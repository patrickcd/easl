"""Project and target lookup endpoints."""

from datetime import date

from django.db.models.functions import Coalesce
from django.shortcuts import get_object_or_404
from ninja import Router
from ninja.errors import HttpError

from easlweb.models import Project, Target, User
from easlweb.services import _note_feed_summary

from .schemas import NotePreviewOut, ProjectClientOut, ProjectOut, TargetProgressOut
from .target_progress import target_progress_rows

# Case notes shown per client on the project page's client list (issue #35).
RECENT_NOTES_PER_CLIENT = 3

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
    clinicians only those they are assigned to."""
    qs = Project.objects.select_related("contract", "lead_practitioner")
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
    """Clients with recent case notes in this project, most recent first.

    Supports the staff navigation flow (issue #35): home -> project ->
    client. Same visibility rule as get_project: external clinicians only
    reach projects they are assigned to (404 otherwise, no information
    leak). Notes are previewed, not returned in full — content stays
    behind the note detail endpoint.
    """
    project = get_object_or_404(_visible_projects(request.auth), pk=project_id)
    notes = (
        project.case_notes.filter(client__isnull=False)
        .annotate(effective_at=Coalesce("last_updated_at", "timestamp"))
        .select_related("client", "author")
        .order_by("-effective_at")
    )
    grouped: dict[int, ProjectClientOut] = {}
    for note in notes:
        entry = grouped.get(note.client_id)
        if entry is None:
            client = note.client
            entry = ProjectClientOut(
                id=client.id,
                sqid=client.sqid,
                display_name=client.display_name,
                identity_status=client.identity_status,
                recent_notes=[],
            )
            grouped[note.client_id] = entry
        if len(entry.recent_notes) < RECENT_NOTES_PER_CLIENT:
            entry.recent_notes.append(
                NotePreviewOut(
                    sqid=note.sqid,
                    timestamp=note.effective_at,
                    author=note.author.get_full_name() or note.author.username,
                    summary=_note_feed_summary(note.content),
                )
            )
    return list(grouped.values())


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
