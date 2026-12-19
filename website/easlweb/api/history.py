"""Shared change-history rendering for auditlog-tracked models.

Turns raw django-auditlog LogEntry rows into the displayable per-field
structure the API returns: choice fields as their labels, foreign keys as
the string representation of the related object, m2m link changes as
"Added/Removed …" phrases, and long text edits as line-aware diffs.

Consumed by the CaseNote and TaskRecord history endpoints, which pass in
the set of bookkeeping fields to keep out of the output.
"""

import difflib

from auditlog.models import LogEntry
from django.core.exceptions import (
    FieldDoesNotExist,
    ObjectDoesNotExist,
    ValidationError,
)
from django.utils.text import capfirst

_ACTION_LABELS = {
    LogEntry.Action.CREATE: "created",
    LogEntry.Action.UPDATE: "updated",
    LogEntry.Action.DELETE: "deleted",
    LogEntry.Action.ACCESS: "accessed",
}

_M2M_VERBS = {"add": "Added", "delete": "Removed", "clear": "Cleared"}

# Line-aware text diffs: context lines kept around each change, and a cap on
# rendered rows so rewriting a huge note doesn't flood the history panel.
_DIFF_CONTEXT = 2
_DIFF_MAX_LINES = 80

# Bookkeeping fields no longer tracked (see models.py) — also hidden from
# entries logged before the registration was tightened.
CASENOTE_HIDDEN_FIELDS = {
    "id",
    "sqid",
    "timestamp",
    "last_updated_at",
    "last_updated_by",
    "polymorphic_ctype",
}

TASKRECORD_HIDDEN_FIELDS = {
    "id",
    "sqid",
    "polymorphic_ctype",
}


def _line_diff(old: str, new: str) -> list[dict]:
    """Render a text edit as changed lines plus a little context.

    Runs of unchanged lines longer than the context window collapse into a
    single ellipsis row, so a one-line edit inside a long note shows just the
    edited line in place.
    """
    old_lines = old.splitlines()
    new_lines = new.splitlines()
    matcher = difflib.SequenceMatcher(a=old_lines, b=new_lines, autojunk=False)
    rendered: list[dict] = []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            rendered.extend({"type": "context", "text": t} for t in old_lines[i1:i2])
            continue
        if tag != "insert":
            rendered.extend({"type": "remove", "text": t} for t in old_lines[i1:i2])
        if tag != "delete":
            rendered.extend({"type": "add", "text": t} for t in new_lines[j1:j2])

    keep = set()
    for idx, line in enumerate(rendered):
        if line["type"] == "context":
            continue
        keep.update(
            range(
                max(0, idx - _DIFF_CONTEXT),
                min(len(rendered), idx + _DIFF_CONTEXT + 1),
            )
        )

    rows: list[dict] = []
    previous = -1
    for idx, line in enumerate(rendered):
        if idx not in keep:
            continue
        if previous >= 0 and idx > previous + 1:
            hidden = idx - previous - 1
            rows.append({"type": "ellipsis", "text": _ellipsis_text(hidden)})
        rows.append(line)
        previous = idx

    if len(rows) > _DIFF_MAX_LINES:
        hidden = len(rows) - _DIFF_MAX_LINES + 1
        rows = [
            *rows[: _DIFF_MAX_LINES - 1],
            {"type": "ellipsis", "text": _ellipsis_text(hidden, more=True)},
        ]
    return rows


def _ellipsis_text(hidden: int, more: bool = False) -> str:
    noun = "line" if hidden == 1 else "lines"
    prefix = "more " if more else ""
    return f"… {hidden} {prefix}{noun}"


def _field_label(model, field_name: str) -> str:
    try:
        return str(capfirst(model._meta.get_field(field_name).verbose_name))
    except AttributeError, FieldDoesNotExist:
        # AttributeError: stale content_type (model class is None)
        return field_name


def _display_value(field, value: str) -> str | None:
    """Human-readable rendering of one auditlog diff value.

    auditlog stores missing values as "None" — surfaced to clients as null.
    Choice fields are shown as their label, foreign keys as the string
    representation of the related object.
    """
    if value in ("None", ""):
        return None
    if getattr(field, "choices", None):
        return dict(field.choices).get(value, value)
    if field.get_internal_type() in ("ForeignKey", "OneToOneField"):
        try:
            return str(field.related_model._default_manager.get(pk=value))
        except ObjectDoesNotExist, ValidationError, TypeError, ValueError:
            return value
    return value


def _history_changes(entry: LogEntry, hidden_fields: set[str]) -> list[dict]:
    """Flatten one auditlog entry into displayable per-field changes."""
    raw = entry.changes_dict
    if not raw:
        return []
    model = entry.content_type.model_class()
    changes = []
    for field_name, values in raw.items():
        if field_name in hidden_fields:
            continue
        if isinstance(values, dict) and values.get("type") == "m2m":
            objects = ", ".join(values.get("objects", []))
            verb = _M2M_VERBS.get(values.get("operation", ""), "Changed")
            changes.append(
                {
                    "field": _field_label(model, field_name),
                    "old": None,
                    "new": f"{verb} {objects}".strip(),
                }
            )
            continue
        if not (isinstance(values, (list, tuple)) and len(values) == 2):
            continue
        try:
            field = model._meta.get_field(field_name)
        except AttributeError, FieldDoesNotExist:
            # AttributeError: stale content_type (model class is None)
            field = None
        old, new = values
        # Long text edits get a line-aware diff so small changes inside a
        # large value are visible (old/new stay available for other clients).
        # Diffs are computed on the raw stored strings: auditlog's "None"
        # sentinel marks a missing side (e.g. the CREATE entry), while "" is
        # a real value — wiping or filling a note must still diff.
        diff = None
        if (
            field is not None
            and field.get_internal_type() == "TextField"
            and "None" not in values
        ):
            diff = _line_diff(old, new)
        old = _display_value(field, old) if field else old
        new = _display_value(field, new) if field else new
        changes.append(
            {
                "field": (
                    _field_label(model, field_name) if field is not None else field_name
                ),
                "old": old,
                "new": new,
                "diff": diff,
            }
        )
    return changes


def history_entry_to_dict(entry: LogEntry, hidden_fields: set[str]) -> dict:
    actor = entry.actor
    return {
        "id": entry.id,
        "timestamp": entry.timestamp,
        "action": _ACTION_LABELS.get(entry.action, "updated"),
        "actor": (
            {
                "id": actor.id,
                "username": actor.username,
                "full_name": actor.get_full_name() or actor.username,
            }
            if actor
            else None
        ),
        "remote_addr": entry.remote_addr,
        "changes": _history_changes(entry, hidden_fields),
    }
