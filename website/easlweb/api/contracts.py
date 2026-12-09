"""Contract lookup endpoints (backing the SPA contract report pages)."""

from django.shortcuts import get_object_or_404
from ninja import Router

from easlweb.models import Contract

from .schemas import ContractOut

router = Router()


def _contract_to_dict(contract: Contract) -> dict:
    # .all()/sorted() reuse the prefetch_related cache; .count()/.order_by()
    # on the manager would issue a query per contract.
    projects = sorted(contract.projects.all(), key=lambda p: p.name)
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
