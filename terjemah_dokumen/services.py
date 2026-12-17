"""Layanan Terjemah Dokumen (Word/PDF) berbasis Kamus Biak + MATA KAMASAN.

Alur kerja:
1. Validasi berkas (.docx/.pdf, maks 10 MB, PDF maks 20 halaman).
2. Ekstrak teks dengan python-docx atau pdfplumber (fallback PyPDF2).
3. Deteksi bahasa sumber bila diminta (heuristik Kamus Biak + skrip + stopword).
4. Terjemahkan:
   - pasangan yang melibatkan Biak: Kamus Biak lebih dulu (kata/frasa);
     bagian di luar kamus diterjemahkan AI MATA KAMASAN (lokal/DeepSeek);
   - pasangan non-Biak: AI Online (DeepSeek) atau AI Lokal jika aktif.
5. Ekspor hasil ke .docx, .pdf, dan .txt; simpan berkas + riwayat.
"""

from __future__ import annotations

import io
import json
import logging
import re
import uuid
from pathlib import Path

from django.conf import settings
from django.utils.text import get_valid_filename

from kamus_biak import services as kamus_services
from studio.services import ai

KOSONG = "belum tersedia"

BAHASA = {
    "bi": {"label": "Biak", "kolom": None},
    "id": {"label": "Indonesia", "kolom": "arti_id"},
    "en": {"label": "Inggris", "kolom": "arti_en"},
    "nl": {"label": "Belanda", "kolom": "arti_nl"},
    "zh": {"label": "China", "kolom": "arti_zh"},
    "ja": {"label": "Jepang", "kolom": "arti_ja"},
}

SUMBER = [("auto", "Deteksi otomatis")] + [
    (kode, BAHASA[kode]["label"]) for kode in ("bi", "id", "en", "nl", "zh", "ja")
]
TARGET = [
    (kode, BAHASA[kode]["label"]) for kode in ("id", "en", "nl", "zh", "ja", "bi")
]

PROVIDER = [
    ("auto", "Otomatis (AI Lokal bila aktif, lalu DeepSeek)"),
    ("lokal", "AI Lokal (Ollama)"),
    ("deepseek", "AI Online (DeepSeek)"),
]

MAX_UKURAN = 10 * 1024 * 1024
MAKS_HALAMAN_PDF = 20
MAKS_KARAKTER = 80_000
MAKS_CHUNK_AI = 3000
CATATAN_OTOMATIS = (
    "Terjemahan otomatis—periksa ulang istilah hukum/adat sebelum digunakan resmi."
)

# Ambang deteksi Biak: minimal 2 kata cocok dan rasio >= 20% dari total kata
# (kata tunggal yang tepat ada di kamus juga dianggap Biak).
AMBANG_BIAK_MIN_KATA = 2
AMBANG_BIAK_RASIO = 0.2

logger = logging.getLogger(__name__)

PROVIDER_LABEL = {
    "kamus": "Kamus Biak",
    "kamus+ollama": "Kamus Biak + AI Lokal (Ollama)",
    "kamus+deepseek": "Kamus Biak + AI Online (DeepSeek)",
    "kamus+lokal": "Kamus Biak + AI Lokal (Ollama)",
    "kamus (sebagian)": "Kamus Biak sebagian (AI tidak aktif/gagal)",
    "ollama": "AI Lokal (Ollama)",
    "lokal": "AI Lokal (Ollama)",
    "deepseek": "AI Online (DeepSeek)",
    "tidak perlu": "Tidak perlu terjemahan",
}

EKSTENSI = {".docx", ".pdf"}

_KOLOM_KAMUS = ("kata_biak", "arti_id", "arti_en", "arti_nl", "arti_zh",
                "arti_ja", "kategori", "jenis", "sumber", "status_validasi")
_DEFAULT_KAMUS = {"kategori": "sehari-hari", "sumber": "seed-kejadian",
                  "status_validasi": "belum"}

INSTRUKSI_TIDAK_MENGARANG = (
    "Jika kata Biak tidak ada di kamus, JANGAN mengarang. "
    "Tandai dengan [tidak ditemukan] dan jelaskan."
)
INSTRUKSI_PERKIRAAN_BIAK = (
    "Gunakan Kamus Biak lebih dulu untuk padanan yang sudah tersedia. "
    "Hanya kata yang belum ada di kamus yang boleh diisi perkiraan, dan setiap "
    "kata perkiraan WAJIB ditandai [perkiraan]."
)
_KORPUS_KANDIDAT = (
    "data/korpus_biak_kejadian_1-4.txt",
    "data/korpus_biak_kejadian_1_4.txt",
    "data/kejadian_biak.txt",
    "data/korpus_biak_kejadian_1-4.json",
    "mata_kamasan/data/korpus_biak_kejadian_1-4.txt",
)

_STOP_ID = {
    "yang", "dan", "di", "ke", "dari", "untuk", "dengan", "pada", "bahwa",
    "tidak", "ini", "itu", "adalah", "dalam", "oleh", "sebagai", "atau",
    "akan", "juga", "karena", "tentang", "dapat", "harus", "para",
    "masyarakat", "hukum", "adat", "hak", "atas", "secara", "tersebut",
    "merupakan", "serta", "bila", "jika", "maka", "telah", "sudah", "belum",
    "lebih", "satu", "dua", "saya", "kami", "kita", "mereka", "dia", "ialah",
    "kepada", "bagi", "tanpa", "sesuai", "berdasarkan", "menurut", "serta",
}
_STOP_EN = {
    "the", "and", "of", "to", "in", "that", "is", "for", "with", "on", "as",
    "by", "this", "are", "be", "or", "from", "not", "at", "an", "which",
    "have", "has", "was", "were", "it", "its", "their", "they", "will",
    "would", "shall", "should", "may", "can", "all", "any", "under",
    "between", "within", "such", "been", "being", "into", "than", "then",
    "there", "these", "those", "but", "if", "when", "where", "who", "whom",
}


class TerjemahError(Exception):
    """Galat dengan pesan yang aman ditampilkan ke pengguna."""


# ------------------------------------------------------------------ utilitas
def label_bahasa(kode: str) -> str:
    return (BAHASA.get((kode or "").lower()) or BAHASA["id"])["label"]


