from django.urls import path

from . import views

app_name = "terjemah_dokumen"

urlpatterns = [
    path("", views.index, name="index"),
    path("<int:pk>/", views.detail, name="detail"),
    path("<int:pk>/unduh/<str:fmt>/", views.unduh, name="unduh"),
    path("<int:pk>/asli/", views.unduh_asli, name="unduh_asli"),
]
