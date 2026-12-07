"""
Service layer for the Activity Stream feature.

Provides a unified view of recent activities across TaskRecords and CaseNotes,
enabling the home page dashboard to show a consolidated feed.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import TYPE_CHECKING

from django.db.models import Q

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
    ) -> list[NormalizedActivity]:
        activities: list[NormalizedActivity] = []

        if user is not None:
            activities.extend(
                ActivityService._activities_for_user(user, client, project)
            )
        else:
            activities.extend(ActivityService._activities_all(client, project))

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

        # Notes on the user's task records (collaborative)
        user_task_ids = list(user_tasks.values_list("id", flat=True))
        collaborative_notes = (
            CaseNote.objects.filter(
                task_record__in=user_task_ids,
            )
            .exclude(author=user)
            .select_related(
                "project",
                "author",
                "task_record",
            )
            .prefetch_related("clients", "contributors")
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
            collaborative_notes = collaborative_notes.filter(combined_filter)

        for task in user_tasks:
            from django.urls import reverse

            related_items = [
                {
                    "name": c.display_name,
                    "url": reverse("client-detail", kwargs={"sqid": c.sqid}),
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
                }
                for c in note.clients.all()[:3]
            ]
            results.append(
                NormalizedActivity(
                    type="note",
                    instance=note,
                    timestamp=note.timestamp,
                    summary=note.get_category_display(),
                    url=reverse("note-detail", kwargs={"pk": note.sqid}),
                    related_items=related_items,
                    actor=note.author.get_full_name() or note.author.username,
                )
            )

        for note in collaborative_notes:
            from django.urls import reverse

            related_items = [
                {
                    "name": c.display_name,
                    "url": reverse("client-detail", kwargs={"sqid": c.sqid}),
                }
                for c in note.clients.all()[:3]
            ]
            results.append(
                NormalizedActivity(
                    type="note",
                    instance=note,
                    timestamp=note.timestamp,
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

        results: list[NormalizedActivity] = []

        for task in task_qs:
            from django.urls import reverse

            related_items = [
                {
                    "name": c.display_name,
                    "url": reverse("client-detail", kwargs={"sqid": c.sqid}),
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
                }
                for c in note.clients.all()[:3]
            ]
            results.append(
                NormalizedActivity(
                    type="note",
                    instance=note,
                    timestamp=note.timestamp,
                    summary=note.get_category_display(),
                    url=reverse("note-detail", kwargs={"pk": note.sqid}),
                    related_items=related_items,
                    actor=note.author.get_full_name() or note.author.username,
                )
            )

        return results
