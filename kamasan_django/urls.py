from django.contrib import admin
from django.urls import include, path
from django.views.generic import RedirectView

urlpatterns = [
    path("admin/", admin.site.urls),
    path("analytics/", include("analytics.urls")),
    path("studio/", include("studio.urls")),
    path("", RedirectView.as_view(url="/studio/", permanent=False)),
]