def label_provider(kode: str) -> str:
    kode = (kode or "").strip()
    return PROVIDER_LABEL.get(kode, kode or "-")


def _normalisasi_banding(teks: str) -> str:
    return re.sub(r"\s+", " ", (teks or "").strip()).casefold()


def folder_penyimpanan() -> Path:
    root = getattr(settings, "TERJEMAH_MEDIA_ROOT", None)
    if not root:
        root = Path(settings.BASE_DIR) / "media" / "translations"
    jalur = Path(root)
    jalur.mkdir(parents=True, exist_ok=True)
    return jalur


# --------------------------------------------------------------- validasi
def periksa_unggahan(nama: str, ukuran: int) -> str:
    """Validasi nama/ekstensi dan ukuran berkas; kembalikan ekstensi tanpa titik."""
    ext = Path(nama or "").suffix.lower()
    if ext not in EKSTENSI:
        raise TerjemahError("Format berkas harus .docx atau .pdf.")
    if not ukuran or ukuran <= 0:
        raise TerjemahError("Berkas kosong.")
    if ukuran > MAX_UKURAN:
        raise TerjemahError("Ukuran berkas melebihi batas 10 MB.")
    return ext[1:]


# --------------------------------------------------------------- ekstraksi
def ekstrak_docx(data: bytes) -> str:
    try:
        from docx import Document
        doc = Document(io.BytesIO(data))
    except Exception as exc:
        raise TerjemahError(f"Berkas .docx tidak dapat dibaca: {exc}") from exc

    baris: list[str] = []
    for paragraf in doc.paragraphs:
        teks = (paragraf.text or "").strip()
        if teks:
            baris.append(teks)
    for tabel in doc.tables:
        for row in tabel.rows:
            sel = [(c.text or "").strip() for c in row.cells]
            if any(sel):
                baris.append(" | ".join(sel))
    return "\n".join(baris).strip()


def ekstrak_pdf(data: bytes) -> tuple[str, int]:
    """Ekstrak teks PDF; tolak bila lebih dari 20 halaman."""
    try:
        import pdfplumber

        with pdfplumber.open(io.BytesIO(data)) as pdf:
            jumlah = len(pdf.pages)
            if jumlah > MAKS_HALAMAN_PDF:
                raise TerjemahError(
                    f"PDF memiliki {jumlah} halaman; maksimal {MAKS_HALAMAN_PDF} halaman."
                )
            potongan = []
            for hal in pdf.pages:
                teks = (hal.extract_text() or "").strip()
                if teks:
                    potongan.append(teks)
            return "\n\n".join(potongan).strip(), jumlah
    except TerjemahError:
        raise
    except Exception:
        pass

    try:
        from PyPDF2 import PdfReader

        reader = PdfReader(io.BytesIO(data))
        jumlah = len(reader.pages)
        if jumlah > MAKS_HALAMAN_PDF:
            raise TerjemahError(
                f"PDF memiliki {jumlah} halaman; maksimal {MAKS_HALAMAN_PDF} halaman."
            )
        potongan = [((p.extract_text() or "").strip()) for p in reader.pages]
        return "\n\n".join(x for x in potongan if x).strip(), jumlah
    except TerjemahError:
        raise
    except Exception as exc:
        raise TerjemahError(f"Berkas .pdf tidak dapat dibaca: {exc}") from exc


def ekstrak_berkas(nama: str, data: bytes) -> dict:
    fmt = periksa_unggahan(nama, len(data))
    halaman = None
    if fmt == "docx":
        teks = ekstrak_docx(data)
        if not teks:
            raise TerjemahError("Dokumen .docx tidak memuat teks yang dapat diekstrak.")
    else:
        teks, halaman = ekstrak_pdf(data)
        if not teks:
            raise TerjemahError(
                "PDF tidak memuat teks yang dapat diekstrak (mungkin hasil pindai)."
            )
    if len(teks) > MAKS_KARAKTER:
        raise TerjemahError(
            f"Teks terlalu panjang ({len(teks):,} karakter); "
            f"maksimal {MAKS_KARAKTER:,} karakter."
        )
    return {
        "format": fmt,
        "teks": teks,
        "halaman": halaman,
        "jumlah_karakter": len(teks),
    }


# -------------------------------------------------------------------- kamus
def _normalisasi_entri_kamus(mentah: dict) -> dict:
    hasil = {}
    for k in _KOLOM_KAMUS:
        nilai = str(mentah.get(k) or "").strip()
        if not nilai and k in _DEFAULT_KAMUS:
            nilai = _DEFAULT_KAMUS[k]
        hasil[k] = nilai
    return hasil


def muat_kamus() -> list[dict]:
    """Ambil entri Kamus Biak dari database; bila kosong pakai data JSON seed."""
    entri: list[dict] = []
    try:
        from kamus_biak.models import KamusBiak

        for obj in KamusBiak.objects.all():
            mentah = {k: getattr(obj, k, "") for k in _KOLOM_KAMUS}
            entri.append(_normalisasi_entri_kamus(mentah))
    except Exception:
        entri = []
    if not entri:
        try:
            mentah = kamus_services.muat_json().get("entri") or []
            entri = [
                _normalisasi_entri_kamus(e)
                for e in mentah if isinstance(e, dict)
            ]
        except Exception:
            entri = []
    return entri


def _ada_cjk(teks: str) -> bool:
    return any(
        ("\u3040" <= c <= "\u30ff") or ("\u4e00" <= c <= "\u9fff")
        for c in (teks or "")
    )


def _token_kata(teks: str) -> list[str]:
    return re.findall(r"[^\W\d_]+", teks or "", flags=re.UNICODE)


