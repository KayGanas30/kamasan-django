from django.urls import path

from . import views

app_name = "kamus_biak"

urlpatterns = [
    path("", views.index, name="index"),
    path("tambah/", views.tambah, name="tambah"),
]
