"""Task Record CRUD endpoints."""

from datetime import datetime

from auditlog.models import LogEntry
from django.shortcuts import get_object_or_404
from ninja import Query, Router, Schema
from ninja.errors import HttpError

from easlweb.models import TaskRecord

from .history import TASKRECORD_HIDDEN_FIELDS, history_entry_to_dict
from .schemas import TaskRecordHistoryEntry, TaskRecordIn, TaskRecordOut

router = Router()


class TaskFilter(Schema):
    mine: bool = True
    limit: int = 50
    project_id: int | None = None


def _task_to_dict(task: TaskRecord) -> dict:
    return {
        "id": task.id,
        "sqid": task.sqid,
        "project": {
            "id": task.project_id,
            "name": task.project.name,
        },
        "clients": [
            {"id": c.id, "sqid": c.sqid, "display_name": c.display_name}
            for c in task.clients.all()
        ],
        "staff": {
            "id": task.staff_id,
            "username": task.staff.username,
            "full_name": task.staff.get_full_name() or task.staff.username,
        },
        "date": task.date,
        "task_type": task.task_type,
        "interaction_type": task.interaction_type,
        "details": task.details,
        "sessions_taken": task.sessions_taken,
    }


@router.get("", response=list[TaskRecordOut])
def list_tasks(request, filters: Query[TaskFilter]):
    qs = (
        TaskRecord.objects.select_related("project", "staff")
        .prefetch_related("clients")
        .order_by("-date")
    )
    if filters.mine:
        qs = qs.filter(staff=request.auth)
    if filters.project_id:
        qs = qs.filter(project_id=filters.project_id)
    return [_task_to_dict(t) for t in qs[: filters.limit]]


@router.get("/{task_id}/", response=TaskRecordOut)
def get_task(request, task_id: str):
    task = get_object_or_404(
        TaskRecord.objects.select_related("project", "staff").prefetch_related(
            "clients"
        ),
        sqid=task_id,
    )
    return _task_to_dict(task)


@router.post("", response=TaskRecordOut)
def create_task(request, payload: TaskRecordIn):
    if not request.auth.has_staff_access:
        raise HttpError(403, "External clinicians have read-only access.")
    user = request.auth
    data = payload.dict()

    project_id = data.pop("project_id")
    client_ids = data.pop("client_ids", [])
    sessions_taken = data.pop("sessions_taken", None)
    date_val: datetime = data.pop("date")

    task = TaskRecord(
        staff=user,
        project_id=project_id,
        date=date_val,
        **data,
    )
    if sessions_taken:
        task.sessions_taken = sessions_taken

    task.save()
    if client_ids:
        task.clients.set(client_ids)
    task.refresh_from_db()
    return _task_to_dict(task)


@router.patch("/{task_id}/", response=TaskRecordOut)
def update_task(request, task_id: str, payload: TaskRecordIn):
    # Staff update their own task records; management any of them.  A
    # disallowed edit is a 403, not a 404: the record itself is readable
    # via the detail endpoint, so hiding it would be inconsistent.
    user = request.auth
    if not user.has_staff_access:
        raise HttpError(403, "External clinicians have read-only access.")
    task = get_object_or_404(
        TaskRecord.objects.select_related("project", "staff"), sqid=task_id
    )
    if not user.is_management and task.staff_id != user.id:
        raise HttpError(403, "Staff can only edit their own task records.")
    data = payload.dict()

    project_id = data.pop("project_id")
    client_ids = data.pop("client_ids", [])
    sessions_taken = data.pop("sessions_taken", None)
    date_val: datetime = data.pop("date")

    for attr, value in data.items():
        setattr(task, attr, value)

    task.project_id = project_id
    task.date = date_val
    if sessions_taken:
        task.sessions_taken = sessions_taken

    task.save()
    task.clients.set(client_ids)
    task.refresh_from_db()
    return _task_to_dict(task)


# --- Change history (django-auditlog) ----------------------------------------


@router.get("/{task_id}/history/", response=list[TaskRecordHistoryEntry])
def task_history(request, task_id: str):
    """Change history for a task record, newest first.

    Read access matches the task detail endpoint: any authenticated user
    may view the history of any task record.
    """
    task = get_object_or_404(TaskRecord, sqid=task_id)
    entries = (
        LogEntry.objects.get_for_object(task)
        # content_type: the renderer resolves the model class per entry;
        # without this it is one query per history entry.
        .select_related("actor", "content_type")
        .order_by("-timestamp", "-id")
    )
    return [history_entry_to_dict(e, TASKRECORD_HIDDEN_FIELDS) for e in entries]
