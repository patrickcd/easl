"""Tests for the SPA detail endpoints (client, project, task, note, export)."""

from datetime import timedelta

import pytest
from django.test import Client as DjangoClient
from django.utils import timezone
from easlweb.models import CaseNote, Client, Project, User

pytestmark = pytest.mark.django_db


def _client_for(user=None) -> DjangoClient:
    http = DjangoClient()
    if user is not None:
        http.force_login(user)
    return http


def _staff_user(n: int = 1) -> User:
    return User.objects.create(
        username=f"staffuser{n}",
        first_name="Stella",
        last_name="Admin",
        email_address=f"stella{n}@example.com",
        user_type=User.UserType.MANAGEMENT,
    )


# ---------------------------------------------------------------------------
# Client detail
# ---------------------------------------------------------------------------


def test_client_detail_requires_authentication(client):
    response = _client_for().get(f"/api/clients/{client.sqid}/")
    assert response.status_code == 401


def test_client_detail_by_sqid(user, client):
    response = _client_for(user).get(f"/api/clients/{client.sqid}/")
    assert response.status_code == 200
    body = response.json()
    assert body["sqid"] == client.sqid
    assert body["display_name"] == client.display_name
    assert body["borough_name"] == client.borough.name
    assert body["identifying_features"] == client.identifying_features


def test_client_detail_unknown_sqid(user, client):
    response = _client_for(user).get("/api/clients/nosuchsqid/")
    assert response.status_code == 404


# ---------------------------------------------------------------------------
# Project detail
# ---------------------------------------------------------------------------


def test_project_detail_staff_sees_any_project(project):
    response = _client_for(_staff_user()).get(f"/api/projects/{project.id}/")
    assert response.status_code == 200
    body = response.json()
    assert body["id"] == project.id
    assert body["name"] == project.name
    assert body["contract_id"] == project.contract_id
    assert body["contract_name"] == project.contract.name


def test_external_user_sees_only_assigned_projects(external_user, project):
    # The external user leads the project but is not in project.staff.
    response = _client_for(external_user).get(f"/api/projects/{project.id}/")
    assert response.status_code == 404

    project.staff.add(external_user)
    response = _client_for(external_user).get(f"/api/projects/{project.id}/")
    assert response.status_code == 200


def test_project_detail_unknown_id(user):
    response = _client_for(user).get("/api/projects/999999/")
    assert response.status_code == 404


def test_projects_list_ordered_by_name(project):
    """The home page's project cards must render in a deterministic order."""
    contract = project.contract
    Project.objects.create(name="Zebra Outreach", contract=contract)
    Project.objects.create(name="Aardvark Outreach", contract=contract)

    response = _client_for(_staff_user()).get("/api/projects/")

    names = [p["name"] for p in response.json()]
    assert names == sorted(names)


# ---------------------------------------------------------------------------
# Project clients (issue #35: home -> project -> client navigation)
# ---------------------------------------------------------------------------


def _make_client(n: int) -> Client:
    return Client.objects.create(first_name=f"Case{n}", alias=f"C{n}")


def _make_note(project, client, author, content, minutes_ago=0):
    # timestamp is auto_now_add, so it is backdated via queryset update.
    note = CaseNote.objects.create(
        project=project,
        client=client,
        author=author,
        content=content,
    )
    CaseNote.objects.filter(pk=note.pk).update(
        timestamp=timezone.now() - timedelta(minutes=minutes_ago)
    )
    note.refresh_from_db()
    return note


def test_project_clients_requires_authentication(project):
    response = _client_for().get(f"/api/projects/{project.id}/clients/")
    assert response.status_code == 401


def test_project_clients_unknown_id(user):
    response = _client_for(user).get("/api/projects/999999/clients/")
    assert response.status_code == 404


def test_project_clients_lists_clients_with_notes(user, project, client):
    other = _make_client(2)
    _make_note(project, client, user, "First contact, outreach begun", minutes_ago=60)
    _make_note(project, other, user, "X" * 150, minutes_ago=30)

    response = _client_for(user).get(f"/api/projects/{project.id}/clients/")
    assert response.status_code == 200
    body = response.json()

    # Clients ordered by their most recent note's created date: 'other'
    # (30 min ago) first.
    assert [c["display_name"] for c in body] == [
        other.display_name,
        client.display_name,
    ]
    first = body[0]
    assert first["sqid"] == other.sqid
    assert first["identity_status"] == other.identity_status
    # Client entries only: no per-client note payload (issue #72).
    assert set(first) == {"id", "sqid", "display_name", "identity_status"}


def test_project_clients_caps_at_twelve(user, project):
    by_sqid = {}
    for i in range(14):
        made = _make_client(i)
        by_sqid[made.sqid] = i
        _make_note(project, made, user, f"Note {i}", minutes_ago=i)

    response = _client_for(user).get(f"/api/projects/{project.id}/clients/")
    body = response.json()
    assert len(body) == 12
    # Newest notes first: clients 0-11; the two oldest fall off the end.
    expected = [sqid for sqid, _ in sorted(by_sqid.items(), key=lambda kv: kv[1])][:12]
    assert [c["sqid"] for c in body] == expected


def test_project_clients_orders_by_note_created_date(user, project, client):
    # Ranking is by note created date (issue #72): editing an old note
    # does not promote the client above newer notes.
    old = _make_note(project, client, user, "Old note", minutes_ago=1000)
    CaseNote.objects.filter(pk=old.pk).update(
        last_updated_at=timezone.now(),
    )
    other = _make_client(3)
    _make_note(project, other, user, "Newer note", minutes_ago=500)

    response = _client_for(user).get(f"/api/projects/{project.id}/clients/")
    body = response.json()
    assert [c["sqid"] for c in body] == [other.sqid, client.sqid]


