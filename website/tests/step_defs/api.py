"""Thin HTTP helper for the BDD contract suite.

All When/Then steps talk to the backend through ApiSession, which drives
django.test.Client — the full WSGI stack (middleware, auth, routing) — and
parses JSON responses.  Routes live here so scenarios and steps never
hardcode URLs.
"""

from django.test import Client

_API_ROOT = "/api"


def api_path(*parts: str) -> str:
    return "/".join([_API_ROOT, *(part.strip("/") for part in parts)]) + "/"


def task_records_path() -> str:
    return "task-records"


def task_record_path(sqid: str) -> str:
    return f"task-records/{sqid}"


def task_record_history_path(sqid: str) -> str:
    return f"task-records/{sqid}/history"


class ApiSession:
    """One signed-in user's view of the API."""

    def __init__(self, user):
        self.user = user
        self.http = Client()
        self.http.force_login(user)
        self.status_code = None
        self.body = None

    def _record(self, response):
        self.status_code = response.status_code
        try:
            self.body = response.json()
        except ValueError:
            self.body = None
        return self

    def get(self, path, params=None):
        return self._record(self.http.get(api_path(path), data=params or {}))

    def post(self, path, payload=None):
        return self._record(
            self.http.post(
                api_path(path), payload or {}, content_type="application/json"
            )
        )

    def patch(self, path, payload=None):
        return self._record(
            self.http.patch(
                api_path(path), payload or {}, content_type="application/json"
            )
        )


def session_for(ctx, name: str) -> ApiSession:
    """The named persona's API session from the scenario scratchpad."""
    return ctx["sessions"][name]


def choice_code(choices, label: str) -> str:
    """API value for a human-readable choice label."""
    for value, choice_label in choices:
        if choice_label == label:
            return value
    raise ValueError(f"no choice labelled {label!r}")
