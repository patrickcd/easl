"""Tests for the populate_data management command.

Regression tests for issue #41: seeded CaseNotes used to all be stamped
"now" (timestamp is auto_now_add), so the Recent Activity views showed
nothing but case notes. The command must instead produce a balanced
interleaving of time-ordered TaskRecords and CaseNotes.
"""

from datetime import timedelta

import pytest
from auditlog.context import disable_auditlog
from django.core.management import call_command
from django.utils import timezone
from easlweb.models import (
    Borough,
    CaseNote,
    CaseNoteAttachment,
    Client,
    Contract,
    Project,
    Target,
    TaskRecord,
    User,
)
from easlweb.services import ActivityService

pytestmark = pytest.mark.django_db


@pytest.fixture(scope="module", autouse=True)
def populated_data(django_db_setup, django_db_blocker):
    """Seed the dummy data once for this module.

    Uses ``--small``: the tests exercise the seeding logic, not its volume,
    and full-volume seeding costs ~8s (mostly password hashing on user
    creation and ~600 individual inserts) for no extra coverage.

    The teardown deletes every seeded row. pytest-django does not roll back
    module-scoped fixture data when the scope ends, so without this the rows
    would leak into every later module in the session (dashboard KPI sums,
    activity feeds...). The suite only ever passed because this module
    happens to sort last alphabetically.
    """
    with django_db_blocker.unblock():
        call_command("populate_data", "--small")
        yield
        # Same order as the command's _clear_database: TaskRecord.staff and
        # CaseNote.author are PROTECT FKs, so users go last.
        with disable_auditlog():
            CaseNoteAttachment.objects.all().delete()
            CaseNote.objects.all().delete()
            TaskRecord.objects.all().delete()
            Target.objects.all().delete()
            Project.objects.all().delete()
            Client.objects.all().delete()
            Contract.objects.all().delete()
            Borough.objects.all().delete()
            User.objects.all().delete()


def test_no_note_is_stamped_in_the_future():
    assert not CaseNote.objects.filter(timestamp__gt=timezone.now()).exists()


def test_note_timestamps_spread_over_the_seed_window():
    """Notes must not all cluster at 'now': at least some should be months
    old, mirroring the 18-month task record window."""
    month_ago = timezone.now() - timedelta(days=30)
    assert CaseNote.objects.filter(timestamp__lt=month_ago).exists()


def test_linked_notes_follow_their_task_record():
    """A note linked to a task should be timestamped after that task's
    date, never before it."""
    for note in CaseNote.objects.filter(task_record__isnull=False):
        task = note.task_record
        assert task is not None
        assert note.timestamp >= task.date


def test_recent_activity_interleaves_tasks_and_notes():
    """The most recent activity page must contain both task records and
    case notes, not a wall of notes."""
    activities = ActivityService.get_recent_activities(limit=20)
    types = {activity.type for activity in activities}
    assert types == {"task", "note"}


def test_task_and_note_counts_are_balanced():
    """Both record types exist in comparable quantity (no type swamping)."""
    task_count = TaskRecord.objects.count()
    note_count = CaseNote.objects.count()
    assert task_count > 0 and note_count > 0
    # Neither type should outnumber the other by more than ~10x.
    assert max(task_count, note_count) <= 10 * min(task_count, note_count)
