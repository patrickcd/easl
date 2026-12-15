"""Tests for the dashboard data API (/api/dashboard/)."""

from datetime import UTC, date, datetime

import pytest
from django.test import Client as DjangoClient
from easlweb.models import Borough, Client, Target, TaskRecord, User

pytestmark = pytest.mark.django_db

# Fixed period so year/quarter/month filters behave deterministically.
WHEN = datetime(2025, 3, 10, 10, 0, tzinfo=UTC)


@pytest.fixture
def user(contract):
    """Dashboard endpoints are management-only (ManagementAuth), so the
    requesting user is management; tasks still credit them as staff."""
    return User.objects.create(
        username="testuser",
        first_name="Alice",
        last_name="Smith",
        email_address="alice@example.com",
        user_type=User.UserType.MANAGEMENT,
    )


def _client_for(user=None) -> DjangoClient:
    http = DjangoClient()
    if user is not None:
        http.force_login(user)
    return http


def _make_task(
    project,
    staff,
    sessions="2.5",
    when=WHEN,
    client_obj=None,
):
    task = TaskRecord.objects.create(
        project=project,
        staff=staff,
        date=when,
        task_type=TaskRecord.TaskType.REFLECTIVE,
        interaction_type=TaskRecord.InteractionType.F2F,
        sessions_taken=sessions,
    )
    if client_obj is not None:
        task.clients.add(client_obj)
    return task


# ---------------------------------------------------------------------------
# Auth
# ---------------------------------------------------------------------------


def test_dashboard_requires_authentication():
    response = _client_for().get("/api/dashboard/kpis/?year=2025")
    assert response.status_code == 401


# ---------------------------------------------------------------------------
# KPIs
# ---------------------------------------------------------------------------


def test_kpis_sum_sessions(user, contract, project, client):
    _make_task(project, user, sessions="2.5", client_obj=client)
    _make_task(project, user, sessions="1.5", client_obj=client)
    response = _client_for(user).get("/api/dashboard/kpis/?year=2025")
    assert response.status_code == 200
    body = response.json()
    assert body["total_sessions_delivered"] == 4.0
    assert body["total_contracts"] == 1
    assert body["total_projects"] == 1


def test_kpis_year_filter_excludes_other_years(user, project):
    _make_task(project, user, when=datetime(2024, 6, 1, tzinfo=UTC))
    response = _client_for(user).get("/api/dashboard/kpis/?year=2025")
    assert response.status_code == 200
    assert response.json()["total_sessions_delivered"] == 0.0


def test_non_numeric_sessions_count_as_zero(user, project):
    """Non-numeric session strings must not crash the endpoints."""
    _make_task(project, user, sessions="two")
    response = _client_for(user).get("/api/dashboard/kpis/?year=2025")
    assert response.status_code == 200
    assert response.json()["total_sessions_delivered"] == 0.0


# ---------------------------------------------------------------------------
# Chart endpoints
# ---------------------------------------------------------------------------


def test_sessions_by_contract(user, contract, project):
    _make_task(project, user, sessions="3")
    _make_task(project, user, sessions="1")
    response = _client_for(user).get("/api/dashboard/sessions-by-contract/?year=2025")
    assert response.status_code == 200
    assert response.json()["items"] == [
        {"name": contract.name, "value": 2.0, "target": None},
    ]


def test_sessions_by_clinician_and_filter(user, project):
    other = User.objects.create(
        username="otherclinician",
        first_name="Bea",
        last_name="Ng",
        email_address="bea@example.com",
    )
    _make_task(project, user, sessions="2")
    _make_task(project, other, sessions="5")

    response = _client_for(user).get("/api/dashboard/sessions-by-clinician/?year=2025")
    items = response.json()["items"]
    assert {i["value"] for i in items} == {1.0}

    filtered = _client_for(user).get(
        f"/api/dashboard/sessions-by-clinician/?year=2025&clinician_id={user.id}"
    )
    items = filtered.json()["items"]
    assert [i["name"] for i in items] == ["Alice Smith"]
    assert items[0]["value"] == 1.0


