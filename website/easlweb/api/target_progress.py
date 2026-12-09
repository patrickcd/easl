"""Shared target-progress computation (contract and project endpoints).

A row is one Target: its value prorated to the requested period, against
the plain count of the project's TaskRecords in that period. The two
consumers agreed on these rules:

- Only targets whose window *overlaps* the period are listed — a target
  from outside the period has no meaningful comparison.
- Proration uses inclusive day counts, so one-day windows work and an
  annual target of 100 shows ~25 over a 3-month period.
- Delivery = count of TaskRecords with date (UTC day, matching the Word
  report's `date__date` convention) inside the period. sessions_taken is
  deprecated and deliberately not used here.
"""

from collections.abc import Iterable
from datetime import date

from django.db.models import Count

from easlweb.models import Project, Target, TaskRecord


def _overlap_days(target: Target, period_start: date, period_end: date) -> int:
    lo = max(target.start_date, period_start)
    hi = min(target.end_date, period_end)
    return (hi - lo).days + 1  # inclusive both ends


def target_progress_rows(
    projects: Iterable[Project],
    period_start: date,
    period_end: date,
) -> list[dict]:
    """Build prorated per-target progress rows for the given projects."""
    project_ids = [p.id for p in projects]
    projects_by_id = {p.id: p for p in projects}

    delivered: dict[int, int] = dict(
        TaskRecord.objects.filter(
            project_id__in=project_ids,
            date__date__gte=period_start,
            date__date__lte=period_end,
        )
        .values("project_id")
        .annotate(n=Count("id"))
        .values_list("project_id", "n")
    )

    targets = (
        Target.objects.filter(
            project_id__in=project_ids,
            start_date__lte=period_end,
            end_date__gte=period_start,
        )
        .select_related("project")
        .order_by("project__name", "start_date", "name")
    )

    rows = []
    for target in targets:
        window_days = (target.end_date - target.start_date).days + 1
        ratio = _overlap_days(target, period_start, period_end) / window_days
        value = round(float(target.target_value or 0) * ratio, 2)
        count = delivered.get(target.project_id, 0)
        rows.append(
            {
                "project_id": target.project_id,
                "project_name": projects_by_id[target.project_id].name,
                "target_id": target.id,
                "target_name": target.name,
                "start_date": target.start_date,
                "end_date": target.end_date,
                "target_value": value,
                "delivered": count,
                "pct": round(count / value * 100, 1) if value > 0 else None,
            }
        )
    return rows
