"""Backup & pulihkan database (zip), simpan 14 terakhir."""
import shutil
import sqlite3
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


def buat_backup(label=""):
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
                import time; time.sleep(0.2)
    bersihkan()
    return {"ok": True, "nama": nama, "ukuran": tujuan.stat().st_size}


def bersihkan():
    daftar = sorted(folder().glob("backup-*.zip"), reverse=True)
    for lama in daftar[MAKS:]:
        lama.unlink(missing_ok=True)


def daftar():
    hasil = []
    for f in sorted(folder().glob("backup-*.zip"), reverse=True):
        hasil.append({"nama": f.name, "ukuran": f.stat().st_size,
                      "waktu": datetime.fromtimestamp(f.stat().st_mtime)})
    return hasil


def pulihkan(nama):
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
    return not any(f.name.startswith(f"backup-{hari}") for f in folder().glob("backup-*.zip"))

