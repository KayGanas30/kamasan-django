#!/usr/bin/env python
"""Ekstrak kamus Biak–Indonesia dari PDF/teks (mis. Suparno 1977) ke JSON.

Skrip ini TIDAK mengarang entri: hanya pasangan kata yang benar-benar ada di
berkas sumber yang diambil. Format teks yang didukung (dideteksi otomatis per
baris)::

    kata_biak = arti Indonesia
    kata_biak : arti Indonesia
    kata_biak - arti Indonesia
    kata_biak <TAB> arti Indonesia
    kata_biak | arti Indonesia
    1. kata_biak = arti Indonesia

Berkas sumber boleh berupa ``.pdf``, ``.txt``, ``.tsv``, ``.csv``, ``.docx``,
atau ``.json``. Hasil disimpan sebagai JSON berformat sama dengan
``data/kamus_biak.json`` (field ``sumber`` dan ``status_validasi`` ikut diisi).

Contoh pemakaian::

    .venv-django\\Scripts\\python.exe scripts\\import_kamus_suparno.py ^
        --input "data/Suparno_1977_Kamus_Biak.pdf" ^
        --output data/kamus_biak_suparno.json ^
        --gabung-ke data/kamus_biak.json ^
        --sumber suparno-1977 --status-validasi belum

Setelah digabung ke ``data/kamus_biak.json``, jalankan::

    .venv-django\\Scripts\\python.exe scripts\\import_kamus_biak.py
"""

from __future__ import annotations

import argparse
import io
import json
import re
import sys
from pathlib import Path

AKAR = Path(__file__).resolve().parent.parent
DEFAULT_OUTPUT = AKAR / "data" / "kamus_biak_suparno.json"
KOLOM_ENTRI = ("kata_biak", "arti_id", "arti_en", "arti_nl", "arti_zh",
               "arti_ja", "kategori", "jenis", "sumber", "status_validasi")

_PREFIX_NOMOR = re.compile(r"^\s*(?:\d+[\.\)]|[a-zA-Z][\.\)])\s+")
_PREFIX_BULLET = re.compile(r"^\s*[-•*]\s+")
_POLA_BIAK = re.compile(r"^[^\W\d_]+(?:[ '\-’][^\W\d_]+)*$", re.UNICODE)
_HEADER_BIAK = {"kata", "biak", "bahasa", "indonesia", "no", "nomor", "daftar"}
_HEADER_ARTI = {"arti", "terjemahan", "meaning", "keterangan", "indonesia"}


def baca_teks_file(path: str | Path) -> str:
    """Baca teks dari PDF/DOCX/TXT/TSV/CSV. PDF memakai pdfplumber (fallback PyPDF2)."""
    jalur = Path(path)
    if not jalur.is_file():
        raise FileNotFoundError(f"Berkas sumber tidak ditemukan: {jalur}")
    ext = jalur.suffix.lower()
    data = jalur.read_bytes()

    if ext == ".pdf":
        try:
            import pdfplumber

            with pdfplumber.open(io.BytesIO(data)) as pdf:
                halaman = [(p.extract_text() or "") for p in pdf.pages]
            teks = "\n".join(halaman).strip()
            if teks:
                return teks
        except Exception:
            pass
        try:
            from PyPDF2 import PdfReader

            reader = PdfReader(io.BytesIO(data))
            return "\n".join((p.extract_text() or "") for p in reader.pages)
        except Exception as exc:
            raise ValueError(f"PDF tidak dapat dibaca: {exc}") from exc

    if ext == ".docx":
        try:
            from docx import Document

            dok = Document(io.BytesIO(data))
            baris = [(p.text or "") for p in dok.paragraphs]
            for tabel in dok.tables:
                for row in tabel.rows:
                    baris.append("\t".join((c.text or "").strip() for c in row.cells))
            return "\n".join(baris)
        except Exception as exc:
            raise ValueError(f"DOCX tidak dapat dibaca: {exc}") from exc

    if ext in (".txt", ".tsv", ".csv", ".md", ""):
        return data.decode("utf-8-sig", errors="replace")

    if ext == ".json":
        return data.decode("utf-8-sig", errors="replace")

    # Coba tebak sebagai teks biasa
    return data.decode("utf-8-sig", errors="replace")


