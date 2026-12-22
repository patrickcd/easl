"""Project Memo API tests (issue #69).

Memos record meetings/encounters on a project. Visibility follows the
project rules (management/staff see all, external clinicians only their
assigned projects), and only management/staff may write. Issue #68 adds
the user-set meeting_date (distinct from the audit dates) and the
combined write-up Word export.
"""

import datetime

import pytest
from django.test import Client as DjangoClient
from docx import Document
from easlweb.models import CaseNote, Memo, Project, User
from easlweb.reports.writeup_report import generate_writeup_document

pytestmark = pytest.mark.django_db


def _client_for(user=None) -> DjangoClient:
    http = DjangoClient()
    if user is not None:
        http.force_login(user)
    return http


def _management_user(n: int = 1) -> User:
    return User.objects.create(
        username=f"manager{n}",
        first_name="Mona",
        last_name="Ger",
        email_address=f"mona{n}@example.com",
        user_type=User.UserType.MANAGEMENT,
    )


def _memo_payload(project_id: int, **overrides) -> dict:
    payload = {
        "project_id": project_id,
        "title": "Weekly team meeting",
        "content": "Discussed caseload and upcoming outreach shifts.",
    }
    payload |= overrides
    return payload


# ---------------------------------------------------------------------------
# Authentication & creation
# ---------------------------------------------------------------------------


def test_memo_list_requires_authentication():
    response = _client_for().get("/api/memos/")
    assert response.status_code == 401


def test_staff_can_create_memo(user, project):
    response = _client_for(user).post(
        "/api/memos/", _memo_payload(project.id), content_type="application/json"
    )
    assert response.status_code == 200
    body = response.json()
    assert body["title"] == "Weekly team meeting"
    assert body["content"].startswith("Discussed")
    assert body["project"]["id"] == project.id
    assert body["created_by"]["username"] == user.username
    assert body["updated_by"] is None
    assert body["updated_at"] is None
    assert body["case_notes"] == []
    assert Memo.objects.filter(sqid=body["sqid"]).exists()


def test_create_memo_rejects_title_over_150_chars(user, project):
    response = _client_for(user).post(
        "/api/memos/",
        _memo_payload(project.id, title="x" * 151),
        content_type="application/json",
    )
    assert response.status_code == 422


def test_create_memo_unknown_project(user):
    response = _client_for(user).post(
        "/api/memos/", _memo_payload(99999), content_type="application/json"
    )
    assert response.status_code == 404


def test_external_user_cannot_create_memo(external_user, project):
    response = _client_for(external_user).post(
        "/api/memos/", _memo_payload(project.id), content_type="application/json"
    )
    assert response.status_code == 403
    assert Memo.objects.count() == 0


# ---------------------------------------------------------------------------
# Listing & detail
# ---------------------------------------------------------------------------


def test_list_memos_returns_all_visible(user, project, memo):
    other = Project.objects.create(name="Second project")
    Memo.objects.create(
        project=other,
        created_by=user,
        title="Other project memo",
        content="Not this one.",
    )
    response = _client_for(user).get("/api/memos/")
    assert response.status_code == 200
    assert {m["title"] for m in response.json()} == {
        memo.title,
        "Other project memo",
    }


def test_list_memos_scoped_to_project(user, project, memo):
    other = Project.objects.create(name="Second project")
    Memo.objects.create(
        project=other,
        created_by=user,
        title="Other project memo",
        content="Not this one.",
    )
    response = _client_for(user).get(f"/api/memos/?project_id={project.id}")
    assert response.status_code == 200
    body = response.json()
    assert [m["sqid"] for m in body] == [memo.sqid]


def test_memo_detail_by_sqid(user, memo):
    response = _client_for(user).get(f"/api/memos/{memo.sqid}/")
    assert response.status_code == 200
    body = response.json()
    assert body["sqid"] == memo.sqid
    assert body["title"] == memo.title
    assert body["created_at"] is not None


def test_memo_detail_unknown_sqid(user):
    response = _client_for(user).get("/api/memos/nosuchsqid/")
    assert response.status_code == 404


def test_external_user_sees_only_assigned_project_memos(external_user, project, memo):
    other = Project.objects.create(name="Unassigned project")
    Memo.objects.create(
        project=other,
        created_by=external_user,
        title="Hidden memo",
        content="External user is not assigned here.",
    )
    external_user.assigned_projects.add(memo.project)

    response = _client_for(external_user).get("/api/memos/")
    assert response.status_code == 200
    assert [m["sqid"] for m in response.json()] == [memo.sqid]

    response = _client_for(external_user).get(f"/api/memos/{memo.sqid}/")
    assert response.status_code == 200


def test_external_user_cannot_read_unassigned_project_memo(
    external_user, project, memo
):
    response = _client_for(external_user).get(f"/api/memos/{memo.sqid}/")
    assert response.status_code == 404


# ---------------------------------------------------------------------------
# Update & delete
# ---------------------------------------------------------------------------


