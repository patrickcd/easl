"""Merging duplicate Client records (admin action + merge service)."""

import datetime

import pytest
from auditlog.models import LogEntry as AuditLogEntry
from django import forms
from django.contrib.admin.models import CHANGE, DELETION
from django.contrib.admin.models import LogEntry as AdminLogEntry
from django.contrib.contenttypes.models import ContentType
from django.test import Client as DjangoClient
from django.urls import reverse
from django.utils import timezone
from easlweb.merging import ClientMergeForm, merge_clients
from easlweb.models import Borough, CaseNote, Client, TaskRecord, User

pytestmark = pytest.mark.django_db

CHANGE_LIST_URL = reverse("admin:easlweb_client_changelist")
MERGE_URL = reverse("admin:easlweb_client_merge")


# ---------------------------------------------------------------------------
# Fixtures & helpers
# ---------------------------------------------------------------------------


@pytest.fixture
def admin_user(db) -> User:
    return User.objects.create(
        username="admin",
        first_name="Ada",
        last_name="Admin",
        email_address="admin@example.com",
        user_type=User.UserType.MANAGEMENT,
    )


@pytest.fixture
def django_admin_client(db, admin_user) -> DjangoClient:
    dc = DjangoClient()
    dc.force_login(admin_user)
    return dc


@pytest.fixture
def second_borough(db) -> Borough:
    return Borough.objects.create(name="Camden", ordering_value=2)


def make_task(project, user, **kw) -> TaskRecord:
    return TaskRecord.objects.create(
        project=project,
        staff=user,
        date=timezone.now(),
        task_type=TaskRecord.TaskType.REFLECTIVE,
        interaction_type=TaskRecord.InteractionType.F2F,
        **kw,
    )


# ---------------------------------------------------------------------------
# merge_clients service
# ---------------------------------------------------------------------------


def test_merge_moves_related_records_to_survivor(project, user, admin_user, borough):
    survivor = Client.objects.create(
        first_name="Jo", last_name="Bloggs", alias="JB", borough=borough
    )
    duplicate = Client.objects.create(first_name="Jo", last_name="Blogs", alias="JB")
    duplicate_pk = duplicate.pk  # delete() clears the in-memory pk

    dup_only_task = make_task(project, user)
    dup_only_task.clients.add(duplicate)
    shared_task = make_task(project, user)
    shared_task.clients.add(survivor, duplicate)

    note = CaseNote.objects.create(
        author=user,
        category=CaseNote.NoteCategory.GENERAL,
        content="Merged note",
    )
    note.clients.add(duplicate)

    merged = merge_clients(
        primary=survivor, duplicates=[duplicate], field_sources={}, user=admin_user
    )

    assert merged == survivor
    assert not Client.objects.filter(pk=duplicate_pk).exists()
    assert set(
        TaskRecord.objects.filter(clients=survivor).values_list("pk", flat=True)
    ) == {dup_only_task.pk, shared_task.pk}
    assert set(
        CaseNote.objects.filter(clients=survivor).values_list("pk", flat=True)
    ) == {note.pk}
    # The shared task keeps exactly one link to the survivor: the auto-created
    # through table enforces uniqueness on (task record, client).
    through = TaskRecord.clients.through
    assert (
        through.objects.filter(
            taskrecord_id=shared_task.pk, client_id=survivor.pk
        ).count()
        == 1
    )
    assert set(shared_task.clients.values_list("pk", flat=True)) == {survivor.pk}


def test_merge_applies_chosen_field_values(second_borough, admin_user):
    survivor = Client.objects.create(first_name="Jo", alias="JB")
    duplicate = Client.objects.create(
        first_name="Joseph",
        alias="Joey",
        dob=datetime.date(1990, 1, 2),
        borough=second_borough,
        identifying_features="Tattoo on neck",
        chain_id="CH-42",
        identity_status="confirmed",
    )

    merged = merge_clients(
        primary=survivor,
        duplicates=[duplicate],
        field_sources={
            "first_name": duplicate,
            "dob": duplicate,
            "borough": duplicate,
            "identity_status": duplicate,
        },
        user=admin_user,
    )

    assert merged.pk == survivor.pk
    assert merged.first_name == "Joseph"
    assert merged.dob == datetime.date(1990, 1, 2)
    assert merged.borough == second_borough
    assert merged.identity_status == "confirmed"
    # Fields not mentioned keep the primary's values.
    assert merged.last_name is None
    assert merged.alias == "JB"
    assert merged.chain_id is None
    assert merged.identifying_features is None


