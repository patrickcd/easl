"""Tests for the /api/activities/ feed endpoint."""

from datetime import timedelta

import pytest
from django.test import Client as DjangoClient
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from easlweb.models import CaseNote, Client, Contract, Project, TaskRecord, User

pytestmark = pytest.mark.django_db

API = "/api/activities/"


def _colleague(n: int = 1) -> User:
    return User.objects.create(
        username=f"colleague{n}",
        first_name="Ben",
        last_name="Okafor",
        email_address=f"ben{n}@example.com",
        user_type=User.UserType.STAFF,
    )


def _logged_in(user) -> DjangoClient:
    client = DjangoClient()
    client.force_login(user)
    return client


def _get(user=None, query=""):
    client = DjangoClient()
    if user is not None:
        client.force_login(user)
    return client.get(API + query)


# ---------------------------------------------------------------------------
# Auth
# ---------------------------------------------------------------------------


def test_requires_authentication():
    response = _get()
    assert response.status_code == 401


# ---------------------------------------------------------------------------
# Merge + ordering
# ---------------------------------------------------------------------------


def test_feed_merges_tasks_and_notes_newest_first(user, task_record, case_note):
    task_record.date = timezone.now() - timedelta(hours=2)
    task_record.save(update_fields=["date"])

    response = _get(user)

    assert response.status_code == 200
    items = response.json()
    assert [i["type"] for i in items] == ["note", "task"]
    assert items[1]["sqid"] == task_record.sqid
    assert items[0]["actor"] == "Alice Smith"


def test_edited_note_bubbles_up_by_last_updated(user, task_record, case_note):
    """Feed orders notes by effective update time, not creation time."""
    task_record.date = timezone.now() - timedelta(days=1)
    task_record.save(update_fields=["date"])
    edited_at = timezone.now() - timedelta(days=5)
    CaseNote.objects.filter(pk=case_note.pk).update(last_updated_at=edited_at)

    items = _get(user).json()

    assert [i["type"] for i in items] == ["task", "note"]
    # DB storage truncates microseconds — compare at second precision.
    stored = parse_datetime(items[1]["timestamp"])
    assert stored is not None
    assert abs((stored - edited_at).total_seconds()) < 1


def test_limit_truncates_feed(user, project, client, case_note):
    for i in range(3):
        CaseNote.objects.create(
            project=project,
            author=user,
            category=CaseNote.NoteCategory.GENERAL,
            content=f"note {i}",
        )
    notes = list(CaseNote.objects.exclude(pk=case_note.pk).order_by("pk"))
    for offset, note in enumerate(notes, start=1):
        CaseNote.objects.filter(pk=note.pk).update(
            timestamp=timezone.now() - timedelta(hours=offset)
        )
    # Back-date the fixture note so the ordering is fully deterministic.
    CaseNote.objects.filter(pk=case_note.pk).update(
        timestamp=timezone.now() - timedelta(hours=4)
    )

    items = _get(user, "?limit=2").json()

    assert len(items) == 2
    assert items[0]["summary"] == CaseNote.NoteCategory.GENERAL.label


# ---------------------------------------------------------------------------
# mine vs all
# ---------------------------------------------------------------------------


def test_mine_excludes_colleague_activity(user, project, client):
    colleague = _colleague()
    CaseNote.objects.create(
        project=project,
        author=colleague,
        category=CaseNote.NoteCategory.GENERAL,
        content="Not the user's business",
    )

    mine = _get(user).json()
    everything = _get(user, "?mine=false").json()

    assert mine == []
    assert len(everything) == 1
    assert everything[0]["actor"] == "Ben Okafor"


def test_all_mode_available_to_any_authenticated_user(project, client):
    """Org policy: all staff see everything — including external clinicians."""
    colleague = _colleague()
    CaseNote.objects.create(
        project=project,
        author=colleague,
        category=CaseNote.NoteCategory.CLINICAL,
        content="Joint assessment",
    )
    external = User.objects.create(
        username="ext@example.com",
        email_address="ext@example.com",
        user_type=User.UserType.EXTERNAL,
    )

    items = _get(external, "?mine=false").json()

    assert len(items) == 1
    assert items[0]["type"] == "note"


def test_contributed_note_counts_as_mine(user, project, client):
    note = CaseNote.objects.create(
        project=project,
        author=_colleague(),
        category=CaseNote.NoteCategory.CLINICAL,
        content="A joint assessment note",
    )
    note.contributors.add(user)

    items = _get(user).json()

    assert [i["type"] for i in items] == ["note"]


# ---------------------------------------------------------------------------
# Filters
# ---------------------------------------------------------------------------


def test_search_filters_by_content(user, task_record, case_note):
    task_record.details = "A unique outreach follow-up"
    task_record.save(update_fields=["details"])

    hit = _get(user, "?q=unique+outreach").json()
    miss = _get(user, "?q=zzz-nothing-matches").json()

    assert [i["sqid"] for i in hit] == [task_record.sqid]
    assert miss == []


@pytest.mark.parametrize("query", ["oh", "DO", "jd"])
@pytest.mark.parametrize("mine", [True, False])
def test_search_matches_client_names_and_aliases(
    user, project, client, task_record, case_note, query, mine
):
    duplicate_match = Client.objects.create(
        first_name="John", last_name="Doe", alias="JD"
    )
    task_record.clients.add(duplicate_match)
    case_note.clients.add(duplicate_match)
    collaborative_note = CaseNote.objects.create(
        project=project,
        author=_colleague(),
        category=CaseNote.NoteCategory.GENERAL,
        content="Collaborative note",
    )
    collaborative_note.clients.add(client, duplicate_match)
    collaborative_note.contributors.add(user)
    unrelated_note = CaseNote.objects.create(
        project=project,
        author=user,
        category=CaseNote.NoteCategory.GENERAL,
        content="Unrelated note",
    )

    response = _get(user, f"?q={query}&mine={str(mine).lower()}")

    assert response.status_code == 200
    items = response.json()
    assert len(items) == 3
    assert {(item["type"], item["sqid"]) for item in items} == {
        ("task", task_record.sqid),
        ("note", case_note.sqid),
        ("note", collaborative_note.sqid),
    }
    assert ("note", unrelated_note.sqid) not in {
        (item["type"], item["sqid"]) for item in items
    }


