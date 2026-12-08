"""Client search and detail endpoints."""

from django.shortcuts import get_object_or_404

from django.db.models import Q
from ninja import Router

from easlweb.models import Client

from .schemas import ClientIn, ClientOut

router = Router()


def _client_to_dict(client: Client) -> dict:
    return {
        "id": client.id,
        "sqid": client.sqid,
        "display_name": client.display_name,
        "first_name": client.first_name,
        "last_name": client.last_name,
        "alias": client.alias,
        "identity_status": client.identity_status,
        "dob": client.dob,
        "borough_name": client.borough.name if client.borough else None,
        "chain_id": client.chain_id,
        "identifying_features": client.identifying_features,
    }


@router.get("", response=list[ClientOut])
def search_clients(request, q: str = ""):
    if not q or len(q) < 2:
        return []
    qs = Client.objects.filter(
        Q(first_name__icontains=q)
        | Q(last_name__icontains=q)
        | Q(alias__icontains=q)
        | Q(chain_id__icontains=q)
    ).select_related("borough")[:20]
    return [_client_to_dict(c) for c in qs]


@router.get("/{client_id}/", response=ClientOut)
def get_client(request, client_id: str):
    """Fetch a single client by sqid (the client detail page)."""
    client = get_object_or_404(
        Client.objects.select_related("borough"),
        sqid=client_id,
    )
    return _client_to_dict(client)


@router.post("", response=ClientOut)
def create_client(request, data: ClientIn):
    client = Client.objects.create(
        first_name=data.first_name,
        last_name=data.last_name,
        alias=data.alias,
        identity_status=data.identity_status,
        dob=data.dob,
        borough_id=data.borough_id,
        chain_id=data.chain_id,
    )
    return _client_to_dict(client)
