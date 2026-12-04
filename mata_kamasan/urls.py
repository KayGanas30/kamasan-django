from django.urls import path

from . import views

app_name = "mata_kamasan"

urlpatterns = [
    path("", views.index, name="index"),
    path("tanya/", views.tanya, name="tanya"),
    path("reset/", views.reset, name="reset"),
    path("memori/", views.simpan_memori, name="simpan_memori"),
    path("memori/hapus/", views.hapus_memori, name="hapus_memori"),
    path("berkas/<str:nama>/", views.berkas, name="berkas"),
    path("indeks/", views.indeks, name="indeks"),
    path("status/", views.status_json, name="status"),
]
