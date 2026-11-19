import io
import pathlib
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import TestCase
from docx import Document
from openpyxl import load_workbook

from studio.models import Manuskrip, PolRegulasi, SidPerkara
from studio.services import analitik, cepat, kemiripan, manuskrip as ms


class CepatTest(TestCase):
    def test_pecah_bagian(self):
        teks = ("ABSTRAK\nRingkasan penelitian.\n\nPENDAHULUAN\nLatar belakang masalah.\n\n"
                "METODE\nWawancara.\n\nKESIMPULAN\nIzin dicabut.")
        d = cepat.pecah(teks)
        self.assertIn("Abstract", d)
        self.assertIn("Introduction", d)
        self.assertIn("Methods", d)
        self.assertIn("Ringkasan", d["Abstract"])

    def test_tanpa_judul_aman(self):
        self.assertEqual(list(cepat.pecah("Teks biasa tanpa judul.")), ["Introduction"])

    def test_kata_kunci(self):
        self.assertEqual(cepat.kata_kunci_dari("Kata kunci: adat; ulayat"), "adat; ulayat")


class ManuskripTest(TestCase):
    def test_bagian_dan_profil(self):
        self.assertEqual(len(ms.BAGIAN), 7)
        self.assertEqual(ms.PROFIL["pena"]["font"], "Book Antiqua")
        self.assertEqual(ms.PROFIL["pena"]["abstrak_maks"], 150)
        self.assertEqual(ms.PROFIL["ijmmu"]["abstrak_maks"], 300)

    def test_docx_pdf_xlsx(self):
        isi = {"Abstract": "This study examines legal pluralism."}
        d = ms.docx_bytes("Judul", "Q1", isi, "en", "fh")
        p = ms.pdf_bytes("Judul", "Q1", isi, "en")
        x = ms.xlsx_bytes("kasus,nilai\nA,10\nB,20\n")
        self.assertEqual(d[:2], b"PK")
        self.assertEqual(p[:4], b"%PDF")
        self.assertTrue(x[:2] == b"PK")
        wb = load_workbook(io.BytesIO(x))
        self.assertIn("Statistik", wb.sheetnames)
        self.assertTrue(str(wb["Statistik"].cell(row=2, column=2).value).startswith("="))

    def test_docx_pena_book_antiqua(self):
        doc = Document(io.BytesIO(ms.docx_bytes("J", "Pena", {"Abstract": "x"}, "en", "pena")))
        self.assertEqual(doc.styles["Normal"].font.name, "Book Antiqua")
        self.assertEqual(doc.styles["Normal"].font.size.pt, 12)

    def test_kepatuhan(self):
        l = ms.periksa_kepatuhan("Hak Ulayat dan Izin Tambang", "kata " * 120, "a; b; c", 4000, "pena")
        self.assertGreaterEqual(l["persen"], 75)
        g = ms.periksa_kepatuhan("Judul", "kata " * 200, "", 1000, "pena")
        self.assertLess(g["persen"], 60)


class AnalitikTest(TestCase):
    def test_fpic(self):
        h = analitik.skor_fpic({"Informasi awal": "selesai", "Konsultasi": "selesai"})
        self.assertEqual(h["persen"], 40.0)

    def test_dampak(self):
        h = analitik.analisis_dampak("Izin tambang mencakup tanah ulayat, hutan adat, dan memaksa relokasi kampung tanpa ganti rugi.")
        self.assertEqual(h["skor"], 84)
        self.assertEqual(h["status"], "risiko tinggi")

    def test_naskah(self):
        data = {"judul": "Hak Ulayat", "abstrak": "kata " * 200, "pendahuluan": "kata " * 700,
                "metode": "kata " * 500, "hasil": "kata " * 900, "pembahasan": "kata " * 800,
                "kesimpulan": "kata " * 200}
        self.assertEqual(analitik.nilai_naskah(data)["skor"], 100.0)

    def test_sitasi(self):
        s = analitik.periksa_sitasi("Sudiyono. 2021. Hukum Adat. doi:10.1/x\nTanpa tahun. Laporan.")
        self.assertEqual(s["jumlah"], 2)
        self.assertEqual(len(s["tanpa_tahun"]), 1)

    def test_sinkron(self):
        a = SimpleNamespace(judul="Perlindungan Adat", ringkasan="wajib melindungi adat")
        b = SimpleNamespace(judul="Izin Tambang", ringkasan="memberi izin, mengabaikan adat")
        hasil = analitik.sinkron_regulasi([a, b])
        self.assertEqual(hasil[0]["status"], "bertentangan")

    def test_simulasi(self):
        args = [SimpleNamespace(pihak="Penggugat", jenis="bukti", bobot=5),
                SimpleNamespace(pihak="Tergugat", jenis="bantahan", bobot=2)]
        pres = [SimpleNamespace(amar="Mengabulkan", skor=0)]
        h = analitik.simulasi(args, pres)
        self.assertEqual(h["skenario"][0]["peluang"], 78.8)


