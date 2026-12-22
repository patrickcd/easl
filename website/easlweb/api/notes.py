"""Case Note endpoints."""

from auditlog.models import LogEntry
from django.http import FileResponse
from django.shortcuts import get_object_or_404
from ninja import Router
from ninja.errors import HttpError

from easlweb.models import CaseNote
from easlweb.reports.casenote_report import generate_casenote_document

from .history import CASENOTE_HIDDEN_FIELDS, history_entry_to_dict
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
        "client": (
            {
                "id": note.client.id,
                "sqid": note.client.sqid,
                "display_name": note.client.display_name,
            }
            if note.client is not None
            else None
        ),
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
        "memo": (
            {
                "id": note.memo.id,
                "sqid": note.memo.sqid,
                "title": note.memo.title,
            }
            if note.memo is not None
            else None
        ),
        "timestamp": note.timestamp,
        "meeting_date": note.meeting_date,
        "content": note.content,
        "attachments": [
            {
                "id": att.id,
                "original_filename": att.original_filename,
                "description": att.description,
                "size_bytes": att.size_bytes,
                "uploaded_at": att.uploaded_at,
            }
            for att in note.attachments.all()  # ty: ignore[missing-attribute]  # reverse relation
        ],
    }


@router.get("/{note_id}/", response=CaseNoteOut)
def get_note(request, note_id: str):
    note = get_object_or_404(
        CaseNote.objects.select_related(
            "project",
            "client",
            "author",
            "last_updated_by",
            "memo",
            "task_record__project",
            "task_record__staff",
        ).prefetch_related("attachments"),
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


@router.get("/{note_id}/history/", response=list[CaseNoteHistoryEntry])
def note_history(request, note_id: str):
    """Change history for a case note, newest first.

    Read access matches the note detail endpoint: any authenticated user
    may view the history of any note.
    """
    note = get_object_or_404(CaseNote, sqid=note_id)
    entries = (
        LogEntry.objects.get_for_object(note)
        # content_type: the renderer resolves the model class per entry;
        # without this it is one query per history entry.
        .select_related("actor", "content_type")
        .order_by("-timestamp", "-id")
    )
    return [history_entry_to_dict(e, CASENOTE_HIDDEN_FIELDS) for e in entries]


@router.post("", response=CaseNoteOut)
def create_note(request, payload: CaseNoteIn):
    if not request.auth.has_staff_access:
        raise HttpError(403, "External clinicians have read-only access.")
    user = request.auth
    data = payload.dict()
    project_id = data.pop("project_id", None)
    client_id = data.pop("client_id", None)
    task_record_id = data.pop("task_record_id", None)
    memo_id = data.pop("memo_id", None)

    note = CaseNote(author=user, **data)
    if project_id is not None:
        note.project_id = project_id
    if client_id is not None:
        note.client_id = client_id
    if task_record_id is not None:
        note.task_record_id = task_record_id
    if memo_id is not None:
        note.memo_id = memo_id

    note.save()
    note.refresh_from_db()
    return _note_to_dict(note)


@router.patch("/{note_id}/", response=CaseNoteOut)
def update_note(request, note_id: str, payload: CaseNoteIn):
    note = _editable_note(request, note_id)
    data = payload.dict()
    project_id = data.pop("project_id", None)
    client_id = data.pop("client_id", None)
    task_record_id = data.pop("task_record_id", None)
    memo_id = data.pop("memo_id", None)
    # meeting_date is only applied when provided: partial PATCHers (e.g. the
    # note edit page) must not wipe it. Clearing happens by writing up a new
    # session, not by nulling the field (issue #68).
    data.pop("meeting_date", None)
    if payload.meeting_date is not None:
        note.meeting_date = payload.meeting_date

    for attr, value in data.items():
        setattr(note, attr, value)

    if project_id is not None:
        note.project_id = project_id
    else:
        note.project_id = None
    if client_id is not None:
        note.client_id = client_id
    else:
        note.client_id = None
    if task_record_id is not None:
        note.task_record_id = task_record_id
    else:
        note.task_record_id = None
    if memo_id is not None:
        note.memo_id = memo_id
    else:
        note.memo_id = None

    # Stamp the collaborative-editing metadata so edited notes surface in the
    # activity feed (which orders by last_updated_at).
    note.save(updated_by=request.auth)
    note.refresh_from_db()
    return _note_to_dict(note)


@router.patch("/{note_id}/content/", response=CaseNoteOut)
def update_note_content(request, note_id: str, payload: ContentUpdate):
    """Auto-save endpoint: updates only the content field."""
    note = _editable_note(request, note_id)
    note.content = payload.content
    note.save(updated_by=request.auth)
    return _note_to_dict(note)


@router.delete("/{note_id}/", response=CaseNoteOut)
def delete_note(request, note_id: str):
    """Hard-delete a case note (issue #68 write-up section removal).

    Same gate as PATCH: management and staff may delete any note; external
    clinicians are read-only and get a 404 (not 403) so writable state is
    never disclosed. django-auditlog records the deletion.
    """
    note = _editable_note(request, note_id)
    data = _note_to_dict(note)
    note.delete()
    return data
