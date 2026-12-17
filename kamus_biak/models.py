from django.db import models


class KamusBiak(models.Model):
    """Entri Kamus Bahasa Biak beserta padanan lima bahasa.

    Modul ini berdiri sendiri (app ``kamus_biak``) agar tidak mengganggu
    fitur Kamasan yang sudah berjalan. Data awal diimpor dari
    ``data/kamus_biak.json`` lewat ``scripts/import_kamus_biak.py``.
    """

    kata_biak = models.CharField(max_length=150, unique=True)
    arti_id = models.CharField(max_length=255, blank=True, default="")
    arti_en = models.CharField(max_length=255, blank=True, default="")
    arti_nl = models.CharField(max_length=255, blank=True, default="")
    arti_zh = models.CharField(max_length=255, blank=True, default="")
    arti_ja = models.CharField(max_length=255, blank=True, default="")
    kategori = models.CharField(max_length=50, blank=True, default="sehari-hari", db_index=True)
    jenis = models.CharField(max_length=50, blank=True, default="")
    sumber = models.CharField(max_length=80, blank=True, default="seed-kejadian", db_index=True)
    status_validasi = models.CharField(max_length=30, blank=True, default="belum")

    class Meta:
        ordering = ["kata_biak"]
        verbose_name = "Entri Kamus Biak"
        verbose_name_plural = "Kamus Biak"

    def __str__(self):
        return f"{self.kata_biak} — {self.arti_id}"

    def arti(self, bahasa: str = "id") -> str:
        """Padanan dalam bahasa target; ``belum tersedia`` bila kosong."""
        kolom = {
            "id": self.arti_id,
            "en": self.arti_en,
            "nl": self.arti_nl,
            "zh": self.arti_zh,
            "ja": self.arti_ja,
        }.get(bahasa, self.arti_id)
        return (kolom or "").strip() or "belum tersedia"
