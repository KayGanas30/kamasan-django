from django.urls import path
from . import views

app_name = "studio"

urlpatterns = [
    path("", views.hub, name="hub"),
    path("mulai/", views.mulai, name="mulai"),
    path("mulai/<int:pk>/", views.mulai_hasil, name="mulai_hasil"),
    path("manuskrip/", views.manuskrip_list, name="manuskrip"),
    path("manuskrip/<int:pk>/", views.manuskrip_detail, name="manuskrip_detail"),
    path("manuskrip/<int:pk>/simpan/", views.simpan, name="manuskrip_simpan"),
    path("manuskrip/<int:pk>/bagian/<int:idx>/", views.tulis_bagian, name="manuskrip_bagian"),
    path("manuskrip/<int:pk>/ekspor/<str:fmt>/<str:lang>/", views.ekspor, name="manuskrip_ekspor"),
    path("kemiripan/", views.kemiripan_view, name="kemiripan"),
    path("template/", views.template, name="template"),
    path("template/<str:kode>/docx/", views.template_docx, name="template_docx"),
]