def _pisah_baris(baris: str) -> tuple[str, str] | None:
    """Pisahkan satu baris menjadi (kata_biak, arti) berdasarkan separator."""
    teks = baris.strip()
    if not teks or teks.startswith("#") or teks.startswith("//"):
        return None
    teks = _PREFIX_NOMOR.sub("", teks)
    teks = _PREFIX_BULLET.sub("", teks).strip()
    if not teks:
        return None

    kandidat: list[tuple[str, str]] = []
    if "\t" in teks:
        kiri, kanan = teks.split("\t", 1)
        kandidat.append((kiri, kanan))
    for sep in ("=", ":", "|"):
        if sep in teks:
            kiri, kanan = teks.split(sep, 1)
            kandidat.append((kiri, kanan))
            break
    m = re.search(r"\s+[–—-]\s+", teks)
    if m:
        kandidat.append((teks[:m.start()], teks[m.end():]))
    m2 = re.match(r"^([^\s].{0,60}?)\s{2,}(.+)$", teks)
    if m2:
        kandidat.append((m2.group(1), m2.group(2)))

    for kiri, kanan in kandidat:
        biak = re.sub(r"\s+", " ", kiri).strip(" .;,")
        arti = re.sub(r"\s+", " ", kanan).strip(" .;,")
        if not biak or not arti:
            continue
        if biak.lower() in _HEADER_BIAK or arti.lower() in _HEADER_ARTI:
            continue
        if len(biak) > 80 or not _POLA_BIAK.fullmatch(biak):
            continue
        if re.fullmatch(r"[\d\W_]+", arti, re.UNICODE):
            continue
        return biak, arti[:255]
    return None


_POLA_SUPARNO = re.compile(
    r"^(?P<kata>[A-Za-z][A-Za-z'’\-]{0,29})"
    r"(?:\s+(?P<rom>[IVX]{1,4}))?"
    r"(?:\s*\((?P<ket>[^)]{0,60})\))?"
    r"\s+(?P<arti>.{2,180}?)\s*:\s*(?P<contoh>.*)$"
)
_KATA_HEADER = {
    "maksud", "tujuan", "pertama", "kedua", "ketiga", "pada", "dalam",
    "bab", "daftar", "kata", "pengantar", "prakata", "pendahuluan",
    "catatan", "keterangan", "contoh", "misalnya",
}


def _buat_entri(kata: str, arti_id: str = "", arti_en: str = "", jenis: str = "",
                sumber: str = "suparno-1977", status_validasi: str = "belum",
                kategori: str = "sehari-hari") -> dict:
    return {
        "kata_biak": (kata or "").strip()[:150],
        "arti_id": (arti_id or "").strip()[:255],
        "arti_en": (arti_en or "").strip()[:255],
        "arti_nl": "",
        "arti_zh": "",
        "arti_ja": "",
        "kategori": (kategori or "sehari-hari")[:50],
        "jenis": (jenis or "").strip()[:50],
        "sumber": (sumber or "suparno-1977")[:80],
        "status_validasi": (status_validasi or "belum")[:30],
    }


def _parse_baris_suparno(baris: str) -> tuple[str, str] | None:
    """Parse satu baris entri kamus Suparno (format: kata [ROM] [(ket)] arti: contoh)."""
    teks = re.sub(r"[\xb7•\u2022]+", " ", baris or "")
    teks = re.sub(r"\s+", " ", teks).strip()
    m = _POLA_SUPARNO.match(teks)
    if not m:
        return None
    kata = m.group("kata").strip("'’-")
    arti = m.group("arti").strip()
    if not kata or kata.lower() in _KATA_HEADER:
        return None
    if re.search(r"\b(?:lih|lib|lihat)\.\s", arti.lower()):
        return None
    arti = re.sub(r"^(?:[1Il][\.\)]|[1-9][\.\)])\s*", "", arti).strip()
    arti = re.sub(r"\s+", " ", arti).strip(" .,:;")
    if len(arti) < 2 or not re.search(r"[A-Za-zÀ-ÿ]", arti):
        return None
    if len(arti) > 200:
        arti = arti[:200].rsplit(" ", 1)[0] if " " in arti[:200] else arti[:200]
    return kata[:150], arti[:255]


