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
        is_staff=True,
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


def test_project_detail_non_staff_sees_only_assigned_projects(user, project):
    # user leads the project but is not in project.staff nor is_staff.
    response = _client_for(user).get(f"/api/projects/{project.id}/")
    assert response.status_code == 404

    project.staff.add(user)
    response = _client_for(user).get(f"/api/projects/{project.id}/")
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
    assert response["Content-Disposition"].endswith(".docx\"")


def test_note_export_unknown_sqid(user, case_note):
    response = _client_for(user).get("/api/case-notes/nosuchsqid/export/")
    assert response.status_code == 404


def test_note_export_requires_authentication(case_note):
    response = _client_for().get(f"/api/case-notes/{case_note.sqid}/export/")
    assert response.status_code == 401