class KemiripanTest(TestCase):
    def test_tinggi_untuk_teks_sama(self):
        m = Manuskrip.objects.create(judul="Sumber")
        teks = ("Masyarakat adat Kamasan menolak izin tambang di tanah ulayat karena tidak ada "
                "musyawarah dan ganti rugi layak. ") * 4
        from studio.models import ManuskripBagian
        ManuskripBagian.objects.create(manuskrip=m, nama="Abstract", isi=teks)
        self.assertGreater(kemiripan.periksa(teks)["persen"], 80)

    def test_rendah_untuk_teks_berbeda(self):
        teks = ("Penelitian menguji pengaruh suhu terhadap pertumbuhan bakteri pada media kultur "
                "laboratorium dengan metode spektrofotometri. ") * 3
        self.assertLess(kemiripan.periksa(teks)["persen"], 15)


class HalamanTest(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="staf", password="x", is_staff=True, is_superuser=True)
        self.user.is_staff = True
        self.user.is_superuser = True
        self.user.save()
        self.client.force_login(self.user)

    def test_semua_halaman(self):
        for p in ["/studio/", "/studio/mulai/", "/studio/manuskrip/", "/studio/kemiripan/",
                  "/studio/template/", "/studio/jurnal/", "/studio/politik/", "/studio/adat/",
                  "/studio/sidang/", "/studio/cerdas/", "/studio/online/", "/studio/pantau/"]:
            self.assertEqual(self.client.get(p).status_code, 200, p)
        self.assertEqual(self.client.get("/studio/template/pena/docx/").content[:2], b"PK")

    def test_alur_mulai_cepat(self):
        teks = "ABSTRAK\n" + "kata " * 120 + "\nPENDAHULUAN\n" + "isi " * 300 + "\nKESIMPULAN\nSelesai."
        r = self.client.post("/studio/mulai/", {"judul": "Uji", "profil": "pena", "naskah": teks,
                                                "data_csv": "a,b\n1,2\n3,4"})
        self.assertEqual(r.status_code, 302)
        m = Manuskrip.objects.get(judul="Uji")
        self.assertGreaterEqual(m.bagian.count(), 3)
        h = self.client.get(f"/studio/mulai/{m.pk}/")
        self.assertContains(h, "Kepatuhan")
        for fmt in ("docx", "pdf", "xlsx"):
            self.assertEqual(self.client.get(f"/studio/manuskrip/{m.pk}/ekspor/{fmt}/en/").status_code, 200)

    def test_politik_konflik(self):
        self.client.post("/studio/politik/", {"aksi": "regulasi", "jenis": "UU", "judul": "Perlindungan Adat",
                                              "ringkasan": "wajib melindungi adat"})
        self.client.post("/studio/politik/", {"aksi": "regulasi", "jenis": "PERDA", "judul": "Izin Tambang",
                                              "ringkasan": "memberi izin, mengabaikan adat"})
        self.assertEqual(PolRegulasi.objects.count(), 2)
        self.assertContains(self.client.get("/studio/politik/"), "bertentangan")

    def test_sidang_simulasi(self):
        self.client.post("/studio/sidang/", {"aksi": "perkara", "nomor": "1/2026", "judul": "Ulayat"})
        p = SidPerkara.objects.first()
        self.client.post("/studio/sidang/", {"aksi": "argumen", "perkara_id": p.pk, "pihak": "Penggugat",
                                             "jenis": "bukti", "isi": "peta", "bobot": 5})
        r = self.client.post("/studio/sidang/", {"aksi": "simulasi", "perkara_id": p.pk})
        self.assertContains(r, "dikabulkan")

    @patch("studio.views_extra.ai.ai_tanya")
    def test_tulis_dan_terjemah(self, ai_palsu):
        ai_palsu.return_value = {"ok": True, "jawaban": "Teks akademik.", "model": "uji"}
        m = Manuskrip.objects.create(judul="AI", profil="fh")
        self.client.post(f"/studio/manuskrip/{m.pk}/bagian/0/", {"provider": "lokal"})
        self.client.post(f"/studio/manuskrip/{m.pk}/terjemah/0/zh/", {"provider": "lokal"})
        self.assertEqual(m.terjemahan.filter(lang="zh").count(), 1)

    def test_cerdas_indeks(self):
        tmp = tempfile.mkdtemp()
        pathlib.Path(tmp, "a.txt").write_text("Masyarakat adat menolak izin tambang di tanah ulayat. " * 8,
                                             encoding="utf-8")
        r = self.client.post("/studio/cerdas/", {"aksi": "indeks", "folder": tmp})
        self.assertContains(r, "berkas")

    def test_online_toggle_dan_ping(self):
        self.assertContains(self.client.get("/studio/online/"), "MATI")
        self.client.post("/studio/online/", {"aksi": "sakelar"})
        self.assertContains(self.client.get("/studio/online/"), "MENYALA")
        from django.test import Client
        self.assertEqual(Client().post("/studio/api/ping/", data='{"nama":"laptop","user":"uji"}',
                                       content_type="application/json").status_code, 200)
        self.assertContains(self.client.get("/studio/pantau/"), "Pengguna Terpantau")


