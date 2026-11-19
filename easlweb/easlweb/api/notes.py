"""Case Note CRUD endpoints."""

from typing import Optional

from django.shortcuts import get_object_or_404
from ninja import Query, Router, Schema

from easlweb.models import CaseNote

from .schemas import CaseNoteIn, CaseNoteOut
from .tasks import _task_to_dict

router = Router()


class NoteFilter(Schema):
    mine: bool = True
    limit: int = 50
    client_id: Optional[int] = None


def _note_to_dict(note: CaseNote) -> dict:
    return {
        "id": note.id,
        "client": {
            "id": note.client_id,
            "display_name": note.client.display_name,
        },
        "author": {
            "id": note.author_id,
            "username": note.author.username,
            "full_name": note.author.get_full_name() or note.author.username,
        },
        "task_record": _task_to_dict(note.task_record) if note.task_record else None,
        "timestamp": note.timestamp,
        "category": note.category,
        "risk_level": note.risk_level,
        "content": note.content,
    }


@router.get("", response=list[CaseNoteOut])
def list_notes(request, filters: Query[NoteFilter]):
    qs = CaseNote.objects.select_related(
        "client", "author", "task_record__project", "task_record__client", "task_record__target", "task_record__staff"
    ).order_by("-timestamp")
    if filters.mine:
        qs = qs.filter(author=request.auth)
    if filters.client_id:
        qs = qs.filter(client_id=filters.client_id)
    return [_note_to_dict(n) for n in qs[: filters.limit]]


@router.get("/{note_id}/", response=CaseNoteOut)
def get_note(request, note_id: int):
    note = get_object_or_404(
        CaseNote.objects.select_related(
            "client", "author", "task_record__project", "task_record__client", "task_record__target", "task_record__staff"
        ),
        id=note_id,
    )
    return _note_to_dict(note)


@router.post("", response=CaseNoteOut)
def create_note(request, payload: CaseNoteIn):
    user = request.auth
    data = payload.dict()
    client_id = data.pop("client_id")
    task_record_id = data.pop("task_record_id", None)

    note = CaseNote(author=user, client_id=client_id, **data)
    if task_record_id is not None:
        note.task_record_id = task_record_id

    note.save()
    note.refresh_from_db()
    return _note_to_dict(note)


@router.patch("/{note_id}/", response=CaseNoteOut)
def update_note(request, note_id: int, payload: CaseNoteIn):
    note = get_object_or_404(CaseNote, id=note_id, author=request.auth)
    data = payload.dict()
    client_id = data.pop("client_id")
    task_record_id = data.pop("task_record_id", None)

    for attr, value in data.items():
        setattr(note, attr, value)

    note.client_id = client_id
    if task_record_id is not None:
        note.task_record_id = task_record_id
    else:
        note.task_record_id = None

    note.save()
    note.refresh_from_db()
    return _note_to_dict(note)
