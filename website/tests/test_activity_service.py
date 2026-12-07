import re
from datetime import UTC, date, datetime

import pytest
from django.test import Client as DjangoClient
from django.urls import reverse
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


def test_home_activity_search_uses_filters(user, task_record, case_note):
    task_record.details = "Homepage searchable task"
    task_record.save(update_fields=["details"])
    case_note.content = "Homepage unrelated note"
    case_note.save(update_fields=["content"])
    client = DjangoClient()
    client.force_login(user)

    response = client.get(
        reverse("home"),
        {
            "mode": "my",
            "q": "homepage searchable",
            "type": "task",
            "project": task_record.project_id,
            "interaction_type": TaskRecord.InteractionType.F2F,
            "date_from": task_record.date.date().isoformat(),
        },
    )

    assert response.status_code == 200
    assert [activity.instance for activity in response.context["activities"]] == [
        task_record
    ]
    assert b"Filter" in response.content
    assert b"Interaction type" in response.content
    # The selected record type persists in a hidden control, so later plain
    # Search/Apply/checkbox submissions keep it (PR review fix).
    assert b'name="type" value="task"' in response.content
    # Hidden input must precede the tab buttons: without JS both values are
    # submitted and Django QueryDict.get takes the LAST (the clicked tab).
    content = response.content
    assert content.index(b'<input type="hidden" name="type"') < content.index(
        b'<button type="submit" name="type"'
    )
    # The Recent Activity search icon is a toggle button, and the panel is
    # revealed because a search/filter is active.
    assert b'uk-toggle="target: #activity-search"' in response.content
    assert b'aria-controls="activity-search"' in response.content
    assert b"hidden" not in _search_form_tag(response)


def _search_form_tag(response) -> bytes:
    return re.search(
        rb'<form id="activity-search"[^>]*>', response.content
    ).group(0)


def test_home_activity_mode_scope(user):
    """The 'My Activity' checkbox + hidden mode=all serialization contract."""
    client = DjangoClient()
    client.force_login(user)

    # Checked checkbox submits mode=my last (hidden all comes first in the
    # form; Django QueryDict.get takes the last value).
    both = client.get(reverse("home"), {"mode": ["all", "my"]})
    assert both.context["mode"] == "my"

    unchecked = client.get(reverse("home"), {"mode": "all"})
    assert unchecked.context["mode"] == "all"

    # Direct URL without mode still defaults to "my".
    default = client.get(reverse("home"))
    assert default.context["mode"] == "my"

    response = client.get(reverse("home"), {"mode": "my"})
    assert re.search(
        rb'name="mode" value="my"[^>]*checked', response.content
    )
    assert b'name="mode" value="all"' in response.content


def test_home_activity_search_panel_hidden_by_default(user):
    """The search panel is hidden until toggled or linked with ?search=open."""
    client = DjangoClient()
    client.force_login(user)

    response = client.get(reverse("home"))
    assert response.status_code == 200
    assert b"hidden" in _search_form_tag(response)

    revealed = client.get(reverse("home"), {"search": "open"})
    assert revealed.status_code == 200
    assert b"hidden" not in _search_form_tag(revealed)

    # Selecting the "All Records" tab submits type="" — the panel must stay up.
    all_records = client.get(reverse("home"), {"mode": "my", "type": ""})
    assert all_records.status_code == 200
    assert b"hidden" not in _search_form_tag(all_records)


def test_home_htmx_type_change_returns_area_fragment(user, task_record):
    """Switching record type re-renders the form too, so the type-specific
    filter controls appear/disappear with the selection (PR review fix)."""
    client = DjangoClient()
    client.force_login(user)

    response = client.get(
        reverse("home"),
        {"type": "task"},
        HTTP_HX_REQUEST="true",
        HTTP_HX_TARGET="activity-search-area",
    )

    assert response.status_code == 200
    content = response.content
    assert b"<html" not in content
    assert b'<div id="activity-search-area"' in content
    assert b'<form id="activity-search"' in content
    # Task-specific controls render; note-only controls do not.
    assert b'name="task_type"' in content
    assert b'"note_category"' not in content
    # The selection persists in the hidden control for later plain searches.
    assert b'name="type" value="task"' in content


def test_home_htmx_request_returns_results_fragment(user, task_record):
    """htmx requests swap only the results region, not the whole page."""
    client = DjangoClient()
    client.force_login(user)

    response = client.get(
        reverse("home"), {"mode": "my", "type": "task"}, HTTP_HX_REQUEST="true"
    )

    assert response.status_code == 200
    content = response.content
    assert b"<html" not in content
    assert b'<div id="activity-results"' in content
    assert [a.instance for a in response.context["activities"]] == [task_record]
    # The search form itself is not re-rendered in the fragment.
    assert b'<form id="activity-search"' not in content


def test_home_htmx_cancel_returns_area_fragment(user):
    """Cancel swaps form + results: panel hidden, query cleared, no reload."""
    client = DjangoClient()
    client.force_login(user)

    # The Cancel link carries only mode + panel=hidden — no form fields.
    response = client.get(
        reverse("home"),
        {"mode": "my", "panel": "hidden"},
        HTTP_HX_REQUEST="true",
    )

    assert response.status_code == 200
    assert b"<html" not in response.content
    assert b'<div id="activity-search-area"' in response.content
    assert b"hidden" in _search_form_tag(response)
    assert not response.context["activity_filters"].get("q")


def test_home_activity_search_treats_invalid_filters_as_empty(user):
    client = DjangoClient()
    client.force_login(user)

    response = client.get(
        reverse("home"),
        {"project": "not-an-id", "date_from": "not-a-date"},
    )

    assert response.status_code == 200

    # "²".isdigit() is True but int("²") raises ValueError (PR review fix).
    unicode_digit = client.get(reverse("home"), {"project": "²"})

    assert unicode_digit.status_code == 200
    assert unicode_digit.context["activity_filters"].get("project") == "²"
    # Non-decimal strings are treated as "no project filter" but do reveal
    # the search panel, matching other invalid filters.
    assert unicode_digit.context["show_search"] is True
