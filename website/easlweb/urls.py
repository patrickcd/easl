from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import path
from django.views.generic import RedirectView

from easlweb.api import api
from easlweb.views import (
    CaseNoteDetailView,
    CaseNoteListView,
    CaseNoteSetupView,
    CaseNoteUpdateView,
    ClientDetailView,
    ContractReportView,
    ProjectDetailView,
    ProjectHoursReportView,
    TaskRecordCreateView,
    TaskRecordDetailView,
    TaskRecordListView,
    attachment_download,
    client_quick_create,
    client_search,
    serve_spa,
    serve_web_app,
)

urlpatterns = [
    path("easldb/", admin.site.urls),
    path("api/", api.urls),
    path("tasks/", TaskRecordListView.as_view(), name="task-list"),
    path("task/new/", TaskRecordCreateView.as_view(), name="task-create"),
    path("tasks/<str:sqid>/", TaskRecordDetailView.as_view(), name="task-detail"),
    path("notes/", CaseNoteListView.as_view(), name="note-list"),
    path("notes/new/", CaseNoteSetupView.as_view(), name="note-create"),
    path("notes/<slug:pk>/", CaseNoteDetailView.as_view(), name="note-detail"),
    path("notes/<slug:pk>/edit/", CaseNoteUpdateView.as_view(), name="note-edit"),
    path(
        "attachments/<int:pk>/download/",
        attachment_download,
        name="attachment-download",
    ),
    path("clients/search/", client_search, name="client-search"),
    path("clients/quick-create/", client_quick_create, name="client-quick-create"),
    path("clients/<str:sqid>/", ClientDetailView.as_view(), name="client-detail"),
    path("projects/<int:pk>/", ProjectDetailView.as_view(), name="project-detail"),
    path(
        "reports/project-hours/",
        ProjectHoursReportView.as_view(),
        name="report-project-hours",
    ),
    path(
        "reports/contract/<int:contract_id>/",
        ContractReportView.as_view(),
        name="report-contract",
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
    # Field app (mobile SPA) catch-all
    path("field/", serve_spa, name="field-app"),
    path("field/<path:path>", serve_spa),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

# Web SPA (Vue) — the site's index page and a root catch-all, appended last
# so every Django URL above (all trailing-slash paths) keeps precedence.
# Because the catch-all matches everything, APPEND_SLASH never kicks in:
# unslashed paths are served by the SPA, whose router resolves them
# client-side. The URL name "home" is kept for the {% url 'home' %} links in
# the remaining Django templates.
urlpatterns += [
    path("", serve_web_app, name="home"),
    path("<path:path>", serve_web_app),
]