class SitasiTest(TestCase):
    def test_ganti_penanda_berurutan(self):
        from studio.models import Rujukan
        from studio.services import sitasi
        r1 = Rujukan(penulis="Sudiyono, A.", tahun="2021", judul="Hukum Adat", doi="10.1/x")
        r2 = Rujukan(penulis="Mote, O.", tahun="2020", judul="Ulayat")
        teks = "Klaim satu [CITATION] dan klaim dua [CITATION]."
        hasil = sitasi.ganti_penanda(teks, [r1, r2])
        self.assertIn("[Sudiyono, 2021]", hasil)
        self.assertIn("[Mote, 2020]", hasil)

    def test_format_apa(self):
        from studio.models import Rujukan
        r = Rujukan(penulis="Sudiyono, A.", tahun="2021", judul="Hukum Adat Papua",
                    wadah="Jurnal Hukum", volume="12", nomor="3", halaman="45-67", doi="10.1/x")
        a = r.apa()
        self.assertIn("(2021)", a)
        self.assertIn("12(3)", a)
        self.assertIn("https://doi.org/10.1/x", a)

    def test_bibtex(self):
        from studio.models import Rujukan
        from studio.services import sitasi
        r = Rujukan(penulis="Mote, O.", tahun="2020", judul="Ulayat", wadah="Jurnal")
        self.assertIn("@article", sitasi.ke_bibtex(r))

    def test_pustaka_view(self):
        from django.contrib.auth.models import User
        u = User.objects.create_user(username="pust", password="x"); self.client.force_login(u)
        self.assertEqual(self.client.get("/studio/pustaka/").status_code, 200)
        self.client.post("/studio/pustaka/", {"aksi": "manual", "judul": "Buku Uji", "penulis": "Nama, A.", "tahun": "2022"})
        from studio.models import Rujukan
        self.assertEqual(Rujukan.objects.count(), 1)
        self.assertEqual(self.client.get("/studio/pustaka/docx/").status_code, 200)


