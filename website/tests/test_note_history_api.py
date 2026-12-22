"""Tests for the case note change-history endpoint.

GET /api/case-notes/{sqid}/history/ serves django-auditlog LogEntries in a
display-friendly shape for the SPA's change-history panel.
"""

import json

import pytest
from django.test import Client as DjangoClient
from easlweb.models import CaseNote, Client

pytestmark = pytest.mark.django_db

API = "/api/case-notes/"


def _get_history(user, note_sqid):
    http = DjangoClient()
    http.force_login(user)
    return http.get(f"{API}{note_sqid}/history/")


def _patch_note(user, note_sqid, payload, path=""):
    http = DjangoClient()
    http.force_login(user)
    return http.patch(
        f"{API}{note_sqid}/{path}",
        data=json.dumps(payload),
        content_type="application/json",
    )


# ---------------------------------------------------------------------------
# Access
# ---------------------------------------------------------------------------


def test_history_requires_authentication(case_note):
    response = DjangoClient().get(f"{API}{case_note.sqid}/history/")
    assert response.status_code == 401


def test_history_unknown_sqid(user):
    response = _get_history(user, "nosuchsqid")
    assert response.status_code == 404


# ---------------------------------------------------------------------------
# Create entry
# ---------------------------------------------------------------------------


def test_creation_entry_lists_initial_values(user, project, case_note):
    """The CREATE entry carries initial values with human-readable labels;
    internal bookkeeping fields (id, sqid, timestamps) are not tracked."""
    entries = _get_history(user, case_note.sqid).json()
    created = [e for e in entries if e["action"] == "created"]
    assert len(created) == 1

    changes = {c["field"]: c for c in created[0]["changes"]}
    assert changes["Content"]["new"].startswith("# Assessment")
    assert changes["Project"]["new"] == "Street Outreach Service"
    assert changes["Author"]["new"] == str(user)
    assert "Timestamp" not in changes
    assert "Sqid" not in changes
    assert "Id" not in changes
    # Created via ORM without request context → no actor recorded
    assert created[0]["actor"] is None


def test_client_link_edit_is_logged(user, case_note):
    """Re-pointing a note's client is a tracked field change (issue #62)."""
    from easlweb.models import Client

    other = Client.objects.create(first_name="Jane", last_name="Roe")
    case_note.client = other
    case_note.save()

    entries = _get_history(user, case_note.sqid).json()
    # The re-point is the newest entry; FK values render as display names.
    assert entries[0]["action"] == "updated"
    assert entries[0]["changes"][0]["field"] == "Client"
    assert entries[0]["changes"][0]["old"] == "John Doe (aka JD)"
    assert entries[0]["changes"][0]["new"] == "Jane Roe"


# ---------------------------------------------------------------------------
# Update entries
# ---------------------------------------------------------------------------


def test_update_attributed_to_editor(user, case_note):
    response = _patch_note(
        user, case_note.sqid, {"content": "Revised assessment"}, path="content/"
    )
    assert response.status_code == 200

    entries = _get_history(user, case_note.sqid).json()
    latest = entries[0]
    assert latest["action"] == "updated"
    assert latest["actor"]["username"] == user.username

    change = latest["changes"][0]
    assert change["field"] == "Content"
    assert change["new"] == "Revised assessment"
    assert change["old"].startswith("# Assessment")


def test_content_edit_diff_is_line_aware(user, case_note):
    """Editing one line of a long note yields a diff showing just that line
    (plus context), not the whole value twice."""
    lines = [f"Line {i}" for i in range(1, 31)]
    _patch_note(user, case_note.sqid, {"content": "\n".join(lines)}, path="content/")
    lines[29] = "Line 30 (edited)"
    response = _patch_note(
        user, case_note.sqid, {"content": "\n".join(lines)}, path="content/"
    )
    assert response.status_code == 200

    latest = _get_history(user, case_note.sqid).json()[0]
    change = latest["changes"][0]
    assert change["field"] == "Content"
    diff = change["diff"]
    removed = [line["text"] for line in diff if line["type"] == "remove"]
    added = [line["text"] for line in diff if line["type"] == "add"]
    assert removed == ["Line 30"]
    assert added == ["Line 30 (edited)"]
    # Two context lines before the change; nothing after (end of note).
    context = [line["text"] for line in diff if line["type"] == "context"]
    assert context == ["Line 28", "Line 29"]
    assert len(diff) == 4


def test_content_diff_has_full_values_and_no_context_needed(user, case_note):
    """Single-line edits still get a (trivial) diff, and old/new keep the
    full values for clients that want them."""
    response = _patch_note(
        user, case_note.sqid, {"content": "One line"}, path="content/"
    )
    assert response.status_code == 200
    response = _patch_note(
        user, case_note.sqid, {"content": "One line, edited"}, path="content/"
    )
    assert response.status_code == 200

    change = _get_history(user, case_note.sqid).json()[0]["changes"][0]
    assert [(line["type"], line["text"]) for line in change["diff"]] == [
        ("remove", "One line"),
        ("add", "One line, edited"),
    ]
    assert change["old"] == "One line"
    assert change["new"] == "One line, edited"


