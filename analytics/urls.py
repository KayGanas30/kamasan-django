from django.urls import path
from . import views

app_name = "analytics"

urlpatterns = [
    path("", views.index, name="index"),
    path("hasil/<int:pk>/", views.detail, name="detail"),
    path("hasil/<int:pk>/ekspor/<str:fmt>/", views.ekspor, name="ekspor"),
    path("kamus/tambah/", views.kamus_tambah, name="kamus_tambah"),
    path("kamus/<int:pk>/hapus/", views.kamus_hapus, name="kamus_hapus"),
]
