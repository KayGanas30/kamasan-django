"""Memori kerja MATA KAMASAN: mengingat naskah yang sedang dikerjakan.

Disimpan di tabel ``studio_pengaturan`` yang sudah ada (kunci per pengguna), jadi
tidak perlu model atau migrasi baru dan tidak mengubah struktur database.
"""

from __future__ import annotations

import json
from datetime import datetime

from studio.models import Pengaturan

AWALAN = "mata_memori_"
BATAS_GILIRAN = 5


def _kunci(user) -> str:
    return f"{AWALAN}{getattr(user, 'pk', 0)}"


def kosong() -> dict:
    return {
        "profil": {"judul": "", "jurnal": "", "bidang": "", "tahap": "", "catatan": ""},
        "giliran": [],
        "diperbarui": "",
    }


def ambil(user) -> dict:
    """Baca memori pengguna; selalu mengembalikan struktur lengkap."""
    mentah = Pengaturan.ambil(_kunci(user), "")
    if not mentah:
        return kosong()
    try:
        data = json.loads(mentah)
    except (TypeError, ValueError):
        return kosong()
    dasar = kosong()
    dasar["profil"].update({k: str(v) for k, v in (data.get("profil") or {}).items()})
    dasar["giliran"] = list(data.get("giliran") or [])[:BATAS_GILIRAN]
    dasar["diperbarui"] = data.get("diperbarui", "")
    return dasar


def simpan(user, data: dict) -> dict:
    data["diperbarui"] = datetime.now().strftime("%d/%m/%Y %H:%M")
    Pengaturan.setel(_kunci(user), json.dumps(data, ensure_ascii=False))
    return data


def set_profil(user, profil: dict) -> dict:
    data = ambil(user)
    for k in ("judul", "jurnal", "bidang", "tahap", "catatan"):
        if k in profil:
            data["profil"][k] = (profil.get(k) or "").strip()[:400]
    return simpan(user, data)


def catat(user, tanya: str, jawab: str) -> dict:
    """Simpan giliran terakhir agar sesi berikutnya masih nyambung."""
    data = ambil(user)
    data["giliran"] = ([{"tanya": (tanya or "")[:300], "jawab": (jawab or "")[:400]}]
                       + data["giliran"])[:BATAS_GILIRAN]
    return simpan(user, data)


def hapus(user) -> None:
    Pengaturan.objects.filter(kunci=_kunci(user)).delete()


def terisi(memori: dict) -> bool:
    profil = (memori or {}).get("profil") or {}
    return any((profil.get(k) or "").strip() for k in profil) or bool((memori or {}).get("giliran"))


def blok(memori: dict) -> str:
    """Ubah memori menjadi blok teks untuk prompt."""
    if not terisi(memori):
        return ""
    profil = memori.get("profil") or {}
    baris = [f"- {label}: {profil.get(kunci)}"
             for label, kunci in (("Judul naskah", "judul"), ("Jurnal target", "jurnal"),
                                  ("Bidang", "bidang"), ("Tahap", "tahap"),
                                  ("Catatan", "catatan"))
             if (profil.get(kunci) or "").strip()]
    giliran = ""
    for g in (memori.get("giliran") or [])[:3]:
        giliran += f"\n  T: {g.get('tanya', '')[:160]}\n  J: {g.get('jawab', '')[:200]}"
    teks = "[MEMORI KERJA]"
    if baris:
        teks += "\nNaskah yang sedang dikerjakan pengguna:\n" + "\n".join(baris)
    if giliran:
        teks += "\nPercakapan sebelumnya:" + giliran
    return teks
