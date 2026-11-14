"""Pecah naskah utuh jadi bagian (mode cepat)."""
import re

POLA = [
    ("Abstract", r"^(abstrak|abstract)\b"),
    ("Introduction", r"^(pendahuluan|introduction|latar belakang)\b"),
    ("Methods", r"^(metode|metodologi|methods?)\b"),
    ("Results", r"^(hasil( dan pembahasan)?|results?|temuan)\b"),
    ("Discussion", r"^(pembahasan|discussion)\b"),
    ("Conclusion", r"^(kesimpulan|conclusion|penutup)\b"),
    ("Novelty & Policy Implications", r"^(kebaruan|novelty|implikasi|rekomendasi)\b"),
    ("References", r"^(daftar pustaka|referensi|references)\b"),
]


def pecah(teks):
    hasil, sekarang = {}, None
    for b in (teks or "").splitlines():
        bersih = b.strip().strip(":").strip()
        cocok = None
        if len(bersih) <= 70 and not bersih.endswith(".") and len(bersih.split()) <= 8:
            for nama, pola in POLA:
                if re.match(pola, bersih, re.I):
                    cocok = nama
                    break
        if cocok:
            sekarang = cocok
            hasil.setdefault(sekarang, [])
        elif sekarang:
            hasil[sekarang].append(b)
    keluaran = {n: "\n".join(v).strip() for n, v in hasil.items() if "\n".join(v).strip()}
    if not keluaran and (teks or "").strip():
        keluaran["Introduction"] = teks.strip()
    return keluaran


def kata_kunci_dari(teks):
    m = re.search(r"(?:kata kunci|keywords?)\s*[:：]\s*(.+)", teks or "", re.I)
    return m.group(1).strip()[:250] if m else ""