class BackupTest(TestCase):
    def test_buat_daftar_pulihkan(self):
        import tempfile, shutil
        from pathlib import Path
        from django.test import override_settings
        from studio.services import backup
        tmp = Path(tempfile.mkdtemp())
        db = tmp / "db.sqlite3"
        import sqlite3 as _s
        k = _s.connect(db); k.execute("CREATE TABLE uji(x)"); k.commit(); k.close()
        with override_settings(BASE_DIR=tmp, DATABASES={"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": str(db)}}):
            backup.MAKS = 2
            hasil = backup.buat_backup("uji")
            self.assertTrue(hasil["ok"])
            self.assertTrue(backup.daftar())
            self.assertFalse(backup.perlu_backup_harian())
            pulih = backup.pulihkan(hasil["nama"])
            self.assertTrue(pulih["ok"])
        shutil.rmtree(tmp, ignore_errors=True)

    def test_halaman_backup_admin(self):
        from django.contrib.auth.models import User
        u = User.objects.create_user(username="adm", password="x", is_staff=True)
        self.client.force_login(u)
        self.assertEqual(self.client.get("/studio/backup/").status_code, 200)


class TerjemahJurnalTest(TestCase):
    def test_prompt_memuat_glosarium_dan_aturan(self):
        from studio.services import terjemah
        p = terjemah.prompt_jurnal("zh", "Tanah ulayat dan putusan pengadilan. [CITATION]", "Judul")
        self.assertIn("习惯法", p)
        self.assertIn("祖传土地", p)
        self.assertIn("[CITATION]", p)
        self.assertIn("Simplified Chinese", p)
        self.assertIn("Jangan terjemahkan penanda", p)

    def test_glosarium_tiga_bahasa(self):
        from studio.services import terjemah
        for lang in ("zh", "ja", "ko"):
            g = terjemah.glosarium_untuk(lang)
            self.assertIn("hukum adat", g)
            self.assertTrue(g["hukum adat"])

    def test_terjemahkan_memakai_prompt_jurnal(self):
        from unittest.mock import patch
        from studio.services import terjemah
        with patch("studio.services.terjemah.ai.ai_tanya") as ai_palsu:
            ai_palsu.return_value = {"ok": True, "jawaban": "判決", "model": "uji"}
            h = terjemah.terjemahkan("putusan", "zh", "lokal", "Judul")
            self.assertTrue(h["ok"])
            prompt = ai_palsu.call_args[0][0]
            self.assertIn("GLOSARIUM", prompt)
            self.assertFalse(ai_palsu.call_args[1].get("pakai_protokol", False))

    def test_bahasa_tidak_didukung(self):
        from studio.services import terjemah
        self.assertFalse(terjemah.terjemahkan("teks", "xx")["ok"])

    @patch("studio.views_extra.terjemah.terjemahkan")
    def test_terjemah_semua_dan_halaman(self, terjemah_palsu):
        terjemah_palsu.return_value = {"ok": True, "jawaban": "译文", "model": "uji"}
        from django.contrib.auth.models import User
        from studio.models import Manuskrip, ManuskripBagian, ManuskripTerjemahan
        u = User.objects.create_user(username="tj", password="x"); self.client.force_login(u)
        m = Manuskrip.objects.create(judul="Naskah", profil="fh")
        for nama in ("Abstract", "Introduction"):
            ManuskripBagian.objects.create(manuskrip=m, nama=nama, isi="Teks " * 60)
        r = self.client.post(f"/studio/manuskrip/{m.pk}/terjemah-semua/zh/", {"provider": "lokal"})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(ManuskripTerjemahan.objects.filter(manuskrip=m, lang="zh").count(), 2)
        self.assertEqual(self.client.get("/studio/glosarium/").status_code, 200)

class EksporTerjemahanTest(TestCase):
    def test_docx_zh_memakai_terjemahan(self):
        import io
        from docx import Document
        from django.contrib.auth.models import User
        from studio.models import Manuskrip, ManuskripBagian, ManuskripTerjemahan
        u = User.objects.create_user(username="eks", password="x"); self.client.force_login(u)
        m = Manuskrip.objects.create(judul="Naskah", profil="fh")
        ManuskripBagian.objects.create(manuskrip=m, nama="Abstract", isi="Masyarakat adat menolak izin.")
        ManuskripTerjemahan.objects.create(manuskrip=m, lang="zh", nama="Abstract", isi="原住民社群拒绝许可。")
        r = self.client.get(f"/studio/manuskrip/{m.pk}/ekspor/docx/zh/")
        self.assertEqual(r.status_code, 200)
        teks = "\n".join(p.text for p in Document(io.BytesIO(r.content)).paragraphs)
        self.assertIn("原住民社群", teks)
        self.assertNotIn("Masyarakat adat menolak", teks)

