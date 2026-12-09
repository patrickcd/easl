"""Tests for the contracts API endpoints (SPA contract report pages)."""

import pytest
from django.test import Client as DjangoClient
from easlweb.models import Contract, Project

pytestmark = pytest.mark.django_db


def _client_for(user=None) -> DjangoClient:
    http = DjangoClient()
    if user is not None:
        http.force_login(user)
    return http


def test_contract_list_requires_authentication():
    response = _client_for().get("/api/contracts/")
    assert response.status_code == 401


def test_contract_list_ordered_by_name(user, contract):
    Contract.objects.create(name="Zetec Outreach")
    Contract.objects.create(name="Alpha Care")
    response = _client_for(user).get("/api/contracts/")
    assert response.status_code == 200
    body = response.json()
    assert [c["name"] for c in body] == [
        "Alpha Care",
        "GLA Outreach 2024",  # from the shared `contract` fixture
        "Zetec Outreach",
    ]


def test_contract_list_includes_project_count(user, contract, project):
    Project.objects.create(name="Aftercare", contract=contract)  # sorts first
    response = _client_for(user).get("/api/contracts/")
    assert response.status_code == 200
    body = response.json()
    entry = next(c for c in body if c["id"] == contract.id)
    assert entry["project_count"] == 2
    assert entry["is_gla_contract"] is False
    assert entry["expectations"] == "Annual targets"
    assert entry["projects"] == [
        {"id": entry["projects"][0]["id"], "name": "Aftercare"},
        {"id": project.id, "name": "Street Outreach Service"},
    ]


def test_contract_detail(user, contract, project):
    response = _client_for(user).get(f"/api/contracts/{contract.id}/")
    assert response.status_code == 200
    body = response.json()
    assert body["id"] == contract.id
    assert body["name"] == contract.name
    assert body["project_count"] == 1
    assert body["projects"] == [
        {"id": project.id, "name": "Street Outreach Service"}
    ]


def test_contract_detail_unknown_id(user):
    response = _client_for(user).get("/api/contracts/999999/")
    assert response.status_code == 404