def deteksi_bahasa(teks: str) -> tuple[str, str]:
    """Heuristik: skrip CJK -> stopword ID/EN -> kecocokan Kamus Biak >= ambang.

    Stopword Indonesia (dan, yang, di, ke, dari, ini, itu, dengan, untuk) dan
    Inggris (the, and, of, to, in, is, are) dihitung lebih dulu agar teks
    Indonesia pendek yang kebetulan memuat satu kata mirip Biak tidak salah
    diklasifikasikan sebagai Bahasa Biak.
    """
    teks = teks or ""
    token = _token_kata(teks)
    if not token:
        return "id", "Teks tidak memuat kata yang dikenali; diasumsikan Indonesia."
    total = len(token)

    # --- skrip CJK (China/Jepang) berdasarkan karakter ---
    kana = sum(1 for c in teks if "\u3040" <= c <= "\u30ff")
    han = sum(1 for c in teks if "\u4e00" <= c <= "\u9fff")
    huruf = sum(1 for c in teks if c.isalpha()) or 1
    if kana >= 2 and (kana / huruf) >= 0.03:
        return "ja", "Huruf kana Jepang terdeteksi."
    if han >= 2 and (han / huruf) >= 0.08:
        return "zh", "Huruf Han (China) terdeteksi."

    # --- hitung stopword ID vs EN ---
    kecil = [t.lower() for t in token]
    skor_id = sum(1 for t in kecil if t in _STOP_ID)
    skor_en = sum(1 for t in kecil if t in _STOP_EN)

    # --- hitung kecocokan Kamus Biak ---
    cocok = 0
    entri = muat_kamus()
    if entri:
        rendah = teks.lower()
        for e in sorted(entri, key=lambda x: len(x.get("kata_biak", "")), reverse=True):
            frase = (e.get("kata_biak") or "").strip().lower()
            if not frase:
                continue
            jumlah = len(re.findall(r"(?<!\w)" + re.escape(frase) + r"(?!\w)", rendah))
            if jumlah:
                cocok += jumlah * max(1, len(_token_kata(frase)))
    rasio = (cocok / total) if total else 0.0
    biak_cukup = (
        (cocok >= AMBANG_BIAK_MIN_KATA and rasio >= AMBANG_BIAK_RASIO)
        or (total == 1 and cocok == 1)
    )

    # Mayoritas stopword Indonesia/Inggris menang lebih dulu (mengurangi salah deteksi
    # karena kamus Biak yang besar memuat kata serapan yang mirip kata Indonesia).
    if skor_id > skor_en and skor_id >= 1:
        return "id", (
            f"Mayoritas stopword Indonesia ({skor_id} vs {skor_en}); "
            f"kecocokan Kamus Biak {cocok}/{total}."
        )
    if skor_en > skor_id and skor_en >= 1:
        return "en", (
            f"Mayoritas stopword Inggris ({skor_en} vs {skor_id}); "
            f"kecocokan Kamus Biak {cocok}/{total}."
        )
    if biak_cukup:
        return "bi", (
            f"{cocok} dari {total} kata cocok dengan Kamus Biak "
            f"(ambang >= {AMBANG_BIAK_MIN_KATA} kata dan >= {int(AMBANG_BIAK_RASIO * 100)}%)."
        )
    if skor_id > skor_en:
        return "id", "Kata fungsi Indonesia lebih dominan."
    if skor_en > skor_id:
        return "en", "Kata fungsi Inggris lebih dominan."
    return "id", "Tidak ada ciri bahasa lain yang kuat; diasumsikan Indonesia."


def _padanan_utama(nilai: str) -> str:
    for bagian in re.split(r";", nilai or ""):
        bersih = bagian.strip()
        if bersih:
            return bersih
    return ""


def _peta_dari_kamus(entri: list[dict], sumber: str, target: str) -> dict:
    peta: dict[str, dict] = {}
    if sumber == "bi" and target != "bi":
        kolom = BAHASA[target]["kolom"]
        for e in entri:
            frase = (e.get("kata_biak") or "").strip()
            padanan = _padanan_utama(e.get(kolom) or "")
            if not frase or not padanan:
                continue
            peta.setdefault(frase.lower(), {
                "padanan": padanan, "asal": frase, "jenis": "maju",
            })
    elif target == "bi" and sumber != "bi":
        kolom = BAHASA[sumber]["kolom"]
        # Prioritaskan entri seed-kejadian yang sudah tervalidasi, lalu Suparno 1977,
        # lalu Oxford, agar padanan baku tidak tertimpa entri baru yang kebetulan sama.
        urutan_sumber = {"seed-kejadian": 0, "suparno-1977": 1, "oxford": 2}
        entri_urut = sorted(
            entri,
            key=lambda e: (
                urutan_sumber.get((e.get("sumber") or "").strip().lower(), 9),
                (e.get("kata_biak") or "").casefold(),
            ),
        )
        for e in entri_urut:
            frase_biak = (e.get("kata_biak") or "").strip()
            nilai = (e.get(kolom) or "").strip()
            if not frase_biak or not nilai:
                continue
            for alt in re.split(r"[;/]", nilai):
                alt = alt.strip()
                if not alt:
                    continue
                varian = {alt.lower()}
                tanpa_kurung = re.sub(r"\s*\([^)]*\)", "", alt).strip().lower()
                if tanpa_kurung:
                    varian.add(tanpa_kurung)
                for varian_item in varian:
                    if varian_item:
                        peta.setdefault(varian_item, {
                            "padanan": frase_biak, "asal": nilai, "jenis": "balik",
                        })
    return peta


def _pola_kamus(peta: dict) -> re.Pattern | None:
    if not peta:
        return None
    frasa = sorted(peta.keys(), key=len, reverse=True)
    latin = [f for f in frasa if not _ada_cjk(f)]
    cjk = [f for f in frasa if _ada_cjk(f)]
    bagian = []
    if latin:
        bagian.append(r"(?<!\w)(?:" + "|".join(re.escape(f) for f in latin) + r")(?!\w)")
    if cjk:
        bagian.append(r"(?:" + "|".join(re.escape(f) for f in cjk) + r")")
    if not bagian:
        return None
    return re.compile("|".join(bagian), re.IGNORECASE)


def terapkan_kamus(teks: str, peta: dict) -> tuple[str, list[dict], list[str]]:
    """Ganti kata/frasa yang ada di kamus; kembalikan (draf, terpakai, kata_unknown)."""
    teks = teks or ""
    pola = _pola_kamus(peta)
    if pola is None:
        unknown = [t for t in _token_kata(teks) if len(t) >= 2]
        return teks, [], unknown

    potongan: list[str] = []
    terpakai: list[dict] = []
    unknown: list[str] = []
    pos = 0
    for m in pola.finditer(teks):
        if m.start() > pos:
            potongan.append(teks[pos:m.start()])
            unknown.extend(_token_kata(teks[pos:m.start()]))
        kunci = m.group(0).lower()
        info = peta.get(kunci)
        if info:
            potongan.append(info["padanan"])
            terpakai.append({
                "dari": info["asal"], "ke": info["padanan"],
                "kata_ketemu": m.group(0),
            })
        else:
            potongan.append(m.group(0))
        pos = m.end()
    if pos < len(teks):
        potongan.append(teks[pos:])
        unknown.extend(_token_kata(teks[pos:]))

    unknown = [u for u in unknown if len(u) >= 2]
    unik: dict[tuple[str, str], dict] = {}
    for item in terpakai:
        unik[(item["dari"], item["ke"])] = item
    return "".join(potongan), list(unik.values()), unknown


