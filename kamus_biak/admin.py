from django.contrib import admin

from .models import KamusBiak


@admin.register(KamusBiak)
class KamusBiakAdmin(admin.ModelAdmin):
    list_display = ("kata_biak", "arti_id", "kategori", "jenis", "sumber", "status_validasi")
    search_fields = ("kata_biak", "arti_id", "arti_en", "arti_nl", "sumber")
    list_filter = ("kategori", "jenis", "sumber", "status_validasi")
