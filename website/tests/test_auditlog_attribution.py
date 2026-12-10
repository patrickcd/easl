"""Audit log actor attribution.

Changes made through the API must be logged by django-auditlog with the
acting user as actor, both when authenticating via Azure Easy Auth headers
(production) and via Django sessions (development / admin).
"""

import json

import pytest
from auditlog.models import LogEntry
from django.contrib.contenttypes.models import ContentType
from django.test import Client as DjangoClient
from easlweb.models import CaseNote, Client, User

pytestmark = pytest.mark.django_db

API = "/api/case-notes/"


def _post_note(client, **extra):
    payload = {"category": "GENERAL", "content": "Logged with attribution"}
    return client.post(
        API,
        data=json.dumps(payload),
        content_type="application/json",
        **extra,
    )


def _create_entry(object_id: int) -> LogEntry:
    return LogEntry.objects.get(
        content_type=ContentType.objects.get_for_model(CaseNote),
        object_id=str(object_id),
        action=LogEntry.Action.CREATE,
    )


def test_easy_auth_change_attributed_to_header_user():
    """Production: user resolved from X-MS-CLIENT-PRINCIPAL-NAME."""
    response = _post_note(
        DjangoClient(), HTTP_X_MS_CLIENT_PRINCIPAL_NAME="field.worker@example.com"
    )
    assert response.status_code == 200

    note_id = response.json()["id"]
    entry = _create_entry(note_id)

    assert entry.actor is not None
    assert entry.actor.username == "field.worker@example.com"
    assert entry.actor_email == "field.worker@example.com"


def test_session_change_attributed_to_logged_in_user(user):
    """Development / admin: user resolved from the Django session."""
    client = DjangoClient()
    client.force_login(user)

    response = _post_note(client)
    assert response.status_code == 200

    entry = _create_entry(response.json()["id"])
    assert entry.actor == user


def test_unauthenticated_change_is_rejected():
    response = _post_note(DjangoClient())
    assert response.status_code == 401


def test_first_sight_user_created_once():
    """Header user is created by middleware and not duplicated by the
    Ninja authenticator (which reuses request.user)."""
    response = _post_note(
        DjangoClient(), HTTP_X_MS_CLIENT_PRINCIPAL_NAME="newcomer@example.com"
    )
    assert response.status_code == 200
    assert User.objects.filter(username="newcomer@example.com").count() == 1


def test_client_creation_attributed_to_logged_in_user(user):
    """Clients created via the API are audit-logged with the acting user."""
    client = DjangoClient()
    client.force_login(user)

    response = client.post(
        "/api/clients/",
        data=json.dumps({"alias": "Newly created"}),
        content_type="application/json",
    )
    assert response.status_code == 200

    created = Client.objects.get(sqid=response.json()["sqid"])
    entry = LogEntry.objects.get(
        content_type=ContentType.objects.get_for_model(Client),
        object_pk=str(created.pk),
    )
    assert entry.action == LogEntry.Action.CREATE
    assert entry.actor == user