def cek_cakupan_kamus(teks: str, sumber: str = "bi", target: str = "id") -> dict:
    """Hitung persentase kata yang ditemukan di Kamus Biak vs fallback ke AI."""
    teks = teks or ""
    sumber_input = (sumber or "auto").strip().lower()
    if sumber_input not in {k for k, _ in SUMBER}:
        sumber_input = "auto"
    target = (target or "id").strip().lower()
    if target not in BAHASA:
        target = "id"
    sumber_efektif = sumber_input
    if sumber_input == "auto":
        sumber_efektif, _ = deteksi_bahasa(teks)

    tokens = [t for t in _token_kata(teks) if len(t) >= 2]
    total = len(tokens)
    terlibat = sumber_efektif == "bi" or target == "bi"
    matched = 0
    unknown: list[str] = []

    if terlibat:
        peta = {}
        if sumber_efektif != target:
            peta = _peta_dari_kamus(muat_kamus(), sumber_efektif, target)
        pola = _pola_kamus(peta) if peta else None
        if pola:
            pos = 0
            for m in pola.finditer(teks):
                if m.start() > pos:
                    unknown.extend(t for t in _token_kata(teks[pos:m.start()])
                                   if len(t) >= 2)
                matched += len([t for t in _token_kata(m.group(0)) if len(t) >= 2])
                pos = m.end()
            if pos < len(teks):
                unknown.extend(t for t in _token_kata(teks[pos:]) if len(t) >= 2)
        else:
            unknown = list(tokens)
        matched = min(matched, total)
        if not unknown and total > matched:
            unknown = list(tokens[matched:])
    else:
        unknown = []
        matched = 0

    unik: list[str] = []
    terlihat: set[str] = set()
    for kata in unknown:
        k = kata.casefold()
        if k not in terlihat:
            terlihat.add(k)
            unik.append(kata)

    fallback_count = max(0, total - matched) if terlibat else total
    persen = round((matched / total * 100.0), 2) if (total and terlibat) else 0.0
    persen_fallback = round(100.0 - persen, 2) if total else 0.0
    return {
        "bahasa_sumber": sumber_input,
        "bahasa_sumber_terdeteksi": sumber_efektif,
        "bahasa_target": target,
        "memakai_kamus": bool(terlibat),
        "total_kata": total,
        "kata_ditemukan": matched if terlibat else 0,
        "kata_ditemukan_kamus": matched if terlibat else 0,
        "kata_fallback_ai": fallback_count,
        "kata_tidak_ditemukan": fallback_count,
        "persen_kamus": persen,
        "persen_ditemukan": persen,
        "persen_fallback_ai": persen_fallback,
        "persen_ai": persen_fallback,
        "persen_fallback": persen_fallback,
        "tidak_ditemukan": unik[:20],
        "daftar_tidak_ditemukan": unik[:20],
        "jumlah_tidak_ditemukan_unik": len(unik),
        "catatan": ("" if terlibat else
                    "Pasangan non-Biak tidak memakai Kamus Biak; seluruh kata ditangani AI."),
    }


# ----------------------------------------------------------------------- AI
def _provider_aktif(pilihan: str = "auto") -> str:
    """Pilih provider AI yang benar-benar aktif: ``ollama`` / ``deepseek`` / """
    pilihan = (pilihan or "auto").strip().lower()
    if pilihan not in ("auto", "lokal", "deepseek", "ollama"):
        pilihan = "auto"
    if pilihan in ("auto", "lokal", "ollama"):
        try:
            if ai.status_lokal().get("aktif"):
                return "ollama"
        except Exception:
            pass
    if pilihan in ("auto", "deepseek"):
        try:
            if ai.status_deepseek().get("aktif"):
                return "deepseek"
        except Exception:
            pass
    return ""


def status_ai() -> dict:
    """Status ringkas AI untuk UI/log. Tidak pernah mengembalikan nilai kunci API."""
    try:
        lokal = ai.status_lokal() or {}
    except Exception:
        lokal = {}
    try:
        deepseek = ai.status_deepseek() or {}
    except Exception:
        deepseek = {}
    try:
        kunci_terbaca = bool(ai.kunci_deepseek())
    except Exception:
        kunci_terbaca = False

    ollama_aktif = bool(lokal.get("aktif"))
    deepseek_aktif = bool(deepseek.get("aktif"))
    if ollama_aktif:
        provider_otomatis = "ollama"
    elif deepseek_aktif:
        provider_otomatis = "deepseek"
    else:
        provider_otomatis = ""
    return {
        "ollama_aktif": ollama_aktif,
        "ollama_model": list(lokal.get("model") or []),
        "deepseek_aktif": deepseek_aktif,
        "deepseek_model": deepseek.get("model", ""),
        "deepseek_sumber": deepseek.get("sumber", ""),
        "deepseek_pesan": deepseek.get("pesan", ""),
        "deepseek_kunci_terbaca": kunci_terbaca,
        "provider_otomatis": provider_otomatis,
        "provider_otomatis_label": label_provider(provider_otomatis) if provider_otomatis else "tidak ada",
    }


def _pesan_ai_tidak_aktif(status: dict | None = None) -> str:
    status = status or status_ai()
    ds = "aktif" if status.get("deepseek_aktif") else "tidak aktif"
    kunci = "terbaca" if status.get("deepseek_kunci_terbaca") else "tidak terbaca"
    ol = "aktif" if status.get("ollama_aktif") else "tidak aktif"
    return (
        "AI Online/Lokal tidak aktif; terjemahan tidak dapat dilakukan. "
        f"Status: DeepSeek {ds} (kunci API {kunci}), Ollama {ol}."
    )


