"""Tes modul Terjemah Dokumen (Word/PDF), Kamus Biak, dan integrasi AI."""

from __future__ import annotations

import io
import tempfile
from pathlib import Path
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings

from studio.models import UserProfile

from . import services
from .models import RiwayatTerjemahan

URL = "/studio/glosarium/terjemah-dokumen/"
MIME_DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

PESAN_AI_TIDAK_AKTIF = "AI Online/Lokal tidak aktif; terjemahan tidak dapat dilakukan"


def buat_docx_bytes(teks: str) -> bytes:
    from docx import Document

    doc = Document()
    for baris in (teks or "").split("\n"):
        doc.add_paragraph(baris)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def buat_pdf_bytes(teks: str = "war soren", halaman: int = 1) -> bytes:
    from reportlab.pdfgen import canvas

    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    for i in range(halaman):
        if i == 0:
            c.drawString(72, 750, teks)
        else:
            c.drawString(72, 750, f"Halaman {i + 1}")
        c.showPage()
    c.save()
    return buf.getvalue()


class EkstraksiDanValidasiTest(TestCase):
    def test_periksa_unggahan(self):
        self.assertEqual(services.periksa_unggahan("dokumen.DOCX", 100), "docx")
        self.assertEqual(services.periksa_unggahan("dokumen.pdf", 100), "pdf")
        with self.assertRaises(services.TerjemahError):
            services.periksa_unggahan("dokumen.txt", 100)
        with self.assertRaises(services.TerjemahError):
            services.periksa_unggahan("kosong.pdf", 0)
        with self.assertRaises(services.TerjemahError):
            services.periksa_unggahan("besar.pdf", services.MAX_UKURAN + 1)

    def test_ekstrak_docx_dan_pdf(self):
        docx = buat_docx_bytes("Allah Ifrur supswan\nwar soren")
        hasil_docx = services.ekstrak_berkas("uji.docx", docx)
        self.assertEqual(hasil_docx["format"], "docx")
        self.assertIn("Allah Ifrur supswan", hasil_docx["teks"])
        self.assertIn("war soren", hasil_docx["teks"])

        pdf = buat_pdf_bytes("war soren", halaman=2)
        hasil_pdf = services.ekstrak_berkas("uji.pdf", pdf)
        self.assertEqual(hasil_pdf["format"], "pdf")
        self.assertEqual(hasil_pdf["halaman"], 2)
        self.assertIn("war", hasil_pdf["teks"])

    def test_pdf_lebih_dari_20_halaman_ditolak(self):
        pdf = buat_pdf_bytes("war", halaman=21)
        with self.assertRaises(services.TerjemahError) as konteks:
            services.ekstrak_berkas("tebal.pdf", pdf)
        self.assertIn("20 halaman", str(konteks.exception))

    def test_buat_pdf_unicode_target_zh_ja(self):
        for kode, teks in (("zh", "神创造世界"), ("ja", "神は世界を創造した")):
            data = services.buat_pdf("Uji", teks, {
                "bahasa_target": kode,
                "sumber_label": "Biak",
                "target_label": services.label_bahasa(kode),
            })
            self.assertTrue(data.startswith(b"%PDF"))


class DeteksiBahasaTest(TestCase):
    def test_deteksi_biak_indonesia_inggris_china_jepang(self):
        self.assertEqual(services.deteksi_bahasa("Allah Ifrur supswan")[0], "bi")
        self.assertEqual(services.deteksi_bahasa(
            "Masyarakat adat menolak izin tambang di tanah ulayat.")[0], "id")
        self.assertEqual(services.deteksi_bahasa(
            "The court held that the permit is invalid.")[0], "en")
        self.assertEqual(services.deteksi_bahasa("神创造世界")[0], "zh")
        self.assertEqual(services.deteksi_bahasa("神は世界を創造した")[0], "ja")

    def test_stopword_indonesia_inggris_dan_ambang_biak(self):
        id_teks = ("Saya dan teman pergi ke pasar dari rumah ini untuk membeli itu "
                   "dengan uang.")
        self.assertEqual(services.deteksi_bahasa(id_teks)[0], "id")
        en_teks = "The court and the permit are in the file that is valid."
        self.assertEqual(services.deteksi_bahasa(en_teks)[0], "en")
        # Satu kata mirip Biak tidak boleh mengalahkan stopword Indonesia.
        self.assertEqual(services.deteksi_bahasa("Allah dan manusia")[0], "id")
        # Teks yang didominasi kamus Biak tetap terdeteksi Biak.
        self.assertEqual(services.deteksi_bahasa("Allah Ifrur supswan")[0], "bi")

    def test_bahasa_sama_tidak_diterjemahkan(self):
        hasil = services.terjemahkan_teks("war soren", "bi", "bi")
        self.assertTrue(hasil.get("sama"))
        self.assertIn("bahasa sumber dan target sama", hasil["catatan"])
        self.assertEqual(hasil["provider_dipakai"], "tidak perlu")
        self.assertEqual(hasil["teks"], "war soren")


