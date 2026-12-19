"""Shared fixtures for the BDD step-def modules."""

import pytest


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
