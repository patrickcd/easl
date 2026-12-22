"""Tests for substantive-change filtering of the CaseNote audit trail.

Trivial edits (whitespace-only content tweaks) must not produce LogEntry
records; real content edits and user-defined field changes must.
"""

import json

import pytest
from auditlog.models import LogEntry
from django.contrib.contenttypes.models import ContentType
from django.test import Client as DjangoClient
from easlweb.models import CaseNote

pytestmark = pytest.mark.django_db

API = "/api/case-notes/"


def _entry_count(note) -> int:
    return LogEntry.objects.filter(
        content_type=ContentType.objects.get_for_model(CaseNote),
        object_id=note.pk,
    ).count()


def _patch_content(user, note, content: str):
    http = DjangoClient()
    http.force_login(user)
    return http.patch(
        f"{API}{note.sqid}/content/",
        data=json.dumps({"content": content}),
        content_type="application/json",
    )


# ---------------------------------------------------------------------------
# Suppressed: unsubstantive updates
# ---------------------------------------------------------------------------


def test_whitespace_only_content_update_not_logged(user, case_note):
    """Trailing/leading whitespace changes don't create log entries."""
    before = _entry_count(case_note)

    case_note.content = f"{case_note.content}   "  # trailing
    case_note.save()
    assert _entry_count(case_note) == before

    case_note.content = f"  {case_note.content}"  # leading
    case_note.save()
    assert _entry_count(case_note) == before


def test_whitespace_only_autosave_not_logged(user, case_note):
    """The SPA auto-save endpoint doesn't create entries for whitespace."""
    before = _entry_count(case_note)
    response = _patch_content(user, case_note, f"{case_note.content}\n")
    assert response.status_code == 200
    assert _entry_count(case_note) == before


def test_noop_update_not_logged(user, case_note):
    """Saving unchanged values doesn't create log entries."""
    before = _entry_count(case_note)
    case_note.save()
    assert _entry_count(case_note) == before


# ---------------------------------------------------------------------------
# Logged: substantive updates
# ---------------------------------------------------------------------------


def test_real_content_change_logged(user, case_note):
    before = _entry_count(case_note)
    case_note.content = f"{case_note.content}\nFollow-up completed."
    case_note.save()
    assert _entry_count(case_note) == before + 1


def test_whitespace_plus_real_change_logged(user, case_note):
    """Whitespace changes alongside a real edit still log the update."""
    before = _entry_count(case_note)
    case_note.content = f"  {case_note.content}\nFollow-up completed.  "
    case_note.save()
    assert _entry_count(case_note) == before + 1


def test_field_change_logged_despite_whitespace_only_content(user, case_note):
    """A tracked field change (project) is substantive even if content only
    gained spaces."""
    before = _entry_count(case_note)
    case_note.project = None
    case_note.content = f"  {case_note.content}  "
    case_note.save()

    assert _entry_count(case_note) == before + 1
    entry = LogEntry.objects.filter(
        content_type=ContentType.objects.get_for_model(CaseNote),
        object_id=case_note.pk,
    ).latest("id")
    assert "project" in entry.changes


def test_client_link_change_still_logged(user, case_note):
    """Re-pointing a note's client is a tracked field change (issue #62:
    the client link is a plain FK, tracked via include_fields)."""
    from easlweb.models import Client

    before = _entry_count(case_note)
    other = Client.objects.create(first_name="Jane", last_name="Roe")
    case_note.client = other
    case_note.save()
    assert _entry_count(case_note) == before + 1
