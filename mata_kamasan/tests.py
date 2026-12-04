"""Tes MATA KAMASAN: persona AI, embedding lokal, memori kerja, dan halaman."""

from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings

from . import embedding, memori, persona

PATCH_AI = "mata_kamasan.persona._panggil_ai"
TANPA_EMBED = override_settings(MATA_EMBED=False)


class MesinTestCase(TestCase):
    def test_sistem_prompt_memuat_identitas_dan_larangan_mengarang(self):
        prompt = persona.sistem_prompt()
        self.assertIn("MATA KAMASAN", prompt)
        self.assertIn("JANGAN mengarang", prompt)
        self.assertIn("[IDENTITAS]", prompt)

    def test_korpus_membaca_sepuluh_berkas(self):
        daftar = persona.daftar_berkas()
        self.assertEqual(len(daftar), 10)
        self.assertTrue(all(b["ada"] for b in daftar))
        self.assertGreater(len(persona.korpus()), 10)

    def test_baca_berkas_menolak_path_luar(self):
        self.assertEqual(persona.baca_berkas("../../manage.py"), "")
        self.assertTrue(persona.baca_berkas("SYSTEM_PROMPT_MATA_KAMASAN.txt"))

    def test_pilih_model_mengutamakan_yang_ringan(self):
        self.assertEqual(persona.pilih_model(["logic-big:latest", "qwen2.5:7b", "qwen2.5:3b"]),
                         "qwen2.5:3b")
        self.assertEqual(persona.pilih_model(["logic-big:latest", "qwen2.5:7b"]), "qwen2.5:7b")
        self.assertEqual(persona.pilih_model([]), "")


@TANPA_EMBED
class PencarianKataKunciTestCase(TestCase):
    def test_cari_menemukan_berkas_yang_tepat(self):
        hasil = persona.cari("gaya sitasi OSCOLA untuk artikel hukum")
        self.assertTrue(hasil)
        gabungan = " ".join(h["teks"] for h in hasil).lower()
        self.assertIn("oscola", gabungan)

    def test_cari_tidak_mengembalikan_duplikat(self):
        hasil = persona.cari("cover letter editor jurnal", batas=4)
        sidik = [h["teks"][:90] for h in hasil]
        self.assertEqual(len(sidik), len(set(sidik)))

    def test_susun_prompt_memuat_konteks_dan_pertanyaan(self):
        konteks = persona.cari("cover letter editor jurnal", batas=2)
        prompt = persona.susun_prompt("Buat cover letter", konteks,
                                      [{"tanya": "halo", "jawab": "hai"}])
        for penanda in ("[KONTEKS]", "[PERTANYAAN]", "[RIWAYAT SINGKAT]", "Rujukan konstitusi"):
            self.assertIn(penanda, prompt)


class EmbeddingTestCase(TestCase):
    def test_model_embed_dipilih_dari_daftar(self):
        with patch("mata_kamasan.embedding._tags",
                   return_value=["qwen2.5:3b", "nomic-embed-text:latest"]):
            self.assertEqual(embedding.model_embed(paksa=True), "nomic-embed-text:latest")

    def test_model_embed_kosong_bila_tidak_ada(self):
        with patch("mata_kamasan.embedding._tags", return_value=["qwen2.5:3b", "logic:latest"]):
            self.assertEqual(embedding.model_embed(paksa=True), "")

    def test_kosinus(self):
        self.assertAlmostEqual(embedding.kosinus([1, 0], [1, 0]), 1.0)
        self.assertAlmostEqual(embedding.kosinus([1, 0], [0, 1]), 0.0)
        self.assertEqual(embedding.kosinus([], [1]), 0.0)

    def test_vektor_kosong_tanpa_model(self):
        with patch("mata_kamasan.embedding.model_embed", return_value=""):
            self.assertEqual(embedding.vektor_banyak(["a", "b"]), [])

    def test_pencarian_hibrida_memakai_embedding(self):
        """Pertanyaan dengan sinonim tetap menemukan bagian yang tepat lewat embedding."""

        def vektor_tiruan(teks, model=""):
            daftar = teks if isinstance(teks, list) else [teks]
            hasil = []
            for t in daftar:
                rendah = t.lower()
                if "pengutipan" in rendah or "gaya sitasi" in rendah:
                    hasil.append([1.0, 0.0, 0.0])
                elif "blind" in rendah:
                    hasil.append([0.0, 1.0, 0.0])
                else:
                    hasil.append([0.0, 0.0, 1.0])
            return hasil

        with patch("mata_kamasan.embedding.model_embed", return_value="nomic-embed-text"), \
                patch("mata_kamasan.embedding.vektor_banyak_bercache", side_effect=vektor_tiruan), \
                patch("mata_kamasan.embedding.vektor",
                      side_effect=lambda t, model="": [1.0, 0.0, 0.0]):
            persona._vektor_cache.update({"sidik": "", "model": "", "vektor": []})
            hasil = persona.cari("aturan pengutipan naskah ilmiah")
        self.assertTrue(hasil)
        self.assertIn("sitasi", hasil[0]["teks"].lower())


