import pytest
from django.urls import reverse


pytestmark = pytest.mark.django_db


def test_task_list_links_projects_and_clients(client, user, task_record):
    client.force_login(user)

    response = client.get(reverse("task-list"))

    assert response.status_code == 200
    assert (
        f'href="{reverse("project-detail", args=[task_record.project.pk])}"'
        in response.content.decode()
    )
    assert (
        f'href="{reverse("client-detail", args=[task_record.clients.get().sqid])}"'
        in response.content.decode()
    )


def test_note_list_links_projects_and_clients(client, user, case_note):
    client.force_login(user)

    response = client.get(reverse("note-list"))

    assert response.status_code == 200
    assert (
        f'href="{reverse("project-detail", args=[case_note.project.pk])}"'
        in response.content.decode()
    )
    assert (
        f'href="{reverse("client-detail", args=[case_note.clients.get().sqid])}"'
        in response.content.decode()
    )
