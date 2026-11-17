from django.urls import path

from . import views
from . import views_extra as ve
from . import views_util as vu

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
    path("manuskrip/<int:pk>/terjemah/<int:idx>/<str:lang>/", ve.terjemah_bagian, name="terjemah"),
    path("manuskrip/<int:pk>/terjemah-semua/<str:lang>/", ve.terjemah_semua, name="terjemah_semua"),
    path("glosarium/", ve.glosarium_view, name="glosarium"),
    path("deepseek/", ve.deepseek_view, name="deepseek"),
    path("kemiripan/", views.kemiripan_view, name="kemiripan"),
    path("template/", views.template, name="template"),
    path("template/<str:kode>/docx/", views.template_docx, name="template_docx"),
    path("jurnal/", ve.jurnal, name="jurnal"),
    path("jurnal/<int:pk>/", ve.jurnal_detail, name="jurnal_detail"),
    path("jurnal/<int:pk>/ai/", ve.jurnal_ai, name="jurnal_ai"),
    path("politik/", ve.politik, name="politik"),
    path("adat/", ve.adat, name="adat"),
    path("sidang/", ve.sidang, name="sidang"),
    path("cerdas/", ve.cerdas_view, name="cerdas"),
    path("online/", ve.online_view, name="online"),
    path("pantau/", ve.pantau_view, name="pantau"),
    path("api/ping/", ve.api_ping, name="api_ping"),
    path("backup/", vu.backup_view, name="backup"),
    path("pustaka/", vu.pustaka_view, name="pustaka"),
    path("pustaka/docx/", vu.pustaka_docx, name="pustaka_docx"),
    path("pustaka/bibtex/", vu.pustaka_bibtex, name="pustaka_bibtex"),
    path("manuskrip/<int:pk>/sitasi/<int:idx>/", vu.sitasi_otomatis, name="sitasi_otomatis"),
]



