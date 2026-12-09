"""Tests for the target-progress endpoints (SPA contract/project pages)."""

from datetime import date, datetime, timezone as dt_timezone

import pytest
from django.test import Client as DjangoClient
from easlweb.models import Project, Target, TaskRecord, User

pytestmark = pytest.mark.django_db

# Fixed period for predictable proration maths: 1 Apr – 30 Jun 2026 (91 days).
PERIOD_START = date(2026, 4, 1)
PERIOD_END = date(2026, 6, 30)


def _client_for(user=None) -> DjangoClient:
    http = DjangoClient()
    if user is not None:
        http.force_login(user)
    return http


def _make_task(project, user, day: date) -> TaskRecord:
    return TaskRecord.objects.create(
        project=project,
        staff=user,
        date=datetime(day.year, day.month, day.day, 12, 0, tzinfo=dt_timezone.utc),
        task_type=TaskRecord.TaskType.OTHER,
        interaction_type=TaskRecord.InteractionType.F2F,
    )


def _staff_user() -> User:
    # Project endpoints require Django's is_staff flag or project.staff
    # membership (same pattern as test_detail_endpoints.py).
    return User.objects.create(
        username="staffuser",
        email_address="staff@example.com",
        is_staff=True,
        user_type=User.UserType.INTERNAL_STAFF,
    )


def _make_target(project, name: str, value, start: date, end: date) -> Target:
    return Target.objects.create(
        project=project, name=name, target_value=value, start_date=start, end_date=end
    )


def test_contract_progress_prorates_and_counts(user, contract, project):
    # Annual target of 100 overlapping the 91-day period by 91/365.
    _make_target(project, "Annual delivery", 100, date(2026, 1, 1), date(2026, 12, 31))
    _make_task(project, user, date(2026, 4, 2))
    _make_task(project, user, date(2026, 6, 30))  # boundary: last day counts
    _make_task(project, user, date(2026, 3, 31))  # before the period
    _make_task(project, user, date(2026, 7, 1))  # after the period

    response = _client_for(user).get(
        f"/api/contracts/{contract.id}/target-progress/",
        {"period_start": "2026-04-01", "period_end": "2026-06-30"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["period_start"] == "2026-04-01"
    assert len(body["rows"]) == 1
    row = body["rows"][0]
    assert row["project_id"] == project.id
    assert row["target_name"] == "Annual delivery"
    assert row["delivered"] == 2  # inclusive boundaries, outside tasks excluded
    assert row["target_value"] == round(100 * 91 / 365, 2)  # 24.93
    assert row["pct"] == round(2 / (100 * 91 / 365) * 100, 1)


def test_target_fully_inside_period_is_not_prorated(user, contract, project):
    _make_target(project, "Sprint", 10, date(2026, 4, 1), date(2026, 4, 30))
    _make_task(project, user, date(2026, 4, 15))
    response = _client_for(user).get(
        f"/api/contracts/{contract.id}/target-progress/",
        {"period_start": "2026-04-01", "period_end": "2026-06-30"},
    )
    row = response.json()["rows"][0]
    assert row["target_value"] == 10
    assert row["pct"] == 10.0


def test_target_ending_on_period_start_counts_one_day(user, contract, project):
    _make_target(project, "Tail end", 31, date(2026, 3, 1), date(2026, 4, 1))
    response = _client_for(user).get(
        f"/api/contracts/{contract.id}/target-progress/",
        {"period_start": "2026-04-01", "period_end": "2026-06-30"},
    )
    row = response.json()["rows"][0]
    assert row["target_value"] == round(31 * 1 / 32, 2)  # single overlap day


def test_target_outside_period_excluded(user, contract, project):
    _make_target(project, "Last year", 100, date(2025, 1, 1), date(2025, 12, 31))
    response = _client_for(user).get(
        f"/api/contracts/{contract.id}/target-progress/",
        {"period_start": "2026-04-01", "period_end": "2026-06-30"},
    )
    assert response.status_code == 200
    assert response.json()["rows"] == []


def test_zero_target_value_gives_null_pct(user, contract, project):
    _make_target(project, "Zero", 0, date(2026, 1, 1), date(2026, 12, 31))
    _make_task(project, user, date(2026, 5, 5))
    response = _client_for(user).get(
        f"/api/contracts/{contract.id}/target-progress/",
        {"period_start": "2026-04-01", "period_end": "2026-06-30"},
    )
    row = response.json()["rows"][0]
    assert row["target_value"] == 0.0
    assert row["delivered"] == 1
    assert row["pct"] is None


def test_rows_ordered_by_project_then_target(user, contract, project):
    other = Project.objects.create(name="Aftercare", contract=contract)
    _make_target(project, "Yearly", 100, date(2026, 1, 1), date(2026, 12, 31))
    _make_target(project, "Monthly", 10, date(2026, 6, 1), date(2026, 6, 30))
    _make_target(other, "Weekly", 2, date(2026, 5, 1), date(2026, 5, 7))
    response = _client_for(user).get(
        f"/api/contracts/{contract.id}/target-progress/",
        {"period_start": "2026-04-01", "period_end": "2026-06-30"},
    )
    rows = response.json()["rows"]
    # Projects alphabetical; within a project by target start_date.
    assert [(r["project_name"], r["target_name"]) for r in rows] == [
        ("Aftercare", "Weekly"),
        ("Street Outreach Service", "Yearly"),
        ("Street Outreach Service", "Monthly"),
    ]


def test_progress_requires_authentication(contract):
    response = _client_for().get(
        f"/api/contracts/{contract.id}/target-progress/",
        {"period_start": "2026-04-01", "period_end": "2026-06-30"},
    )
    assert response.status_code == 401


def test_reversed_period_rejected(user, contract):
    response = _client_for(user).get(
        f"/api/contracts/{contract.id}/target-progress/",
        {"period_start": "2026-06-30", "period_end": "2026-04-01"},
    )
    assert response.status_code == 422


def test_unknown_contract_404(user):
    response = _client_for(user).get(
        "/api/contracts/999999/target-progress/",
        {"period_start": "2026-04-01", "period_end": "2026-06-30"},
    )
    assert response.status_code == 404


def test_project_progress_scoped_to_project(contract, project):
    staff = _staff_user()
    other = Project.objects.create(name="Aftercare", contract=contract)
    _make_target(project, "Proj target", 10, date(2026, 1, 1), date(2026, 12, 31))
    _make_target(other, "Other target", 10, date(2026, 1, 1), date(2026, 12, 31))
    _make_task(project, staff, date(2026, 5, 5))
    response = _client_for(staff).get(
        f"/api/projects/{project.id}/target-progress/",
        {"period_start": "2026-04-01", "period_end": "2026-06-30"},
    )
    assert response.status_code == 200
    rows = response.json()["rows"]
    assert [r["target_name"] for r in rows] == ["Proj target"]
    assert rows[0]["delivered"] == 1


def test_project_progress_hidden_from_unassigned_clinician(user, project):
    external = User.objects.create(
        username="external@example.com",
        email_address="external@example.com",
        user_type=User.UserType.EXTERNAL_CLINICIAN,
    )
    response = _client_for(external).get(
        f"/api/projects/{project.id}/target-progress/",
        {"period_start": "2026-04-01", "period_end": "2026-06-30"},
    )
    assert response.status_code == 404  # same rule as get_project

    project.staff.add(external)
    response = _client_for(external).get(
        f"/api/projects/{project.id}/target-progress/",
        {"period_start": "2026-04-01", "period_end": "2026-06-30"},
    )
    assert response.status_code == 200
