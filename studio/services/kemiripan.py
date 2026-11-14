"""Kemiripan internal (shingle 5 kata)."""
import re
from hashlib import md5

from studio.models import JurnalNaskah, ManuskripBagian


def _kata(t):
    return re.findall(r"[a-z0-9]+", (t or "").lower())


def _shingles(kata, k=5):
    if len(kata) < k:
        return {" ".join(kata)} if kata else set()
    return {md5(" ".join(kata[i:i + k]).encode()).hexdigest() for i in range(len(kata) - k + 1)}


def periksa(teks):
    kata = _kata(teks)
    if len(kata) < 20:
        return {"ok": False, "pesan": "Teks terlalu pendek (minimal 20 kata)."}
    sasaran = _shingles(kata)
    hasil = []

    def tambah_sumber(label, isi):
        s = _shingles(_kata(isi))
        if not s:
            return
        iris = sasaran & s
        if iris:
            persen = len(iris) / len(sasaran) * 100
            if persen >= 3:
                hasil.append({"sumber": label, "persen": round(persen, 1), "kata_sama": len(iris) * 5})

    for b in ManuskripBagian.objects.all()[:400]:
        tambah_sumber(f"Manuskrip: {b.manuskrip.judul} — {b.nama}", b.isi)
    for n in JurnalNaskah.objects.all()[:200]:
        tambah_sumber(f"Jurnal: {n.judul}", n.isi)

    hasil.sort(key=lambda x: x["persen"], reverse=True)
    total = min(100.0, round(sum(h["persen"] for h in hasil[:8]), 1))
    if total >= 30:
        status, warna = "TINGGI — wajib ditulis ulang", "bad"
    elif total >= 15:
        status, warna = "SEDANG — perlu parafrase dan sitasi", "warn"
    else:
        status, warna = "RENDAH — relatif aman", "ok"
    return {"ok": True, "persen": total, "status": status, "warna": warna,
            "jumlah_kata": len(kata), "sumber": hasil[:8],
            "catatan": "Internal saja; untuk pengajuan tetap gunakan Turnitin/iThenticate."}
