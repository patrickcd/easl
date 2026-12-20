"""API permission regression tests.

Org policy: MANAGEMENT sees and changes everything; STAFF read all data,
create Task Records and Case Notes, update their own Task Records and any
Case Note. The write constraints tested here: users must not be able to
edit other users' TaskRecords, and external clinicians are read-only.
"""

import pytest
from django.test import Client as DjangoClient
from django.utils import timezone
from easlweb.models import TaskRecord, User

pytestmark = pytest.mark.django_db


def _client_for(user) -> DjangoClient:
    http = DjangoClient()
    http.force_login(user)
    return http


def _patch_payload(task_record: TaskRecord, details: str) -> dict:
    return {
        "project_id": task_record.project_id,
        "client_ids": list(task_record.clients.values_list("id", flat=True)),
        "date": task_record.date.isoformat(),
        "task_type": task_record.task_type,
        "interaction_type": task_record.interaction_type,
        "details": details,
        "sessions_taken": task_record.sessions_taken,
    }


def test_cannot_patch_other_users_task_record(user, task_record):
    other = User.objects.create(
        username="intruder",
        first_name="Not",
        last_name="Owner",
        email_address="intruder@example.com",
    )

    response = _client_for(other).patch(
        f"/api/task-records/{task_record.sqid}/",
        _patch_payload(task_record, "tampered"),
        content_type="application/json",
    )

    # 403, not 404: the record is readable via the detail endpoint, so
    # a disallowed edit must not pretend it does not exist.
    assert response.status_code == 403
    task_record.refresh_from_db()
    assert task_record.details != "tampered"


def test_can_patch_own_task_record(user, task_record):
    response = _client_for(user).patch(
        f"/api/task-records/{task_record.sqid}/",
        _patch_payload(task_record, "updated by self"),
        content_type="application/json",
    )

    assert response.status_code == 200
    task_record.refresh_from_db()
    assert task_record.details == "updated by self"


def test_external_clinician_cannot_patch_own_task_record(external_user, project):
    # An EXTERNAL user editing *another* user's record would already be
    # denied by the ownership rule; owning the record isolates the
    # read-only guard.
    task_record = TaskRecord.objects.create(
        project=project,
        staff=external_user,
        date=timezone.now(),
        task_type=TaskRecord.TaskType.REFLECTIVE,
        interaction_type=TaskRecord.InteractionType.F2F,
        details="external note",
    )

    response = _client_for(external_user).patch(
        f"/api/task-records/{task_record.sqid}/",
        _patch_payload(task_record, "tampered"),
        content_type="application/json",
    )

    assert response.status_code == 403
    task_record.refresh_from_db()
    assert task_record.details == "external note"


def test_task_patch_requires_authentication(task_record):
    response = DjangoClient().patch(
        f"/api/task-records/{task_record.sqid}/",
        _patch_payload(task_record, "anonymous"),
        content_type="application/json",
    )

    assert response.status_code == 401
    task_record.refresh_from_db()
    assert task_record.details != "anonymous"
