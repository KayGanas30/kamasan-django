"""Tes modul Kamus Bahasa Biak dan integrasinya dengan MATA KAMASAN."""

from __future__ import annotations

import importlib.util
import io
from pathlib import Path
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings

from mata_kamasan import persona
from studio.models import UserProfile

from . import services
from .models import KamusBiak

URL_KAMUS = "/studio/glosarium/kamus-biak/"
URL_TAMBAH = "/studio/glosarium/kamus-biak/tambah/"


class SeedJsonTest(TestCase):
    def test_berkas_seed_valid(self):
        data = services.muat_json()
        self.assertEqual(data["meta"].get("bahasa"), "Biak")
        self.assertEqual(data["meta"].get("versi"), "0.3-seed")
        entri = data["entri"]
        self.assertGreaterEqual(len(entri), 52)
        kunci = [e["kata_biak"] for e in entri]
        self.assertEqual(len(kunci), len(set(k.lower() for k in kunci)))
        for e in entri:
            self.assertTrue({"kata_biak", "arti_id", "arti_en", "arti_nl",
                             "arti_zh", "arti_ja", "kategori", "jenis",
                             "sumber", "status_validasi"} <= set(e))
            self.assertIn(e["kategori"], ("sehari-hari", "formal"))
            self.assertTrue(e["sumber"])
            self.assertIn(e["status_validasi"], ("belum", "sebagian", "tervalidasi"))
        sumber = {e["sumber"] for e in entri}
        self.assertIn("seed-kejadian", sumber)


class HalamanKamusTest(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username="penulis_kamus",
                                                         password="rahasia123")
        UserProfile.objects.create(user=self.user, role="penulis")
        KamusBiak.objects.create(
            kata_biak="war", arti_id="air", arti_en="water", arti_nl="",
            arti_zh="水", arti_ja="水", kategori="sehari-hari", jenis="benda")
        KamusBiak.objects.create(
            kata_biak="Allah", arti_id="Allah; Tuhan", arti_en="God", arti_nl="God",
            arti_zh="神", arti_ja="神", kategori="formal", jenis="benda")
        KamusBiak.objects.create(
            kata_biak="Mansren Yesus", arti_id="Tuhan Yesus", arti_en="Lord Jesus",
            arti_nl="Heer Jezus", arti_zh="主耶稣", arti_ja="主イエス",
            kategori="formal", jenis="nama")

    def test_wajib_login(self):
        respons = self.client.get(URL_KAMUS)
        self.assertEqual(respons.status_code, 302)
        self.assertIn("/masuk/", respons["Location"])

    def test_tampil_semua_dan_navigasi(self):
        self.client.force_login(self.user)
        respons = self.client.get(URL_KAMUS)
        self.assertEqual(respons.status_code, 200)
        self.assertContains(respons, "Kamus Bahasa Biak")
        self.assertContains(respons, "Pencarian kata Biak")
        self.assertContains(respons, "Pencarian arti Indonesia")
        self.assertContains(respons, "Tambah istilah")
        self.assertContains(respons, "Kamus Biak")  # menu di bawah Glosarium
        self.assertEqual(len(respons.context["hasil"]), 3)

    def test_cari_kata_biak(self):
        self.client.force_login(self.user)
        respons = self.client.get(URL_KAMUS, {"kata": "war"})
        self.assertEqual(len(respons.context["hasil"]), 1)
        self.assertContains(respons, "air")
        self.assertNotContains(respons, "Allah; Tuhan")

    def test_cari_arti_indonesia(self):
        self.client.force_login(self.user)
        respons = self.client.get(URL_KAMUS, {"arti": "Tuhan Yesus"})
        self.assertEqual(len(respons.context["hasil"]), 1)
        self.assertContains(respons, "Mansren Yesus")

    def test_filter_kategori(self):
        self.client.force_login(self.user)
        formal = self.client.get(URL_KAMUS, {"kategori": "formal"})
        self.assertEqual({e["kata_biak"] for e in formal.context["hasil"]},
                         {"Allah", "Mansren Yesus"})
        harian = self.client.get(URL_KAMUS, {"kategori": "sehari-hari"})
        self.assertEqual({e["kata_biak"] for e in harian.context["hasil"]}, {"war"})

    def test_pilihan_bahasa_target_dan_belum_tersedia(self):
        self.client.force_login(self.user)
        inggris = self.client.get(URL_KAMUS, {"kata": "war", "bahasa": "en"})
        self.assertContains(inggris, "water")
        belanda = self.client.get(URL_KAMUS, {"kata": "war", "bahasa": "nl"})
        self.assertContains(belanda, "belum tersedia")
        jepang = self.client.get(URL_KAMUS, {"kata": "Allah", "bahasa": "ja"})
        self.assertContains(jepang, "神")
        china = self.client.get(URL_KAMUS, {"kata": "Allah", "bahasa": "zh"})
        self.assertContains(china, "神")

    def test_semua_bahasa_target_dikenal(self):
        self.client.force_login(self.user)
        for kode, info in services.BAHASA.items():
            respons = self.client.get(URL_KAMUS, {"bahasa": kode})
            self.assertEqual(respons.status_code, 200)
            self.assertEqual(respons.context["bahasa_target"], kode)
            self.assertContains(respons, info["label"])

    def test_tambah_istilah_manual(self):
        self.client.force_login(self.user)
        respons = self.client.post(URL_TAMBAH, {
            "kata_biak": "manan", "arti_id": "burung", "arti_en": "",
            "kategori": "sehari-hari", "jenis": "benda",
        })
        self.assertEqual(respons.status_code, 302)
        self.assertTrue(KamusBiak.objects.filter(kata_biak="manan").exists())
        obj = KamusBiak.objects.get(kata_biak="manan")
        self.assertEqual(obj.arti_id, "burung")
        self.assertEqual(obj.arti_en, "")
        halaman = self.client.get(URL_KAMUS, {"kata": "manan", "bahasa": "en"})
        self.assertContains(halaman, "belum tersedia")

    def test_tambah_tanpa_arti_ditolak(self):
        self.client.force_login(self.user)
        self.client.post(URL_TAMBAH, {"kata_biak": "manan", "arti_id": ""})
        self.assertFalse(KamusBiak.objects.filter(kata_biak="manan").exists())

    def test_reviewer_hanya_baca(self):
        reviewer = get_user_model().objects.create_user(username="reviewer_kamus",
                                                        password="rahasia123")
        UserProfile.objects.create(user=reviewer, role="reviewer")
        self.client.force_login(reviewer)
        self.assertEqual(self.client.get(URL_KAMUS).status_code, 200)
        respons = self.client.post(URL_TAMBAH, {"kata_biak": "baru", "arti_id": "uji"})
        self.assertEqual(respons.status_code, 403)
        self.assertFalse(KamusBiak.objects.filter(kata_biak="baru").exists())