def test_merge_writes_admin_log_entries(admin_user):
    survivor = Client.objects.create(alias="Alpha")
    duplicate = Client.objects.create(alias="Beta")
    duplicate_pk = duplicate.pk  # delete() clears the in-memory pk

    merge_clients(
        primary=survivor,
        duplicates=[duplicate],
        field_sources={"alias": duplicate},
        user=admin_user,
    )

    ct = ContentType.objects.get_for_model(Client)
    change = AdminLogEntry.objects.get(
        content_type=ct, object_id=str(survivor.pk), action_flag=CHANGE
    )
    assert change.user == admin_user
    assert "Merged duplicate client record(s)" in change.change_message
    assert "Beta" in change.change_message

    deletion = AdminLogEntry.objects.get(
        content_type=ct, object_id=str(duplicate_pk), action_flag=DELETION
    )
    assert deletion.user == admin_user
    assert str(survivor) in deletion.change_message


def test_merge_logs_client_changes_in_auditlog(admin_user, user, project):
    """Client field diffs, duplicate deletions, and the M2M link moves on
    notes/tasks are all audit-logged, attributed to the acting user, and
    tagged with the merge context."""
    survivor = Client.objects.create(alias="Alpha")
    duplicate = Client.objects.create(alias="Beta")
    duplicate_pk = duplicate.pk  # delete() clears the in-memory pk
    duplicate_sqid = duplicate.sqid
    note = CaseNote.objects.create(
        author=user,
        category=CaseNote.NoteCategory.GENERAL,
        content="Note linked to the duplicate",
    )
    note.clients.add(duplicate)
    task = make_task(project, user)
    task.clients.add(duplicate)
    # Auditlog entries created after this point must come from the merge.
    pre_merge_last_id = (
        AuditLogEntry.objects.order_by("-id").values_list("id", flat=True).first()
    )

    merge_clients(
        primary=survivor,
        duplicates=[duplicate],
        field_sources={"alias": duplicate},
        user=admin_user,
    )

    merge_context = {
        "merge": {
            "surviving_record": survivor.sqid,
            "merged_records": [duplicate_sqid],
            "relinked_case_notes": 1,
            "relinked_task_records": 1,
        }
    }

    # The survivor's consolidated field values are logged as a diff...
    update = AuditLogEntry.objects.get_for_object(survivor).get(
        action=AuditLogEntry.Action.UPDATE
    )
    assert update.actor == admin_user
    assert update.changes == {"alias": ["Alpha", "Beta"]}
    assert update.additional_data == merge_context

    # ...and the duplicate's deletion is logged too.
    ct = ContentType.objects.get_for_model(Client)
    deletion = AuditLogEntry.objects.get(
        content_type=ct,
        object_pk=str(duplicate_pk),
        action=AuditLogEntry.Action.DELETE,
    )
    assert deletion.actor == admin_user
    assert deletion.additional_data == merge_context

    # The link moves themselves are deliberately NOT logged per
    # relationship (one entry per transferred task/note would be noise);
    # their counts are part of the merge context above. The merge creates
    # no entries at all for the moved notes/tasks, and no m2m entries for
    # the surviving Client.
    for linked in (note, task):
        assert (
            not AuditLogEntry.objects.get_for_object(linked)
            .filter(id__gt=pre_merge_last_id)
            .exists()
        )
    assert (
        not AuditLogEntry.objects.get_for_object(survivor)
        .filter(id__gt=pre_merge_last_id, changes__icontains="m2m")
        .exists()
    )

    # The admin history narrative on the survivor includes the counts.
    admin_change = AdminLogEntry.objects.get(
        content_type=ct,
        object_id=str(survivor.pk),
        action_flag=CHANGE,
    )
    assert "relinked 1 case note, 1 task record" in admin_change.change_message


# ---------------------------------------------------------------------------
# ClientMergeForm
# ---------------------------------------------------------------------------


def test_form_only_offers_conflicting_fields():
    a = Client.objects.create(first_name="Jo", alias="A")
    b = Client.objects.create(
        first_name="Joe", alias="B", dob=datetime.date(1990, 1, 2)
    )

    form = ClientMergeForm([a, b])

    assert set(form.fields) == {
        "primary",
        "field_first_name",
        "field_alias",
        "field_dob",
    }
    alias_field = form.fields["field_alias"]
    dob_field = form.fields["field_dob"]
    assert isinstance(alias_field, forms.ChoiceField)
    assert isinstance(dob_field, forms.ChoiceField)
    # Radio labels are the bare values (record identity comes from the
    # table column header in the intermediate page). The Django stubs type
    # `choices` as list | mapping | callable, but the merge form always
    # sets a plain list of (value, label) tuples.
    assert [label for _, label in alias_field.choices] == ["A", "B"]  # ty: ignore[not-iterable]
    assert [label for _, label in dob_field.choices] == [  # ty: ignore[not-iterable]
        "\u2014",
        "1990-01-02",
    ]
    # Default source for a conflicting field: the first record with a value.
    assert dob_field.initial == b.pk


def test_form_rejects_invalid_choices():
    a = Client.objects.create(alias="A")
    b = Client.objects.create(alias="B")

    form = ClientMergeForm([a, b], data={"primary": "999"})

    assert not form.is_valid()


# ---------------------------------------------------------------------------
# Admin action & intermediate view
# ---------------------------------------------------------------------------


