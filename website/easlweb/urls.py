from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import path
from django.views.generic import RedirectView

from easlweb.api import api
from easlweb.views import attachment_download, serve_web_app

urlpatterns = [
    path("easldb/", admin.site.urls),
    path("api/", api.urls),
    path(
        "attachments/<int:pk>/download/",
        attachment_download,
        name="attachment-download",
    ),
    path(
        "login/",
        auth_views.LoginView.as_view(template_name="easlweb/login.html"),
        name="login",
    ),
    path("logout/", auth_views.LogoutView.as_view(next_page="home"), name="logout"),
    path(
        "favicon.png", RedirectView.as_view(url="/static/favicon.png", permanent=False)
    ),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

# Web SPA (Vue) — the site's index page and a root catch-all, appended last
# so every Django URL above (all trailing-slash paths) keeps precedence.
# Because the catch-all matches everything, APPEND_SLASH never kicks in:
# unslashed paths are served by the SPA, whose router resolves them
# client-side. The URL name "home" is kept for the login redirect and the
# links in the remaining Django templates (login.html, 404.html, 500.html).
urlpatterns += [
    path("", serve_web_app, name="home"),
    path("<path:path>", serve_web_app),
]
