"""Contract: task records — creation, ownership, audit.

Scenarios live in ../features/task_records.feature; the human-audited
steps below translate them onto the API.
"""

from pathlib import Path

import pytest
from django.utils import timezone
from easlweb.models import TaskRecord
from pytest_bdd import given, parsers, scenarios, then, when

from .api import (
    choice_code,
    session_for,
    task_record_history_path,
    task_record_path,
    task_records_path,
)
from .shared_steps import *  # star import: brings the shared BDD steps into this module

pytestmark = pytest.mark.django_db

FEATURES_DIR = Path(__file__).resolve().parent.parent / "features"

scenarios(str(FEATURES_DIR / "task_records.feature"))


def _task_payload(ctx, **overrides):
    payload = {
        "project_id": ctx["project"].id,
        "client_ids": [],
        "date": timezone.now().isoformat(),
        "task_type": choice_code(TaskRecord.TaskType.choices, "Reflective Practice"),
        "interaction_type": TaskRecord.InteractionType.F2F,
        "details": "",
    }
    payload.update(overrides)
    return payload


# --- Given: arrangement (ORM allowed) ----------------------------------------


@given(parsers.parse('{name} recorded a "{task_type}" task with details "{details}"'))
def recorded_task(ctx, name, task_type, details):
    task = TaskRecord.objects.create(
        project=ctx["project"],
        staff=ctx["users"][name],
        date=timezone.now(),
        task_type=choice_code(TaskRecord.TaskType.choices, task_type),
        interaction_type=TaskRecord.InteractionType.F2F,
        details=details,
    )
    ctx["task_sqid"] = task.sqid


# --- When: act, through HTTP only ---------------------------------------------


@when(
    parsers.parse(
        '{name} records a "{task_type}" task in the project,'
        " face-to-face, covering {sessions} session"
    )
)
def records_task(ctx, name, task_type, sessions):
    payload = _task_payload(
        ctx,
        task_type=choice_code(TaskRecord.TaskType.choices, task_type),
        sessions_taken=sessions,
    )
    ctx["actor"] = name
    ctx["response"] = session_for(ctx, name).post(task_records_path(), payload)
    if ctx["response"].status_code == 200:
        ctx["task_sqid"] = ctx["response"].body["sqid"]


@when(parsers.parse('{name} changes the task record details to "{details}"'))
def changes_task_details(ctx, name, details):
    session = session_for(ctx, name)
    # Round-trip through the API: resubmit the record as last read, with
    # only the details changed — what the SPA's edit form does.
    current = session.get(task_record_path(ctx["task_sqid"])).body
    payload = {
        "project_id": current["project"]["id"],
        "client_ids": [client["id"] for client in current["clients"]],
        "date": current["date"],
        "task_type": current["task_type"],
        "interaction_type": current["interaction_type"],
        "details": details,
        "sessions_taken": current["sessions_taken"],
    }
    ctx["actor"] = name
    ctx["response"] = session.patch(task_record_path(ctx["task_sqid"]), payload)


# --- Then: assert, on JSON responses only -------------------------------------


@then(parsers.parse("the task record appears in {name}'s task records"))
def appears_in_their_task_records(ctx, name):
    body = session_for(ctx, name).get(task_records_path()).body
    assert any(record["sqid"] == ctx["task_sqid"] for record in body)


@then(parsers.parse('the task record shows type "{task_type}" and {sessions} session'))
def shows_type_and_sessions(ctx, task_type, sessions):
    body = session_for(ctx, ctx["actor"]).get(task_record_path(ctx["task_sqid"])).body
    assert body["task_type"] == choice_code(TaskRecord.TaskType.choices, task_type)
    assert body["sessions_taken"] == sessions


@then(parsers.parse('the task record shows details "{details}"'))
def shows_details(ctx, details):
    body = session_for(ctx, ctx["actor"]).get(task_record_path(ctx["task_sqid"])).body
    assert body["details"] == details


@then(parsers.parse('the task record still shows details "{details}"'))
def still_shows_details(ctx, details):
    body = session_for(ctx, ctx["actor"]).get(task_record_path(ctx["task_sqid"])).body
    assert body["details"] == details


@then("the system refuses the edit as forbidden")
def refuses_edit_as_forbidden(ctx):
    assert ctx["response"].status_code == 403


@then(
    parsers.parse(
        "the task record history shows an edit by {name}"
        ' from "{old_value}" to "{new_value}"'
    )
)
def history_shows_edit(ctx, name, old_value, new_value):
    entries = (
        session_for(ctx, ctx["actor"])
        .get(task_record_history_path(ctx["task_sqid"]))
        .body
    )
    updates = [entry for entry in entries if entry["action"] == "updated"]
    assert updates, "no update entry in the task record history"
    entry = updates[0]
    assert entry["actor"]["full_name"] == name
    details_changes = [
        change for change in entry["changes"] if change["field"] == "Details"
    ]
    assert details_changes, f"no Details change among {entry['changes']}"
    assert details_changes[0]["old"] == old_value
    assert details_changes[0]["new"] == new_value