def test_action_with_single_selection_shows_error(django_admin_client, client):
    response = django_admin_client.post(
        CHANGE_LIST_URL, {"action": "merge_selected", "_selected_action": [client.pk]}
    )
    # Modern admin redirects back to the changelist after a message-only
    # action; the key point is that it never reaches the merge page.
    assert response.status_code == 302
    assert response.url == CHANGE_LIST_URL


def test_action_redirects_to_merge_page(django_admin_client, client):
    other = Client.objects.create(alias="Other")

    response = django_admin_client.post(
        CHANGE_LIST_URL,
        {"action": "merge_selected", "_selected_action": [client.pk, other.pk]},
    )

    assert response.status_code == 302
    assert response.url == f"{MERGE_URL}?ids={client.pk},{other.pk}"


def test_merge_page_renders_selection(django_admin_client, client):
    other = Client.objects.create(alias="Other", dob=datetime.date(1990, 3, 3))

    response = django_admin_client.get(MERGE_URL, {"ids": f"{client.pk},{other.pk}"})

    assert response.status_code == 200
    body = response.content.decode()
    assert "Surviving record" in body
    assert 'name="primary"' in body
    assert 'name="field_alias"' in body
    assert 'name="field_dob"' in body
    # Conflict rows are a value grid: the other record's dob value appears
    # as the radio label in its column.
    assert f'field_dob" value="{other.pk}"' in body
    assert "1990-03-03</label>" in body


def test_merge_page_rejects_unknown_ids(django_admin_client):
    response = django_admin_client.get(MERGE_URL, {"ids": "999999,1000000"})

    assert response.status_code == 302
    assert response.url == CHANGE_LIST_URL


def test_merge_view_post_merges_records(django_admin_client, client, second_borough):
    duplicate = Client.objects.create(
        first_name="Joseph",
        alias="Joe",
        dob=datetime.date(1980, 5, 5),
        borough=second_borough,
        chain_id="CH-42",
    )
    duplicate_pk = duplicate.pk  # delete() clears the in-memory pk
    form = ClientMergeForm([client, duplicate])
    data = {"primary": str(client.pk)}
    for name in form.fields:
        if name != "primary":
            data[name] = str(duplicate.pk)  # take the duplicate's value everywhere

    response = django_admin_client.post(
        f"{MERGE_URL}?ids={client.pk},{duplicate.pk}", data
    )

    assert response.status_code == 302
    # Back to the changelist, not the surviving record's form.
    assert response.url == CHANGE_LIST_URL
    assert not Client.objects.filter(pk=duplicate_pk).exists()
    client.refresh_from_db()
    assert client.first_name == "Joseph"
    assert client.borough == second_borough
    assert client.dob == datetime.date(1980, 5, 5)
    assert client.chain_id == "CH-42"


# ---------------------------------------------------------------------------
# Merge visibility in the admin audit views
# ---------------------------------------------------------------------------


def _merged_pair(admin_user):
    """Merge two records (one linked case note) and return the survivor."""
    survivor = Client.objects.create(alias="Alpha")
    duplicate = Client.objects.create(alias="Beta")
    note = CaseNote.objects.create(
        author=admin_user,
        category=CaseNote.NoteCategory.GENERAL,
        content="Note linked to the duplicate",
    )
    note.clients.add(duplicate)
    merge_clients(
        primary=survivor,
        duplicates=[duplicate],
        field_sources={"alias": duplicate},
        user=admin_user,
    )
    return survivor, duplicate


def test_logentry_admin_shows_merge_info(django_admin_client, admin_user):
    survivor, duplicate = _merged_pair(admin_user)
    changelist = reverse("admin:auditlog_logentry_changelist")

    body = django_admin_client.get(changelist).content.decode()
    assert f"{survivor.sqid} ← {duplicate.sqid}" in body
    assert "relinked 1 case note" in body

    # The event filter narrows to merge entries (and back).
    merge_qs = (
        django_admin_client.get(changelist, {"event": "merge"}).context["cl"].queryset
    )
    assert merge_qs.count() == 2  # survivor update + duplicate deletion
    assert all((e.additional_data or {}).get("merge") for e in merge_qs)

    other_qs = (
        django_admin_client.get(changelist, {"event": "other"}).context["cl"].queryset
    )
    assert not any((e.additional_data or {}).get("merge") for e in other_qs)


def test_client_auditlog_page_shows_merge_badge(django_admin_client, admin_user):
    survivor, duplicate = _merged_pair(admin_user)

    url = reverse("admin:easlweb_client_auditlog", args=(survivor.pk,))
    body = django_admin_client.get(url).content.decode()

    assert "merge-badge" in body
    assert f"{survivor.sqid} ← {duplicate.sqid}" in body
    assert "relinked 1 case note" in body
    # The non-merge create entry carries no badge (the other occurrence
    # of the string is the CSS rule).
    assert body.count('class="entry-action merge-badge"') == 1
