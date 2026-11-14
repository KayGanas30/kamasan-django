"""Backup & pulihkan database: SQLite (zip) atau PostgreSQL (pg_dump)."""
import os
import shutil
import sqlite3
import subprocess
import time
import zipfile
from datetime import datetime
from pathlib import Path

from django.conf import settings

MAKS = 14


def folder():
    p = Path(settings.BASE_DIR) / "backups"
    p.mkdir(exist_ok=True)
    return p


def db_path():
    return Path(settings.DATABASES["default"]["NAME"])


def mesin():
    return settings.DATABASES["default"]["ENGINE"].rsplit(".", 1)[-1]


def _pg_dump():
    return shutil.which("pg_dump") or shutil.which("pg_dump.exe")


def buat_backup(label=""):
    if mesin() == "postgresql":
        return _backup_postgres(label)
    return _backup_sqlite(label)


def _backup_sqlite(label=""):
    sumber = db_path()
    if not sumber.exists():
        return {"ok": False, "pesan": "Database belum ada."}
    nama = f"backup-{datetime.now():%Y%m%d-%H%M%S}{'-' + label if label else ''}.zip"
    tujuan = folder() / nama
    sementara = folder() / "_salinan.db"
    src = dst = None
    try:
        src = sqlite3.connect(sumber)
        dst = sqlite3.connect(sementara)
        src.backup(dst)
        dst.close(); dst = None
        src.close(); src = None
        with zipfile.ZipFile(tujuan, "w", zipfile.ZIP_DEFLATED) as z:
            z.write(sementara, "db.sqlite3")
    except Exception as e:
        return {"ok": False, "pesan": f"Gagal membuat backup: {e}"}
    finally:
        for koneksi in (src, dst):
            try:
                if koneksi is not None:
                    koneksi.close()
            except Exception:
                pass
        for _ in range(5):
            try:
                sementara.unlink(missing_ok=True)
                break
            except PermissionError:
                time.sleep(0.2)
    bersihkan()
    return {"ok": True, "nama": nama, "ukuran": tujuan.stat().st_size}


def _backup_postgres(label=""):
    dump = _pg_dump()
    if not dump:
        return {"ok": False, "pesan": "pg_dump tidak ditemukan. Pasang PostgreSQL client tools."}
    cfg = settings.DATABASES["default"]
    nama = f"backup-{datetime.now():%Y%m%d-%H%M%S}{'-' + label if label else ''}.sql"
    tujuan = folder() / nama
    env = {**os.environ, "PGPASSWORD": cfg.get("PASSWORD", "")}
    perintah = [dump, "-h", cfg.get("HOST", "127.0.0.1"), "-p", str(cfg.get("PORT", "5432")),
                "-U", cfg.get("USER", "postgres"), "-Fp", "-f", str(tujuan), cfg.get("NAME", "kamasan")]
    hasil = subprocess.run(perintah, env=env, capture_output=True, text=True)
    if hasil.returncode != 0:
        return {"ok": False, "pesan": f"pg_dump gagal: {hasil.stderr[:300]}"}
    bersihkan()
    return {"ok": True, "nama": nama, "ukuran": tujuan.stat().st_size}


def bersihkan():
    pola = "backup-*.sql" if mesin() == "postgresql" else "backup-*.zip"
    daftar_berkas = sorted(folder().glob(pola), reverse=True)
    for lama in daftar_berkas[MAKS:]:
        lama.unlink(missing_ok=True)


def daftar():
    pola = "backup-*.sql" if mesin() == "postgresql" else "backup-*.zip"
    hasil = []
    for f in sorted(folder().glob(pola), reverse=True):
        hasil.append({"nama": f.name, "ukuran": f.stat().st_size,
                      "waktu": datetime.fromtimestamp(f.stat().st_mtime)})
    return hasil


def pulihkan(nama):
    if mesin() == "postgresql":
        return {"ok": False, "pesan": "Pemulihan PostgreSQL: gunakan psql -f <berkas> setelah database dikosongkan."}
    sumber = folder() / nama
    if not sumber.exists() or not sumber.name.startswith("backup-"):
        return {"ok": False, "pesan": "Berkas backup tidak ditemukan."}
    target = db_path()
    cadangan = target.with_suffix(f".sebelum-pulih-{datetime.now():%Y%m%d%H%M%S}.db")
    if target.exists():
        shutil.copy2(target, cadangan)
    with zipfile.ZipFile(sumber) as z:
        with z.open("db.sqlite3") as f, open(target, "wb") as out:
            shutil.copyfileobj(f, out)
    return {"ok": True, "pesan": f"Dipulihkan dari {nama}. Salinan sebelumnya: {cadangan.name}"}


def perlu_backup_harian():
    hari = datetime.now().strftime("%Y%m%d")
    pola = "backup-*.sql" if mesin() == "postgresql" else "backup-*.zip"
    return not any(f.name.startswith(f"backup-{hari}") for f in folder().glob(pola))