def _pesan_ai_gagal(detail: str) -> str:
    return (
        "AI Online/Lokal tidak aktif; terjemahan tidak dapat dilakukan. "
        f"Detail: {detail}"
    )


def _potong(teks: str, maks: int = MAKS_CHUNK_AI) -> list[str]:
    teks = (teks or "").strip()
    if not teks:
        return []
    if len(teks) <= maks:
        return [teks]

    paragraf = re.split(r"\n\s*\n", teks)
    unit: list[str] = []
    for p in paragraf:
        if len(p) <= maks:
            unit.append(p)
            continue
        for kalimat in re.split(r"(?<=[.!?。！？])\s+", p):
            if len(kalimat) <= maks:
                unit.append(kalimat)
            else:
                for i in range(0, len(kalimat), maks):
                    unit.append(kalimat[i:i + maks])

    chunks: list[str] = []
    buf = ""
    for u in unit:
        if not buf:
            buf = u
        elif len(buf) + 2 + len(u) <= maks:
            buf += "\n\n" + u
        else:
            chunks.append(buf)
            buf = u
    if buf:
        chunks.append(buf)
    return chunks


def _contoh_korpus_biak(entri: list[dict] | None = None) -> list[str]:
    """Contoh kalimat/konteks Biak dari korpus Kejadian 1-4 bila tersedia.

    Bila berkas korpus belum ada di proyek, pakai contoh kata/frasa dari entri
    kamus seed Kejadian 1-4 (tidak mengarang ayat/kalimat baru).
    """
    for rel in _KORPUS_KANDIDAT:
        jalur = Path(settings.BASE_DIR) / rel
        if not jalur.is_file():
            continue
        try:
            mentah = jalur.read_text(encoding="utf-8-sig", errors="replace")
        except OSError:
            continue
        if jalur.suffix.lower() == ".json":
            try:
                data = json.loads(mentah)
            except ValueError:
                continue
            baris: list[str] = []
            kandidat = data
            if isinstance(data, dict):
                kandidat = (data.get("kalimat") or data.get("contoh")
                            or data.get("ayat") or data.get("entri") or [])
            if isinstance(kandidat, dict):
                kandidat = list(kandidat.values())
            if isinstance(kandidat, list):
                for item in kandidat[:10]:
                    if isinstance(item, str) and item.strip():
                        baris.append(f"- {item.strip()}")
                    elif isinstance(item, dict):
                        teks = (item.get("teks") or item.get("biak")
                                or item.get("kalimat") or item.get("text") or "")
                        arti = (item.get("arti") or item.get("id")
                                or item.get("indonesia") or "")
                        if str(teks).strip():
                            baris.append(f"- {str(teks).strip()}" +
                                         (f" ({arti})" if str(arti).strip() else ""))
            if baris:
                return baris
        else:
            baris = [b.strip() for b in mentah.splitlines() if b.strip()][:10]
            if baris:
                return [f"- {b}" for b in baris]

    daftar = entri if entri is not None else muat_kamus()
    indeks = {str(e.get("kata_biak", "")).casefold(): e for e in daftar}
    prioritas = ("Allah", "Ifrur", "supswan", "war", "soren", "ras",
                 "arwo", "rov", "mansya", "aiknam")
    contoh: list[str] = []
    for nama in prioritas:
        e = indeks.get(nama.casefold())
        if e:
            contoh.append(f"- {e.get('kata_biak')}: {e.get('arti_id') or KOSONG}")
    if not contoh:
        for e in daftar[:8]:
            contoh.append(f"- {e.get('kata_biak')}: {e.get('arti_id') or KOSONG}")
    return [
        "(Berkas korpus lengkap Kejadian 1-4 belum tersedia; contoh kata/frasa dari "
        "seed Kejadian 1-4, bukan kutipan ayat)",
        *contoh,
    ]


def _prompt_terjemah(teks: str, sumber_label: str, target_label: str,
                     glosarium: list[tuple[str, str]] | None = None,
                     draft: str | None = None,
                     sumber_kode: str | None = None,
                     target_kode: str | None = None) -> str:
    inti = (f"Terjemahkan bagian berikut dari {sumber_label} ke {target_label}, "
            "pertahankan istilah hukum/adat.")
    kode_sumber = (sumber_kode or "").strip().lower()
    kode_target = (target_kode or "").strip().lower()
    libat_biak = kode_sumber == "bi" or kode_target == "bi"
    baris = [
        inti,
        "Anda MATA KAMASAN, asisten akademik FH Universitas Cenderawasih. "
        "Tulis ulang SELURUH teks dalam bahasa target; jangan menyalin teks sumber atau "
        "draf kamus. Pertahankan makna, angka, nama, dan struktur paragraf; jangan menambah "
        "atau mengurangi isi. Hasilkan hanya teks terjemahan tanpa komentar.",
    ]
    if libat_biak:
        baris.append(INSTRUKSI_TIDAK_MENGARANG)
        if kode_target == "bi":
            baris.append(INSTRUKSI_PERKIRAAN_BIAK)
        baris.append("\n[KORPUS BAHASA BIAK - KEJADIAN 1-4 SEBAGAI KONTEKS]")
        baris.extend(_contoh_korpus_biak())
    if glosarium:
        baris.append("\nPadanan Kamus Biak (acuan wajib untuk istilah yang sudah dikenal):")
        for asal, padanan in glosarium[:40]:
            baris.append(f"- {asal} -> {padanan}")
    if draft and draft.strip() and draft.strip() != (teks or "").strip():
        baris.append(f"\nDraf padanan kamus:\n{draft[:3000]}")
    baris.append(f"\nTeks sumber:\n{teks}\n\nHasil terjemahan:")
    return "\n".join(baris)


