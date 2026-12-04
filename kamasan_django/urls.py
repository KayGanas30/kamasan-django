from django.contrib import admin
from django.urls import include, path
from django.views.generic import RedirectView

from . import auth_views, extra_views

urlpatterns = [
    path("admin/", admin.site.urls),
    path("analytics/", include("analytics.urls")),
    path("studio/", include("studio.urls")),
    path("mata/", include("mata_kamasan.urls")),
    path("masuk/", auth_views.masuk),
    path("keluar/", auth_views.keluar),
    path("login/", extra_views.login_redirect),
    path("login", extra_views.login_redirect),
    path("logout/", extra_views.logout_redirect),
    path("logout", extra_views.logout_redirect),
    path("favicon.ico", extra_views.favicon),
    path("sw.js", extra_views.service_worker),
    path("", RedirectView.as_view(url="/studio/", permanent=False)),
]


