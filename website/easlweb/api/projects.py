"""Project and target lookup endpoints."""

from datetime import date

from django.db.models import Max
from django.shortcuts import get_object_or_404
from ninja import Router
from ninja.errors import HttpError

from easlweb.models import Client, Project, Target, User

from .schemas import ProjectClientOut, ProjectOut, TargetProgressOut
from .target_progress import target_progress_rows

# Clients listed on the project page's client grid (issue #72).
CLIENTS_PER_PROJECT_PAGE = 12

router = Router()


def _target_to_dict(target: Target) -> dict:
    return {
        "id": target.id,
        "name": target.name,
        "target_value": target.target_value,
        "start_date": target.start_date,
        "end_date": target.end_date,
    }


def _project_to_dict(project: Project) -> dict:
    return {
        "id": project.id,
        "name": project.name,
        "contract_name": project.contract.name if project.contract else None,
        "contract_id": project.contract_id,
        "lead_practitioner": {
            "id": project.lead_practitioner.id,
            "username": project.lead_practitioner.username,
            "full_name": project.lead_practitioner.get_full_name()
            or project.lead_practitioner.username,
        }
        if project.lead_practitioner
        else None,
        "chain_borough_required": project.chain_borough_required,
        "targets": [
            _target_to_dict(t)
            for t in project.targets.all()  # ty: ignore[missing-attribute]  # reverse relation
        ],
    }


def _visible_projects(user):
    """Projects the user may see: management and staff see all; external
    clinicians only those they are assigned to. Ordered by name so listing
    surfaces (the home page cards, in particular) are deterministic."""
    qs = Project.objects.select_related("contract", "lead_practitioner").order_by(
        "name"
    )
    if user.user_type == User.UserType.EXTERNAL:
        qs = qs.filter(staff=user)
    return qs.distinct()


@router.get("", response=list[ProjectOut])
def list_projects(request):
    return [_project_to_dict(p) for p in _visible_projects(request.auth)]


@router.get("/{project_id}/", response=ProjectOut)
def get_project(request, project_id: int):
    project = get_object_or_404(
        _visible_projects(request.auth).prefetch_related("targets"),
        pk=project_id,
    )
    return _project_to_dict(project)


@router.get("/{project_id}/clients/", response=list[ProjectClientOut])
def project_clients(request, project_id: int):
    """Clients with case notes in this project, newest note first.

    Powers the project page's client grid (issue #72): plain client
    entries — no note payload, the notes stay behind their own endpoints
    — capped at 12, ordered by the created date of each client's most
    recent note. Same visibility rule as get_project: external clinicians
    only reach projects they are assigned to (404 otherwise, no
    information leak).
    """
    project = get_object_or_404(_visible_projects(request.auth), pk=project_id)
    # The filter restricts the join to this project's notes, so the Max
    # annotation is each client's most recent note created date within it.
    clients = (
        Client.objects.filter(case_notes__project=project)
        .annotate(last_note_at=Max("case_notes__timestamp"))
        .order_by("-last_note_at")[:CLIENTS_PER_PROJECT_PAGE]
    )
    return [
        ProjectClientOut(
            id=c.id,
            sqid=c.sqid,
            display_name=c.display_name,
            identity_status=c.identity_status,
        )
        for c in clients
    ]


@router.get("/{project_id}/target-progress/", response=TargetProgressOut)
def project_target_progress(
    request, project_id: int, period_start: date, period_end: date
):
    """Per-target delivery progress for this project's targets."""
    if period_start > period_end:
        raise HttpError(422, "period_start must be on or before period_end")
    # Same visibility rule as get_project: external clinicians only reach
    # projects they are assigned to (404 otherwise, no information leak).
    project = get_object_or_404(_visible_projects(request.auth), pk=project_id)
    return {
        "period_start": period_start,
        "period_end": period_end,
        "rows": target_progress_rows([project], period_start, period_end),
    }
