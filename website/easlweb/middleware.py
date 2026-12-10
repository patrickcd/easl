"""Request middleware for easlweb.

EasyAuthMiddleware maps Azure App Service Easy Auth headers to a Django
user early in the request cycle, so that django-auditlog can attribute
database changes made by API requests to the acting user.

Without it, the user is only resolved inside Django Ninja's view-layer
authenticator (easlweb.api.auth.EasyAuth), which runs *after* all
middleware — too late for auditlog.middleware.AuditlogMiddleware, which
would then log the actor as empty/system.

AppVersionMiddleware stamps the deployed build id on API responses so a
stale SPA tab can detect that a newer build is available (issue #15).
"""

from functools import lru_cache
from pathlib import Path

from django.contrib.auth import get_user_model

User = get_user_model()

# Written by deploy.sh right after checking out the deployed commit; both the
# backend (this module) and the SPA build (via VITE_BUILD_ID) identify
# themselves with the same id.
BUILD_ID_FILE = Path(__file__).resolve().parents[2] / ".build-id"


@lru_cache(maxsize=1)
def get_build_id() -> str:
    """Return the deployed build id, or "dev" outside production deploys.

    Cached per process: a deploy restarts gunicorn, which refreshes the
    value.  Tests monkeypatch BUILD_ID_FILE and call get_build_id.cache_clear().
    """
    try:
        build_id = BUILD_ID_FILE.read_text().strip()
    except OSError:
        return "dev"
    return build_id or "dev"


class AppVersionMiddleware:
    """Add the deployed build id as ``X-App-Version`` on API responses.

    The SPA compares this header (and the polled /api/version/ endpoint)
    against the id baked into its bundle and prompts the user to refresh
    when they differ.  Only /api/ paths are stamped; Django-served pages
    already reflect the latest build on every full page load.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if request.path.startswith("/api/"):
            response["X-App-Version"] = get_build_id()
        return response


def get_easy_auth_user(request):
    """Resolve the Azure Easy Auth principal header to a user.

    The user is created on first sight (same behaviour as the Ninja
    authenticator).  Returns None when the header is absent.
    """
    email = request.META.get("HTTP_X_MS_CLIENT_PRINCIPAL_NAME", "")
    if not email:
        return None
    user, _ = User.objects.get_or_create(
        username=email,
        defaults={
            "email_address": email,
            # AbstractUser's standard field; django-auditlog reads it for
            # LogEntry.actor_email.
            "email": email,
            "first_name": "",
            "last_name": "",
        },
    )
    return user


class EasyAuthMiddleware:
    """Set request.user from Azure App Service Easy Auth headers.

    Must run after AuthenticationMiddleware (so we can override its
    AnonymousUser) and before auditlog.middleware.AuditlogMiddleware.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = get_easy_auth_user(request)
        if user is not None:
            request.user = user
        return self.get_response(request)
