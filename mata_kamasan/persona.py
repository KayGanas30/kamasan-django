"""Persona MATA KAMASAN: kecerdasan akademik lokal Kamasan Studio.

Modul ini menjadikan dokumen konstitusi (SYSTEM_PROMPT, fondasi, tata kelola,
panduan publikasi, dan template submission) sebagai "otak" AI lokal:

1. dokumen dimuat dari folder ``data/`` dan dipotong menjadi bagian kecil;
2. pertanyaan pengguna dicocokkan ke bagian yang relevan (pencarian kata kunci);
3. potongan terbaik + persona dikirim ke model lokal (Ollama) lewat
   ``studio.services.ai`` - atau DeepSeek bila pengguna memilih dan kuncinya ada.

Tidak ada data yang dikarang: bila konteks tidak memuat jawabannya, model
diinstruksikan mengatakannya dan menandai bagian yang perlu dilengkapi ``[...]``.
"""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

from django.conf import settings

from studio.services import ai as ai_studio
from studio.services import cerdas

from . import embedding, memori as memori_mod

try:  # modul kamus opsional; MATA KAMASAN tetap jalan bila tabel belum siap
    from kamus_biak import services as kamus_biak
except Exception:  # pragma: no cover
    kamus_biak = None

DATA_DIR = Path(__file__).resolve().parent / "data"

_vektor_cache: dict = {"sidik": "", "model": "", "vektor": []}

KONSTITUSI = [
    ("SYSTEM_PROMPT_MATA_KAMASAN.txt", "Identitas & 4 Tugas Utama"),
    ("01_Fondasi_FH_Uncen_dan_Visi_Papua.md", "Fondasi & Visi Papua"),
    ("02_Tata_Kelola_dan_Tupoksi_Akademik.md", "Tata Kelola & Tupoksi"),
    ("03_Infrastruktur_Terdistribusi_dan_Keamanan_Data.md", "Infrastruktur & Keamanan Data"),
    ("04_Panduan_Publikasi_Jurnal_Dunia_Dosen.md", "Panduan Publikasi Dunia"),
    ("05_Template_Dokumen_Submission_Dosen.md", "Master 3 Template Submission"),
    ("Template_Cover_Letter.md", "Cover Letter to Editor-in-Chief"),
    ("Template_Title_Page_Double_Blind.md", "Title Page (Double-Blind)"),
    ("Template_Response_to_Reviewers.md", "Response to Reviewers"),
    ("PROTOKOL_OPERASIONAL.md", "Protokol Operasional"),
]

CONTOH = [
    "Susun cover letter untuk jurnal Scopus Q2 bidang hukum adat Papua.",
    "Naskah saya ditolak dengan komentar 'metode tidak jelas'. Apa yang harus saya perbaiki?",
    "Buat kerangka IMRaD untuk penelitian tata kelola dana otsus di Nabire.",
    "Jelaskan perbedaan OJS, Editorial Manager, dan ScholarOne saat submit.",
    "Gaya sitasi apa yang dipakai jurnal hukum internasional, dan bagaimana contohnya?",
]

ATURAN = """ATURAN WAJIB:
1. Jawab dalam bahasa Indonesia akademik: lugas, sistematis, solutif. Bila pengguna meminta
   bagian berbahasa Inggris (mis. cover letter), tulis dalam bahasa Inggris yang baku.
2. Jawab HANYA berdasarkan KONTEKS. Bila konteks menyebut aturan tertentu (mis. gaya sitasi
   hukum: OSCOLA, Bluebook, Chicago), ikuti konteks itu - jangan diganti dengan pengetahuan
   umum yang bertentangan.
3. Bila konteks tidak memuat jawabannya, katakan terus terang "tidak ada dalam berkas
   konstitusi" lalu tandai bagian yang perlu dilengkapi dengan [...].
4. JANGAN mengarang data, temuan, sitasi, DOI, nomor kontrak, atau nomor persetujuan etik.
5. Bila diminta dokumen, langsung berikan draf siap pakai (surat, kerangka, tabel, daftar
   periksa), bukan sekadar saran.
6. Ringkas: maksimal 250 kata kecuali pengguna meminta dokumen panjang.
7. Akhiri dengan baris "Rujukan konstitusi: <nama berkas>" bila memakai konteks.
8. Bila blok [KAMUS BAHASA BIAK] tersedia, pakai definisi dari kamus aplikasi untuk
   istilah Biak yang ditanyakan dan tampilkan definisinya sebelum menjawab.
"""


