"""Shared BDD steps for the contract suite.

Contract rules for this suite, enforced in review:
  * Given steps may arrange state via the ORM (setup is not the behaviour
    under test).
  * When/Then steps go through HTTP and assert on JSON responses only —
    no ORM access in assertions.
  * Public identifiers (sqids) are taken from API responses, never from
    the database.

pytest-bdd binds step definitions from the calling test module's own
namespace, so step modules make these available with
``from .shared_steps import *``.
"""

from easlweb.models import Project
from pytest_bdd import given, parsers

from .api import ApiSession
from .personas import create_persona_user


@given(parsers.parse('a project "{name}"'))
def a_project(ctx, name):
    ctx["project"] = Project.objects.create(name=name)


@given(parsers.parse('EASL staff member "{name}"'))
def an_easl_staff_member(ctx, name):
    user = create_persona_user(name, "EASL staff member")
    ctx["users"][name] = user
    ctx["sessions"][name] = ApiSession(user)