def _panggil_ai(prompt: str, provider: str, chunk: str,
                pembanding: str | None = None) -> dict:
    """Panggil AI (ollama/deepseek) dengan cek aktif dan validasi hasil.

    Mengembalikan ok=False bila provider tidak aktif, gagal, kosong, atau
    mengembalikan teks yang identik dengan sumber / draf kamus (bukan terjemahan).
    """
    provider = (provider or "").strip().lower()
    if provider == "deepseek":
        provider_log = "deepseek"
        provider_api = "deepseek"
        try:
            if not ai.status_deepseek().get("aktif"):
                logger.info("ai provider=deepseek chars=%d status=gagal alasan=tidak_aktif",
                            len(chunk or ""))
                return {"ok": False, "pesan": "DeepSeek belum aktif. Isi kunci di /studio/deepseek/."}
        except Exception:
            logger.info("ai provider=deepseek chars=%d status=gagal alasan=status_error",
                        len(chunk or ""))
            return {"ok": False, "pesan": "DeepSeek belum aktif."}
        num_predict = max(600, min(4000, int(len(chunk or "") * 1.5) + 200))
    else:
        provider_log = "ollama"
        provider_api = "lokal"
        try:
            if not ai.status_lokal().get("aktif"):
                logger.info("ai provider=ollama chars=%d status=gagal alasan=tidak_aktif",
                            len(chunk or ""))
                return {"ok": False, "pesan": "Ollama (AI Lokal) belum aktif."}
        except Exception:
            logger.info("ai provider=ollama chars=%d status=gagal alasan=status_error",
                        len(chunk or ""))
            return {"ok": False, "pesan": "Ollama (AI Lokal) belum aktif."}
        num_predict = max(400, min(2000, len((chunk or "").split()) * 2 + 200))

    try:
        hasil = ai.ai_tanya(prompt, provider=provider_api, num_predict=num_predict,
                            pakai_protokol=False)
    except Exception as exc:
        logger.info("ai provider=%s chars=%d status=gagal alasan=exception",
                    provider_log, len(chunk or ""))
        return {"ok": False, "pesan": f"Gagal memanggil AI: {exc}"}
    if not isinstance(hasil, dict):
        logger.info("ai provider=%s chars=%d status=gagal alasan=respons_tidak_dikenal",
                    provider_log, len(chunk or ""))
        return {"ok": False, "pesan": "Respons AI tidak dikenal."}
    if not hasil.get("ok"):
        logger.info("ai provider=%s chars=%d status=gagal", provider_log, len(chunk or ""))
        return hasil

    jawaban = (hasil.get("jawaban") or "").strip()
    if not jawaban:
        logger.info("ai provider=%s chars=%d status=gagal alasan=jawaban_kosong",
                    provider_log, len(chunk or ""))
        return {"ok": False, "pesan": "Model mengembalikan teks kosong."}

    normal_jawaban = _normalisasi_banding(jawaban)
    # Jangan anggap sukses bila AI mengembalikan teks yang sama dengan sumber.
    if _token_kata(chunk) and normal_jawaban == _normalisasi_banding(chunk):
        logger.info("ai provider=%s chars=%d status=gagal alasan=output_sama_dengan_sumber",
                    provider_log, len(chunk or ""))
        return {
            "ok": False,
            "pesan": "AI mengembalikan teks yang sama dengan sumber; terjemahan tidak terjadi.",
        }
    # Untuk pasangan Biak: bila AI hanya menyalin draf kamus, tidak ada terjemahan
    # tambahan yang terjadi -> anggap gagal (tidak boleh diklaim sukses diam-diam).
    if (pembanding and _token_kata(chunk)
            and normal_jawaban == _normalisasi_banding(pembanding)):
        logger.info("ai provider=%s chars=%d status=gagal alasan=output_sama_dengan_draf_kamus",
                    provider_log, len(chunk or ""))
        return {
            "ok": False,
            "pesan": "AI hanya menyalin draf kamus; terjemahan tambahan tidak terjadi.",
        }

    logger.info("ai provider=%s chars=%d chars_hasil=%d status=sukses",
                provider_log, len(chunk or ""), len(jawaban))
    return {**hasil, "jawaban": jawaban}


