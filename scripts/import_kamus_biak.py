#!/usr/bin/env python
"""Impor seed Kamus Bahasa Biak ke database Kamasan (SQLite/PostgreSQL).

Cara pakai (dari akar proyek, tanpa restart server):

    .venv-django\\Scripts\\python.exe scripts\\import_kamus_biak.py

Skrip ini:
1. membaca ``data/kamus_biak.json``;
2. memastikan migrasi app ``kamus_biak`` sudah diterapkan (hanya bila perlu);
3. memasukkan/memperbarui entri secara idempoten (aman diulang);
4. mencoba ulang sebentar bila SQLite sedang terkunci oleh server yang berjalan.

Tidak menyentuh proses server, tunnel, maupun berkas konfigurasi.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

AKAR = Path(__file__).resolve().parent.parent
if str(AKAR) not in sys.path:
    sys.path.insert(0, str(AKAR))

KOLOM = ("kata_biak", "arti_id", "arti_en", "arti_nl", "arti_zh", "arti_ja",
         "kategori", "jenis", "sumber", "status_validasi")
MAKS = {
    "kata_biak": 150,
    "arti_id": 255,
    "arti_en": 255,
    "arti_nl": 255,
    "arti_zh": 255,
    "arti_ja": 255,
    "kategori": 50,
    "jenis": 50,
    "sumber": 80,
    "status_validasi": 30,
}


def _siapkan_django() -> None:
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "kamasan_django.settings")
    import django

    django.setup()


def _normalisasi(entri: dict, default_sumber: str = "seed-kejadian",
                 default_status: str = "belum") -> dict:
    hasil = {}
    for kolom in KOLOM:
        nilai = str(entri.get(kolom) or "").strip()
        if kolom == "kategori":
            nilai = nilai.lower() or "sehari-hari"
            if nilai not in ("sehari-hari", "formal"):
                nilai = "sehari-hari"
        elif kolom == "sumber":
            nilai = nilai or default_sumber or "seed-kejadian"
        elif kolom == "status_validasi":
            nilai = nilai or default_status or "belum"
        hasil[kolom] = nilai[:MAKS[kolom]]
    return hasil


def _pastikan_migrasi(KamusBiak) -> None:
    from django.core.management import call_command
    from django.db import connection

    tabel = KamusBiak._meta.db_table
    try:
        ada = tabel in connection.introspection.table_names()
        kolom = set()
        if ada:
            with connection.cursor() as kursor:
                kolom = {c.name for c in connection.introspection.get_table_description(kursor, tabel)}
        if not ada or not {"sumber", "status_validasi"} <= kolom:
            call_command("migrate", "kamus_biak", interactive=False, verbosity=0)
    except Exception:
        pass


def _dengan_retry(fungsi, percobaan: int = 6, jeda: float = 0.5):
    from django.db import OperationalError

    for ke in range(percobaan):
        try:
            return fungsi()
        except OperationalError as exc:
            if "locked" not in str(exc).lower() or ke == percobaan - 1:
                raise
            time.sleep(jeda)


def impor(jalur: str | Path | None = None, pastikan_migrasi: bool = True,
          keluaran=print, sumber: str | None = None,
          status_validasi: str | None = None) -> dict:
    """Impor entri dari JSON ke tabel ``kamus_biak_kamusbiak``.

    Idempoten: entri dengan ``kata_biak`` sama (tanpa peka huruf besar/kecil)
    akan diperbarui, entri baru ditambahkan.
    """
    _siapkan_django()
    from kamus_biak.models import KamusBiak

    path = Path(jalur) if jalur else AKAR / "data" / "kamus_biak.json"
    if not path.is_file():
        raise FileNotFoundError(f"Berkas seed tidak ditemukan: {path}")

    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except ValueError as exc:
        raise ValueError(f"JSON tidak valid di {path}: {exc}") from exc

    entri = data.get("entri") if isinstance(data, dict) else data
    if not isinstance(entri, list):
        raise ValueError("Format JSON harus memiliki daftar 'entri'.")
    meta = data.get("meta") if isinstance(data, dict) and isinstance(data.get("meta"), dict) else {}
    default_sumber = sumber or meta.get("sumber") or "seed-kejadian"
    default_status = status_validasi or meta.get("status_validasi") or "belum"

    if pastikan_migrasi:
        _dengan_retry(lambda: _pastikan_migrasi(KamusBiak))

    baru = diperbarui = dilewati = 0
    for mentah in entri:
        if not isinstance(mentah, dict):
            dilewati += 1
            continue
        row = _normalisasi(mentah, default_sumber=default_sumber,
                           default_status=default_status)
        if not row["kata_biak"]:
            dilewati += 1
            continue

        def _simpan(row=row):
            obj = KamusBiak.objects.filter(kata_biak__iexact=row["kata_biak"]).first()
            if obj is None:
                KamusBiak.objects.create(**row)
                return True
            for kolom in KOLOM:
                if kolom == "kata_biak":
                    continue
                setattr(obj, kolom, row[kolom])
            obj.save()
            return False

        dibuat = _dengan_retry(_simpan)
        if dibuat:
            baru += 1
        else:
            diperbarui += 1

    total = _dengan_retry(lambda: KamusBiak.objects.count())
    hasil = {"baru": baru, "diperbarui": diperbarui, "dilewati": dilewati, "total": total}
    keluaran(
        f"Selesai: {baru} entri baru, {diperbarui} diperbarui, {dilewati} dilewati. "
        f"Total di database: {total} entri."
    )
    return hasil


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Impor Kamus Bahasa Biak ke database Kamasan.")
    parser.add_argument("--json", dest="jalur", default=None,
                        help="Path berkas JSON (bawaan: data/kamus_biak.json)")
    parser.add_argument("--tanpa-migrasi", action="store_true",
                        help="Lewati pemeriksaan/penerapan migrasi tabel kamus")
    parser.add_argument("--sumber", default=None,
                        help="Nilai default field sumber bila tidak ada di JSON (mis. suparno-1977)")
    parser.add_argument("--status-validasi", default=None,
                        help="Nilai default field status_validasi (belum/sebagian/tervalidasi)")
    args = parser.parse_args(argv)
    try:
        impor(jalur=args.jalur, pastikan_migrasi=not args.tanpa_migrasi,
              sumber=args.sumber, status_validasi=args.status_validasi)
    except Exception as exc:
        print(f"GAGAL: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