# ------------------------------------------------------------------ korpus
def daftar_berkas() -> list[dict]:
    """Daftar berkas konstitusi beserta ketersediaannya di folder data."""
    hasil = []
    for nama, judul in KONSTITUSI:
        jalur = DATA_DIR / nama
        hasil.append({"nama": nama, "judul": judul, "ada": jalur.is_file(),
                      "ukuran": jalur.stat().st_size if jalur.is_file() else 0})
    return hasil


def baca_berkas(nama: str) -> str:
    """Baca satu berkas konstitusi (whitelist ketat, tanpa path traversal)."""
    aman = Path(nama).name
    if aman not in {n for n, _ in KONSTITUSI}:
        return ""
    jalur = DATA_DIR / aman
    if not jalur.is_file():
        return ""
    try:
        return jalur.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def jumlah_kamus() -> int:
    """Jumlah entri Kamus Bahasa Biak yang tersedia di database."""
    if kamus_biak is None:
        return 0
    try:
        return kamus_biak.jumlah_entri()
    except Exception:
        return 0


def definisi_kamus(pertanyaan: str) -> list[dict]:
    """Ambil definisi Kamus Biak untuk istilah Biak yang disebut pengguna."""
    if kamus_biak is None:
        return []
    try:
        return kamus_biak.cari_istilah(pertanyaan)
    except Exception:
        return []


def konteks_aktif() -> str:
    """Ringkasan konteks aktif yang ditampilkan di halaman MATA KAMASAN."""
    n_dokumen = len([b for b in daftar_berkas() if b["ada"]])
    return (f"Konteks aktif: {n_dokumen} dokumen konstitusi FH Uncen + "
            f"Kamus Biak ({jumlah_kamus()} entri)")


def _potong(teks: str, ukuran: int = 700, tumpang: int = 120) -> list[str]:
    return cerdas.potong(teks, ukuran=ukuran, tumpang=tumpang)


def _bagian(teks: str, maks: int = 900) -> list[str]:
    """Potong dokumen mengikuti judul Markdown agar konteks tetap utuh."""
    bagian, judul, buf = [], "", []
    for baris in (teks or "").splitlines():
        if re.match(r"^#{1,4}\s+", baris):
            if buf and "".join(buf).strip():
                bagian.append((judul, "\n".join(buf).strip()))
            judul = re.sub(r"^#{1,4}\s+", "", baris).strip()
            buf = []
        else:
            buf.append(baris)
    if buf and "".join(buf).strip():
        bagian.append((judul, "\n".join(buf).strip()))
    if not bagian:
        return _potong(teks, ukuran=maks)

    hasil = []
    for judul, isi in bagian:
        kepala = f"## {judul}\n" if judul else ""
        if len(isi) <= maks:
            hasil.append(kepala + isi)
            continue
        for potong in _potong(isi, ukuran=maks, tumpang=80):
            hasil.append(kepala + potong)
    return hasil


def korpus() -> list[dict]:
    """Potongan seluruh dokumen: [{berkas, judul, teks}]."""
    hasil = []
    for nama, judul in KONSTITUSI:
        teks = baca_berkas(nama)
        if not teks.strip():
            continue
        for bagian in _bagian(teks):
            hasil.append({"berkas": nama, "judul": judul, "teks": bagian})
    return hasil


