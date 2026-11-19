"""Azure App Service Easy Auth backend for Django Ninja."""

from django.contrib.auth import get_user_model
from ninja.security import APIKeyHeader

User = get_user_model()


class EasyAuth(APIKeyHeader):
    """Authenticate via Azure App Service Easy Auth headers.

    In production, App Service injects these headers after Entra ID sign-in.
    In development, this falls back to Django session auth if the header is absent.
    """

    param_name = "X-MS-CLIENT-PRINCIPAL-NAME"
    header_name = "X-MS-CLIENT-PRINCIPAL-NAME"

    def authenticate(self, request, key):
        email = request.META.get("HTTP_X_MS_CLIENT_PRINCIPAL_NAME", "")
        if email:
            user, _ = User.objects.get_or_create(
                username=email,
                defaults={
                    "email_address": email,
                    "first_name": "",
                    "last_name": "",
                },
            )
            return user

        # Dev fallback: use Django's authenticated user if no Azure headers
        if request.user and request.user.is_authenticated:
            return request.user

        return None