class TerjemahanKamusTest(TestCase):
    def test_biak_ke_indonesia_dengan_kamus_tanpa_ai(self):
        with patch.object(services.ai, "ai_tanya") as tiruan:
            hasil = services.terjemahkan_teks("war soren", "bi", "id", "auto")
        tiruan.assert_not_called()
        self.assertEqual(hasil["teks"], "air tanah")
        self.assertEqual(hasil["provider_dipakai"], "kamus")
        self.assertFalse(hasil["ai_dipakai"])
        self.assertEqual(len(hasil["terpakai_kamus"]), 2)

    def test_biak_ke_semua_bahasa_target_dari_kamus(self):
        for target, diharapkan in (("id", "air"), ("en", "water"), ("nl", "water"),
                                   ("zh", "水"), ("ja", "水")):
            hasil = services.terjemahkan_teks("war", "bi", target, "auto")
            self.assertEqual(hasil["teks"], diharapkan)
            self.assertEqual(hasil["provider_dipakai"], "kamus")

    def test_indonesia_ke_biak_dengan_kamus(self):
        self.assertEqual(services.terjemahkan_teks("air", "id", "bi")["teks"], "war")
        self.assertEqual(services.terjemahkan_teks("tanah", "id", "bi")["teks"], "soren")

    def test_kata_di_luar_kamus_fallback_ke_ai_mata_kamasan(self):
        with patch.object(services.ai, "status_lokal",
                          return_value={"aktif": True, "model": ["m"]}), \
                patch.object(services.ai, "status_deepseek",
                             return_value={"aktif": False, "model": ""}), \
                patch.object(services.ai, "ai_tanya",
                             return_value={"ok": True, "jawaban": "Allah menciptakan burung.",
                                           "model": "m"}) as tiruan:
            hasil = services.terjemahkan_teks("Allah Ifrur manan", "bi", "id", "auto")
        prompt = tiruan.call_args.args[0]
        self.assertIn("Terjemahkan bagian berikut dari Biak ke Indonesia, "
                      "pertahankan istilah hukum/adat.", prompt)
        self.assertIn("MATA KAMASAN", prompt)
        self.assertIn("Ifrur -> menciptakan", prompt)
        self.assertEqual(hasil["teks"], "Allah menciptakan burung.")
        self.assertEqual(hasil["provider_dipakai"], "kamus+ollama")
        self.assertTrue(hasil["ai_dipakai"])
        self.assertIn("manan", hasil["kata_di_luar_kamus"])

    def test_ai_tidak_aktif_memakai_kamus_sebagian_dengan_peringatan(self):
        with patch.object(services.ai, "status_lokal",
                          return_value={"aktif": False, "model": []}), \
                patch.object(services.ai, "status_deepseek",
                             return_value={"aktif": False, "model": ""}), \
                patch.object(services.ai, "kunci_deepseek", return_value=""), \
                patch.object(services.ai, "ai_tanya") as tiruan:
            hasil = services.terjemahkan_teks("Allah Ifrur manan", "bi", "id", "auto")
        tiruan.assert_not_called()
        self.assertIn("menciptakan", hasil["teks"])
        self.assertEqual(hasil["provider_dipakai"], "kamus (sebagian)")
        self.assertTrue(hasil["peringatan"])
        self.assertIn("PERINGATAN", hasil["catatan"])
        self.assertIn(PESAN_AI_TIDAK_AKTIF, hasil["catatan"])

    # ---- Kasus utama bug: Indonesia -> Inggris ----
    def test_indonesia_ke_inggris_ai_mock_sukses_menghasilkan_inggris(self):
        teks = "Masyarakat adat menolak izin tambang di tanah ulayat."
        inggris = "Indigenous communities reject the mining permit on customary land."
        with patch.object(services.ai, "status_lokal",
                          return_value={"aktif": False, "model": []}), \
                patch.object(services.ai, "status_deepseek",
                             return_value={"aktif": True, "model": "deepseek-chat",
                                           "sumber": "uji"}), \
                patch.object(services.ai, "kunci_deepseek", return_value="dummy"), \
                patch.object(services.ai, "ai_tanya",
                             return_value={"ok": True, "jawaban": inggris,
                                           "model": "deepseek-chat"}) as tiruan:
            hasil = services.terjemahkan_teks(teks, "id", "en", "auto")
        self.assertEqual(hasil["teks"], inggris)
        self.assertNotEqual(hasil["teks"], teks)
        self.assertEqual(hasil["provider_dipakai"], "deepseek")
        prompt = tiruan.call_args.args[0]
        self.assertIn("Terjemahkan bagian berikut dari Indonesia ke Inggris, "
                      "pertahankan istilah hukum/adat.", prompt)
        self.assertEqual(tiruan.call_args.kwargs["provider"], "deepseek")

    def test_indonesia_ke_inggris_ai_nonaktif_error_jelas_bukan_teks_asli(self):
        teks = "Masyarakat adat menolak izin tambang di tanah ulayat."
        with patch.object(services.ai, "status_lokal",
                          return_value={"aktif": False, "model": []}), \
                patch.object(services.ai, "status_deepseek",
                             return_value={"aktif": False, "model": ""}), \
                patch.object(services.ai, "kunci_deepseek", return_value=""), \
                patch.object(services.ai, "ai_tanya") as tiruan:
            with self.assertRaises(services.TerjemahError) as konteks:
                services.terjemahkan_teks(teks, "id", "en", "auto")
        pesan = str(konteks.exception)
        self.assertIn(PESAN_AI_TIDAK_AKTIF, pesan)
        self.assertIn("kunci API tidak terbaca", pesan)
        tiruan.assert_not_called()

    def test_ai_mengembalikan_teks_sama_dianggap_gagal(self):
        teks = "Masyarakat adat menolak izin tambang di tanah ulayat."
        with patch.object(services.ai, "status_lokal",
                          return_value={"aktif": True, "model": ["m"]}), \
                patch.object(services.ai, "status_deepseek",
                             return_value={"aktif": False, "model": ""}), \
                patch.object(services.ai, "ai_tanya",
                             return_value={"ok": True, "jawaban": teks, "model": "m"}):
            with self.assertRaises(services.TerjemahError) as konteks:
                services.terjemahkan_teks(teks, "id", "en", "auto")
        self.assertIn(PESAN_AI_TIDAK_AKTIF, str(konteks.exception))
        self.assertIn("sama dengan sumber", str(konteks.exception))

    def test_non_biak_memakai_ai_dan_prompt_sesuai(self):
        with patch.object(services.ai, "status_lokal",
                          return_value={"aktif": True, "model": ["m"]}), \
                patch.object(services.ai, "status_deepseek",
                             return_value={"aktif": False, "model": ""}), \
                patch.object(services.ai, "ai_tanya",
                             return_value={"ok": True, "jawaban": "Pengadilan menolak izin.",
                                           "model": "m"}) as tiruan:
            hasil = services.terjemahkan_teks("The court rejected the permit.", "en", "id")
        prompt = tiruan.call_args.args[0]
        self.assertIn("Terjemahkan bagian berikut dari Inggris ke Indonesia, "
                      "pertahankan istilah hukum/adat.", prompt)
        self.assertEqual(hasil["teks"], "Pengadilan menolak izin.")
        self.assertEqual(hasil["provider_dipakai"], "ollama")
        self.assertEqual(tiruan.call_args.kwargs["provider"], "lokal")

    def test_non_biak_tanpa_ai_menolak_dengan_pesan_jelas(self):
        with patch.object(services.ai, "status_lokal",
                          return_value={"aktif": False, "model": []}), \
                patch.object(services.ai, "status_deepseek",
                             return_value={"aktif": False, "model": ""}), \
                patch.object(services.ai, "kunci_deepseek", return_value=""):
            with self.assertRaises(services.TerjemahError) as konteks:
                services.terjemahkan_teks("The court rejected the permit.", "en", "id")
        self.assertIn(PESAN_AI_TIDAK_AKTIF, str(konteks.exception))

    def test_status_ai_tidak_membocorkan_nilai_kunci(self):
        with patch.object(services.ai, "status_lokal",
                          return_value={"aktif": False, "model": []}), \
                patch.object(services.ai, "status_deepseek",
                             return_value={"aktif": True, "model": "deepseek-chat",
                                           "sumber": "settings"}), \
                patch.object(services.ai, "kunci_deepseek", return_value="RAHASIA-SEKALI"):
            st = services.status_ai()
        self.assertTrue(st["deepseek_kunci_terbaca"])
        self.assertEqual(st["provider_otomatis"], "deepseek")
        self.assertNotIn("RAHASIA-SEKALI", str(st))