class MemoriTestCase(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username="dosen_memori", password="x")

    def test_awal_kosong(self):
        data = memori.ambil(self.user)
        self.assertEqual(data["profil"]["judul"], "")
        self.assertFalse(memori.terisi(data))

    def test_simpan_dan_baca_profil(self):
        memori.set_profil(self.user, {"judul": "Hak Ulayat Papua", "jurnal": "JLP",
                                      "tahap": "menunggu review"})
        data = memori.ambil(self.user)
        self.assertEqual(data["profil"]["judul"], "Hak Ulayat Papua")
        self.assertEqual(data["profil"]["tahap"], "menunggu review")
        self.assertTrue(memori.terisi(data))

    def test_catat_giliran_membatasi_lima(self):
        for i in range(7):
            memori.catat(self.user, f"tanya {i}", f"jawab {i}")
        data = memori.ambil(self.user)
        self.assertEqual(len(data["giliran"]), 5)
        self.assertEqual(data["giliran"][0]["tanya"], "tanya 6")

    def test_blok_prompt_memuat_identitas_naskah(self):
        memori.set_profil(self.user, {"judul": "Hak Ulayat Papua", "tahap": "revisi mayor"})
        teks = memori.blok(memori.ambil(self.user))
        self.assertIn("[MEMORI KERJA]", teks)
        self.assertIn("Hak Ulayat Papua", teks)
        self.assertIn("revisi mayor", teks)

    def test_blok_kosong_bila_tidak_ada_memori(self):
        self.assertEqual(memori.blok(memori.ambil(self.user)), "")

    def test_hapus(self):
        memori.set_profil(self.user, {"judul": "X"})
        memori.hapus(self.user)
        self.assertFalse(memori.terisi(memori.ambil(self.user)))

    def test_memori_ikut_masuk_prompt(self):
        memori.set_profil(self.user, {"judul": "Naskah Uji Memori"})
        prompt = persona.susun_prompt("Lanjutkan abstrak", [], memori=memori.ambil(self.user))
        self.assertIn("[MEMORI KERJA]", prompt)
        self.assertIn("Naskah Uji Memori", prompt)


@override_settings(MATA_EMBED=False)
class TanyaTestCase(TestCase):
    def test_tanya_memanggil_ai_dengan_persona(self):
        with patch(PATCH_AI, return_value={"ok": True, "jawaban": "Draf siap.",
                                           "model": "qwen2.5:3b"}) as tiruan:
            hasil = persona.tanya("Susun cover letter untuk jurnal Scopus")
        self.assertTrue(hasil["ok"])
        self.assertIn("JANGAN mengarang", tiruan.call_args.args[0])

    def test_tanya_meneruskan_model_dan_provider(self):
        with patch(PATCH_AI, return_value={"ok": True, "jawaban": "x", "model": "m"}) as tiruan:
            persona.tanya("uji", provider="lokal", model="qwen2.5:7b")
        self.assertEqual(tiruan.call_args.args[1], "lokal")
        self.assertEqual(tiruan.call_args.args[2], "qwen2.5:7b")

    def test_tanya_saat_ai_mati_memberi_petunjuk(self):
        with patch(PATCH_AI, return_value={"ok": False, "pesan": "Ollama belum aktif di x."}):
            hasil = persona.tanya("Susun cover letter")
        self.assertFalse(hasil["ok"])
        self.assertIn("ollama pull", hasil["pesan"])

    def test_tanya_menolak_pertanyaan_terlalu_pendek(self):
        self.assertFalse(persona.tanya("hi")["ok"])