def test_content_diff_when_either_side_is_empty(user, case_note):
    """Filling an empty note, or wiping it, still gets a line diff — ""
    is a real value; only the "None" sentinel means a missing side."""
    response = _patch_note(user, case_note.sqid, {"content": ""}, path="content/")
    assert response.status_code == 200

    wipe = _get_history(user, case_note.sqid).json()[0]["changes"][0]
    assert wipe["old"].startswith("# Assessment")
    assert wipe["new"] is None  # display mapping: "" shown as "(empty)"
    assert wipe["diff"]
    assert all(line["type"] == "remove" for line in wipe["diff"])
    assert wipe["diff"][0]["text"] == "# Assessment"

    response = _patch_note(
        user,
        case_note.sqid,
        {"content": "First line\nSecond line"},
        path="content/",
    )
    assert response.status_code == 200

    fill = _get_history(user, case_note.sqid).json()[0]["changes"][0]
    assert [(line["type"], line["text"]) for line in fill["diff"]] == [
        ("add", "First line"),
        ("add", "Second line"),
    ]


def test_content_diff_ellipsis_is_singular_for_one_line(user, case_note):
    """A one-line gap between hunks reads "… 1 line", not "… 1 lines"."""
    lines = [
        "A one",
        "c two",
        "c three",
        "c four",
        "c five",
        "c six",
        "Z seven",
        "c eight",
    ]
    _patch_note(user, case_note.sqid, {"content": "\n".join(lines)}, path="content/")
    lines[0] = "A one (edited)"
    lines[6] = "Z seven (edited)"
    response = _patch_note(
        user, case_note.sqid, {"content": "\n".join(lines)}, path="content/"
    )
    assert response.status_code == 200

    diff = _get_history(user, case_note.sqid).json()[0]["changes"][0]["diff"]
    assert [line["type"] for line in diff] == [
        "remove",
        "add",
        "context",
        "context",
        "ellipsis",
        "context",
        "context",
        "remove",
        "add",
        "context",
    ]
    assert diff[4]["text"] == "… 1 line"


def test_content_diff_collapses_far_apart_changes(user, case_note):
    """Changes far apart in the note are separated by an ellipsis row."""
    lines = [f"Line {i}" for i in range(1, 101)]
    _patch_note(user, case_note.sqid, {"content": "\n".join(lines)}, path="content/")
    lines[0] = "Line 1 (edited)"
    lines[99] = "Line 100 (edited)"
    response = _patch_note(
        user, case_note.sqid, {"content": "\n".join(lines)}, path="content/"
    )
    assert response.status_code == 200

    diff = _get_history(user, case_note.sqid).json()[0]["changes"][0]["diff"]
    types = [line["type"] for line in diff]
    assert types == [
        "remove",
        "add",
        "context",
        "context",
        "ellipsis",
        "context",
        "context",
        "remove",
        "add",
    ]
    assert diff[4]["text"] == "… 94 lines"


def test_content_diff_caps_huge_rewrites(user, case_note):
    """A full rewrite of a very long note is capped, with a trailing
    ellipsis row counting the hidden lines."""
    _patch_note(
        user,
        case_note.sqid,
        {"content": "\n".join(f"Line {i}" for i in range(1, 101))},
        path="content/",
    )
    response = _patch_note(
        user,
        case_note.sqid,
        {"content": "\n".join(f"New {i}" for i in range(1, 101))},
        path="content/",
    )
    assert response.status_code == 200

    diff = _get_history(user, case_note.sqid).json()[0]["changes"][0]["diff"]
    assert len(diff) == 80
    assert diff[-1] == {"type": "ellipsis", "text": "… 121 more lines"}


def test_creation_entry_has_no_diff(user, case_note):
    """Diffs describe edits; the CREATE entry keeps plain initial values."""
    entries = _get_history(user, case_note.sqid).json()
    created = [e for e in entries if e["action"] == "created"]
    content_change = next(c for c in created[0]["changes"] if c["field"] == "Content")
    assert content_change["diff"] is None


def test_client_repoint_logged(user, case_note):
    """Changing a note's client through the API logs the FK change."""
    jane = Client.objects.create(first_name="Jane", last_name="Roe")
    response = _patch_note(
        user,
        case_note.sqid,
        {
            "content": case_note.content,
            "client_id": jane.id,
        },
    )
    assert response.status_code == 200

    entries = _get_history(user, case_note.sqid).json()
    client_change = next(
        c for e in entries for c in e["changes"] if c["field"] == "Client"
    )
    assert client_change["old"] == "John Doe (aka JD)"
    assert client_change["new"] == "Jane Roe"


def test_bookkeeping_fields_hidden_from_legacy_entries(user, case_note):
    """Entries logged before the registration was tightened stored diffs for
    id/sqid/timestamp etc. — the endpoint must still hide them."""
    from auditlog.models import LogEntry
    from django.contrib.contenttypes.models import ContentType

    LogEntry.objects.create(
        content_type=ContentType.objects.get_for_model(CaseNote),
        object_pk=str(case_note.pk),
        object_id=case_note.pk,
        object_repr=str(case_note),
        action=LogEntry.Action.UPDATE,
        changes={
            "id": ["1", "2"],
            "sqid": ["aaaa", "bbbb"],
            "timestamp": ["2024-01-01T00:00:00+00:00", "2024-01-02T00:00:00+00:00"],
            "content": ["old", "new"],
        },
    )

    entries = _get_history(user, case_note.sqid).json()
    fields = {c["field"] for e in entries for c in e["changes"]}
    assert "Content" in fields
    assert "Id" not in fields
    assert "Sqid" not in fields
    assert "Timestamp" not in fields


# ---------------------------------------------------------------------------
# Ordering
# ---------------------------------------------------------------------------


def test_newest_first_ordering(user, case_note):
    entries = _get_history(user, case_note.sqid).json()
    timestamps = [e["timestamp"] for e in entries]
    assert timestamps == sorted(timestamps, reverse=True)
