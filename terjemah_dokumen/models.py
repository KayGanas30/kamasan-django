from django.conf import settings
from django.db import models


class RiwayatTerjemahan(models.Model):
    """Riwayat terjemahan dokumen: metadata, teks asli, hasil, dan berkas.

    Berkas asli serta hasil (.txt/.docx) disimpan di folder
    ``media/translations/<folder>/`` agar riwayat bisa dibuka kembali.
    """

    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                              null=True, blank=True, related_name="riwayat_terjemahan")
    judul = models.CharField(max_length=255)
    nama_file = models.CharField(max_length=255)
    format_file = models.CharField(max_length=10, blank=True, default="")
    ukuran_file = models.BigIntegerField(default=0)
    bahasa_sumber = models.CharField(max_length=10)
    bahasa_sumber_terdeteksi = models.CharField(max_length=10, blank=True, default="")
    bahasa_target = models.CharField(max_length=10)
    provider = models.CharField(max_length=30, blank=True, default="")
    jumlah_karakter = models.IntegerField(default=0)
    teks_asli = models.TextField(blank=True, default="")
    teks_hasil = models.TextField(blank=True, default="")
    catatan = models.TextField(blank=True, default="")
    cakupan_kamus = models.TextField(blank=True, default="{}")
    folder = models.CharField(max_length=64, blank=True, default="")
    berkas_asli = models.CharField(max_length=255, blank=True, default="")
    berkas_hasil_txt = models.CharField(max_length=255, blank=True, default="")
    berkas_hasil_docx = models.CharField(max_length=255, blank=True, default="")
    dibuat = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-id"]
        verbose_name = "Riwayat Terjemahan Dokumen"
        verbose_name_plural = "Riwayat Terjemahan Dokumen"

    def __str__(self):
        return f"{self.nama_file} ({self.bahasa_sumber}→{self.bahasa_target})"

    def label_sumber(self) -> str:
        from .services import label_bahasa

        if self.bahasa_sumber == "auto":
            kode = self.bahasa_sumber_terdeteksi or ""
            return f"Deteksi otomatis ({label_bahasa(kode)})" if kode else "Deteksi otomatis"
        return label_bahasa(self.bahasa_sumber)

    def label_target(self) -> str:
        from .services import label_bahasa

        return label_bahasa(self.bahasa_target)

    def label_provider(self) -> str:
        from .services import label_provider

        return label_provider(self.provider)

    def cakupan_dict(self) -> dict:
        import json

        try:
            data = json.loads(self.cakupan_kamus or "{}")
        except (TypeError, ValueError):
            return {}
        return data if isinstance(data, dict) else {}

    def peringatan(self) -> str:
        """Peringatan UI bila hasil berasal dari kamus sebagian / AI gagal / identik asli."""
        p = (self.provider or "").lower()
        c = (self.catatan or "").lower()
        identik = bool(
            (self.teks_asli or "").strip()
            and (self.teks_hasil or "").strip() == (self.teks_asli or "").strip()
        )
        if identik:
            return ("Hasil identik dengan teks asli; kemungkinan terjemahan tidak terjadi. "
                    "Periksa ulang atau ulangi dengan mesin AI yang aktif.")
        if ("sebagian" in p or "gagal" in c or "ai tidak aktif" in c
                or "ai online/lokal tidak aktif" in c or "peringatan" in c):
            return ("Hasil ini berasal dari Kamus Biak sebagian atau AI gagal; "
                    "bagian di luar kamus mungkin belum diterjemahkan. "
                    "Periksa ulang istilah hukum/adat sebelum digunakan.")
        return ""