def test_project_clients_skips_unattached_notes(user, project, client):
    CaseNote.objects.create(
        project=project,
        client=None,
        author=user,
        content="Quick note before a client was picked",
    )
    _make_note(project, client, user, "Attached note")

    response = _client_for(user).get(f"/api/projects/{project.id}/clients/")
    body = response.json()
    assert [c["sqid"] for c in body] == [client.sqid]


def test_project_clients_external_user_sees_only_assigned(
    external_user,
    project,
    client,
):
    _make_note(project, client, external_user, "External note")
    response = _client_for(external_user).get(f"/api/projects/{project.id}/clients/")
    assert response.status_code == 404

    project.staff.add(external_user)
    response = _client_for(external_user).get(f"/api/projects/{project.id}/clients/")
    assert response.status_code == 200
    body = response.json()
    assert [c["sqid"] for c in body] == [client.sqid]


# ---------------------------------------------------------------------------
# Task / note detail payloads
# ---------------------------------------------------------------------------


def test_task_detail_includes_client_sqid(user, task_record, client):
    response = _client_for(user).get(f"/api/task-records/{task_record.sqid}/")
    assert response.status_code == 200
    body = response.json()
    assert body["clients"][0]["sqid"] == client.sqid


def test_note_detail_includes_attachments(user, case_note, case_note_attachment):
    response = _client_for(user).get(f"/api/case-notes/{case_note.sqid}/")
    assert response.status_code == 200
    body = response.json()
    assert len(body["attachments"]) == 1
    assert body["attachments"][0]["original_filename"] == (
        case_note_attachment.original_filename
    )
    assert body["attachments"][0]["size_bytes"] == case_note_attachment.size_bytes


# ---------------------------------------------------------------------------
# Case note docx export
# ---------------------------------------------------------------------------


def test_note_export_returns_docx_attachment(user, case_note):
    response = _client_for(user).get(f"/api/case-notes/{case_note.sqid}/export/")
    assert response.status_code == 200
    assert response["Content-Type"] == (
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    )
    assert "attachment" in response["Content-Disposition"]
    assert response["Content-Disposition"].endswith('.docx"')


def test_note_export_unknown_sqid(user, case_note):
    response = _client_for(user).get("/api/case-notes/nosuchsqid/export/")
    assert response.status_code == 404


def test_note_export_requires_authentication(case_note):
    response = _client_for().get(f"/api/case-notes/{case_note.sqid}/export/")
    assert response.status_code == 401


# ---------------------------------------------------------------------------
# Note edit permissions (author or staff, matching CaseNoteUpdateView)
# ---------------------------------------------------------------------------


def _note_payload(case_note) -> dict:
    return {
        "project_id": case_note.project_id,
        "client_id": case_note.client_id,
        "task_record_id": case_note.task_record_id,
        "content": case_note.content,
    }


def test_author_can_edit_note(user, case_note):
    response = _client_for(user).patch(
        f"/api/case-notes/{case_note.sqid}/",
        _note_payload(case_note),
        content_type="application/json",
    )
    assert response.status_code == 200


def test_staff_can_edit_other_users_note(user, case_note):
    other = User.objects.create(
        username="author2",
        first_name="Other",
        last_name="Author",
        email_address="author2@example.com",
    )
    case_note.author = other
    case_note.save()

    payload = _note_payload(case_note) | {"content": "Staff edited"}
    response = _client_for(_staff_user()).patch(
        f"/api/case-notes/{case_note.sqid}/",
        payload,
        content_type="application/json",
    )
    assert response.status_code == 200
    case_note.refresh_from_db()
    assert case_note.content == "Staff edited"


def test_external_user_cannot_edit_note(user, case_note, external_user):
    # Notes are editable by management and staff (any note); the EXTERNAL
    # role is read-only, so it may not edit even its own would-be notes.
    case_note.author = external_user
    case_note.save()

    response = _client_for(external_user).patch(
        f"/api/case-notes/{case_note.sqid}/",
        _note_payload(case_note),
        content_type="application/json",
    )
    assert response.status_code == 404


def test_staff_can_autosave_other_users_note_content(user, case_note):
    other = User.objects.create(
        username="author4",
        first_name="Other",
        last_name="Author",
        email_address="author4@example.com",
    )
    case_note.author = other
    case_note.save()

    response = _client_for(_staff_user()).patch(
        f"/api/case-notes/{case_note.sqid}/content/",
        {"content": "Autosaved by staff"},
        content_type="application/json",
    )
    assert response.status_code == 200
    case_note.refresh_from_db()
    assert case_note.content == "Autosaved by staff"


# ---------------------------------------------------------------------------
# Note deletion (issue #68 write-up section removal)
# ---------------------------------------------------------------------------


def test_staff_can_delete_note(user, case_note):
    response = _client_for(user).delete(f"/api/case-notes/{case_note.sqid}/")
    assert response.status_code == 200
    assert not CaseNote.objects.filter(pk=case_note.pk).exists()


def test_external_user_cannot_delete_note(external_user, case_note):
    response = _client_for(external_user).delete(f"/api/case-notes/{case_note.sqid}/")
    assert response.status_code == 404
    assert CaseNote.objects.filter(pk=case_note.pk).exists()


def test_delete_note_requires_authentication(case_note):
    response = _client_for().delete(f"/api/case-notes/{case_note.sqid}/")
    assert response.status_code == 401
    assert CaseNote.objects.filter(pk=case_note.pk).exists()
