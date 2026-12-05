"""Project and target lookup endpoints."""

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


@router.get("", response=list[ProjectOut])
def list_projects(request):
    user = request.auth
    qs = Project.objects.select_related("contract", "lead_practitioner")
    if not user.is_staff:
        qs = qs.filter(staff=user)
    return [
        {
            "id": p.id,
            "name": p.name,
            "contract_name": p.contract.name if p.contract else None,
            "lead_practitioner": {
                "id": p.lead_practitioner.id,
                "username": p.lead_practitioner.username,
                "full_name": p.lead_practitioner.get_full_name()
                or p.lead_practitioner.username,
            }
            if p.lead_practitioner
            else None,
            "chain_borough_required": p.chain_borough_required,
            "targets": [_target_to_dict(t) for t in p.targets.all()],
        }
        for p in qs.distinct()
    ]


@router.get("/{project_id}/targets/", response=list[TargetOut])
def list_targets(request, project_id: int):
    return [_target_to_dict(t) for t in Target.objects.filter(project_id=project_id)]