def test_update_memo_stamps_updated_by(user, memo):
    editor = _management_user()
    response = _client_for(editor).patch(
        f"/api/memos/{memo.sqid}/",
        _memo_payload(memo.project_id, title="Renamed memo", content="New body."),
        content_type="application/json",
    )
    assert response.status_code == 200
    body = response.json()
    assert body["title"] == "Renamed memo"
    assert body["content"] == "New body."
    assert body["created_by"]["username"] == user.username
    assert body["updated_by"]["username"] == editor.username
    assert body["updated_at"] is not None
    memo.refresh_from_db()
    assert memo.title == "Renamed memo"


def test_patch_keeps_project_when_omitted(user, memo):
    response = _client_for(user).patch(
        f"/api/memos/{memo.sqid}/",
        {"title": "Still same project", "content": "kept"},
        content_type="application/json",
    )
    assert response.status_code == 200
    memo.refresh_from_db()
    assert memo.title == "Still same project"


def test_patch_can_move_memo_to_another_project(user, memo):
    target = Project.objects.create(name="Target project")
    response = _client_for(user).patch(
        f"/api/memos/{memo.sqid}/",
        _memo_payload(target.id),
        content_type="application/json",
    )
    assert response.status_code == 200
    assert response.json()["project"]["id"] == target.id


def test_patch_rejects_title_over_150_chars(user, memo):
    response = _client_for(user).patch(
        f"/api/memos/{memo.sqid}/",
        _memo_payload(memo.project_id, title="x" * 151),
        content_type="application/json",
    )
    assert response.status_code == 422


def test_external_user_cannot_update_memo(external_user, project, memo):
    external_user.assigned_projects.add(project)
    response = _client_for(external_user).patch(
        f"/api/memos/{memo.sqid}/",
        _memo_payload(project.id, title="Tampered"),
        content_type="application/json",
    )
    assert response.status_code == 404
    memo.refresh_from_db()
    assert memo.title == "Homeless outreach team meeting"


def test_delete_memo_detaches_case_notes(user, memo, case_note):
    case_note.memo = memo
    case_note.save()
    response = _client_for(user).delete(f"/api/memos/{memo.sqid}/")
    assert response.status_code == 200
    assert response.json()["sqid"] == memo.sqid
    assert not Memo.objects.filter(pk=memo.pk).exists()
    case_note.refresh_from_db()
    assert case_note.memo is None
    # The note itself survives the memo's deletion.
    assert CaseNote.objects.filter(pk=case_note.pk).exists()


def test_external_user_cannot_delete_memo(external_user, project, memo):
    response = _client_for(external_user).delete(f"/api/memos/{memo.sqid}/")
    assert response.status_code == 404
    assert Memo.objects.filter(pk=memo.pk).exists()


# ---------------------------------------------------------------------------
# Case note linkage (CaseNote.memo backref)
# ---------------------------------------------------------------------------


def test_case_note_can_link_to_memo(user, memo):
    response = _client_for(user).post(
        "/api/case-notes/",
        {
            "project_id": memo.project_id,
            "memo_id": memo.id,
            "content": "In-meeting note",
        },
        content_type="application/json",
    )
    assert response.status_code == 200
    body = response.json()
    assert body["memo"]["sqid"] == memo.sqid
    assert body["memo"]["title"] == memo.title

    memo_response = _client_for(user).get(f"/api/memos/{memo.sqid}/")
    note_refs = memo_response.json()["case_notes"]
    assert [n["sqid"] for n in note_refs] == [body["sqid"]]


# ---------------------------------------------------------------------------
# Meeting date (issue #68)
# ---------------------------------------------------------------------------


def test_create_memo_with_meeting_date(user, project):
    response = _client_for(user).post(
        "/api/memos/",
        _memo_payload(project.id, meeting_date="2024-03-14"),
        content_type="application/json",
    )
    assert response.status_code == 200
    assert response.json()["meeting_date"] == "2024-03-14"


def test_create_memo_defaults_to_null_meeting_date(user, project):
    response = _client_for(user).post(
        "/api/memos/", _memo_payload(project.id), content_type="application/json"
    )
    assert response.status_code == 200
    assert response.json()["meeting_date"] is None


def test_patch_meeting_date(user, memo):
    response = _client_for(user).patch(
        f"/api/memos/{memo.sqid}/",
        {"title": memo.title, "content": memo.content, "meeting_date": "2024-03-14"},
        content_type="application/json",
    )
    assert response.status_code == 200
    assert response.json()["meeting_date"] == "2024-03-14"
    memo.refresh_from_db()
    assert memo.meeting_date is not None
    # The write-up date (created_at) is never touched by meeting_date.
    assert response.json()["created_at"] is not None


def test_patch_without_meeting_date_leaves_it_unchanged(user, memo):
    memo.meeting_date = datetime.date(2024, 3, 14)
    memo.save()
    response = _client_for(user).patch(
        f"/api/memos/{memo.sqid}/",
        {"title": memo.title, "content": memo.content},
        content_type="application/json",
    )
    assert response.status_code == 200
    assert response.json()["meeting_date"] == "2024-03-14"


