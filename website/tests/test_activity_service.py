from datetime import UTC, date, datetime

import pytest
from easlweb.models import CaseNote, Project, TaskRecord, User
from easlweb.services import ActivityService

pytestmark = pytest.mark.django_db


def test_text_search_combines_tasks_and_notes(task_record, case_note):
    task_record.details = "A unique outreach follow-up"
    task_record.save(update_fields=["details"])
    case_note.content = "The unique outreach follow-up was documented."
    case_note.save(update_fields=["content"])

    activities = ActivityService.get_recent_activities(search="UNIQUE OUTREACH")

    assert {activity.instance for activity in activities} == {
        task_record,
        case_note,
    }
    assert {activity.type for activity in activities} == {"task", "note"}


def test_search_can_be_limited_to_one_activity_type(task_record, case_note):
    task_record.details = "Shared search term"
    task_record.save(update_fields=["details"])
    case_note.content = "Shared search term"
    case_note.save(update_fields=["content"])

    tasks = ActivityService.get_recent_activities(
        search="shared search",
        activity_type="task",
    )
    notes = ActivityService.get_recent_activities(
        search="shared search",
        activity_type="note",
    )

    assert [activity.instance for activity in tasks] == [task_record]
    assert [activity.instance for activity in notes] == [case_note]


def test_task_filters_apply_only_relevant_fields(
    task_record, case_note, project, contract, user
):
    other_project = Project.objects.create(
        name="Another Project",
        contract=contract,
        lead_practitioner=user,
    )
    other_task = TaskRecord.objects.create(
        project=other_project,
        staff=user,
        date=datetime(2025, 2, 10, 10, tzinfo=UTC),
        task_type=TaskRecord.TaskType.OTHER,
        interaction_type=TaskRecord.InteractionType.TELEPHONE,
        details="Filtered task",
    )
    task_record.date = datetime(2025, 1, 10, 10, tzinfo=UTC)
    task_record.save(update_fields=["date"])

    activities = ActivityService.get_recent_activities(
        activity_type="task",
        project=project,
        task_type=TaskRecord.TaskType.REFLECTIVE,
        interaction_type=TaskRecord.InteractionType.F2F,
        date_from=date(2025, 1, 1),
        date_to=date(2025, 1, 31),
    )

    assert [activity.instance for activity in activities] == [task_record]
    assert other_task not in [activity.instance for activity in activities]
    assert case_note not in [activity.instance for activity in activities]


def test_case_note_filters_include_dates_and_category(case_note):
    CaseNote.objects.filter(pk=case_note.pk).update(
        timestamp=datetime(2025, 3, 15, 12, tzinfo=UTC)
    )
    other_note = CaseNote.objects.create(
        author=case_note.author,
        category=CaseNote.NoteCategory.GENERAL,
        content="A different note",
    )

    activities = ActivityService.get_recent_activities(
        activity_type="note",
        note_category=CaseNote.NoteCategory.CLINICAL,
        date_from=date(2025, 3, 1),
        date_to=date(2025, 3, 31),
    )

    assert [activity.instance for activity in activities] == [case_note]
    assert other_note not in [activity.instance for activity in activities]


def _colleague() -> User:
    return User.objects.create(
        username="colleague",
        first_name="Ben",
        last_name="Okafor",
        user_type=User.UserType.INTERNAL_STAFF,
    )


def test_my_activity_includes_contributed_notes(user, project, client):
    """Notes listing the user as contributor count as their activity, even
    though someone else authored them and they sit on no task of theirs."""
    note = CaseNote.objects.create(
        project=project,
        author=_colleague(),
        category=CaseNote.NoteCategory.CLINICAL,
        content="A joint assessment note",
    )
    note.clients.add(client)
    note.contributors.add(user)

    activities = ActivityService.get_recent_activities(user=user)

    assert [activity.instance for activity in activities] == [note]


def test_my_activity_does_not_duplicate_notes(user, project, client, task_record):
    """A colleague's note on the user's task record that also lists the user
    as a contributor matches both relevance criteria but must appear once."""
    note = CaseNote.objects.create(
        project=project,
        author=_colleague(),
        task_record=task_record,
        category=CaseNote.NoteCategory.GENERAL,
        content="A collaborative note on a shared task",
    )
    note.clients.add(client)
    note.contributors.add(user)

    activities = ActivityService.get_recent_activities(user=user)

    instances = [activity.instance for activity in activities]
    assert instances.count(note) == 1
    assert set(instances) == {note, task_record}


def test_my_activity_excludes_unrelated_notes(user, project, client):
    """Notes by others with no link to the user stay out of 'My Activity'."""
    note = CaseNote.objects.create(
        project=project,
        author=_colleague(),
        category=CaseNote.NoteCategory.GENERAL,
        content="Nothing to do with the user",
    )
    note.clients.add(client)

    activities = ActivityService.get_recent_activities(user=user)

    assert activities == []