def test_sessions_by_task_type(user, project):
    _make_task(project, user, sessions="2")
    response = _client_for(user).get("/api/dashboard/sessions-by-task-type/?year=2025")
    assert response.status_code == 200
    assert response.json()["items"] == [
        {"name": "Reflective Practice", "value": 1.0, "target": None},
    ]


def test_sessions_by_project(user, project):
    _make_task(project, user, sessions="2.25")
    response = _client_for(user).get("/api/dashboard/sessions-by-project/?year=2025")
    assert response.status_code == 200
    assert response.json()["items"] == [
        {"name": project.name, "value": 1.0, "target": None},
    ]


def test_project_chart_counts_task_records_and_prorates_target(user, project):
    Target.objects.create(
        project=project,
        name="Annual target",
        target_value=400,
        start_date=date(2025, 1, 1),
        end_date=date(2025, 12, 31),
    )
    _make_task(project, user, sessions="2")
    _make_task(project, user, sessions="")

    response = _client_for(user).get(
        "/api/dashboard/sessions-by-project/?year=2025&quarter=1"
    )

    assert response.status_code == 200
    assert response.json()["items"] == [
        {"name": project.name, "value": 2.0, "target": 98.63},
    ]


def test_contract_chart_aggregates_project_targets(user, contract, project):
    Target.objects.create(
        project=project,
        name="Annual target",
        target_value=400,
        start_date=date(2025, 1, 1),
        end_date=date(2025, 12, 31),
    )
    _make_task(project, user)

    response = _client_for(user).get(
        "/api/dashboard/sessions-by-contract/?year=2025&quarter=1"
    )

    assert response.status_code == 200
    assert response.json()["items"] == [
        {"name": contract.name, "value": 1.0, "target": 98.63},
    ]


def test_sessions_by_project_borough_filter(borough, user, project, client):
    other_borough = Borough.objects.create(name="Camden", ordering_value=2)
    other_client = Client.objects.create(alias="CC", borough=other_borough)
    _make_task(project, user, sessions="2", client_obj=client)
    _make_task(project, user, sessions="8", client_obj=other_client)

    response = _client_for(user).get(
        f"/api/dashboard/sessions-by-project/?year=2025&borough_id={borough.id}"
    )
    assert response.json()["items"] == [
        {"name": project.name, "value": 1.0, "target": None},
    ]


# ---------------------------------------------------------------------------
# Contracts matrix
# ---------------------------------------------------------------------------


def test_contracts_matrix_with_project_rows(user, contract, project):
    _make_task(project, user, sessions="4")
    response = _client_for(user).get("/api/dashboard/contracts-matrix/?year=2025")
    assert response.status_code == 200
    rows = response.json()["rows"]
    assert len(rows) == 1
    row = rows[0]
    assert row["contract_name"] == contract.name
    assert row["sessions_delivered"] == 4.0
    assert row["projects"] == [
        {
            "name": project.name,
            "target_per_quarter": 0.0,
            "target_to_date": 0.0,
            "sessions_delivered": 4.0,
        },
    ]


def test_contracts_matrix_excludes_contracts_without_tasks(
    user,
    contract,
    project,
):
    _make_task(project, user, sessions="4")
    TaskRecord.objects.all().delete()
    response = _client_for(user).get("/api/dashboard/contracts-matrix/?year=2025")
    assert response.json()["rows"] == []


# ---------------------------------------------------------------------------
# Filter options
# ---------------------------------------------------------------------------


def test_filter_options(user, borough, project, client):
    _make_task(project, user, client_obj=client)
    response = _client_for(user).get("/api/dashboard/filter-options/")
    assert response.status_code == 200
    body = response.json()
    assert {"id": borough.id, "name": "Westminster"} in body["boroughs"]
    assert {"id": user.id, "name": "Alice Smith"} in body["clinicians"]


def test_filter_options_clinicians_only_users_with_tasks(user, borough):
    # 'user' (management, for the management-only endpoint) has no tasks,
    # and neither does this idle staff user — neither may be listed.
    User.objects.create(
        username="idler",
        first_name="Ivy",
        last_name="Idle",
        email_address="ivy@example.com",
    )
    response = _client_for(user).get("/api/dashboard/filter-options/")
    body = response.json()
    assert body["clinicians"] == []
    assert body["boroughs"] == [{"id": borough.id, "name": borough.name}]
