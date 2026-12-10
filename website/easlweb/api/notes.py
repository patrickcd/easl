"""Case Note CRUD endpoints."""

from auditlog.models import LogEntry
from django.core.exceptions import (
    FieldDoesNotExist,
    ObjectDoesNotExist,
    ValidationError,
)
from django.http import FileResponse
from django.shortcuts import get_object_or_404
from django.utils.text import capfirst
from ninja import Query, Router, Schema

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


class NoteFilter(Schema):
    mine: bool = True
    limit: int = 50
    client_id: int | None = None


def _editable_note(request, note_id: str) -> CaseNote:
    """Note the caller may edit: their own, or any if staff — same
    permission as the CaseNoteUpdateView queryset."""
    qs = (
        CaseNote.objects.all()
        if request.auth.is_staff
        else CaseNote.objects.filter(author=request.auth)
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


@router.get("", response=list[CaseNoteOut])
def list_notes(request, filters: Query[NoteFilter]):
    qs = (
        CaseNote.objects.select_related(
            "project",
            "author",
            "task_record__project",
            "task_record__staff",
        )
        .prefetch_related("clients", "attachments")
        .order_by("-timestamp")
    )
    if filters.mine:
        qs = qs.filter(author=request.auth)
    if filters.client_id:
        qs = qs.filter(clients__id=filters.client_id)
    return [_note_to_dict(n) for n in qs[: filters.limit]]


@router.get("/{note_id}/", response=CaseNoteOut)
def get_note(request, note_id: str):
    note = get_object_or_404(
        CaseNote.objects.select_related(
            "project",
            "author",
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
    except (AttributeError, FieldDoesNotExist):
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
        except (ObjectDoesNotExist, ValidationError, TypeError, ValueError):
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
        except (AttributeError, FieldDoesNotExist):
            # AttributeError: stale content_type (model class is None)
            field = None
        old, new = values
        changes.append(
            {
                "field": (
                    _field_label(model, field_name) if field is not None else field_name
                ),
                "old": _display_value(field, old) if field else old,
                "new": _display_value(field, new) if field else new,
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