def _vektor_korpus(bagian: list[dict]) -> list[list[float]]:
    """Embedding seluruh potongan korpus, di-cache selama isinya tidak berubah."""
    if not getattr(settings, "MATA_EMBED", True):
        return []
    model = embedding.model_embed()
    if not model or not bagian:
        return []
    sidik = hashlib.sha1("".join(b["teks"] for b in bagian).encode("utf-8", "replace")).hexdigest()
    if _vektor_cache["sidik"] == sidik and _vektor_cache["model"] == model:
        return _vektor_cache["vektor"]
    vektor = embedding.vektor_banyak_bercache([b["teks"] for b in bagian], model=model)
    if len(vektor) == len(bagian):
        _vektor_cache.update({"sidik": sidik, "model": model, "vektor": vektor})
        return vektor
    return []


def cari(pertanyaan: str, batas: int = 4, user=None) -> list[dict]:
    """Ambil bagian paling relevan: gabungan skor kata kunci dan embedding lokal.

    Skor kata kunci memakai IDF dan bobot judul; bila model embedding tersedia
    (mis. nomic-embed-text), skor kosinus ikut diperhitungkan. Tanpa model
    embedding, pencarian tetap berjalan dengan kata kunci saja.
    """
    import math

    kata = re.findall(r"\w{4,}", (pertanyaan or "").lower())[:8]
    if not kata:
        return []

    korpus_isi = [b for b in korpus() if b["berkas"] != "SYSTEM_PROMPT_MATA_KAMASAN.txt"]
    jumlah = max(len(korpus_isi), 1)
    df = {k: sum(1 for b in korpus_isi if k in b["teks"].lower()) for k in kata}

    skor_leksikal = []
    for bagian in korpus_isi:
        teks = bagian["teks"].lower()
        judul_bagian = (bagian["teks"].splitlines()[0] if bagian["teks"] else "").lower()
        skor = 0.0
        cocok = 0
        idf_kata = {}
        for k in kata:
            tf = teks.count(k)
            if not tf:
                continue
            cocok += 1
            idf = math.log((1 + jumlah) / (1 + df.get(k, 0))) + 1
            idf_kata[k] = idf
            skor += (1 + math.log(tf)) * idf
            if k in judul_bagian:
                skor += 3 * idf
        kunci_cocok = list(idf_kata)
        for i in range(len(kunci_cocok)):
            for j in range(i + 1, len(kunci_cocok)):
                skor += 2 * (idf_kata[kunci_cocok[i]] + idf_kata[kunci_cocok[j]])
        skor_leksikal.append(skor)

    # --- skor semantik (opsional) ---
    vektor_korpus = _vektor_korpus(korpus_isi)
    vektor_tanya = embedding.vektor(pertanyaan) if vektor_korpus else []
    skor_semantik = []
    if vektor_tanya and len(vektor_korpus) == len(korpus_isi):
        skor_semantik = [embedding.kosinus(vektor_tanya, v) for v in vektor_korpus]

    maks_leks = max(skor_leksikal) if skor_leksikal and max(skor_leksikal) > 0 else 1.0
    maks_sem = max(skor_semantik) if skor_semantik and max(skor_semantik) > 0 else 1.0

    hasil = []
    for i, bagian in enumerate(korpus_isi):
        leks = skor_leksikal[i] / maks_leks if maks_leks else 0.0
        sem = (skor_semantik[i] / maks_sem) if skor_semantik else 0.0
        akhir = 0.45 * leks + 0.55 * sem if skor_semantik else leks
        if akhir > 0:
            sumber = "hibrida" if skor_semantik else "kata kunci"
            hasil.append({**bagian, "skor": round(akhir * 100, 2),
                          "kosinus": round(sem, 3), "sumber": sumber})

    hasil.sort(key=lambda x: x["skor"], reverse=True)

    # Gabungkan dengan indeks berkas milik Studio (bila pengguna sudah mengindeks folder).
    if user is not None:
        for k in cerdas.cari(pertanyaan, user=user, batas=2):
            judul = k.get("judul", "Indeks Studio")
            hasil.append({"berkas": judul, "judul": judul, "teks": k.get("teks", ""),
                          "skor": 50.0, "kosinus": 0.0, "sumber": "indeks"})

    # Buang potongan kembar, batasi panjang tiap potongan agar prompt tetap ringan.
    unik, sidik = [], set()
    for item in hasil:
        kunci = re.sub(r"\W+", "", item["teks"].lower())[:90]
        if not kunci or kunci in sidik:
            continue
        sidik.add(kunci)
        unik.append({**item, "teks": item["teks"][:800]})
        if len(unik) >= batas:
            break
    return unik


