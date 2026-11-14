import sqlite3
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand

from analytics.models import AnalysisHistory, KamusIstilah


class Command(BaseCommand):
    help = "Impor studio_riwayat dan adat_istilah dari kamasan_data.db"

    def handle(self, *args, **opts):
        db = Path(settings.BASE_DIR) / "kamasan_data.db"
        if not db.exists():
            self.stderr.write(f"DB tidak ditemukan: {db}")
            return
        con = sqlite3.connect(db)
        n_h = n_k = 0
        try:
            for judul, nk, nw, konsep, relasi, dibuat in con.execute(
                    "SELECT judul, jumlah_kalimat, jumlah_kata, konsep, relasi, dibuat FROM studio_riwayat"):
                AnalysisHistory.objects.create(judul=(judul or "tanpa judul")[:255], jumlah_kalimat=nk or 0,
                                               jumlah_kata=nw or 0, konsep=konsep or "[]", relasi=relasi or "[]")
                n_h += 1
        except sqlite3.Error as e:
            self.stderr.write(f"Lewati riwayat: {e}")
        try:
            for istilah, makna, kategori in con.execute("SELECT istilah, makna, kategori FROM adat_istilah"):
                KamusIstilah.objects.update_or_create(istilah=(istilah or "")[:100], defaults={
                    "makna": (makna or "")[:255], "kategori": (kategori or "umum")[:50]})
                n_k += 1
        except sqlite3.Error as e:
            self.stderr.write(f"Lewati kamus: {e}")
        con.close()
        self.stdout.write(self.style.SUCCESS(f"Impor: {n_h} riwayat, {n_k} istilah."))