class DeepSeekTerpasangTest(TestCase):
    def setUp(self):
        from django.contrib.auth.models import User
        from studio.models import Pengaturan
        Pengaturan.objects.all().delete()
        self.admin = User.objects.create_user(username="adm2", password="x", is_staff=True)

    def test_tanpa_kunci_belum_aktif(self):
        from studio.services import ai
        self.assertFalse(ai.status_deepseek()["aktif"])
        self.assertFalse(ai.ai_tanya("halo", provider="deepseek")["ok"])

    def test_simpan_kunci_lewat_halaman(self):
        from studio.models import Pengaturan
        from studio.services import ai
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get("/studio/deepseek/").status_code, 200)
        r = self.client.post("/studio/deepseek/", {"aksi": "simpan", "kunci": "sk-uji-1234567890",
                                                   "model": "deepseek-chat"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(Pengaturan.ambil("deepseek_key"), "sk-uji-1234567890")
        s = ai.status_deepseek()
        self.assertTrue(s["aktif"])
        self.assertEqual(s["sumber"], "halaman pengaturan")
        self.assertEqual(ai.kunci_deepseek(), "sk-uji-1234567890")

    def test_hapus_kunci(self):
        from studio.models import Pengaturan
        self.client.force_login(self.admin)
        Pengaturan.setel("deepseek_key", "sk-uji")
        self.client.post("/studio/deepseek/", {"aksi": "hapus"})
        self.assertEqual(Pengaturan.ambil("deepseek_key"), "")

    @patch("studio.services.ai._post")
    def test_panggilan_memakai_kunci_dan_model(self, post_palsu):
        from studio.models import Pengaturan
        from studio.services import ai
        Pengaturan.setel("deepseek_key", "sk-abc")
        Pengaturan.setel("deepseek_model", "deepseek-reasoner")
        post_palsu.return_value = {"choices": [{"message": {"content": "Jawaban uji"}}]}
        h = ai.ai_tanya("Tugas", provider="deepseek")
        self.assertTrue(h["ok"])
        self.assertEqual(h["model"], "deepseek-reasoner")
        args, kwargs = post_palsu.call_args
        self.assertEqual(kwargs["headers"]["Authorization"], "Bearer sk-abc")
        self.assertEqual(args[1]["model"], "deepseek-reasoner")

    @patch("studio.services.ai.urllib.request.urlopen")
    def test_uji_koneksi(self, buka):
        from studio.models import Pengaturan
        from studio.services import ai
        Pengaturan.setel("deepseek_key", "sk-abc")
        buka.return_value.__enter__.return_value.read.return_value = b'{"data":[{"id":"deepseek-chat"}]}'
        self.assertTrue(ai.uji_deepseek()["ok"])

    def test_halaman_hanya_staf(self):
        from django.contrib.auth.models import User
        u = User.objects.create_user(username="biasa", password="x")
        self.client.force_login(u)
        self.assertEqual(self.client.get("/studio/deepseek/").status_code, 302)

class MasukTest(TestCase):
    def test_login_berhasil_dan_gagal(self):
        from django.contrib.auth.models import User
        User.objects.create_user(username="dosen1", password="Rahasia#123")
        r = self.client.post("/masuk/", {"username": "dosen1", "password": "salah"})
        self.assertContains(r, "salah")
        r = self.client.post("/masuk/", {"username": "dosen1", "password": "Rahasia#123"})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(r.headers["Location"], "/studio/")
        self.assertEqual(self.client.get("/keluar/").status_code, 302)

class KeluarTest(TestCase):
    def test_tombol_keluar_tampil_dan_berfungsi(self):
        from django.contrib.auth.models import User
        u = User.objects.create_user(username="keluar1", password="x")
        self.client.force_login(u)
        halaman = self.client.get("/studio/")
        self.assertContains(halaman, "Keluar")
        self.assertContains(halaman, "keluar1")
        r = self.client.get("/keluar/")
        self.assertEqual(r.status_code, 302)
        self.assertEqual(r.headers["Location"], "/masuk/")
        self.assertEqual(self.client.get("/studio/").status_code, 302)
