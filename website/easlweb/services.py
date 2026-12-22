"""
Service layer for the Activity Stream feature.

Provides a unified view of recent activities across TaskRecords and CaseNotes,
enabling the home page dashboard to show a consolidated feed.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import TYPE_CHECKING

from django.db.models import DateTimeField, Q
from django.db.models.functions import Coalesce

if TYPE_CHECKING:
    from django.contrib.auth.models import User

    from easlweb.models import CaseNote, Client, Contract, Project, TaskRecord


def _note_feed_summary(content: str) -> str:
    """Feed summary for a case note: its content, collapsed and truncated."""
    collapsed = " ".join(content.split())
    return collapsed if len(collapsed) <= 100 else collapsed[:99] + "…"


def _note_client_items(note: CaseNote) -> list[dict]:
    """Related-items list for a note: its (single) client, if any."""
    if note.client is None:
        return []
    return [{"name": note.client.display_name, "sqid": note.client.sqid}]


@dataclass
class NormalizedActivity:
    """A unified representation of any activity type."""

    type: str  # 'task' or 'note'
    instance: TaskRecord | CaseNote
    timestamp: datetime
    summary: str
    actor: str = ""  # display name of staff/author
    related_items: list[dict] = field(
        default_factory=list
    )  # [{"name": str, "sqid": str}]


class ActivityService:
    """Fetch and normalize recent activities across the system."""

    @staticmethod
    def get_recent_activities(
        user: User | None = None,
        client: Client | None = None,
        project: Project | None = None,
        contract: Contract | None = None,
        limit: int = 10,
        *,
        search: str = "",
        activity_type: str = "",
        task_type: str = "",
        interaction_type: str = "",
        date_from: date | None = None,
        date_to: date | None = None,
        project_ids: Iterable[int] | None = None,
    ) -> list[NormalizedActivity]:
        activities: list[NormalizedActivity] = []

        if user is not None:
            activities.extend(
                ActivityService._activities_for_user(
                    user,
                    client,
                    project,
                    contract,
                    search,
                    activity_type,
                    task_type,
                    interaction_type,
                    date_from,
                    date_to,
                    project_ids,
                )
            )
        else:
            activities.extend(
                ActivityService._activities_all(
                    client,
                    project,
                    contract,
                    search,
                    activity_type,
                    task_type,
                    interaction_type,
                    date_from,
                    date_to,
                    project_ids,
                )
            )

        # Sort by timestamp descending and truncate
        activities.sort(key=lambda a: a.timestamp, reverse=True)
        return activities[:limit]

    # ------------------------------------------------------------------ #
    #  Private helpers
    # ------------------------------------------------------------------ #

    @staticmethod
    def _scope_filter(
        client: Client | None,
        project: Project | None,
        contract: Contract | None,
        clients_field: str = "clients",
        project_ids: Iterable[int] | None = None,
    ) -> Q | None:
        """Combine optional scope filters (ANDed) into a single Q, or None.

        ``clients_field`` is the model's link to Client: ``clients`` (m2m on
        TaskRecord) or ``client`` (FK on CaseNote, issue #62).
        """
        filters: list[Q] = []
        if client is not None:
            filters.append(Q(**{clients_field: client}))
        if project is not None:
            filters.append(Q(project=project))
        if contract is not None:
            filters.append(Q(project__contract=contract))
        if project_ids is not None:
            filters.append(Q(project__in=project_ids))
        if not filters:
            return None
        combined: Q = filters[0]
        for extra in filters[1:]:
            combined &= extra
        return combined

    @classmethod
    def _activities_for_user(
        cls,
        user: User,
        client: Client | None,
        project: Project | None,
        contract: Contract | None,
        search: str,
        activity_type: str,
        task_type: str,
        interaction_type: str,
        date_from: date | None,
        date_to: date | None,
        project_ids: Iterable[int] | None = None,
    ) -> list[NormalizedActivity]:
        """Fetch activities relevant to a specific user."""
        from easlweb.models import CaseNote, TaskRecord

        user_tasks = (
            TaskRecord.objects.filter(staff=user)
            .select_related(
                "project",
                "staff",
            )
            .prefetch_related("clients")
        )

        # Notes authored by the user
        user_notes = (
            CaseNote.objects.filter(author=user)
            .select_related(
                "project",
                "client",
                "author",
                "task_record",
            )
            .prefetch_related("contributors")
        )

        # Notes authored by others but relevant to the user: attached to the
        # user's task records, or listing the user as a contributor. Case
        # notes are collaborative; who initially created one is arbitrary.
        user_task_ids = list(user_tasks.values_list("id", flat=True))
        related_notes = (
            CaseNote.objects.filter(
                Q(task_record__in=user_task_ids) | Q(contributors=user)
            )
            .exclude(author=user)
            .select_related(
                "project",
                "client",
                "author",
                "task_record",
            )
            .prefetch_related("contributors")
            .distinct()
        )

        results: list[NormalizedActivity] = []

        combined_filter = cls._scope_filter(
            client, project, contract, project_ids=project_ids
        )
        note_filter = cls._scope_filter(
            client, project, contract, clients_field="client", project_ids=project_ids
        )
        if combined_filter:
            user_tasks = user_tasks.filter(combined_filter)
            user_notes = user_notes.filter(note_filter)
            related_notes = related_notes.filter(note_filter)

        user_tasks, user_notes, related_notes = cls._apply_activity_filters(
            user_tasks,
            user_notes,
            related_notes,
            search=search,
            activity_type=activity_type,
            task_type=task_type,
            interaction_type=interaction_type,
            date_from=date_from,
            date_to=date_to,
        )

        for task in user_tasks:
            related_items = [
                {
                    "name": c.display_name,
                    "sqid": c.sqid,
                }
                for c in task.clients.all()[:3]
            ]
            results.append(
                NormalizedActivity(
                    type="task",
                    instance=task,
                    timestamp=task.date,
                    summary=task.get_task_type_display(),
                    related_items=related_items,
                    actor=task.staff.get_full_name() or task.staff.username,
                )
            )

        for note in user_notes:
            results.append(
                NormalizedActivity(
                    type="note",
                    instance=note,
                    # Effective update time: edits bump the note up the feed.
                    timestamp=note.last_updated_at or note.timestamp,
                    summary=_note_feed_summary(note.content),
                    related_items=_note_client_items(note),
                    actor=note.author.get_full_name() or note.author.username,
                )
            )

        for note in related_notes:
            results.append(
                NormalizedActivity(
                    type="note",
                    instance=note,
                    # Effective update time: edits bump the note up the feed.
                    timestamp=note.last_updated_at or note.timestamp,
                    summary=_note_feed_summary(note.content),
                    related_items=_note_client_items(note),
                    actor=note.author.get_full_name() or note.author.username,
                )
            )

        return results

    @classmethod
    def _activities_all(
        cls,
        client: Client | None,
        project: Project | None,
        contract: Contract | None,
        search: str,
        activity_type: str,
        task_type: str,
        interaction_type: str,
        date_from: date | None,
        date_to: date | None,
        project_ids: Iterable[int] | None = None,
    ) -> list[NormalizedActivity]:
        """Fetch all recent activities (no user filter)."""
        from easlweb.models import CaseNote, TaskRecord

        task_qs = TaskRecord.objects.select_related(
            "project",
            "staff",
        ).prefetch_related("clients")

        note_qs = CaseNote.objects.select_related(
            "project",
            "client",
            "author",
            "task_record",
        ).prefetch_related("contributors")

        combined_filter = cls._scope_filter(
            client, project, contract, project_ids=project_ids
        )
        if combined_filter:
            task_qs = task_qs.filter(combined_filter)
            note_qs = note_qs.filter(
                cls._scope_filter(
                    client,
                    project,
                    contract,
                    clients_field="client",
                    project_ids=project_ids,
                )
            )

        task_qs, note_qs, _ = cls._apply_activity_filters(
            task_qs,
            note_qs,
            note_qs.none(),
            search=search,
            activity_type=activity_type,
            task_type=task_type,
            interaction_type=interaction_type,
            date_from=date_from,
            date_to=date_to,
        )

        results: list[NormalizedActivity] = []

        for task in task_qs:
            related_items = [
                {
                    "name": c.display_name,
                    "sqid": c.sqid,
                }
                for c in task.clients.all()[:3]
            ]
            results.append(
                NormalizedActivity(
                    type="task",
                    instance=task,
                    timestamp=task.date,
                    summary=task.get_task_type_display(),
                    related_items=related_items,
                    actor=task.staff.get_full_name() or task.staff.username,
                )
            )

        for note in note_qs:
            results.append(
                NormalizedActivity(
                    type="note",
                    instance=note,
                    # Effective update time: edits bump the note up the feed.
                    timestamp=note.last_updated_at or note.timestamp,
                    summary=_note_feed_summary(note.content),
                    related_items=_note_client_items(note),
                    actor=note.author.get_full_name() or note.author.username,
                )
            )

        return results

    @staticmethod
    def _apply_activity_filters(
        task_qs,
        note_qs,
        collaborative_note_qs,
        *,
        search: str,
        activity_type: str,
        task_type: str,
        interaction_type: str,
        date_from: date | None,
        date_to: date | None,
    ):
        """Apply source-specific search and filter values to activity querysets."""
        search = search.strip()
        if search:
            task_client_match = (
                Q(clients__first_name__icontains=search)
                | Q(clients__last_name__icontains=search)
                | Q(clients__alias__icontains=search)
            )
            note_client_match = (
                Q(client__first_name__icontains=search)
                | Q(client__last_name__icontains=search)
                | Q(client__alias__icontains=search)
            )
            task_qs = task_qs.filter(Q(details__icontains=search) | task_client_match)
            note_match = Q(content__icontains=search) | note_client_match
            note_qs = note_qs.filter(note_match)
            collaborative_note_qs = collaborative_note_qs.filter(note_match)

        if activity_type in {"task", "TR"}:
            note_qs = note_qs.none()
            collaborative_note_qs = collaborative_note_qs.none()
        elif activity_type in {"note", "CN"}:
            task_qs = task_qs.none()

        if task_type:
            task_qs = task_qs.filter(task_type=task_type)
        if interaction_type:
            task_qs = task_qs.filter(interaction_type=interaction_type)
        if date_from or date_to:
            # Date filters match the effective update time so that they agree
            # with the feed ordering (edited notes count as recent activity).
            effective_ts = Coalesce(
                "last_updated_at", "timestamp", output_field=DateTimeField()
            )
            note_qs = note_qs.annotate(effective_ts=effective_ts)
            collaborative_note_qs = collaborative_note_qs.annotate(
                effective_ts=effective_ts
            )
        if date_from or date_to:
            # Date filters match the effective update time so that they agree
            # with the feed ordering (edited notes count as recent activity).
            effective_ts = Coalesce(
                "last_updated_at", "timestamp", output_field=DateTimeField()
            )
            note_qs = note_qs.annotate(effective_ts=effective_ts)
            collaborative_note_qs = collaborative_note_qs.annotate(
                effective_ts=effective_ts
            )
        if date_from:
            task_qs = task_qs.filter(date__date__gte=date_from)
            note_qs = note_qs.filter(effective_ts__date__gte=date_from)
            collaborative_note_qs = collaborative_note_qs.filter(
                effective_ts__date__gte=date_from
            )
        if date_to:
            task_qs = task_qs.filter(date__date__lte=date_to)
            note_qs = note_qs.filter(effective_ts__date__lte=date_to)
            collaborative_note_qs = collaborative_note_qs.filter(
                effective_ts__date__lte=date_to
            )

        return task_qs.distinct(), note_qs.distinct(), collaborative_note_qs.distinct()
