"""Contract lookup endpoints (backing the SPA contract report pages)."""

from datetime import date

from django.http import FileResponse
from django.shortcuts import get_object_or_404
from ninja import Router
from ninja.errors import HttpError

from easlweb.models import Contract
from easlweb.reports.contract_report import generate_contract_report

from .schemas import ContractOut, TargetProgressOut
from .target_progress import target_progress_rows

router = Router()


def _contract_to_dict(contract: Contract) -> dict:
    # .all()/sorted() reuse the prefetch_related cache; .count()/.order_by()
    # on the manager would issue a query per contract.
    projects = sorted(contract.projects.all(), key=lambda p: p.name)  # ty: ignore[missing-attribute]  # reverse relation
    return {
        "id": contract.id,
        "name": contract.name,
        "expectations": contract.expectations,
        "is_gla_contract": contract.is_gla_contract,
        "project_count": len(projects),
        "projects": [{"id": p.id, "name": p.name} for p in projects],
    }


@router.get("", response=list[ContractOut])
def list_contracts(request):
    return [
        _contract_to_dict(c)
        for c in Contract.objects.all().order_by("name").prefetch_related("projects")
    ]


@router.get("/{contract_id}/", response=ContractOut)
def get_contract(request, contract_id: int):
    contract = get_object_or_404(
        Contract.objects.prefetch_related("projects"), pk=contract_id
    )
    return _contract_to_dict(contract)


@router.get("/{contract_id}/report/")
def contract_report(request, contract_id: int, period_start: date, period_end: date):
    """Download the contract's monitoring report as a Word document."""
    if period_start > period_end:
        raise HttpError(422, "period_start must be on or before period_end")
    contract = get_object_or_404(Contract, pk=contract_id)
    buf = generate_contract_report(contract, period_start, period_end)
    filename = (
        f"EASL_Monitoring_Report_{contract.name.replace(' ', '_')}_{period_start}.docx"
    )
    return FileResponse(
        buf,
        as_attachment=True,
        filename=filename,
        content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )


@router.get("/{contract_id}/target-progress/", response=TargetProgressOut)
def contract_target_progress(
    request, contract_id: int, period_start: date, period_end: date
):
    """Per-target delivery progress for the contract's projects.

    Like the rest of the contracts API, no per-user project filtering —
    every authenticated user may inspect any contract.
    """
    if period_start > period_end:
        raise HttpError(422, "period_start must be on or before period_end")
    contract = get_object_or_404(Contract.objects.only("id"), pk=contract_id)
    return {
        "period_start": period_start,
        "period_end": period_end,
        "rows": target_progress_rows(
            contract.projects.order_by("name"),  # ty: ignore[missing-attribute]  # reverse relation
            period_start,
            period_end,
        ),
    }