class CakupanDanPromptBiakTest(TestCase):
    def test_cakupan_kamus_menghitung_persentase_dan_daftar(self):
        c = services.cek_cakupan_kamus("war soren manan", "bi", "id")
        self.assertEqual(c["total_kata"], 3)
        self.assertEqual(c["kata_ditemukan"], 2)
        self.assertEqual(c["kata_fallback_ai"], 1)
        self.assertAlmostEqual(c["persen_kamus"], 66.67, places=2)
        self.assertAlmostEqual(c["persen_fallback_ai"], 33.33, places=2)
        self.assertEqual(c["tidak_ditemukan"], ["manan"])
        self.assertEqual(c["daftar_tidak_ditemukan"], ["manan"])
        self.assertTrue(c["memakai_kamus"])

    def test_cakupan_daftar_maksimal_20_kata(self):
        from itertools import islice, product
        import string

        kata = ["".join(t) for t in islice(product(string.ascii_lowercase, repeat=3), 25)]
        c = services.cek_cakupan_kamus(" ".join(kata), "bi", "id")
        self.assertEqual(c["total_kata"], 25)
        self.assertEqual(c["kata_ditemukan"], 0)
        self.assertEqual(len(c["tidak_ditemukan"]), 20)

    def test_cakupan_non_biak_tidak_memakai_kamus(self):
        c = services.cek_cakupan_kamus("Masyarakat adat menolak izin tambang.", "id", "en")
        self.assertFalse(c["memakai_kamus"])
        self.assertEqual(c["persen_kamus"], 0.0)
        self.assertEqual(c["persen_fallback_ai"], 100.0)
        self.assertEqual(c["tidak_ditemukan"], [])

    def test_prompt_biak_memuat_instruksi_tidak_mengarang_dan_korpus(self):
        p = services._prompt_terjemah(
            "Allah Ifrur manan", "Biak", "Indonesia",
            sumber_kode="bi", target_kode="id")
        self.assertIn(services.INSTRUKSI_TIDAK_MENGARANG, p)
        self.assertIn("Jika kata Biak tidak ada di kamus, JANGAN mengarang. "
                      "Tandai dengan [tidak ditemukan] dan jelaskan.", p)
        self.assertIn("KEJADIAN 1-4", p)
        self.assertIn("Kejadian 1-4", p)
        self.assertIn("- Allah:", p)

    def test_prompt_indonesia_ke_biak_meminta_perkiraan(self):
        p = services._prompt_terjemah(
            "Masyarakat adat menolak izin.", "Indonesia", "Biak",
            sumber_kode="id", target_kode="bi")
        self.assertIn(services.INSTRUKSI_TIDAK_MENGARANG, p)
        self.assertIn("[perkiraan]", p)
        self.assertIn("Kamus Biak lebih dulu", p)
        self.assertIn("KEJADIAN 1-4", p)

    def test_fallback_ai_mengembalikan_tidak_ditemukan_dihormati(self):
        jawaban = ("Allah menciptakan [tidak ditemukan] — kata 'manan' tidak ada "
                   "di kamus.")
        with patch.object(services.ai, "status_lokal",
                          return_value={"aktif": True, "model": ["m"]}), \
                patch.object(services.ai, "status_deepseek",
                             return_value={"aktif": False, "model": ""}), \
                patch.object(services.ai, "ai_tanya",
                             return_value={"ok": True, "jawaban": jawaban,
                                           "model": "m"}) as tiruan:
            hasil = services.terjemahkan_teks("Allah Ifrur manan", "bi", "id", "auto")
        prompt = tiruan.call_args.args[0]
        self.assertIn(services.INSTRUKSI_TIDAK_MENGARANG, prompt)
        self.assertEqual(hasil["teks"], jawaban)
        self.assertIn("[tidak ditemukan]", hasil["teks"])
        self.assertNotIn("burung", hasil["teks"])

    def test_fallback_indonesia_ke_biak_tanda_perkiraan(self):
        jawaban = "Allah [perkiraan] [perkiraan]"
        with patch.object(services.ai, "status_lokal",
                          return_value={"aktif": True, "model": ["m"]}), \
                patch.object(services.ai, "status_deepseek",
                             return_value={"aktif": False, "model": ""}), \
                patch.object(services.ai, "ai_tanya",
                             return_value={"ok": True, "jawaban": jawaban,
                                           "model": "m"}) as tiruan:
            hasil = services.terjemahkan_teks("Allah dan manusia", "id", "bi", "auto")
        prompt = tiruan.call_args.args[0]
        self.assertIn("[perkiraan]", prompt)
        self.assertIn("Kamus Biak lebih dulu", prompt)
        self.assertEqual(hasil["teks"], jawaban)
        self.assertIn("[perkiraan]", hasil["teks"])