# --------------------------------------------------------------- terjemahan
def terjemahkan_teks(teks: str, sumber: str, target: str,
                     provider: str = "auto") -> dict:
    """Terjemahkan teks sesuai bahasa sumber/target.

    Aturan penting:
    - sumber == target: tidak menerjemahkan, kembalikan ``sama=True`` + pesan.
    - pasangan non-Biak: langsung ke AI (tanpa Kamus Biak); kegagalan AI selalu
      menjadi ``TerjemahError`` dan TIDAK mengembalikan teks asli.
    - pasangan melibatkan Biak: Kamus Biak lebih dulu; kata di luar kamus ke AI;
      bila AI gagal total dan kamus tidak menemukan padanan -> ``TerjemahError``.
    """
    teks = (teks or "").strip()
    if not teks:
        raise TerjemahError("Teks yang akan diterjemahkan kosong.")
    sumber_input = (sumber or "auto").strip().lower()
    if sumber_input not in {k for k, _ in SUMBER}:
        raise TerjemahError("Bahasa sumber tidak dikenal.")
    target = (target or "").strip().lower()
    if target not in BAHASA:
        raise TerjemahError("Bahasa target tidak dikenal.")

    catatan_deteksi = ""
    sumber_efektif = sumber_input
    if sumber_input == "auto":
        sumber_efektif, catatan_deteksi = deteksi_bahasa(teks)

    dasar = {
        "bahasa_sumber": sumber_input,
        "bahasa_sumber_terdeteksi": sumber_efektif,
        "bahasa_target": target,
        "terpakai_kamus": [],
        "ai_dipakai": False,
        "kata_di_luar_kamus": [],
        "sama": False,
        "peringatan": False,
    }

    logger.info("terjemah mulai: sumber=%s target=%s chars=%d provider_diminta=%s",
                sumber_efektif, target, len(teks), provider or "auto")

    if sumber_efektif == target:
        catatan = "bahasa sumber dan target sama; terjemahan tidak dilakukan."
        if catatan_deteksi:
            catatan = f"{catatan_deteksi} {catatan}"
        logger.info("terjemah dilewati: sumber=target=%s chars=%d status=sama",
                    target, len(teks))
        return {**dasar, "teks": teks, "sama": True, "pesan": catatan,
                "provider_dipakai": "tidak perlu", "catatan": catatan}

    # ---- pasangan yang melibatkan Bahasa Biak ----
    if sumber_efektif == "bi" or target == "bi":
        entri = muat_kamus()
        peta = _peta_dari_kamus(entri, sumber_efektif, target)
        draf, terpakai, unknown = terapkan_kamus(teks, peta)
        unknown_unik = sorted(set(unknown))

        if not unknown_unik:
            catatan = "Diterjemahkan dengan Kamus Biak (tanpa AI)."
            if catatan_deteksi:
                catatan = f"{catatan_deteksi} {catatan}"
            logger.info("terjemah sukses: provider=kamus chars=%d status=sukses", len(draf))
            return {**dasar, "teks": draf, "provider_dipakai": "kamus",
                    "terpakai_kamus": terpakai, "catatan": catatan}

        dipilih = _provider_aktif(provider)
        if not dipilih:
            st = status_ai()
            if not terpakai:
                pesan = _pesan_ai_tidak_aktif(st) + " Kamus Biak juga tidak menemukan padanan untuk teks ini."
                logger.warning("terjemah gagal: provider=kamus chars=%d status=gagal alasan=AI tidak aktif & kamus kosong",
                               len(teks))
                raise TerjemahError(pesan)
            pesan_ai = _pesan_ai_tidak_aktif(st)
            catatan = (
                "PERINGATAN: hasil ini hanya padanan Kamus Biak sebagian; "
                "kata di luar kamus belum diterjemahkan. " + pesan_ai
            )
            if catatan_deteksi:
                catatan = f"{catatan_deteksi} {catatan}"
            logger.warning("terjemah sukses sebagian: provider=kamus (sebagian) chars=%d status=sebagian",
                           len(draf))
            return {**dasar, "teks": draf, "provider_dipakai": "kamus (sebagian)",
                    "terpakai_kamus": terpakai, "kata_di_luar_kamus": unknown_unik[:40],
                    "peringatan": True, "catatan": catatan}

        hasil_bagian: list[str] = []
        berhasil_ai = 0
        pesan_gagal: list[str] = []
        for chunk in _potong(teks):
            draf_c, terpakai_c, unknown_c = terapkan_kamus(chunk, peta)
            unknown_c = [u for u in unknown_c if len(u) >= 2]
            if not unknown_c:
                hasil_bagian.append(draf_c)
                continue
            prompt = _prompt_terjemah(
                chunk, label_bahasa(sumber_efektif), label_bahasa(target),
                glosarium=[(t["dari"], t["ke"]) for t in terpakai_c],
                draft=draf_c, sumber_kode=sumber_efektif, target_kode=target,
            )
            jawab = _panggil_ai(prompt, dipilih, chunk, pembanding=draf_c)
            if jawab.get("ok"):
                hasil_bagian.append((jawab.get("jawaban") or "").strip())
                berhasil_ai += 1
            else:
                pesan_gagal.append(str(jawab.get("pesan") or "AI gagal."))
                # fallback hanya ke draf kamus (bukan teks asli mentah); bila
                # kamus juga kosong ditangani sebagai kegagalan di bawah.
                hasil_bagian.append(draf_c)

        if berhasil_ai == 0 and not terpakai:
            detail = pesan_gagal[0] if pesan_gagal else "AI tidak merespons."
            logger.warning("terjemah gagal: provider=kamus+%s chars=%d status=gagal",
                           dipilih, len(teks))
            raise TerjemahError(_pesan_ai_gagal(detail))

        hasil_teks = "\n\n".join(x for x in hasil_bagian if x).strip() or draf
        catatan_bits: list[str] = []
        if catatan_deteksi:
            catatan_bits.append(catatan_deteksi)
        catatan_bits.append(
            f"Kamus Biak dipakai untuk {len(terpakai)} padanan"
            + (f"; {len(unknown_unik)} kata di luar kamus ditangani AI." if berhasil_ai else ".")
        )
        if pesan_gagal:
            catatan_bits.append(
                "PERINGATAN: sebagian bagian gagal diterjemahkan AI dan memakai padanan kamus ("
                + "; ".join(sorted(set(pesan_gagal))[:2]) + ")."
            )
        if berhasil_ai:
            provider_dipakai = f"kamus+{dipilih}"
            status_sukses = "sukses" if not pesan_gagal else "sukses_sebagian"
        else:
            provider_dipakai = "kamus (sebagian)"
            status_sukses = "sebagian"
        logger.info("terjemah %s: provider=%s chars=%d", status_sukses,
                    provider_dipakai, len(hasil_teks))
        return {**dasar, "teks": hasil_teks, "provider_dipakai": provider_dipakai,
                "terpakai_kamus": terpakai, "ai_dipakai": bool(berhasil_ai),
                "kata_di_luar_kamus": unknown_unik[:40],
                "peringatan": bool(pesan_gagal) or not bool(berhasil_ai),
                "catatan": " ".join(catatan_bits).strip()}

    # ---- pasangan non-Biak: langsung ke AI, tanpa Kamus Biak ----
    dipilih = _provider_aktif(provider)
    if not dipilih:
        st = status_ai()
        pesan = _pesan_ai_tidak_aktif(st)
        logger.warning("terjemah gagal: provider=none chars=%d status=gagal alasan=AI tidak aktif",
                       len(teks))
        raise TerjemahError(pesan)

    hasil_bagian = []
    for chunk in _potong(teks):
        prompt = _prompt_terjemah(chunk, label_bahasa(sumber_efektif), label_bahasa(target),
                                  sumber_kode=sumber_efektif, target_kode=target)
        jawab = _panggil_ai(prompt, dipilih, chunk)
        if not jawab.get("ok"):
            pesan = str(jawab.get("pesan") or "AI tidak merespons.")
            logger.warning("terjemah gagal: provider=%s chars=%d status=gagal alasan=%s",
                           dipilih, len(teks), pesan)
            raise TerjemahError(_pesan_ai_gagal(pesan))
        hasil_bagian.append((jawab.get("jawaban") or "").strip())

    hasil_teks = "\n\n".join(x for x in hasil_bagian if x).strip()
    if not hasil_teks or _normalisasi_banding(hasil_teks) == _normalisasi_banding(teks):
        logger.warning("terjemah gagal: provider=%s chars=%d status=gagal alasan=output_sama_dengan_sumber",
                       dipilih, len(teks))
        raise TerjemahError(_pesan_ai_gagal(
            "AI mengembalikan teks yang sama dengan sumber; terjemahan tidak terjadi."))

    catatan = catatan_deteksi
    logger.info("terjemah sukses: provider=%s chars=%d status=sukses",
                dipilih, len(hasil_teks))
    return {**dasar, "teks": hasil_teks, "provider_dipakai": dipilih,
            "ai_dipakai": True, "catatan": catatan, "peringatan": False}