class ImporSkripTest(TestCase):
    def test_impor_json_idempoten(self):
        jalur = Path(settings.BASE_DIR) / "scripts" / "import_kamus_biak.py"
        spec = importlib.util.spec_from_file_location("import_kamus_biak_uji", jalur)
        modul = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(modul)

        jumlah_json = len(services.muat_json().get("entri") or [])
        keluaran: list[str] = []
        pertama = modul.impor(keluaran=keluaran.append)
        self.assertEqual(pertama["baru"], jumlah_json)
        self.assertEqual(pertama["total"], jumlah_json)
        self.assertEqual(KamusBiak.objects.count(), jumlah_json)

        kedua = modul.impor(keluaran=keluaran.append)
        self.assertEqual(kedua["baru"], 0)
        self.assertEqual(kedua["diperbarui"], jumlah_json)
        self.assertEqual(KamusBiak.objects.count(), jumlah_json)
        self.assertTrue(any(f"Total di database: {jumlah_json} entri" in baris
                            for baris in keluaran))
        contoh = KamusBiak.objects.get(kata_biak="war")
        self.assertEqual(contoh.sumber, "seed-kejadian")
        self.assertEqual(contoh.status_validasi, "belum")


class ImporSuparnoTest(TestCase):
    """Impor kamus dari file contoh (mock) Suparno/teks berhasil menambah entri."""

    @staticmethod
    def _muat_modul(nama: str, berkas: str):
        jalur = Path(settings.BASE_DIR) / "scripts" / berkas
        spec = importlib.util.spec_from_file_location(nama, jalur)
        modul = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(modul)
        return modul

    def test_impor_file_contoh_menambah_entri_json_dan_database(self):
        import json
        import tempfile

        modul = self._muat_modul("import_kamus_suparno_uji", "import_kamus_suparno.py")
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            contoh = tmp_path / "kamus_contoh.txt"
            contoh.write_text(
                "# Kamus Biak contoh (mock)\n"
                "Kata = Arti\n"
                "zzqa = burung uji\n"
                "01. zzqb - rumah uji\n"
                "zzqc : laut uji\n"
                "zzqa = duplikat\n",
                encoding="utf-8",
            )
            out_json = tmp_path / "kamus_suparno.json"
            hasil = modul.impor_dari_file(
                contoh, output_path=out_json, sumber="suparno-mock",
                status_validasi="belum",
            )
            self.assertEqual(hasil["jumlah"], 3)
            data = json.loads(out_json.read_text(encoding="utf-8"))
            self.assertEqual(len(data["entri"]), 3)
            peta = {e["kata_biak"]: e for e in data["entri"]}
            self.assertEqual(peta["zzqa"]["arti_id"], "burung uji")
            self.assertEqual(peta["zzqb"]["arti_id"], "rumah uji")
            self.assertEqual(peta["zzqc"]["arti_id"], "laut uji")
            for e in data["entri"]:
                self.assertEqual(e["sumber"], "suparno-mock")
                self.assertEqual(e["status_validasi"], "belum")

            # Gabung ke salinan seed: entri baru bertambah, entri lama tetap.
            salinan = tmp_path / "kamus_biak.json"
            salinan.write_text(
                (Path(settings.BASE_DIR) / "data" / "kamus_biak.json").read_text(
                    encoding="utf-8"), encoding="utf-8")
            jumlah_awal = len(json.loads(salinan.read_text(encoding="utf-8"))["entri"])
            g = modul.gabung_ke_json(data["entri"], salinan)
            self.assertEqual(g["ditambah"], 3)
            self.assertEqual(g["total_entri"], jumlah_awal + 3)

            # Impor ke database memakai scripts/import_kamus_biak.py.
            impor_db = self._muat_modul("import_kamus_biak_uji2", "import_kamus_biak.py")
            keluaran: list[str] = []
            hasil_db = impor_db.impor(jalur=out_json, keluaran=keluaran.append)
            self.assertEqual(hasil_db["baru"], 3)
            self.assertTrue(KamusBiak.objects.filter(
                kata_biak="zzqa", arti_id="burung uji", sumber="suparno-mock",
                status_validasi="belum").exists())

    def test_ekstrak_dari_pdf_contoh(self):
        import tempfile

        from reportlab.pdfgen import canvas

        modul = self._muat_modul("import_kamus_suparno_uji_pdf", "import_kamus_suparno.py")
        with tempfile.TemporaryDirectory() as tmp:
            jalur = Path(tmp) / "contoh.pdf"
            buf = io.BytesIO()
            c = canvas.Canvas(buf)
            c.drawString(72, 760, "manan = burung")
            c.drawString(72, 740, "waya - rumah")
            c.save()
            jalur.write_bytes(buf.getvalue())
            entri = modul.ekstrak_pasangan_dari_file(jalur, sumber="suparno-pdf")
            peta = {e["kata_biak"]: e["arti_id"] for e in entri}
            self.assertEqual(peta.get("manan"), "burung")
            self.assertEqual(peta.get("waya"), "rumah")


