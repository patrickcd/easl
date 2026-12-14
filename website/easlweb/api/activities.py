"""Activity feed endpoint: TaskRecords and CaseNotes merged chronologically."""

from datetime import date, datetime
from typing import Literal

from django.shortcuts import get_object_or_404
from ninja import Field, Query, Router, Schema

from easlweb.models import Client, Contract, Project
from easlweb.services import ActivityService, NormalizedActivity

router = Router()


class ActivityFilter(Schema):
    """Query parameters for the merged activity feed."""

    mine: bool = True  # false = all staff activity (org policy: everyone sees all)
    q: str = ""  # substring search: task details, note content, and client names/aliases
    type: Literal["task", "note"] | None = None
    project_id: int | None = None
    client_id: int | None = None
    contract_id: int | None = None
    task_type: str | None = None
    interaction_type: str | None = None
    note_category: str | None = None
    date_from: date | None = None
    date_to: date | None = None
    limit: int = Field(default=50, ge=1, le=100)


class RelatedItemOut(Schema):
    display_name: str
    sqid: str


class ActivityOut(Schema):
    type: Literal["task", "note"]
    sqid: str
    # Effective sort time: TaskRecord.date, or CaseNote.last_updated_at
    # falling back to creation timestamp.
    timestamp: datetime
    summary: str
    actor: str
    related_items: list[RelatedItemOut] = Field(default_factory=list)


def _activity_to_dict(activity: NormalizedActivity) -> dict:
    return {
        "type": activity.type,
        "sqid": activity.instance.sqid,
        "timestamp": activity.timestamp,
        "summary": activity.summary,
        "actor": activity.actor,
        "related_items": [
            {"display_name": item["name"], "sqid": item["sqid"]}
            for item in activity.related_items
        ],
    }


@router.get("", response=list[ActivityOut])
def list_activities(request, filters: Query[ActivityFilter]):
    """Merged feed of tasks and case notes, newest first.

    Per org policy all authenticated staff can see everything; `mine=true`
    (the default) narrows the feed to the caller's own tasks/notes plus
    collaborative notes they contributed to. Fetch detail for an item via
    `/task-records/{sqid}/` or `/case-notes/{sqid}/`.
    """
    user = request.auth if filters.mine else None
    project = (
        get_object_or_404(Project, pk=filters.project_id)
        if filters.project_id is not None
        else None
    )
    client = (
        get_object_or_404(Client, pk=filters.client_id)
        if filters.client_id is not None
        else None
    )
    contract = (
        get_object_or_404(Contract, pk=filters.contract_id)
        if filters.contract_id is not None
        else None
    )
    activities = ActivityService.get_recent_activities(
        user=user,
        client=client,
        project=project,
        contract=contract,
        limit=filters.limit,
        search=filters.q,
        activity_type=filters.type or "",
        task_type=filters.task_type or "",
        interaction_type=filters.interaction_type or "",
        note_category=filters.note_category or "",
        date_from=filters.date_from,
        date_to=filters.date_to,
    )
    return [_activity_to_dict(a) for a in activities]