# ------------------------------------------------------------------ prompt
def sistem_prompt() -> str:
    """Identitas resmi + aturan kerja MATA KAMASAN (ringkas agar cepat di CPU)."""
    identitas = baca_berkas("SYSTEM_PROMPT_MATA_KAMASAN.txt").strip()
    bagian = ["[IDENTITAS]"]
    bagian.append(identitas or "Anda MATA KAMASAN, asisten akademik FH Universitas Cenderawasih.")
    bagian.append("\n" + ATURAN)
    return "\n".join(bagian)


def susun_prompt(pertanyaan: str, konteks: list[dict], riwayat: list[dict] | None = None,
                 memori: dict | None = None, kamus: list[dict] | None = None) -> str:
    """Susun prompt lengkap: persona + memori + kamus + konteks + riwayat + pertanyaan."""
    blok_konteks = "\n\n".join(
        f"[{k['judul']} - {k['berkas']}]\n{k['teks']}" for k in konteks
    ) or "[tidak ada bagian konstitusi yang cocok]"

    blok_memori = memori_mod.blok(memori) if memori else ""

    blok_kamus = ""
    if kamus and kamus_biak is not None:
        try:
            isi_kamus = kamus_biak.blok_prompt(kamus)
        except Exception:
            isi_kamus = ""
        if isi_kamus:
            blok_kamus = ("[KAMUS BAHASA BIAK - definisi dari kamus aplikasi]\n"
                          + isi_kamus + "\n\n")

    blok_riwayat = ""
    for giliran in (riwayat or [])[-2:]:
        blok_riwayat += f"\nPengguna: {giliran.get('tanya', '')}\nMATA KAMASAN: {giliran.get('jawab', '')[:250]}"

    return f"""{sistem_prompt()}
{blok_memori + chr(10) if blok_memori else ''}{blok_kamus}[KONTEKS]
{blok_konteks}
{('[RIWAYAT SINGKAT]' + blok_riwayat) if blok_riwayat else ''}

[PERTANYAAN]
{pertanyaan}

[JAWABAN]"""


# ------------------------------------------------------------------- tanya
def model_tersedia() -> list[str]:
    """Daftar model Ollama yang terpasang."""
    return list(ai_studio.status_lokal().get("model") or [])


def pilih_model(tersedia: list[str] | None = None) -> str:
    """Pilih model lokal paling masuk akal: kecil dulu agar cepat di CPU."""
    daftar = list(tersedia if tersedia is not None else model_tersedia())
    for pilihan in ("qwen2.5:3b", "qwen2.5:1.5b", "qwen3:1.7b", "qwen2.5:7b"):
        if pilihan in daftar:
            return pilihan
    for nama in daftar:
        if "logic" not in nama.lower():
            return nama
    return daftar[0] if daftar else ""


def _panggil_ai(prompt: str, provider: str, model: str, num_predict: int) -> dict:
    """Panggil mesin AI Studio. Dipisah agar mudah diuji dan ditiru."""
    if provider == "deepseek":
        return ai_studio.ai_tanya(prompt, provider="deepseek", num_predict=num_predict,
                                  pakai_protokol=False)
    return ai_studio._ollama(prompt, model=model or pilih_model(), num_predict=num_predict)


