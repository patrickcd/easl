"""Azure App Service Easy Auth backend for Django Ninja."""

from django.contrib.auth import get_user_model
from ninja.security import APIKeyHeader

from easlweb.middleware import get_easy_auth_user

User = get_user_model()


class EasyAuth(APIKeyHeader):
    """Authenticate via Azure App Service Easy Auth headers.

    In production, App Service injects these headers after Entra ID sign-in.
    easlweb.middleware.EasyAuthMiddleware has normally already resolved the
    header to request.user.  In development, this falls back to Django
    session auth if the header is absent.
    """

    param_name = "X-MS-CLIENT-PRINCIPAL-NAME"
    header_name = "X-MS-CLIENT-PRINCIPAL-NAME"

    def authenticate(self, request, key):
        # Preferred: user already resolved from the Easy Auth header (or a
        # Django session in development).
        if request.user and request.user.is_authenticated:
            return request.user

        # Fallback: resolve the header here (when the middleware is absent).
        user = get_easy_auth_user(request)
        if user is not None:
            return user

        return None
