"""Reusable BDD steps for the contract suite.

Contract rules for this suite, enforced in review:
  * Given steps may arrange state via the ORM (setup is not the behaviour
    under test).
  * When/Then steps go through HTTP and assert on JSON responses only —
    no ORM access in assertions.
  * Public identifiers (sqids) are taken from API responses, never from
    the database.
"""

import pytest
from easlweb.models import Project
from pytest_bdd import given, parsers

from .api import ApiSession
from .personas import create_persona_user


@pytest.fixture
def ctx():
    """Per-scenario scratchpad shared between steps."""
    return {
        "project": None,
        "users": {},  # persona name -> User
        "sessions": {},  # persona name -> ApiSession
        "actor": None,  # persona that acted last; Then steps read its view
        "task_sqid": None,
        "response": None,
    }


def session_for(ctx, name: str) -> ApiSession:
    return ctx["sessions"][name]


def choice_code(choices, label: str) -> str:
    """API value for a human-readable choice label."""
    for value, choice_label in choices:
        if choice_label == label:
            return value
    raise ValueError(f"no choice labelled {label!r}")


# --- Given: arrangement (ORM allowed) ----------------------------------------


@given(parsers.parse('a project "{name}"'))
def a_project(ctx, name):
    ctx["project"] = Project.objects.create(name=name)


@given(parsers.parse('EASL staff member "{name}"'))
def an_easl_staff_member(ctx, name):
    user = create_persona_user(name, "EASL staff member")
    ctx["users"][name] = user
    ctx["sessions"][name] = ApiSession(user)
