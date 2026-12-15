"""Tests for the SPA detail endpoints (client, project, task, note, export)."""

import pytest
from django.test import Client as DjangoClient
from easlweb.models import User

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
        "client_ids": list(case_note.clients.values_list("id", flat=True)),
        "task_record_id": case_note.task_record_id,
        "category": case_note.category,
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