@override_settings(MATA_EMBED=False)
class HalamanTestCase(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username="dosen_uji", password="rahasia123")
        self.client.force_login(self.user)

    def test_wajib_login(self):
        self.client.logout()
        respons = self.client.get("/mata/")
        self.assertEqual(respons.status_code, 302)
        self.assertIn("/masuk/", respons["Location"])

    def test_index_tampil(self):
        respons = self.client.get("/mata/")
        self.assertEqual(respons.status_code, 200)
        self.assertContains(respons, "MATA KAMASAN")
        self.assertContains(respons, "Mesin AI lokal")
        self.assertContains(respons, "Naskah yang sedang dikerjakan")

    def test_simpan_memori_lewat_halaman(self):
        respons = self.client.post("/mata/memori/", {
            "judul": "Hak Ulayat Papua", "jurnal": "JLP", "tahap": "revisi mayor"})
        self.assertEqual(respons.status_code, 302)
        self.assertIn("Hak Ulayat Papua", memori.ambil(self.user)["profil"]["judul"])
        self.assertContains(self.client.get("/mata/"), "Hak Ulayat Papua")

    def test_hapus_memori_lewat_halaman(self):
        memori.set_profil(self.user, {"judul": "X"})
        self.client.post("/mata/memori/hapus/")
        self.assertFalse(memori.terisi(memori.ambil(self.user)))

    def test_tanya_membawa_memori_dan_menyimpan_giliran(self):
        memori.set_profil(self.user, {"judul": "Naskah Memori"})
        with patch("mata_kamasan.views.persona.tanya",
                   return_value={"ok": True, "jawaban": "Baik.", "model": "m",
                                 "provider": "lokal", "rujukan": []}) as tiruan:
            self.client.post("/mata/tanya/", {"pertanyaan": "Lanjutkan abstrak"})
        self.assertEqual(tiruan.call_args.kwargs["memori"]["profil"]["judul"], "Naskah Memori")
        self.assertEqual(len(self.client.session["mata_chat"]), 1)
        self.assertEqual(len(memori.ambil(self.user)["giliran"]), 1)

    def test_tanya_kosong_ditolak(self):
        self.client.post("/mata/tanya/", {"pertanyaan": "  "})
        self.assertNotIn("mata_chat", self.client.session)

    def test_tanya_saat_ai_mati_tidak_menyimpan(self):
        with patch(PATCH_AI, return_value={"ok": False, "pesan": "Ollama belum aktif."}):
            respons = self.client.post("/mata/tanya/", {"pertanyaan": "Uji"}, follow=True)
        self.assertContains(respons, "Ollama")
        self.assertNotIn("mata_chat", self.client.session)

    def test_provider_aneh_jatuh_ke_lokal(self):
        with patch(PATCH_AI, return_value={"ok": True, "jawaban": "x", "model": "m"}) as tiruan:
            self.client.post("/mata/tanya/", {"pertanyaan": "Uji provider", "provider": "entah"})
        self.assertEqual(tiruan.call_args.args[1], "lokal")

    def test_reset_membersihkan_percakapan(self):
        self.client.session["mata_chat"] = [{"tanya": "a", "jawab": "b"}]
        self.client.session.save()
        self.client.get("/mata/reset/")
        self.assertNotIn("mata_chat", self.client.session)

    def test_berkas_konstitusi_dan_whitelist(self):
        self.assertEqual(self.client.get("/mata/berkas/SYSTEM_PROMPT_MATA_KAMASAN.txt/").status_code,
                         200)
        self.assertEqual(self.client.get("/mata/berkas/tidak_ada.md/").status_code, 404)

    def test_status_json(self):
        data = self.client.get("/mata/status/").json()
        for kunci in ("lokal", "model_disarankan", "embedding", "rag", "berkas"):
            self.assertIn(kunci, data)
        self.assertEqual(data["berkas"], 10)
