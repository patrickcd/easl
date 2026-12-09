"""Request middleware for easlweb.

EasyAuthMiddleware maps Azure App Service Easy Auth headers to a Django
user early in the request cycle, so that django-auditlog can attribute
database changes made by API requests to the acting user.

Without it, the user is only resolved inside Django Ninja's view-layer
authenticator (easlweb.api.auth.EasyAuth), which runs *after* all
middleware — too late for auditlog.middleware.AuditlogMiddleware, which
would then log the actor as empty/system.
"""

from django.contrib.auth import get_user_model

User = get_user_model()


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