def test_patching_note_without_meeting_date_keeps_it(user, memo):
    response = _client_for(user).post(
        "/api/case-notes/",
        {
            "project_id": memo.project_id,
            "memo_id": memo.id,
            "meeting_date": "2024-03-14",
            "content": "In-meeting note",
        },
        content_type="application/json",
    )
    sqid = response.json()["sqid"]

    response = _client_for(user).patch(
        f"/api/case-notes/{sqid}/",
        {"project_id": memo.project_id, "memo_id": memo.id, "content": "Edited"},
        content_type="application/json",
    )
    assert response.status_code == 200
    assert response.json()["meeting_date"] == "2024-03-14"


def test_case_note_accepts_meeting_date(user, memo):
    response = _client_for(user).post(
        "/api/case-notes/",
        {
            "project_id": memo.project_id,
            "memo_id": memo.id,
            "meeting_date": "2024-03-14",
            "content": "In-meeting note",
        },
        content_type="application/json",
    )
    assert response.status_code == 200
    assert response.json()["meeting_date"] == "2024-03-14"


# ---------------------------------------------------------------------------
# Write-up Word export (issue #68)
# ---------------------------------------------------------------------------


def test_export_memo_returns_docx_attachment(user, memo, case_note):
    case_note.memo = memo
    case_note.save()
    response = _client_for(user).get(f"/api/memos/{memo.sqid}/export/")
    assert response.status_code == 200
    assert response["Content-Type"] == (
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    )
    assert "attachment" in response["Content-Disposition"]
    assert response["Content-Disposition"].endswith('.docx"')


def test_export_memo_filename_uses_project_and_date(user, memo, case_note):
    case_note.memo = memo
    case_note.save()
    memo.meeting_date = datetime.date(2024, 3, 14)
    memo.save()
    response = _client_for(user).get(f"/api/memos/{memo.sqid}/export/")
    assert (
        "WriteUp_street-outreach-service_2024-03-14.docx"
        in response["Content-Disposition"]
    )


def test_export_memo_filename_falls_back_to_created_date(user, memo):
    response = _client_for(user).get(f"/api/memos/{memo.sqid}/export/")
    assert "WriteUp_street-outreach-service_" in response["Content-Disposition"]


def test_export_memo_document_combines_memo_and_notes(user, memo, case_note):
    case_note.memo = memo
    case_note.save()
    # Read via the generator (the response body is streamed and its
    # attribute is invisible to static checks); the endpoint tests above
    # pin the HTTP contract, this one pins the document content.
    doc = Document(generate_writeup_document(memo))
    text = "\n".join(p.text for p in doc.paragraphs)
    assert memo.title in text
    assert case_note.client.display_name in text
    assert "Meeting:" in text
    assert "Written up:" in text
    # The note's markdown body rendered into document text (markers stripped).
    assert "The patient presented with anxiety" in text


def test_export_memo_excludes_notes_from_other_projects(user, memo, case_note, borough):
    """The export inherits the memo's project-scoped visibility: a note
    linked to the memo from another project (the note API does not force
    memo/project consistency) must not leak into the document."""
    case_note.memo = memo
    case_note.save()

    other_project = Project.objects.create(name="Other project")
    other_note = CaseNote.objects.create(
        project=other_project,
        author=user,
        memo=memo,
        content="Cross-project secret",
    )
    unattached = CaseNote.objects.create(
        author=user,
        memo=memo,
        content="No project at all",
    )

    doc = Document(generate_writeup_document(memo))
    text = "\n".join(p.text for p in doc.paragraphs)
    assert "The patient presented with anxiety" in text  # same-project note
    assert "Cross-project secret" not in text
    assert "No project at all" not in text
    assert other_note.client is None
    assert unattached.pk is not None  # both notes survive, just not exported


def test_export_memo_requires_authentication(memo):
    response = _client_for().get(f"/api/memos/{memo.sqid}/export/")
    assert response.status_code == 401


def test_export_memo_unknown_sqid(user, memo):
    response = _client_for(user).get("/api/memos/nosuchsqid/export/")
    assert response.status_code == 404


def test_export_memo_external_assigned_user_can_download(
    external_user, memo, case_note
):
    case_note.memo = memo
    case_note.save()
    external_user.assigned_projects.add(memo.project)
    response = _client_for(external_user).get(f"/api/memos/{memo.sqid}/export/")
    assert response.status_code == 200


def test_export_memo_external_unassigned_user_gets_404(external_user, memo):
    response = _client_for(external_user).get(f"/api/memos/{memo.sqid}/export/")
    assert response.status_code == 404


def test_patching_note_without_memo_id_clears_link(user, memo, case_note):
    case_note.memo = memo
    case_note.save()
    response = _client_for(user).patch(
        f"/api/case-notes/{case_note.sqid}/",
        {
            "project_id": memo.project_id,
            "client_id": None,
            "content": case_note.content,
        },
        content_type="application/json",
    )
    assert response.status_code == 200
    assert response.json()["memo"] is None
    case_note.refresh_from_db()
    assert case_note.memo is None
