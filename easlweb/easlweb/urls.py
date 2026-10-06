from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import path

from easlweb.views import (
    HomeView,
    TaskRecordCreateView,
    client_search,
    target_options,
)

urlpatterns = [
    path("", HomeView.as_view(), name="home"),
    path("easldb/", admin.site.urls),
    path("task/new/", TaskRecordCreateView.as_view(), name="task-create"),
    path("targets/options/", target_options, name="target-options"),
    path("clients/search/", client_search, name="client-search"),
    path(
        "login/",
        auth_views.LoginView.as_view(template_name="easlweb/login.html"),
        name="login",
    ),
    path("logout/", auth_views.LogoutView.as_view(next_page="home"), name="logout"),
]
