import io

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase

from analytics.models import AnalysisHistory, KamusIstilah
from analytics.services import extraction as ex

TEKS = ("Masyarakat adat Kamasan menolak izin tambang di tanah ulayat. "
        "Pemerintah daerah menerbitkan izin tanpa musyawarah. "
        "Masyarakat adat menuntut pencabutan izin tambang di tanah ulayat. "
        "Konflik adat dan izin tambang terus memanas di Kamasan.")


class PraprosesTest(TestCase):
    def test_stopword_dibuang(self):
        token = ex.tokenisasi("yang dan di tanah ulayat")
        self.assertIn("ulayat", token)
        self.assertNotIn("yang", token)

    def test_kamus_lokal_dipertahankan(self):
        self.assertIn("kamasan", ex.tokenisasi("yang kamasan", {"kamasan"}))

    def test_pecah_kalimat(self):
        kalimat = ex.pecah_kalimat(TEKS)
        self.assertGreaterEqual(len(kalimat), 3)


class EkstraksiTest(TestCase):
    def test_konsep_dan_pmi(self):
        kalimat = ex.pecah_kalimat(TEKS)
        token_per = [ex.tokenisasi(k) for k in kalimat]
        semua = [t for baris in token_per for t in baris]
        konsep = ex.ekstrak_konsep(token_per)
        self.assertTrue(konsep)
        self.assertIn("konsep", konsep[0])
        pmi = ex.hitung_pmi(semua, min_cooccurrence=2)
        self.assertTrue(all("pmi" in r for r in pmi))


class TampilanTest(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="dosen", password="x")

    def test_wajib_login(self):
        self.assertEqual(self.client.get("/analytics/").status_code, 302)

    def test_alur_analisis_dan_ekspor(self):
        self.client.force_login(self.user)
        r = self.client.post("/analytics/", {"judul": "Uji", "teks": TEKS})
        self.assertEqual(r.status_code, 302)
        rec = AnalysisHistory.objects.first()
        self.assertIsNotNone(rec)
        d = self.client.get(f"/analytics/hasil/{rec.pk}/")
        self.assertContains(d, "Konsep Utama")
        for fmt, tipe in [("md", "text/markdown"), ("html", "text/html"), ("docx", "wordprocessingml")]:
            e = self.client.get(f"/analytics/hasil/{rec.pk}/ekspor/{fmt}/")
            self.assertEqual(e.status_code, 200)
            self.assertIn(tipe, e["Content-Type"])

    def test_upload_txt(self):
        self.client.force_login(self.user)
        f = SimpleUploadedFile("catatan.txt", (TEKS * 5).encode(), content_type="text/plain")
        r = self.client.post("/analytics/", {"judul": "TXT", "berkas": f})
        self.assertEqual(r.status_code, 302)
        self.assertTrue(AnalysisHistory.objects.filter(judul="TXT").exists())

    def test_kamus(self):
        self.client.force_login(self.user)
        self.client.post("/analytics/kamus/tambah/", {"istilah": "nayaken", "makna": "tanah"})
        self.assertTrue(KamusIstilah.objects.filter(istilah="nayaken").exists())