def test_type_filter(user, task_record, case_note):
    tasks_only = _get(user, "?type=task").json()
    notes_only = _get(user, "?type=note").json()

    assert [i["sqid"] for i in tasks_only] == [task_record.sqid]
    assert [i["sqid"] for i in notes_only] == [case_note.sqid]


def test_task_and_note_category_filters(user, task_record, case_note):
    assert _get(user, "?type=task&task_type=OTHER").json() == []
    assert [
        i["sqid"] for i in _get(user, "?type=task&task_type=REFLECTIVE").json()
    ] == [task_record.sqid]
    assert [
        i["sqid"] for i in _get(user, "?type=note&note_category=CLINICAL").json()
    ] == [case_note.sqid]


def test_project_filter(user, project, contract, task_record):
    other_project = Project.objects.create(
        name="Another Project", contract=contract, lead_practitioner=user
    )
    TaskRecord.objects.create(
        project=other_project,
        staff=user,
        date=timezone.now(),
        task_type=TaskRecord.TaskType.OTHER,
        interaction_type=TaskRecord.InteractionType.TELEPHONE,
        details="Elsewhere",
    )

    items = _get(user, f"?project_id={project.id}&mine=false").json()

    assert [i["sqid"] for i in items] == [task_record.sqid]


def test_contract_filter_spans_projects(user, project, contract, task_record):
    """Contract scoping aggregates activity across all of the contract's projects."""
    second_project = Project.objects.create(
        name="Second Project", contract=contract, lead_practitioner=user
    )
    second_task = TaskRecord.objects.create(
        project=second_project,
        staff=user,
        date=timezone.now(),
        task_type=TaskRecord.TaskType.OTHER,
        interaction_type=TaskRecord.InteractionType.TELEPHONE,
        details="On another project under the same contract",
    )
    other_contract = Contract.objects.create(name="Other Contract")
    orphan_project = Project.objects.create(
        name="Unrelated Project", contract=other_contract, lead_practitioner=user
    )
    TaskRecord.objects.create(
        project=orphan_project,
        staff=user,
        date=timezone.now(),
        task_type=TaskRecord.TaskType.OTHER,
        interaction_type=TaskRecord.InteractionType.TELEPHONE,
        details="Under a different contract",
    )

    items = _get(user, f"?contract_id={contract.id}&mine=false").json()

    assert {i["sqid"] for i in items} == {task_record.sqid, second_task.sqid}


def test_unknown_project_or_client_or_contract_returns_404(user):
    assert _get(user, "?project_id=999999").status_code == 404
    assert _get(user, "?client_id=999999").status_code == 404
    assert _get(user, "?contract_id=999999").status_code == 404


def test_client_filter(user, project, client, task_record, case_note):
    other_client = Client.objects.create(alias="AB")

    matching = _get(user, f"?client_id={client.id}&mine=false").json()
    empty = _get(user, f"?client_id={other_client.id}&mine=false").json()

    assert {i["sqid"] for i in matching} == {task_record.sqid, case_note.sqid}
    assert empty == []


def test_date_range_filters(user, task_record, case_note):
    task_record.date = timezone.now() - timedelta(days=2)
    task_record.save(update_fields=["date"])

    notes_only = _get(user, f"?date_from={timezone.now().date().isoformat()}").json()
    tasks_only = _get(
        user, f"?date_to={(timezone.now() - timedelta(days=1)).date().isoformat()}"
    ).json()

    assert [i["type"] for i in notes_only] == ["note"]
    assert [i["type"] for i in tasks_only] == ["task"]


def test_note_date_filter_uses_effective_update_time(user, case_note):
    """An edited note falls out of a date range that only covers its creation."""
    CaseNote.objects.filter(pk=case_note.pk).update(
        last_updated_at=timezone.now() - timedelta(days=10)
    )

    items = _get(user, f"?date_from={timezone.now().date().isoformat()}").json()

    assert items == []


# ---------------------------------------------------------------------------
# Payload shape
# ---------------------------------------------------------------------------


def test_related_items_expose_client_sqids_only(user, task_record, client):
    items = _get(user).json()

    assert items[0]["related_items"] == [
        {"display_name": client.display_name, "sqid": client.sqid}
    ]
    assert set(items[0].keys()) == {
        "type",
        "sqid",
        "timestamp",
        "summary",
        "actor",
        "related_items",
    }


def test_note_patch_stamps_last_updated_at(user, case_note):
    """Full note edits through the API must stamp last_updated_at so the
    activity feed re-orders them (org policy allows author edits)."""
    http = DjangoClient()
    http.force_login(user)
    payload = {
        "project_id": case_note.project_id,
        "client_ids": list(case_note.clients.values_list("id", flat=True)),
        "task_record_id": None,
        "category": case_note.category,
        "content": "Edited content",
    }

    response = http.patch(
        f"/api/case-notes/{case_note.sqid}/",
        payload,
        content_type="application/json",
    )

    assert response.status_code == 200
    case_note.refresh_from_db()
    assert case_note.last_updated_at is not None
