"""Project and target lookup endpoints."""

from django.shortcuts import get_object_or_404
from ninja import Router

from easlweb.models import Project, Target

from .schemas import ProjectOut, TargetOut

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
        "targets": [_target_to_dict(t) for t in project.targets.all()],
    }


def _visible_projects(user):
    """Projects the user may see: all for staff, assigned ones otherwise."""
    qs = Project.objects.select_related("contract", "lead_practitioner")
    if not user.is_staff:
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


@router.get("/{project_id}/targets/", response=list[TargetOut])
def list_targets(request, project_id: int):
    return [_target_to_dict(t) for t in Target.objects.filter(project_id=project_id)]