def _baris_x0(crop) -> list[tuple[float, str]]:
    try:
        words = crop.extract_words(x_tolerance=1, y_tolerance=2)
    except Exception:
        return []
    lines: list[dict] = []
    for w in sorted(words, key=lambda z: (round(z["top"]), z["x0"])):
        if not lines or abs(lines[-1]["top"] - w["top"]) > 3:
            lines.append({"top": w["top"], "x0": w["x0"], "words": [w["text"]]})
        else:
            lines[-1]["words"].append(w["text"])
            lines[-1]["x0"] = min(lines[-1]["x0"], w["x0"])
    return [(b["x0"], " ".join(b["words"])) for b in lines]


def _dua_kolom(page) -> bool:
    try:
        words = page.extract_words(x_tolerance=1, y_tolerance=2)
    except Exception:
        return False
    if len(words) < 80:
        return False
    mid = page.width / 2.0
    cross = sum(1 for x in words if x["x0"] < mid - 5 and x["x1"] > mid + 5)
    kiri = sum(1 for x in words if x["x1"] <= mid + 2)
    kanan = sum(1 for x in words if x["x0"] >= mid - 2)
    return cross <= max(2, int(len(words) * 0.01)) and min(kiri, kanan) >= 30


def _entri_dari_kolom(page, x0: float, x1: float,
                      sumber: str, status_validasi: str) -> list[tuple[str, str]]:
    h = page.height
    crop = page.crop((x0, h * 0.05, x1, h * 0.94))
    baris = _baris_x0(crop)
    body = [(x, t) for x, t in baris if len(t.strip()) > 3]
    if not body:
        return []
    xs = sorted(x for x, _ in body)
    margin = xs[int(len(xs) * 0.05)]
    hasil = []
    for x, teks in baris:
        if len(teks.strip()) <= 3:
            continue
        # Baris entri baru dimulai dekat margin kiri kolom; baris lanjutan menjorok.
        if x > margin + 6.5:
            continue
        pas = _parse_baris_suparno(teks)
        if pas:
            hasil.append(pas)
    return hasil


def _gabung_sense(entri: list[dict]) -> list[dict]:
    """Gabungkan beberapa homonim/sense dengan kata Biak sama (dari sumber)."""
    indeks: dict[str, dict] = {}
    urutan: list[str] = []
    for e in entri:
        kunci = (e.get("kata_biak") or "").casefold()
        if not kunci:
            continue
        if kunci not in indeks:
            indeks[kunci] = dict(e)
            urutan.append(kunci)
            continue
        lama = indeks[kunci]
        for kolom in ("arti_id", "arti_en"):
            baru = (e.get(kolom) or "").strip()
            isi_lama = (lama.get(kolom) or "").strip()
            if baru and baru.casefold() not in isi_lama.casefold():
                gabung = f"{isi_lama}; {baru}" if isi_lama else baru
                if len(gabung) <= 255:
                    lama[kolom] = gabung
        if not lama.get("jenis") and e.get("jenis"):
            lama["jenis"] = e["jenis"]
    return [indeks[k] for k in urutan]


def _ekstrak_pdf_suparno(path: str | Path, sumber: str, status_validasi: str) -> list[dict]:
    """Ekstrak kamus Suparno dari PDF dua kolom (layout-aware)."""
    try:
        import pdfplumber
    except Exception:
        return []
    try:
        with pdfplumber.open(Path(path)) as pdf:
            semua: list[tuple[str, str]] = []
            for page in pdf.pages:
                w = page.width
                if _dua_kolom(page):
                    kandidat = (_entri_dari_kolom(page, 0, w / 2 - 2, sumber, status_validasi)
                                + _entri_dari_kolom(page, w / 2 + 2, w, sumber, status_validasi))
                else:
                    kandidat = _entri_dari_kolom(page, 0, w, sumber, status_validasi)
                # Halaman judul/pendahuluan yang hanya punya sedikit kecocokan dilewati.
                if len(kandidat) >= 4:
                    semua.extend(kandidat)
    except Exception:
        return []
    if not semua:
        return []
    entri = [_buat_entri(kata, arti_id=arti, sumber=sumber,
                         status_validasi=status_validasi)
             for kata, arti in semua]
    return _gabung_sense(entri)