# ----------------------------------------------------------- ekspor & disk
def buat_docx(judul: str, teks: str, meta: dict | None = None) -> bytes:
    from docx import Document
    from docx.oxml.ns import qn
    from docx.shared import Pt

    meta = meta or {}
    kode_target = (meta.get("bahasa_target") or "id").lower()
    font = {"zh": "SimSun", "ja": "Yu Mincho"}.get(kode_target, "Times New Roman")
    doc = Document()
    normal = doc.styles["Normal"]
    normal.font.name = font
    normal.font.size = Pt(11)
    try:
        rpr = normal.element.get_or_add_rPr()
        rfonts = rpr.get_or_add_rFonts()
        rfonts.set(qn("w:eastAsia"), font)
    except Exception:
        pass

    kepala = doc.add_paragraph()
    run = kepala.add_run(judul or "Terjemahan Dokumen")
    run.bold = True
    run.font.size = Pt(14)
    run.font.name = font

    baris_meta = []
    if meta.get("nama_file"):
        baris_meta.append(f"Berkas: {meta['nama_file']}")
    if meta.get("sumber_label") and meta.get("target_label"):
        baris_meta.append(f"Bahasa: {meta['sumber_label']} → {meta['target_label']}")
    if baris_meta:
        p_meta = doc.add_paragraph(" · ".join(baris_meta))
        for r in p_meta.runs:
            r.font.size = Pt(9)

    for baris in (teks or "").split("\n"):
        par = doc.add_paragraph(baris)
        for r in par.runs:
            r.font.name = font

    catatan = doc.add_paragraph()
    r_catatan = catatan.add_run(CATATAN_OTOMATIS)
    r_catatan.italic = True
    r_catatan.font.size = Pt(9)

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def buat_pdf(judul: str, teks: str, meta: dict | None = None) -> bytes:
    import html as H

    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import cm
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.cidfonts import UnicodeCIDFont
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

    meta = meta or {}
    kode_target = (meta.get("bahasa_target") or "id").lower()
    font = {"zh": "STSong-Light", "ja": "HeiseiMin-W3"}.get(kode_target, "Helvetica")
    if kode_target in ("zh", "ja"):
        try:
            pdfmetrics.registerFont(UnicodeCIDFont(font))
        except Exception:
            font = "Helvetica"

    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=A4, topMargin=2.2 * cm, bottomMargin=2.2 * cm,
        leftMargin=2.5 * cm, rightMargin=2.5 * cm,
        title=judul or "Terjemahan Dokumen",
    )
    st_judul = ParagraphStyle("J", fontName=font, fontSize=14, leading=20, spaceAfter=6)
    st_meta = ParagraphStyle("M", fontName=font, fontSize=9, leading=13,
                             textColor="#6B6152", spaceAfter=10)
    opsi_isi = {"fontName": font, "fontSize": 11, "leading": 17, "spaceAfter": 6}
    if kode_target in ("zh", "ja"):
        opsi_isi["wordWrap"] = "CJK"
    st_isi = ParagraphStyle("I", **opsi_isi)
    st_catatan = ParagraphStyle("C", fontName=font, fontSize=8, leading=11,
                                textColor="#6B6152")

    cerita = [Paragraph(H.escape(judul or "Terjemahan Dokumen"), st_judul)]
    baris_meta = []
    if meta.get("nama_file"):
        baris_meta.append(f"Berkas: {meta['nama_file']}")
    if meta.get("sumber_label") and meta.get("target_label"):
        baris_meta.append(f"Bahasa: {meta['sumber_label']} → {meta['target_label']}")
    if baris_meta:
        cerita.append(Paragraph(H.escape(" · ".join(baris_meta)), st_meta))
    cerita.append(Spacer(1, 6))

    for baris in (teks or "").split("\n"):
        if baris.strip():
            cerita.append(Paragraph(H.escape(baris), st_isi))
        else:
            cerita.append(Spacer(1, 6))
    cerita.append(Spacer(1, 12))
    cerita.append(Paragraph(H.escape(CATATAN_OTOMATIS), st_catatan))

    try:
        doc.build(cerita)
    except Exception as exc:
        raise TerjemahError(f"PDF belum dapat dibuat: {exc}") from exc
    return buf.getvalue()


def simpan_ke_disk(nama_file_asli: str, data_asli: bytes, teks_hasil: str,
                   judul: str, meta: dict | None = None) -> dict:
    """Simpan berkas asli + hasil (.txt/.docx) ke media/translations/<folder>/."""
    root = folder_penyimpanan()
    folder = uuid.uuid4().hex
    dirpath = root / folder
    dirpath.mkdir(parents=True, exist_ok=True)

    ext = Path(nama_file_asli or "").suffix.lower()
    if ext not in EKSTENSI:
        ext = ".bin"
    dasar = get_valid_filename(Path(nama_file_asli or "dokumen").stem)[:100] or "dokumen"
    nama_aman = f"{dasar}{ext}"
    (dirpath / nama_aman).write_bytes(data_asli)

    nama_txt = "hasil.txt"
    nama_docx = "hasil.docx"
    (dirpath / nama_txt).write_text(teks_hasil or "", encoding="utf-8")

    meta_lengkap = dict(meta or {})
    meta_lengkap.setdefault("nama_file", nama_file_asli)
    docx_bytes = buat_docx(judul, teks_hasil, meta_lengkap)
    (dirpath / nama_docx).write_bytes(docx_bytes)

    return {
        "folder": folder,
        "berkas_asli": nama_aman,
        "berkas_hasil_txt": nama_txt,
        "berkas_hasil_docx": nama_docx,
    }


def jalur_berkas_asli(riwayat) -> Path | None:
    """Path aman berkas asli tersimpan; ``None`` bila tidak ada/di luar folder."""
    if not getattr(riwayat, "folder", "") or not getattr(riwayat, "berkas_asli", ""):
        return None
    try:
        root = folder_penyimpanan().resolve()
        jalur = (root / riwayat.folder / riwayat.berkas_asli).resolve()
        jalur.relative_to(root)
    except (OSError, ValueError):
        return None
    return jalur if jalur.is_file() else None
