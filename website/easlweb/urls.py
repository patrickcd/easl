from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import path
from django.views.generic import RedirectView

from easlweb.api import api
from easlweb.views import (
    BoroughReportView,
    CaseNoteCreateView,
    CaseNoteListView,
    DashboardView,
    HomeView,
    ProjectHoursReportView,
    TaskRecordCreateView,
    TaskRecordListView,
    attachment_download,
    client_search,
    client_quick_create,
    serve_dashboard,
    serve_spa,
    target_options,
)

urlpatterns = [
    path("", HomeView.as_view(), name="home"),
    path("easldb/", admin.site.urls),
    path("api/", api.urls),
    path("tasks/", TaskRecordListView.as_view(), name="task-list"),
    path("task/new/", TaskRecordCreateView.as_view(), name="task-create"),
    path("notes/", CaseNoteListView.as_view(), name="note-list"),
    path("notes/new/", CaseNoteCreateView.as_view(), name="note-create"),
    path(
        "attachments/<int:pk>/download/",
        attachment_download,
        name="attachment-download",
    ),
    path("targets/options/", target_options, name="target-options"),
    path("clients/search/", client_search, name="client-search"),
    path("clients/quick-create/", client_quick_create, name="client-quick-create"),
    path(
        "reports/project-hours/",
        ProjectHoursReportView.as_view(),
        name="report-project-hours",
    ),
    path(
        "reports/borough/<int:project_id>/",
        BoroughReportView.as_view(),
        name="report-borough",
    ),
    path(
        "reports/dashboard/",
        DashboardView.as_view(),
        name="report-dashboard",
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
    # Dashboard SPA catch-all
    path("dashboard/", serve_dashboard, name="dashboard-app"),
    path("dashboard/<path:path>", serve_dashboard),
    # SPA catch-all — must come last
    path("field/", serve_spa, name="field-app"),
    path("field/<path:path>", serve_spa),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
