"""Tests for the SPA upgrade trigger (issue #15).

Covers the /api/version/ endpoint, the X-App-Version middleware stamp, and
the no-cache header on the SPA HTML shell that guarantees a reload picks up
the latest build.
"""

import pytest
from django.test import Client as DjangoClient
from easlweb.middleware import get_build_id

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def build_id_file(tmp_path, monkeypatch):
    """Point BUILD_ID_FILE at a temp file; reset the per-process cache.

    get_build_id() caches the id once per process (gunicorn workers reload
    it on deploy restarts), so tests must clear the cache after
    monkeypatching the path and again on teardown.
    """
    from easlweb import middleware

    path = tmp_path / ".build-id"
    monkeypatch.setattr(middleware, "BUILD_ID_FILE", path)
    get_build_id.cache_clear()
    yield path
    get_build_id.cache_clear()


def _logged_in(user) -> DjangoClient:
    client = DjangoClient()
    client.force_login(user)
    return client


# ---------------------------------------------------------------------------
# /api/version/ endpoint
# ---------------------------------------------------------------------------


def test_version_endpoint_reports_build_id(build_id_file):
    build_id_file.write_text("a1b2c3d4e5f6\n")
    response = DjangoClient().get("/api/version/")
    assert response.status_code == 200
    assert response.json() == {"build_id": "a1b2c3d4e5f6", "api_version": "1.0.0"}


def test_version_endpoint_falls_back_to_dev_without_build_id(build_id_file):
    # No .build-id outside production deploys (local dev, fresh checkouts).
    response = DjangoClient().get("/api/version/")
    assert response.status_code == 200
    assert response.json()["build_id"] == "dev"


# ---------------------------------------------------------------------------
# X-App-Version middleware stamp
# ---------------------------------------------------------------------------


def test_api_responses_stamped_with_build_id(build_id_file):
    build_id_file.write_text("a1b2c3d4e5f6")
    response = DjangoClient().get("/api/version/")
    assert response["X-App-Version"] == "a1b2c3d4e5f6"


def test_non_api_responses_not_stamped(build_id_file):
    build_id_file.write_text("a1b2c3d4e5f6")
    response = DjangoClient().get("/login/")
    assert "X-App-Version" not in response


# ---------------------------------------------------------------------------
# SPA HTML shell caching
# ---------------------------------------------------------------------------


def test_serve_web_app_sends_no_cache(user, monkeypatch, tmp_path):
    # Swap in a throwaway index.html so the test doesn't depend on a
    # production spa build being present.
    index = tmp_path / "index.html"
    index.write_text("<html><body>spa</body></html>")
    monkeypatch.setattr("easlweb.views.WEB_APP_INDEX", index)

    response = _logged_in(user).get("/")
    assert response.status_code == 200
    assert response["Cache-Control"] == "no-cache"