def _ekstrak_toolbox_dari_teks(teks: str, sumber: str, status_validasi: str) -> list[dict]:
    """Ekstrak format Toolbox/MDF (Oxford Biak Database: \\lx, \\ge, \\de, \\ps)."""
    teks = teks or ""
    if "\\lx " not in teks:
        return []
    mentah: list[dict] = []
    lx = ""
    ge: list[str] = []
    de: list[str] = []
    ps: list[str] = []

    def flush() -> None:
        nonlocal lx, ge, de, ps
        if lx:
            gloss = "; ".join(dict.fromkeys(x for x in ge if x))
            if not gloss:
                gloss = "; ".join(dict.fromkeys(x for x in de if x))
            if gloss:
                mentah.append(_buat_entri(
                    lx, arti_id="", arti_en=gloss[:255],
                    jenis=(ps[0] if ps else ""), sumber=sumber,
                    status_validasi=status_validasi,
                ))
        lx = ""; ge = []; de = []; ps = []

    for baris in teks.splitlines():
        b = baris.strip()
        if b.startswith("\\lx "):
            flush()
            lx = b[4:].strip()
        elif not lx:
            continue
        elif b.startswith("\\ge "):
            ge.append(b[4:].strip())
        elif b.startswith("\\de "):
            de.append(b[4:].strip())
        elif b.startswith("\\ps "):
            ps.append(b[4:].strip())
        elif not b:
            flush()
    flush()
    return _gabung_sense(mentah)


def ekstrak_pasangan_dari_teks(teks: str, sumber: str = "suparno-1977",
                               status_validasi: str = "belum") -> list[dict]:
    """Ekstrak pasangan kata Biak–Indonesia dari teks mentah (deteksi format)."""
    teks = teks or ""
    if "\\lx " in teks:
        return _ekstrak_toolbox_dari_teks(teks, sumber, status_validasi)
    hasil: list[dict] = []
    terlihat: set[str] = set()
    for baris in teks.splitlines():
        pasangan = _pisah_baris(baris)
        if not pasangan:
            continue
        biak, arti = pasangan
        kunci = biak.casefold()
        if kunci in terlihat:
            continue
        terlihat.add(kunci)
        hasil.append(_buat_entri(biak, arti_id=arti, sumber=sumber,
                                 status_validasi=status_validasi))
    return hasil


def ekstrak_pasangan_dari_file(path: str | Path, sumber: str = "suparno-1977",
                               status_validasi: str = "belum") -> list[dict]:
    jalur = Path(path)
    if jalur.suffix.lower() == ".pdf":
        entri_pdf = _ekstrak_pdf_suparno(jalur, sumber, status_validasi)
        if entri_pdf:
            return entri_pdf
    teks = baca_teks_file(jalur)
    return ekstrak_pasangan_dari_teks(teks, sumber=sumber, status_validasi=status_validasi)


def _tulis_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def gabung_ke_json(entri_baru: list[dict], path_json: str | Path,
                   timpa: bool = False) -> dict:
    """Gabungkan entri hasil ekstraksi ke berkas JSON kamus yang ada."""
    jalur = Path(path_json)
    if jalur.is_file():
        try:
            data = json.loads(jalur.read_text(encoding="utf-8-sig"))
        except ValueError as exc:
            raise ValueError(f"JSON tujuan tidak valid: {jalur}: {exc}") from exc
        if not isinstance(data, dict):
            data = {"meta": {}, "entri": data if isinstance(data, list) else []}
    else:
        data = {}
    if not isinstance(data.get("meta"), dict):
        data["meta"] = {}
    if not isinstance(data.get("entri"), list):
        data["entri"] = []
    data["meta"].setdefault("bahasa", "Biak")
    data["meta"].setdefault("kategori", ["sehari-hari", "formal"])

    indeks = {}
    for i, e in enumerate(data["entri"]):
        if isinstance(e, dict) and e.get("kata_biak"):
            indeks[str(e["kata_biak"]).casefold()] = i

    ditambah = diperbarui = dilewati = 0
    for entri in entri_baru:
        if not isinstance(entri, dict) or not entri.get("kata_biak"):
            dilewati += 1
            continue
        lengkap = {k: str(entri.get(k) or "") for k in KOLOM_ENTRI}
        lengkap["kategori"] = lengkap["kategori"] or "sehari-hari"
        lengkap["sumber"] = lengkap["sumber"] or "suparno-1977"
        lengkap["status_validasi"] = lengkap["status_validasi"] or "belum"
        kunci = lengkap["kata_biak"].casefold()
        if kunci in indeks:
            if timpa:
                data["entri"][indeks[kunci]] = lengkap
                diperbarui += 1
            else:
                dilewati += 1
            continue
        indeks[kunci] = len(data["entri"])
        data["entri"].append(lengkap)
        ditambah += 1

    _tulis_json(jalur, data)
    return {
        "path": str(jalur),
        "ditambah": ditambah,
        "diperbarui": diperbarui,
        "dilewati": dilewati,
        "total_entri": len(data["entri"]),
    }


