"""Case Note endpoints."""

import difflib

from auditlog.models import LogEntry
from django.core.exceptions import (
    FieldDoesNotExist,
    ObjectDoesNotExist,
    ValidationError,
)
from django.http import FileResponse
from django.shortcuts import get_object_or_404
from django.utils.text import capfirst
from ninja import Router
from ninja.errors import HttpError

from easlweb.models import CaseNote
from easlweb.reports.casenote_report import generate_casenote_document

from .schemas import (
    CaseNoteHistoryEntry,
    CaseNoteIn,
    CaseNoteOut,
    ContentUpdate,
)
from .tasks import _task_to_dict

router = Router()


def _editable_note(request, note_id: str) -> CaseNote:
    """Note the caller may edit: management and staff may edit any note;
    external clinicians are read-only (spec: staff update any Note)."""
    qs = (
        CaseNote.objects.all()
        if request.auth.has_staff_access
        else CaseNote.objects.none()
    )
    return get_object_or_404(qs, sqid=note_id)


def _note_to_dict(note: CaseNote) -> dict:
    return {
        "id": note.id,
        "sqid": note.sqid,
        "project": (
            {"id": note.project.id, "name": note.project.name} if note.project else None
        ),
        "clients": [
            {"id": c.id, "sqid": c.sqid, "display_name": c.display_name}
            for c in note.clients.all()
        ],
        "author": {
            "id": note.author_id,
            "username": note.author.username,
            "full_name": note.author.get_full_name() or note.author.username,
        },
        "last_updated_by": (
            {
                "id": note.last_updated_by_id,
                "username": note.last_updated_by.username,
                "full_name": (
                    note.last_updated_by.get_full_name()
                    or note.last_updated_by.username
                ),
            }
            if note.last_updated_by is not None
            else None
        ),
        "last_updated_at": note.last_updated_at,
        "task_record": _task_to_dict(note.task_record) if note.task_record else None,
        "timestamp": note.timestamp,
        "category": note.category,
        "content": note.content,
        "attachments": [
            {
                "id": att.id,
                "original_filename": att.original_filename,
                "description": att.description,
                "size_bytes": att.size_bytes,
                "uploaded_at": att.uploaded_at,
            }
            for att in note.attachments.all()
        ],
    }


@router.get("/{note_id}/", response=CaseNoteOut)
def get_note(request, note_id: str):
    note = get_object_or_404(
        CaseNote.objects.select_related(
            "project",
            "author",
            "last_updated_by",
            "task_record__project",
            "task_record__staff",
        ).prefetch_related("clients", "attachments"),
        sqid=note_id,
    )
    return _note_to_dict(note)


@router.get("/{note_id}/export/")
def export_note(request, note_id: str):
    """Download the case note as a Word document (docx attachment)."""
    note = get_object_or_404(CaseNote, sqid=note_id)
    buf = generate_casenote_document(note)
    filename = f"CaseNote_{note.pk}_{note.timestamp.strftime('%Y%m%d_%H%M')}.docx"
    return FileResponse(
        buf,
        as_attachment=True,
        filename=filename,
        content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )


# --- Change history (django-auditlog) ----------------------------------------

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


# Bookkeeping fields no longer tracked (see models.py) — also hidden from
# entries logged before the registration was tightened.
_HIDDEN_FIELDS = {
    "id",
    "sqid",
    "timestamp",
    "last_updated_at",
    "last_updated_by",
    "polymorphic_ctype",
}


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


def _history_changes(entry: LogEntry) -> list[dict]:
    """Flatten one auditlog entry into displayable per-field changes."""
    raw = entry.changes_dict
    if not raw:
        return []
    model = entry.content_type.model_class()
    changes = []
    for field_name, values in raw.items():
        if field_name in _HIDDEN_FIELDS:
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


def _history_entry_to_dict(entry: LogEntry) -> dict:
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
        "changes": _history_changes(entry),
    }


@router.get("/{note_id}/history/", response=list[CaseNoteHistoryEntry])
def note_history(request, note_id: str):
    """Change history for a case note, newest first.

    Read access matches the note detail endpoint: any authenticated user
    may view the history of any note.
    """
    note = get_object_or_404(CaseNote, sqid=note_id)
    entries = (
        LogEntry.objects.get_for_object(note)
        .select_related("actor")
        .order_by("-timestamp", "-id")
    )
    return [_history_entry_to_dict(e) for e in entries]


@router.post("", response=CaseNoteOut)
def create_note(request, payload: CaseNoteIn):
    if not request.auth.has_staff_access:
        raise HttpError(403, "External clinicians have read-only access.")
    user = request.auth
    data = payload.dict()
    project_id = data.pop("project_id", None)
    client_ids = data.pop("client_ids", [])
    task_record_id = data.pop("task_record_id", None)

    note = CaseNote(author=user, **data)
    if project_id is not None:
        note.project_id = project_id
    if task_record_id is not None:
        note.task_record_id = task_record_id

    note.save()
    if client_ids:
        note.clients.set(client_ids)
    note.refresh_from_db()
    return _note_to_dict(note)


@router.patch("/{note_id}/", response=CaseNoteOut)
def update_note(request, note_id: str, payload: CaseNoteIn):
    note = _editable_note(request, note_id)
    data = payload.dict()
    project_id = data.pop("project_id", None)
    client_ids = data.pop("client_ids", [])
    task_record_id = data.pop("task_record_id", None)

    for attr, value in data.items():
        setattr(note, attr, value)

    if project_id is not None:
        note.project_id = project_id
    else:
        note.project_id = None
    if task_record_id is not None:
        note.task_record_id = task_record_id
    else:
        note.task_record_id = None

    # Stamp the collaborative-editing metadata so edited notes surface in the
    # activity feed (which orders by last_updated_at).
    note.save(updated_by=request.auth)
    note.clients.set(client_ids)
    note.refresh_from_db()
    return _note_to_dict(note)


@router.patch("/{note_id}/content/", response=CaseNoteOut)
def update_note_content(request, note_id: str, payload: ContentUpdate):
    """Auto-save endpoint: updates only the content field."""
    note = _editable_note(request, note_id)
    note.content = payload.content
    note.save(updated_by=request.auth)
    return _note_to_dict(note)
