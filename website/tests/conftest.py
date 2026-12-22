"""Shared pytest fixtures for the easlweb test suite."""

import pytest
from django.test import override_settings
from django.utils import timezone

# Enable database access for all fixtures by default
pytestmark = pytest.mark.django_db

from easlweb.models import (
    Borough,
    CaseNote,
    CaseNoteAttachment,
    Client,
    Contract,
    Memo,
    Project,
    TaskRecord,
    User,
)

# ---------------------------------------------------------------------------
# Django settings overrides
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def media_root(tmp_path):
    """Provide a temporary media root for all tests."""
    media_dir = tmp_path / "media"
    media_dir.mkdir()
    with override_settings(MEDIA_ROOT=media_dir):
        yield media_dir


@pytest.fixture(autouse=True, scope="session")
def fast_password_hasher():
    """Hash passwords with MD5 during tests.

    Login flows in tests use force_login (no hashing), but any test-created
    user WITH a password pays PBKDF2 (~0.35s per hash) — e.g. the seeded
    users in populate_data. Hash strength is irrelevant under test.
    """
    with override_settings(
        PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"]
    ):
        yield


@pytest.fixture(autouse=True)
def plain_static_storage():
    """Use plain static storage in tests.

    The production CompressedManifestStaticFilesStorage requires a collected
    STATIC_ROOT (manifest), which CI's fresh checkout doesn't have. Pages are
    still rendered with {% static %} URLs, just without manifest hashing.
    """
    with override_settings(
        STORAGES={
            "default": {
                "BACKEND": "django.core.files.storage.FileSystemStorage",
            },
            "staticfiles": {
                "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage",
            },
        }
    ):
        yield


# ---------------------------------------------------------------------------
# Lookup table fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def borough():
    return Borough.objects.create(name="Westminster", ordering_value=1)


@pytest.fixture
def contract():
    return Contract.objects.create(
        name="GLA Outreach 2024", expectations="Annual targets"
    )


@pytest.fixture
def user(contract):
    return User.objects.create(
        username="testuser",
        first_name="Alice",
        last_name="Smith",
        email_address="alice@example.com",
        user_type=User.UserType.STAFF,
        profession="Social Worker",
    )


@pytest.fixture
def external_user(contract):
    """EXTERNAL role: read-only, sees only assigned projects."""
    return User.objects.create(
        username="extuser",
        first_name="Bob",
        last_name="Jones",
        email_address="bob@example.com",
        user_type=User.UserType.EXTERNAL,
        profession="Psychiatrist",
    )


# ---------------------------------------------------------------------------
# Organisation fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def project(contract, user):
    return Project.objects.create(
        name="Street Outreach Service",
        contract=contract,
        lead_practitioner=user,
    )


# ---------------------------------------------------------------------------
# Person fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def client(borough):
    return Client.objects.create(
        first_name="John",
        last_name="Doe",
        alias="JD",
        borough=borough,
    )


# ---------------------------------------------------------------------------
# Activity fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def task_record(project, user, client):
    tr = TaskRecord.objects.create(
        project=project,
        staff=user,
        date=timezone.now(),
        task_type=TaskRecord.TaskType.REFLECTIVE,
        interaction_type=TaskRecord.InteractionType.F2F,
        details="Reflective practice session",
    )
    tr.clients.add(client)
    return tr


# ---------------------------------------------------------------------------
# Core case note fixture
# ---------------------------------------------------------------------------


@pytest.fixture
def case_note(user, project, client):
    cn = CaseNote.objects.create(
        project=project,
        client=client,
        author=user,
        content='# Assessment\n\nThe patient presented with **anxiety** and *depressive symptoms*.\n\n- Session 1: Initial intake\n- Session 2: CBT\n\n> "I feel much better now."\n\n1. First step\n2. Second step',
    )
    return cn


# ---------------------------------------------------------------------------
# Project memo fixture (issue #69)
# ---------------------------------------------------------------------------


@pytest.fixture
def memo(project, user):
    return Memo.objects.create(
        project=project,
        created_by=user,
        title="Homeless outreach team meeting",
        content="Met with the outreach team to review the case load.",
    )


# ---------------------------------------------------------------------------
# Attachment fixture
# ---------------------------------------------------------------------------


@pytest.fixture
def case_note_attachment(case_note, tmp_path):
    # Create a dummy file
    file_path = tmp_path / "test_attachment.txt"
    file_path.write_text("Attachment content")

    from django.core.files import File

    with open(file_path, "rb") as f:
        attachment = CaseNoteAttachment.objects.create(
            case_note=case_note,
            file=File(f, name="test_attachment.txt"),
            original_filename="test_attachment.txt",
            mime_type="text/plain",
            size_bytes=file_path.stat().st_size,
            description="Test attachment",
            uploaded_by=case_note.author,
        )
    return attachment