@override_settings(MATA_EMBED=False)
class IntegrasiMataKamasanTest(TestCase):
    def setUp(self):
        KamusBiak.objects.create(
            kata_biak="war", arti_id="air", arti_en="water", arti_nl="water",
            arti_zh="水", arti_ja="水", kategori="sehari-hari", jenis="benda")
        self.user = get_user_model().objects.create_user(username="analis_kamus",
                                                         password="rahasia123")
        UserProfile.objects.create(user=self.user, role="analis")

    def test_cari_istilah_utuh_bukan_subkata(self):
        self.assertEqual([e["kata_biak"] for e in services.cari_istilah("Apa arti kata war?")],
                         ["war"])
        self.assertEqual(services.cari_istilah("Susun cover letter untuk jurnal"), [])

    def test_definisi_dari_kamus_dimasukkan_ke_prompt_dan_sebelum_jawaban(self):
        with patch("mata_kamasan.persona._panggil_ai",
                   return_value={"ok": True, "jawaban": "Air adalah unsur kehidupan.",
                                 "model": "m"}) as tiruan:
            hasil = persona.tanya("Apa arti kata war dalam bahasa Biak?")
        prompt = tiruan.call_args.args[0]
        self.assertIn("[KAMUS BAHASA BIAK", prompt)
        self.assertIn("war: air", prompt)
        self.assertIn("water", prompt)
        self.assertTrue(hasil["ok"])
        self.assertTrue(hasil["jawaban"].startswith("Definisi Kamus Biak:"))
        self.assertIn("- war: air", hasil["jawaban"])
        self.assertIn("Air adalah unsur kehidupan.", hasil["jawaban"])
        self.assertIn("Kamus Bahasa Biak", hasil["rujukan"])

    def test_status_konteks_aktif_dan_halaman_mata(self):
        status = persona.status()
        self.assertEqual(status["kamus_biak"], 1)
        self.assertEqual(
            status["konteks_aktif"],
            "Konteks aktif: 10 dokumen konstitusi FH Uncen + Kamus Biak (1 entri)")
        self.client.force_login(self.user)
        respons = self.client.get("/mata/")
        self.assertContains(
            respons,
            "Konteks aktif: 10 dokumen konstitusi FH Uncen + Kamus Biak (1 entri)")
