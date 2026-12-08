"""
Service layer for the Activity Stream feature.

Provides a unified view of recent activities across TaskRecords and CaseNotes,
enabling the home page dashboard to show a consolidated feed.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import TYPE_CHECKING

from django.db.models import DateTimeField, Q
from django.db.models.functions import Coalesce

if TYPE_CHECKING:
    from django.contrib.auth.models import User

    from easlweb.models import Client, Project


@dataclass
class NormalizedActivity:
    """A unified representation of any activity type."""

    type: str  # 'task' or 'note'
    instance: object  # TaskRecord or CaseNote
    timestamp: datetime
    summary: str
    url: str
    actor: str = ""  # display name of staff/author
    related_items: list[dict] = field(
        default_factory=list
    )  # [{"name": str, "url": str}]


class ActivityService:
    """Fetch and normalize recent activities across the system."""

    @staticmethod
    def get_recent_activities(
        user: User | None = None,
        client: Client | None = None,
        project: Project | None = None,
        limit: int = 10,
        *,
        search: str = "",
        activity_type: str = "",
        task_type: str = "",
        interaction_type: str = "",
        note_category: str = "",
        date_from: date | None = None,
        date_to: date | None = None,
    ) -> list[NormalizedActivity]:
        activities: list[NormalizedActivity] = []

        if user is not None:
            activities.extend(
                ActivityService._activities_for_user(
                    user,
                    client,
                    project,
                    search,
                    activity_type,
                    task_type,
                    interaction_type,
                    note_category,
                    date_from,
                    date_to,
                )
            )
        else:
            activities.extend(
                ActivityService._activities_all(
                    client,
                    project,
                    search,
                    activity_type,
                    task_type,
                    interaction_type,
                    note_category,
                    date_from,
                    date_to,
                )
            )

        # Sort by timestamp descending and truncate
        activities.sort(key=lambda a: a.timestamp, reverse=True)
        return activities[:limit]

    # ------------------------------------------------------------------ #
    #  Private helpers
    # ------------------------------------------------------------------ #

    @classmethod
    def _activities_for_user(
        cls,
        user: User,
        client: Client | None,
        project: Project | None,
        search: str,
        activity_type: str,
        task_type: str,
        interaction_type: str,
        note_category: str,
        date_from: date | None,
        date_to: date | None,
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
                "author",
                "task_record",
            )
            .prefetch_related("clients", "contributors")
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
                "author",
                "task_record",
            )
            .prefetch_related("clients", "contributors")
            .distinct()
        )

        results: list[NormalizedActivity] = []

        # Build client filter for narrowing
        client_filter: Q | None = None
        if client is not None:
            client_filter = Q(clients=client)

        project_filter: Q | None = None
        if project is not None:
            project_filter = Q(project=project)

        # Combine filters
        combined_filter: Q | None = None
        if client_filter and project_filter:
            combined_filter = client_filter & project_filter
        elif client_filter:
            combined_filter = client_filter
        elif project_filter:
            combined_filter = project_filter

        if combined_filter:
            user_tasks = user_tasks.filter(combined_filter)
            user_notes = user_notes.filter(combined_filter)
            related_notes = related_notes.filter(combined_filter)

        user_tasks, user_notes, related_notes = cls._apply_activity_filters(
            user_tasks,
            user_notes,
            related_notes,
            search=search,
            activity_type=activity_type,
            task_type=task_type,
            interaction_type=interaction_type,
            note_category=note_category,
            date_from=date_from,
            date_to=date_to,
        )

        for task in user_tasks:
            from django.urls import reverse

            related_items = [
                {
                    "name": c.display_name,
                    "url": reverse("client-detail", kwargs={"sqid": c.sqid}),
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
                    url=reverse("task-detail", kwargs={"sqid": task.sqid}),
                    related_items=related_items,
                    actor=task.staff.get_full_name() or task.staff.username,
                )
            )

        for note in user_notes:
            from django.urls import reverse

            related_items = [
                {
                    "name": c.display_name,
                    "url": reverse("client-detail", kwargs={"sqid": c.sqid}),
                    "sqid": c.sqid,
                }
                for c in note.clients.all()[:3]
            ]
            results.append(
                NormalizedActivity(
                    type="note",
                    instance=note,
                    # Effective update time: edits bump the note up the feed.
                    timestamp=note.last_updated_at or note.timestamp,
                    summary=note.get_category_display(),
                    url=reverse("note-detail", kwargs={"pk": note.sqid}),
                    related_items=related_items,
                    actor=note.author.get_full_name() or note.author.username,
                )
            )

        for note in related_notes:
            from django.urls import reverse

            related_items = [
                {
                    "name": c.display_name,
                    "url": reverse("client-detail", kwargs={"sqid": c.sqid}),
                    "sqid": c.sqid,
                }
                for c in note.clients.all()[:3]
            ]
            results.append(
                NormalizedActivity(
                    type="note",
                    instance=note,
                    # Effective update time: edits bump the note up the feed.
                    timestamp=note.last_updated_at or note.timestamp,
                    summary=note.get_category_display(),
                    url=reverse("note-detail", kwargs={"pk": note.sqid}),
                    related_items=related_items,
                    actor=note.author.get_full_name() or note.author.username,
                )
            )

        return results

    @classmethod
    def _activities_all(
        cls,
        client: Client | None,
        project: Project | None,
        search: str,
        activity_type: str,
        task_type: str,
        interaction_type: str,
        note_category: str,
        date_from: date | None,
        date_to: date | None,
    ) -> list[NormalizedActivity]:
        """Fetch all recent activities (no user filter)."""
        from easlweb.models import CaseNote, TaskRecord

        task_qs = TaskRecord.objects.select_related(
            "project",
            "staff",
        ).prefetch_related("clients")

        note_qs = CaseNote.objects.select_related(
            "project",
            "author",
            "task_record",
        ).prefetch_related("clients", "contributors")

        # Apply optional filters
        client_filter: Q | None = None
        if client is not None:
            client_filter = Q(clients=client)

        project_filter: Q | None = None
        if project is not None:
            project_filter = Q(project=project)

        combined_filter: Q | None = None
        if client_filter and project_filter:
            combined_filter = client_filter & project_filter
        elif client_filter:
            combined_filter = client_filter
        elif project_filter:
            combined_filter = project_filter

        if combined_filter:
            task_qs = task_qs.filter(combined_filter)
            note_qs = note_qs.filter(combined_filter)

        task_qs, note_qs, _ = cls._apply_activity_filters(
            task_qs,
            note_qs,
            note_qs.none(),
            search=search,
            activity_type=activity_type,
            task_type=task_type,
            interaction_type=interaction_type,
            note_category=note_category,
            date_from=date_from,
            date_to=date_to,
        )

        results: list[NormalizedActivity] = []

        for task in task_qs:
            from django.urls import reverse

            related_items = [
                {
                    "name": c.display_name,
                    "url": reverse("client-detail", kwargs={"sqid": c.sqid}),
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
                    url=reverse("task-detail", kwargs={"sqid": task.sqid}),
                    related_items=related_items,
                    actor=task.staff.get_full_name() or task.staff.username,
                )
            )

        for note in note_qs:
            from django.urls import reverse

            related_items = [
                {
                    "name": c.display_name,
                    "url": reverse("client-detail", kwargs={"sqid": c.sqid}),
                    "sqid": c.sqid,
                }
                for c in note.clients.all()[:3]
            ]
            results.append(
                NormalizedActivity(
                    type="note",
                    instance=note,
                    # Effective update time: edits bump the note up the feed.
                    timestamp=note.last_updated_at or note.timestamp,
                    summary=note.get_category_display(),
                    url=reverse("note-detail", kwargs={"pk": note.sqid}),
                    related_items=related_items,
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
        note_category: str,
        date_from: date | None,
        date_to: date | None,
    ):
        """Apply source-specific search and filter values to activity querysets."""
        search = search.strip()
        if search:
            task_qs = task_qs.filter(details__icontains=search)
            note_qs = note_qs.filter(content__icontains=search)
            collaborative_note_qs = collaborative_note_qs.filter(
                content__icontains=search
            )

        if activity_type in {"task", "TR"}:
            note_qs = note_qs.none()
            collaborative_note_qs = collaborative_note_qs.none()
        elif activity_type in {"note", "CN"}:
            task_qs = task_qs.none()

        if task_type:
            task_qs = task_qs.filter(task_type=task_type)
        if interaction_type:
            task_qs = task_qs.filter(interaction_type=interaction_type)
        if note_category:
            note_qs = note_qs.filter(category=note_category)
            collaborative_note_qs = collaborative_note_qs.filter(
                category=note_category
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
