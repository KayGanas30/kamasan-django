import json
from django.db import models
from django.conf import settings


class AnalysisHistory(models.Model):
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                              null=True, blank=True, related_name="analysis_history")
    judul = models.CharField(max_length=255)
    jumlah_kalimat = models.IntegerField(default=0)
    jumlah_kata = models.IntegerField(default=0)
    konsep = models.TextField(default="[]")
    relasi = models.TextField(default="[]")
    teks = models.TextField(blank=True, default="")
    dibuat = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-id"]

    def konsep_list(self):
        try:
            return json.loads(self.konsep)
        except Exception:
            return []

    def relasi_list(self):
        try:
            return json.loads(self.relasi)
        except Exception:
            return []


class KamusIstilah(models.Model):
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                              null=True, blank=True, related_name="kamus_istilah")
    istilah = models.CharField(max_length=100)
    makna = models.CharField(max_length=255, blank=True)
    kategori = models.CharField(max_length=50, blank=True, default="umum")
    dibuat = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["istilah"]
        constraints = [
            models.UniqueConstraint(fields=("owner", "istilah"), name="unik_kamus_pengguna"),
        ]
