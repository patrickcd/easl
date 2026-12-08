"""Case Note CRUD endpoints."""

from django.shortcuts import get_object_or_404
from ninja import Query, Router, Schema

from easlweb.models import CaseNote

from .schemas import CaseNoteIn, CaseNoteOut, ContentUpdate
from .tasks import _task_to_dict

router = Router()


class NoteFilter(Schema):
    mine: bool = True
    limit: int = 50
    client_id: int | None = None


def _note_to_dict(note: CaseNote) -> dict:
    return {
        "id": note.id,
        "sqid": note.sqid,
        "project": (
            {"id": note.project.id, "name": note.project.name}
            if note.project
            else None
        ),
        "clients": [
            {"id": c.id, "display_name": c.display_name} for c in note.clients.all()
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
        ).prefetch_related("clients"),
        sqid=note_id,
    )
    return _note_to_dict(note)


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
    note = get_object_or_404(CaseNote, sqid=note_id, author=request.auth)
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
    note = get_object_or_404(CaseNote, sqid=note_id, author=request.auth)
    note.content = payload.content
    note.save(updated_by=request.auth)
    return _note_to_dict(note)