class HalamanTerjemahTest(TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.override = override_settings(TERJEMAH_MEDIA_ROOT=self.tmp.name)
        self.override.enable()
        self.user = get_user_model().objects.create_user(
            username="penulis_terjemah", password="rahasia123")
        UserProfile.objects.create(user=self.user, role="penulis")
        self.client.force_login(self.user)

        # Default test: kedua mesin AI tidak aktif (mencegah panggilan jaringan nyata).
        for target, nilai in (
            ("status_lokal", {"aktif": False, "model": []}),
            ("status_deepseek", {"aktif": False, "model": "", "sumber": ""}),
            ("kunci_deepseek", ""),
        ):
            p = patch.object(services.ai, target, return_value=nilai)
            p.start()
            self.addCleanup(p.stop)

    def tearDown(self):
        self.override.disable()
        self.tmp.cleanup()

    def _folder_kosong(self) -> bool:
        root = Path(self.tmp.name)
        return not root.exists() or not any(root.iterdir())

    def test_wajib_login(self):
        self.client.logout()
        respons = self.client.get(URL)
        self.assertEqual(respons.status_code, 302)
        self.assertIn("/masuk/", respons["Location"])

    def test_halaman_tampil_dan_menu(self):
        respons = self.client.get(URL)
        self.assertEqual(respons.status_code, 200)
        self.assertContains(respons, "Terjemah Dokumen")
        self.assertContains(respons, "Unggah dokumen")
        self.assertContains(respons, "Status mesin AI")
        self.assertContains(respons, "DeepSeek")
        self.assertContains(respons, "Ollama")
        self.assertContains(respons, "Bahasa sumber")
        self.assertContains(respons, "Bahasa target")
        self.assertContains(respons, "Deteksi otomatis")
        self.assertContains(respons, "Terjemahan otomatis—periksa ulang istilah hukum/adat "
                                     "sebelum digunakan resmi.")

    def test_halaman_menampilkan_status_ai_aktif_dan_kunci_terbaca(self):
        with patch.object(services.ai, "status_deepseek",
                          return_value={"aktif": True, "model": "deepseek-chat",
                                        "sumber": "halaman pengaturan"}), \
                patch.object(services.ai, "kunci_deepseek", return_value="dummy"):
            respons = self.client.get(URL)
        self.assertContains(respons, "terbaca")
        self.assertContains(respons, "deepseek-chat")
        self.assertContains(respons, "halaman pengaturan")
        # Token tidak boleh muncul di HTML.
        self.assertNotContains(respons, "dummy")

    def test_unggah_docx_biak_ke_indonesia_alur_lengkap(self):
        docx = buat_docx_bytes("war soren")
        berkas = SimpleUploadedFile("biak.docx", docx, content_type=MIME_DOCX)
        respons = self.client.post(URL, {
            "berkas": berkas, "bahasa_sumber": "bi",
            "bahasa_target": "id", "provider": "auto",
        })
        self.assertEqual(respons.status_code, 302)
        rec = RiwayatTerjemahan.objects.get()
        self.assertEqual(rec.owner, self.user)
        self.assertEqual(rec.bahasa_sumber, "bi")
        self.assertEqual(rec.bahasa_target, "id")
        self.assertEqual(rec.provider, "kamus")
        self.assertIn("air tanah", rec.teks_hasil)

        folder = Path(self.tmp.name) / rec.folder
        self.assertTrue((folder / rec.berkas_asli).is_file())
        self.assertTrue((folder / "hasil.txt").is_file())
        self.assertTrue((folder / "hasil.docx").is_file())

        detail = self.client.get(f"{URL}{rec.pk}/")
        self.assertEqual(detail.status_code, 200)
        self.assertContains(detail, "air tanah")
        self.assertContains(detail, "Kamus Biak")
        self.assertContains(detail, "Cek Cakupan Kamus")
        self.assertContains(detail, "100.0")
        self.assertContains(detail, "Terjemahan otomatis—periksa ulang")
        self.assertNotContains(detail, "Peringatan:")

        txt = self.client.get(f"{URL}{rec.pk}/unduh/txt/")
        self.assertEqual(txt.status_code, 200)
        self.assertIn("text/plain", txt["Content-Type"])
        self.assertIn("air tanah", txt.content.decode("utf-8"))

        doc = self.client.get(f"{URL}{rec.pk}/unduh/docx/")
        self.assertEqual(doc.status_code, 200)
        self.assertIn("wordprocessingml", doc["Content-Type"])
        self.assertTrue(doc.content.startswith(b"PK"))

        pdf = self.client.get(f"{URL}{rec.pk}/unduh/pdf/")
        self.assertEqual(pdf.status_code, 200)
        self.assertEqual(pdf["Content-Type"], "application/pdf")
        self.assertTrue(pdf.content.startswith(b"%PDF"))

        asli = self.client.get(f"{URL}{rec.pk}/asli/")
        self.assertEqual(asli.status_code, 200)
        self.assertEqual(asli.content, docx)

    def test_cakupan_kamus_tampil_di_halaman_detail(self):
        docx = buat_docx_bytes("war soren manan")
        berkas = SimpleUploadedFile("cakupan.docx", docx, content_type=MIME_DOCX)
        respons = self.client.post(URL, {
            "berkas": berkas, "bahasa_sumber": "bi",
            "bahasa_target": "id", "provider": "auto",
        })
        self.assertEqual(respons.status_code, 302)
        rec = RiwayatTerjemahan.objects.get()
        self.assertEqual(rec.provider, "kamus (sebagian)")
        detail = self.client.get(f"{URL}{rec.pk}/")
        self.assertContains(detail, "Cek Cakupan Kamus")
        self.assertContains(detail, "66.67")
        self.assertContains(detail, "33.33")
        self.assertContains(detail, "manan")
        self.assertContains(detail, "Peringatan:")

    def test_deteksi_otomatis_biak_di_unggahan(self):
        docx = buat_docx_bytes("Allah Ifrur supswan")
        berkas = SimpleUploadedFile("kejadian.docx", docx, content_type=MIME_DOCX)
        respons = self.client.post(URL, {
            "berkas": berkas, "bahasa_sumber": "auto",
            "bahasa_target": "en", "provider": "auto",
        })
        self.assertEqual(respons.status_code, 302)
        rec = RiwayatTerjemahan.objects.get()
        self.assertEqual(rec.bahasa_sumber, "auto")
        self.assertEqual(rec.bahasa_sumber_terdeteksi, "bi")
        self.assertEqual(rec.label_sumber(), "Deteksi otomatis (Biak)")
        self.assertIn("God", rec.teks_hasil)
        detail = self.client.get(f"{URL}{rec.pk}/")
        self.assertContains(detail, "Deteksi otomatis (Biak)")

    def test_unggah_indonesia_ke_inggris_ai_mock_sukses(self):
        docx = buat_docx_bytes("Masyarakat adat menolak izin tambang di tanah ulayat.")
        berkas = SimpleUploadedFile("indonesia.docx", docx, content_type=MIME_DOCX)
        inggris = "Indigenous communities reject the mining permit on customary land."
        with patch.object(services.ai, "status_deepseek",
                          return_value={"aktif": True, "model": "deepseek-chat",
                                        "sumber": "uji"}), \
                patch.object(services.ai, "kunci_deepseek", return_value="dummy"), \
                patch.object(services.ai, "ai_tanya",
                             return_value={"ok": True, "jawaban": inggris,
                                           "model": "deepseek-chat"}):
            respons = self.client.post(URL, {
                "berkas": berkas, "bahasa_sumber": "id",
                "bahasa_target": "en", "provider": "auto",
            })
        self.assertEqual(respons.status_code, 302)
        rec = RiwayatTerjemahan.objects.get()
        self.assertEqual(rec.provider, "deepseek")
        self.assertEqual(rec.teks_hasil, inggris)
        self.assertNotEqual(rec.teks_hasil, rec.teks_asli)
        detail = self.client.get(f"{URL}{rec.pk}/")
        self.assertContains(detail, "AI Online (DeepSeek)")
        self.assertContains(detail, "Indigenous communities reject the mining permit")

    def test_unggah_indonesia_ke_inggris_ai_nonaktif_error_tanpa_file_palsu(self):
        docx = buat_docx_bytes("Masyarakat adat menolak izin tambang di tanah ulayat.")
        berkas = SimpleUploadedFile("indonesia.docx", docx, content_type=MIME_DOCX)
        with patch.object(services.ai, "ai_tanya") as tiruan:
            respons = self.client.post(URL, {
                "berkas": berkas, "bahasa_sumber": "id",
                "bahasa_target": "en", "provider": "auto",
            })
        self.assertEqual(respons.status_code, 200)
        self.assertContains(respons, PESAN_AI_TIDAK_AKTIF)
        self.assertNotContains(respons, "Masyarakat adat menolak izin tambang di tanah ulayat.</pre>")
        tiruan.assert_not_called()
        self.assertEqual(RiwayatTerjemahan.objects.count(), 0)
        self.assertTrue(self._folder_kosong())

    def test_unggah_sumber_sama_tampil_pesan_sama_tanpa_file(self):
        docx = buat_docx_bytes("Masyarakat adat menolak izin tambang.")
        berkas = SimpleUploadedFile("sama.docx", docx, content_type=MIME_DOCX)
        respons = self.client.post(URL, {
            "berkas": berkas, "bahasa_sumber": "id",
            "bahasa_target": "id", "provider": "auto",
        })
        self.assertEqual(respons.status_code, 200)
        self.assertContains(respons, "bahasa sumber dan target sama")
        self.assertEqual(RiwayatTerjemahan.objects.count(), 0)
        self.assertTrue(self._folder_kosong())

    def test_detail_menampilkan_provider_dan_peringatan_kamus_sebagian(self):
        rec = RiwayatTerjemahan.objects.create(
            owner=self.user, judul="Sebagian", nama_file="biak.docx",
            bahasa_sumber="bi", bahasa_target="id", provider="kamus (sebagian)",
            teks_asli="Allah Ifrur manan", teks_hasil="Allah menciptakan manan",
            catatan="PERINGATAN: hasil ini hanya padanan Kamus Biak sebagian; "
                    "AI Online/Lokal tidak aktif.",
        )
        detail = self.client.get(f"{URL}{rec.pk}/")
        self.assertEqual(detail.status_code, 200)
        self.assertContains(detail, "Peringatan:")
        self.assertContains(detail, "Kamus Biak sebagian")
        self.assertContains(detail, "kamus (sebagian)")

    def test_detail_menampilkan_provider_ai_online_dan_ai_lokal(self):
        for kode, label in (("deepseek", "AI Online (DeepSeek)"),
                            ("ollama", "AI Lokal (Ollama)"),
                            ("lokal", "AI Lokal (Ollama)")):
            rec = RiwayatTerjemahan.objects.create(
                owner=self.user, judul=f"Uji {kode}", nama_file="uji.docx",
                bahasa_sumber="id", bahasa_target="en", provider=kode,
                teks_asli="Masyarakat adat.", teks_hasil="Indigenous communities.",
            )
            detail = self.client.get(f"{URL}{rec.pk}/")
            self.assertContains(detail, label)
            self.assertContains(detail, kode)

    def test_unggah_non_biak_memakai_ai_lokal_mock(self):
        docx = buat_docx_bytes("The court rejected the permit.")
        berkas = SimpleUploadedFile("english.docx", docx, content_type=MIME_DOCX)
        with patch.object(services.ai, "status_lokal",
                          return_value={"aktif": True, "model": ["m"]}), \
                patch.object(services.ai, "ai_tanya",
                             return_value={"ok": True, "jawaban": "Pengadilan menolak izin.",
                                           "model": "m"}):
            respons = self.client.post(URL, {
                "berkas": berkas, "bahasa_sumber": "auto",
                "bahasa_target": "id", "provider": "auto",
            })
        self.assertEqual(respons.status_code, 302)
        rec = RiwayatTerjemahan.objects.get()
        self.assertEqual(rec.bahasa_sumber_terdeteksi, "en")
        self.assertEqual(rec.provider, "ollama")
        self.assertEqual(rec.teks_hasil, "Pengadilan menolak izin.")

    def test_tolak_format_tidak_didukung(self):
        berkas = SimpleUploadedFile("catatan.txt", b"halo dunia", content_type="text/plain")
        respons = self.client.post(URL, {
            "berkas": berkas, "bahasa_sumber": "id", "bahasa_target": "en",
        })
        self.assertEqual(respons.status_code, 200)
        self.assertContains(respons, "Format berkas harus .docx atau .pdf.")
        self.assertEqual(RiwayatTerjemahan.objects.count(), 0)

    def test_tolak_pdf_lebih_dari_20_halaman(self):
        pdf = buat_pdf_bytes("war", halaman=21)
        berkas = SimpleUploadedFile("tebal.pdf", pdf, content_type="application/pdf")
        respons = self.client.post(URL, {
            "berkas": berkas, "bahasa_sumber": "id", "bahasa_target": "en",
        })
        self.assertEqual(respons.status_code, 200)
        self.assertContains(respons, "maksimal 20 halaman")
        self.assertEqual(RiwayatTerjemahan.objects.count(), 0)

    def test_reviewer_tidak_boleh_mengunggah(self):
        reviewer = get_user_model().objects.create_user(
            username="reviewer_terjemah", password="rahasia123")
        UserProfile.objects.create(user=reviewer, role="reviewer")
        self.client.force_login(reviewer)
        self.assertEqual(self.client.get(URL).status_code, 200)
        berkas = SimpleUploadedFile("biak.docx", buat_docx_bytes("war"),
                                    content_type=MIME_DOCX)
        respons = self.client.post(URL, {
            "berkas": berkas, "bahasa_sumber": "bi", "bahasa_target": "id",
        })
        self.assertEqual(respons.status_code, 403)
        self.assertEqual(RiwayatTerjemahan.objects.count(), 0)

    def test_riwayat_milik_pengguna_lain_tidak_dapat_dibuka(self):
        lain = get_user_model().objects.create_user(username="orang_lain", password="x")
        rec = RiwayatTerjemahan.objects.create(
            owner=lain, judul="Rahasia", nama_file="rahasia.docx",
            bahasa_sumber="bi", bahasa_target="id", teks_hasil="air",
        )
        self.assertEqual(self.client.get(f"{URL}{rec.pk}/").status_code, 404)
        self.assertEqual(
            self.client.get(f"{URL}{rec.pk}/unduh/txt/").status_code, 404)