def impor_dari_file(input_path: str | Path, output_path: str | Path | None = None,
                    sumber: str = "suparno-1977", status_validasi: str = "belum",
                    gabung_ke: str | Path | None = None, timpa: bool = False) -> dict:
    """Ekstrak berkas sumber ke JSON output dan (opsional) gabungkan ke JSON kamus."""
    entri = ekstrak_pasangan_dari_file(input_path, sumber=sumber,
                                       status_validasi=status_validasi)
    output = Path(output_path) if output_path else DEFAULT_OUTPUT
    data_out = {
        "meta": {
            "bahasa": "Biak",
            "versi": "import",
            "sumber": sumber,
            "status_validasi": status_validasi,
            "catatan": (
                "Hasil ekstraksi otomatis dari berkas sumber lokal; "
                "periksa dan validasi dengan penutur asli sebelum dipakai resmi."
            ),
        },
        "entri": entri,
    }
    _tulis_json(output, data_out)
    hasil = {"input": str(input_path), "output": str(output), "jumlah": len(entri),
             "sumber": sumber, "status_validasi": status_validasi}
    if gabung_ke:
        hasil["gabung"] = gabung_ke_json(entri, gabung_ke, timpa=timpa)
    return hasil


def main(argv: list[str] | None = None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    parser = argparse.ArgumentParser(
        description="Ekstrak kamus Biak–Indonesia dari PDF/teks ke JSON.")
    parser.add_argument("--input", required=True,
                        help="Berkas sumber (.pdf/.txt/.tsv/.csv/.docx/.json)")
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT),
                        help=f"JSON hasil ekstraksi (bawaan: {DEFAULT_OUTPUT})")
    parser.add_argument("--gabung-ke", default=None,
                        help="Opsional: gabungkan hasil ke JSON kamus, mis. data/kamus_biak.json")
    parser.add_argument("--sumber", default="suparno-1977",
                        help="Nilai field sumber (mis. suparno-1977, oxford, talking-dictionary)")
    parser.add_argument("--status-validasi", default="belum",
                        help="Nilai field status_validasi: belum/sebagian/tervalidasi")
    parser.add_argument("--timpa", action="store_true",
                        help="Timpa entri yang kata Biaknya sudah ada saat menggabung")
    args = parser.parse_args(argv)
    try:
        hasil = impor_dari_file(
            args.input, output_path=args.output, sumber=args.sumber,
            status_validasi=args.status_validasi, gabung_ke=args.gabung_ke,
            timpa=args.timpa,
        )
    except Exception as exc:
        print(f"GAGAL: {exc}", file=sys.stderr)
        return 1
    print(f"Diekstrak {hasil['jumlah']} entri kamus Biak dari {hasil['input']}.")
    print(f"Disimpan ke {hasil['output']} (sumber={hasil['sumber']}, "
          f"status_validasi={hasil['status_validasi']}).")
    if "gabung" in hasil:
        g = hasil["gabung"]
        print(f"Digabung ke {g['path']}: {g['ditambah']} ditambah, "
              f"{g['diperbarui']} diperbarui, {g['dilewati']} dilewati; "
              f"total {g['total_entri']} entri.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
