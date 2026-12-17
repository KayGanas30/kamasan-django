"""Layanan Kamus Bahasa Biak: pencarian, seed JSON, dan integrasi MATA KAMASAN.

Modul ini dipakai oleh halaman Kamus Biak (``kamus_biak.views``) dan oleh
MATA KAMASAN (``mata_kamasan.persona``). Semua akses database dibungkus
penanganan galat agar MATA KAMASAN tetap berjalan walau tabel kamus belum
dimigrasi atau sedang terkunci.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from django.conf import settings

from .models import KamusBiak

# Pilihan bahasa target sesuai urutan yang diminta.
BAHASA = {
    "id": {"label": "Indonesia", "kolom": "arti_id"},
    "en": {"label": "Inggris", "kolom": "arti_en"},
    "nl": {"label": "Belanda", "kolom": "arti_nl"},
    "zh": {"label": "China", "kolom": "arti_zh"},
    "ja": {"label": "Jepang", "kolom": "arti_ja"},
}

KATEGORI = (
    ("sehari-hari", "Sehari-hari"),
    ("formal", "Formal"),
)

KOSONG = "belum tersedia"

KOLOM_ARTI = ("arti_id", "arti_en", "arti_nl", "arti_zh", "arti_ja")


def jalur_json() -> Path:
    """Lokasi berkas seed: ``<BASE_DIR>/data/kamus_biak.json``."""
    return Path(settings.BASE_DIR) / "data" / "kamus_biak.json"


def muat_json() -> dict:
    """Baca berkas seed JSON dengan aman; kembalikan ``{}`` bila gagal."""
    jalur = jalur_json()
    try:
        data = json.loads(jalur.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError, UnicodeDecodeError):
        return {"meta": {}, "entri": []}
    if not isinstance(data, dict):
        return {"meta": {}, "entri": []}
    if not isinstance(data.get("entri"), list):
        data["entri"] = []
    if not isinstance(data.get("meta"), dict):
        data["meta"] = {}
    return data


def meta() -> dict:
    return muat_json().get("meta") or {}


def label_bahasa(kode: str) -> str:
    return (BAHASA.get(kode) or BAHASA["id"])["label"]


def _bersih(teks) -> str:
    return str(teks or "").strip()


def _baris_ke_dict(obj: KamusBiak, bahasa: str = "id") -> dict:
    kode = bahasa if bahasa in BAHASA else "id"
    kolom = BAHASA[kode]["kolom"]
    mentah = _bersih(getattr(obj, kolom, ""))
    return {
        "id": obj.pk,
        "kata_biak": _bersih(obj.kata_biak),
        "arti_id": _bersih(obj.arti_id),
        "arti_en": _bersih(obj.arti_en),
        "arti_nl": _bersih(obj.arti_nl),
        "arti_zh": _bersih(obj.arti_zh),
        "arti_ja": _bersih(obj.arti_ja),
        "kategori": _bersih(obj.kategori),
        "jenis": _bersih(obj.jenis),
        "sumber": _bersih(getattr(obj, "sumber", "")) or "seed-kejadian",
        "status_validasi": _bersih(getattr(obj, "status_validasi", "")) or "belum",
        "arti_target": mentah or KOSONG,
        "arti_target_kosong": not bool(mentah),
        "bahasa_target": kode,
        "bahasa_label": BAHASA[kode]["label"],
    }


def _entri_json_ke_dict(item: dict, bahasa: str = "id") -> dict:
    kode = bahasa if bahasa in BAHASA else "id"
    kolom = BAHASA[kode]["kolom"]
    mentah = _bersih(item.get(kolom, ""))
    return {
        "id": None,
        "kata_biak": _bersih(item.get("kata_biak")),
        "arti_id": _bersih(item.get("arti_id")),
        "arti_en": _bersih(item.get("arti_en")),
        "arti_nl": _bersih(item.get("arti_nl")),
        "arti_zh": _bersih(item.get("arti_zh")),
        "arti_ja": _bersih(item.get("arti_ja")),
        "kategori": _bersih(item.get("kategori")),
        "jenis": _bersih(item.get("jenis")),
        "sumber": _bersih(item.get("sumber")) or "seed-kejadian",
        "status_validasi": _bersih(item.get("status_validasi")) or "belum",
        "arti_target": mentah or KOSONG,
        "arti_target_kosong": not bool(mentah),
        "bahasa_target": kode,
        "bahasa_label": BAHASA[kode]["label"],
    }


def semua_entri(bahasa: str = "id") -> list[dict]:
    """Seluruh entri dari database; bila tabel belum ada, pakai seed JSON."""
    try:
        return [_baris_ke_dict(o, bahasa) for o in KamusBiak.objects.all()]
    except Exception:
        data = muat_json().get("entri") or []
        return [_entri_json_ke_dict(e, bahasa) for e in data if isinstance(e, dict)]


def jumlah_entri() -> int:
    try:
        return KamusBiak.objects.count()
    except Exception:
        return len([e for e in (muat_json().get("entri") or []) if isinstance(e, dict)])


def cari_entri(kata: str = "", arti: str = "", kategori: str = "",
               bahasa: str = "id") -> list[dict]:
    """Pencarian halaman Kamus Biak.

    - ``kata``: cocok sebagian pada kata Biak (tidak peka huruf besar/kecil).
    - ``arti``: cocok sebagian pada arti Indonesia.
    - ``kategori``: tepat ``sehari-hari`` atau ``formal``.
    - ``bahasa``: kode bahasa target untuk kolom padanan.
    """
    kode = bahasa if bahasa in BAHASA else "id"
    kategori = _bersih(kategori).lower()
    if kategori not in {k for k, _ in KATEGORI}:
        kategori = ""
    kata = _bersih(kata)
    arti = _bersih(arti)
    try:
        qs = KamusBiak.objects.all()
        if kata:
            qs = qs.filter(kata_biak__icontains=kata)
        if arti:
            qs = qs.filter(arti_id__icontains=arti)
        if kategori:
            qs = qs.filter(kategori__iexact=kategori)
        hasil = [_baris_ke_dict(o, kode) for o in qs]
        if kata:
            rendah = kata.casefold()
            hasil.sort(key=lambda e: (
                0 if e["kata_biak"].casefold() == rendah
                else 1 if e["kata_biak"].casefold().startswith(rendah) else 2,
                e["kata_biak"].casefold(),
            ))
        return hasil
    except Exception:
        hasil = []
        for e in semua_entri(kode):
            if kata and kata.lower() not in e["kata_biak"].lower():
                continue
            if arti and arti.lower() not in e["arti_id"].lower():
                continue
            if kategori and e["kategori"].lower() != kategori:
                continue
            hasil.append(e)
        return hasil


def _pola_kata(kata: str) -> re.Pattern:
    return re.compile(r"(?<!\w)" + re.escape(kata.casefold()) + r"(?!\w)", re.IGNORECASE)


def cari_istilah(teks: str, batas: int = 8) -> list[dict]:
    """Temukan istilah Biak yang disebut utuh dalam teks pengguna.

    Pencocokan memakai batas kata agar ``su`` tidak cocok dengan ``susun``.
    Istilah multi-kata (mis. ``Mansren Yesus``) diperiksa lebih dulu.
    """
    teks = _bersih(teks)
    if not teks:
        return []
    entri = semua_entri("id")
    kandidat = sorted(
        [e for e in entri if e.get("kata_biak")],
        key=lambda e: len(e["kata_biak"]),
        reverse=True,
    )
    cocok: list[dict] = []
    terpakai: set[str] = set()
    for e in kandidat:
        kata = e["kata_biak"]
        if kata.casefold() in terpakai:
            continue
        if _pola_kata(kata).search(teks):
            terpakai.add(kata.casefold())
            cocok.append(e)
            if len(cocok) >= batas:
                break
    return cocok


def _nilai_atau_kosong(entri: dict, kode: str) -> str:
    return _bersih(entri.get(f"arti_{kode}")) or KOSONG


def baris_definisi(entri: dict) -> str:
    """Satu baris definisi lengkap untuk ditampilkan sebelum jawaban AI."""
    lain = " | ".join(
        f"{BAHASA[k]['label']}: {_nilai_atau_kosong(entri, k)}"
        for k in ("en", "nl", "zh", "ja")
    )
    return (
        f"- {entri.get('kata_biak', '')}: {_bersih(entri.get('arti_id')) or KOSONG} "
        f"({lain}; kategori: {_bersih(entri.get('kategori')) or '-'}; "
        f"jenis: {_bersih(entri.get('jenis')) or '-'})"
    )


def blok_prompt(entri: list[dict]) -> str:
    """Blok definisi ringkas untuk dimasukkan ke prompt MATA KAMASAN."""
    return "\n".join(baris_definisi(e) for e in entri if isinstance(e, dict))


def blok_jawaban(entri: list[dict]) -> str:
    """Awalan jawaban yang menampilkan definisi kamus sebelum penjelasan AI."""
    if not entri:
        return ""
    return "Definisi Kamus Biak:\n" + "\n".join(baris_definisi(e) for e in entri)


def tambah_entri(data: dict) -> tuple[KamusBiak, bool]:
    """Tambah atau perbarui satu entri manual (kunci dicocokkan tanpa peka huruf)."""
    kata = _bersih(data.get("kata_biak"))[:150]
    if not kata:
        raise ValueError("Kata Biak wajib diisi.")
    kategori = _bersih(data.get("kategori")).lower()
    if kategori not in {k for k, _ in KATEGORI}:
        kategori = "sehari-hari"
    nilai = {
        "arti_id": _bersih(data.get("arti_id"))[:255],
        "arti_en": _bersih(data.get("arti_en"))[:255],
        "arti_nl": _bersih(data.get("arti_nl"))[:255],
        "arti_zh": _bersih(data.get("arti_zh"))[:255],
        "arti_ja": _bersih(data.get("arti_ja"))[:255],
        "kategori": kategori[:50],
        "jenis": _bersih(data.get("jenis"))[:50],
    }
    sumber = _bersih(data.get("sumber"))[:80]
    status_validasi = _bersih(data.get("status_validasi"))[:30]
    obj = KamusBiak.objects.filter(kata_biak__iexact=kata).first()
    if obj is None:
        obj = KamusBiak(kata_biak=kata, sumber=sumber or "manual",
                        status_validasi=status_validasi or "belum")
        dibuat = True
    else:
        dibuat = False
        if sumber:
            obj.sumber = sumber
        if status_validasi:
            obj.status_validasi = status_validasi
    for kolom, isi in nilai.items():
        setattr(obj, kolom, isi)
    obj.save()
    return obj, dibuat
