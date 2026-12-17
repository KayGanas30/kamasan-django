from django.contrib import admin

from .models import RiwayatTerjemahan


@admin.register(RiwayatTerjemahan)
class RiwayatTerjemahanAdmin(admin.ModelAdmin):
    list_display = ("nama_file", "bahasa_sumber", "bahasa_sumber_terdeteksi",
                    "bahasa_target", "provider", "dibuat")
    exclude = ()
    search_fields = ("nama_file", "judul", "teks_hasil")
    list_filter = ("bahasa_sumber", "bahasa_target", "provider", "format_file")
