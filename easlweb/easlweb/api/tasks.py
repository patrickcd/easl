"""Task Record CRUD endpoints."""

from datetime import datetime
from typing import Optional

from django.shortcuts import get_object_or_404
from ninja import Query, Router, Schema

from easlweb.models import TaskRecord

from .schemas import TaskRecordIn, TaskRecordOut

router = Router()


class TaskFilter(Schema):
    mine: bool = True
    limit: int = 50
    project_id: Optional[int] = None


def _task_to_dict(task: TaskRecord) -> dict:
    return {
        "id": task.id,
        "project": {
            "id": task.project_id,
            "name": task.project.name,
        },
        "client": (
            {
                "id": task.client_id,
                "display_name": task.client.display_name,
            }
            if task.client_id
            else None
        ),
        "staff": {
            "id": task.staff_id,
            "username": task.staff.username,
            "full_name": task.staff.get_full_name() or task.staff.username,
        },
        "target": (
            {
                "id": task.target_id,
                "name": task.target.name,
            }
            if task.target_id
            else None
        ),
        "date": task.date,
        "task_type": task.task_type,
        "interaction_type": task.interaction_type,
        "details": task.details,
        "sessions_taken": task.sessions_taken,
        "duration_mins": task.duration_mins,
        "is_chargeable": task.is_chargeable,
        "is_cancelled": task.is_cancelled,
    }


@router.get("", response=list[TaskRecordOut])
def list_tasks(request, filters: Query[TaskFilter]):
    qs = TaskRecord.objects.select_related(
        "project", "client", "staff", "target"
    ).order_by("-date")
    if filters.mine:
        qs = qs.filter(staff=request.auth)
    if filters.project_id:
        qs = qs.filter(project_id=filters.project_id)
    return [_task_to_dict(t) for t in qs[: filters.limit]]


@router.get("/{task_id}/", response=TaskRecordOut)
def get_task(request, task_id: int):
    task = get_object_or_404(
        TaskRecord.objects.select_related("project", "client", "staff", "target"),
        id=task_id,
    )
    return _task_to_dict(task)


@router.post("", response=TaskRecordOut)
def create_task(request, payload: TaskRecordIn):
    user = request.auth
    data = payload.dict()

    project_id = data.pop("project_id")
    client_id = data.pop("client_id", None)
    target_id = data.pop("target_id", None)
    sessions_taken = data.pop("sessions_taken", None)
    date_val: datetime = data.pop("date")

    task = TaskRecord(
        staff=user,
        project_id=project_id,
        date=date_val,
        **data,
    )
    if client_id is not None:
        task.client_id = client_id
    if target_id is not None:
        task.target_id = target_id
    if sessions_taken:
        task.sessions_taken = sessions_taken
        if not data.get("duration_mins"):
            task.duration_mins = TaskRecord.SESSION_MINUTES.get(sessions_taken, 0)

    task.save()
    task.refresh_from_db()
    return _task_to_dict(task)


@router.patch("/{task_id}/", response=TaskRecordOut)
def update_task(request, task_id: int, payload: TaskRecordIn):
    task = get_object_or_404(TaskRecord, id=task_id, staff=request.auth)
    data = payload.dict()

    project_id = data.pop("project_id")
    client_id = data.pop("client_id", None)
    target_id = data.pop("target_id", None)
    sessions_taken = data.pop("sessions_taken", None)
    date_val: datetime = data.pop("date")

    for attr, value in data.items():
        setattr(task, attr, value)

    task.project_id = project_id
    task.date = date_val
    if client_id is not None:
        task.client_id = client_id
    if target_id is not None:
        task.target_id = target_id
    if sessions_taken:
        task.sessions_taken = sessions_taken
        if not data.get("duration_mins"):
            task.duration_mins = TaskRecord.SESSION_MINUTES.get(sessions_taken, 0)

    task.save()
    task.refresh_from_db()
    return _task_to_dict(task)
