import pytest
from django.test import Client
from django.urls import reverse

pytestmark = pytest.mark.django_db


def test_task_list_links_projects_and_clients(user, task_record):
    web_client = Client()
    web_client.force_login(user)

    response = web_client.get(reverse("task-list"))

    assert response.status_code == 200
    assert (
        f'href="{reverse("project-detail", args=[task_record.project.pk])}"'
        in response.content.decode()
    )
    assert (
        f'href="{reverse("client-detail", args=[task_record.clients.get().sqid])}"'
        in response.content.decode()
    )


def test_note_list_links_projects_and_clients(user, case_note):
    web_client = Client()
    web_client.force_login(user)

    response = web_client.get(reverse("note-list"))

    assert response.status_code == 200
    assert (
        f'href="{reverse("project-detail", args=[case_note.project.pk])}"'
        in response.content.decode()
    )
    assert (
        f'href="{reverse("client-detail", args=[case_note.clients.get().sqid])}"'
        in response.content.decode()
    )
