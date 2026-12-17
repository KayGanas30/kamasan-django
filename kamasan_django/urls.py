from django.contrib import admin
from django.urls import include, path
from django.views.generic import RedirectView

from . import auth_views, extra_views

urlpatterns = [
    path("admin/", admin.site.urls),
    path("analytics/", include("analytics.urls")),
    path("studio/glosarium/kamus-biak/", include("kamus_biak.urls")),
    path("studio/glosarium/terjemah-dokumen/", include("terjemah_dokumen.urls")),
    path("studio/", include("studio.urls")),
    path("mata/", include("mata_kamasan.urls")),
    path("masuk/", auth_views.masuk),
    path("daftar/", auth_views.daftar, name="daftar"),
    path("keluar/", auth_views.keluar),
    path("akun/ganti-sandi/", auth_views.ganti_sandi, name="ganti_sandi"),
    path("akun/kelola/", auth_views.kelola_pengguna, name="kelola_pengguna"),
    path("login/", extra_views.login_redirect),
    path("login", extra_views.login_redirect),
    path("logout/", extra_views.logout_redirect),
    path("logout", extra_views.logout_redirect),
    path("favicon.ico", extra_views.favicon),
    path("sw.js", extra_views.service_worker),
    path("", RedirectView.as_view(url="/studio/", permanent=False)),
]