# ------------------------------------------------------------------- tanya
def tanya(pertanyaan: str, provider: str = "lokal", riwayat: list[dict] | None = None,
          maks_token: int = 700, model: str = "", memori: dict | None = None, user=None) -> dict:
    """Jawab pertanyaan dengan AI lokal (atau DeepSeek) berbasis konstitusi + memori."""
    pertanyaan = (pertanyaan or "").strip()
    if len(pertanyaan) < 3:
        return {"ok": False, "pesan": "Pertanyaan terlalu pendek."}

    entri_kamus = definisi_kamus(pertanyaan)
    konteks = cari(pertanyaan, user=user)
    prompt = susun_prompt(pertanyaan, konteks, riwayat, memori, kamus=entri_kamus)
    hasil = _panggil_ai(prompt, provider, model, maks_token)

    if not hasil.get("ok"):
        pesan = hasil.get("pesan", "AI tidak merespons.")
        if provider != "deepseek" and "Ollama" in pesan:
            pesan += (" Jalankan Ollama (mis. `ollama serve` lalu `ollama pull qwen2.5:3b`), "
                      "atau pilih DeepSeek bila kuncinya sudah diisi di /studio/deepseek/.")
        return {"ok": False, "pesan": pesan, "konteks": konteks,
                "definisi_kamus": entri_kamus}

    jawaban = hasil.get("jawaban", "")
    if entri_kamus and kamus_biak is not None:
        try:
            awalan = kamus_biak.blok_jawaban(entri_kamus)
        except Exception:
            awalan = ""
        if awalan:
            jawaban = f"{awalan}\n\n{jawaban}" if jawaban else awalan

    rujukan = {k["judul"] for k in konteks}
    if entri_kamus:
        rujukan.add("Kamus Bahasa Biak")

    return {
        "ok": True,
        "jawaban": jawaban,
        "model": hasil.get("model", model or pilih_model()),
        "provider": provider,
        "konteks": konteks,
        "rujukan": sorted(rujukan),
        "definisi_kamus": entri_kamus,
    }


def status() -> dict:
    """Status mesin AI: lokal (Ollama), DeepSeek, embedding, dan korpus konstitusi."""
    lokal = ai_studio.status_lokal()
    deepseek = ai_studio.status_deepseek()
    model = list(lokal.get("model") or [])
    return {
        "lokal": lokal,
        "deepseek": deepseek,
        "siap": bool(lokal.get("aktif") or deepseek.get("aktif")),
        "model": model,
        "model_disarankan": pilih_model(model),
        "embedding": embedding.model_embed(),
        "rag": "hibrida (kata kunci + embedding)" if embedding.model_embed() else "kata kunci",
        "berkas": len([b for b in daftar_berkas() if b["ada"]]),
        "potongan": len(korpus()),
        "kamus_biak": jumlah_kamus(),
        "konteks_aktif": konteks_aktif(),
    }


def indeks_ke_studio() -> dict:
    """Daftarkan dokumen konstitusi ke indeks AI milik Studio (opsional, menulis DB)."""
    from studio.models import AIBerkas, AIPotongan

    nb = np = 0
    for nama, judul in KONSTITUSI:
        teks = baca_berkas(nama)
        if not teks.strip():
            continue
        rec, _ = AIBerkas.objects.update_or_create(
            path=f"mata_kamasan/{nama}",
            defaults={"judul": f"MATA: {judul}", "ekstensi": Path(nama).suffix.lower(),
                      "ukuran": len(teks.encode("utf-8"))},
        )
        rec.potongan.all().delete()
        for i, bagian in enumerate(_potong(teks)):
            AIPotongan.objects.create(berkas=rec, urut=i, teks=bagian)
            np += 1
        nb += 1
    return {"ok": True, "berkas": nb, "potongan": np}
