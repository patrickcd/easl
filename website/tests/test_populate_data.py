"""Tests for the populate_data management command.

Regression tests for issue #41: seeded CaseNotes used to all be stamped
"now" (timestamp is auto_now_add), so the Recent Activity views showed
nothing but case notes. The command must instead produce a balanced
interleaving of time-ordered TaskRecords and CaseNotes.
"""

from datetime import timedelta

import pytest
from django.core.management import call_command
from django.utils import timezone
from easlweb.models import CaseNote, TaskRecord
from easlweb.services import ActivityService

pytestmark = pytest.mark.django_db


@pytest.fixture(scope="module", autouse=True)
def populated_data(django_db_setup, django_db_blocker):
    """Seed the dummy data once for this module.

    Uses ``--small``: the tests exercise the seeding logic, not its volume,
    and full-volume seeding costs ~8s (mostly password hashing on user
    creation and ~600 individual inserts) for no extra coverage.
    """
    with django_db_blocker.unblock():
        call_command("populate_data", "--small")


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
        assert note.timestamp >= note.task_record.date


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
