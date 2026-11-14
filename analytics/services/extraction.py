import math
import re
from collections import Counter

STOPWORDS_ID = set("""
yang dan di ke dari ini itu dengan untuk pada adalah saya kita kami mereka dia kamu akan sudah
telah bisa ada dalam oleh sebagai tidak juga karena atau tetapi namun seperti pasal ayat huruf
angka dimaksud sebagaimana republik indonesia pemerintah daerah provinsi kabupaten kota gubernur
bupati wali kepala menteri presiden pusat undang uu nomor tahun bagian bab paragraf serta secara
lebih lanjut dapat wajib harus sesuai hal tersebut merupakan menjadi dilakukan berdasarkan
mengenai terhadap antar cukup jelas rangka terkait berlaku peraturan ketentuan undangan
perundang dimaksudkan apabila bahwa atas bagi saat masa bersama berbunyi berikut diubah tentang
sebesar puluh lembaran negara
""".split())


def bersihkan_teks(teks):
    if not isinstance(teks, str):
        return ""
    t = teks.lower().replace("-", " ")
    t = re.sub(r"http\S+|www\S+|https\S+", "", t, flags=re.MULTILINE)
    t = re.sub(r"\d+", "", t)
    t = re.sub(r"[^a-z\s]", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def tokenisasi(teks, kamus_lokal=None):
    kamus = kamus_lokal or set()
    hasil = []
    for kata in bersihkan_teks(teks).split():
        if len(kata) < 4 or not any(v in kata for v in "aiueo"):
            continue
        if kata in STOPWORDS_ID and kata not in kamus:
            continue
        hasil.append(kata)
    return hasil


def pecah_kalimat(teks):
    bagian = re.split(r"(?<=[.!?])\s+|\n{2,}", teks or "")
    return [b.strip() for b in bagian if len(b.strip()) > 25]


def ekstrak_konsep(daftar_kata, top_n=15):
    if not daftar_kata:
        return []
    dokumen = []
    for kata in daftar_kata:
        fitur = list(kata) + [f"{a} {b}" for a, b in zip(kata, kata[1:])]
        dokumen.append(Counter(fitur))
    n = len(dokumen)
    df = Counter()
    for d in dokumen:
        df.update(d.keys())
    skor = Counter()
    for d in dokumen:
        for term, tf in d.items():
            skor[term] += (1 + math.log(tf)) * math.log((1 + n) / (1 + df[term]))
    return [{"konsep": t, "skor": round(s, 3)} for t, s in skor.most_common(top_n)]


def hitung_pmi(daftar_kata, jendela=5, min_cooccurrence=5):
    freq = Counter(daftar_kata)
    total = sum(freq.values())
    if not total:
        return []
    pasangan = Counter()
    for i in range(len(daftar_kata)):
        for j in range(i + 1, min(i + jendela, len(daftar_kata))):
            a, b = daftar_kata[i], daftar_kata[j]
            if a != b:
                pasangan[tuple(sorted((a, b)))] += 1
    hasil = []
    for (a, b), fab in pasangan.items():
        if fab < min_cooccurrence:
            continue
        pmi = math.log2((fab / total) / ((freq[a] / total) * (freq[b] / total)))
        if pmi > 0.1:
            hasil.append({"kata_a": a, "kata_b": b, "frekuensi": fab, "pmi": round(pmi, 2)})
    hasil.sort(key=lambda x: (x["frekuensi"], x["pmi"]), reverse=True)
    return hasil[:30]


def cari_konteks(kalimat, kata):
    k = (kata or "").strip().lower()
    return [s for s in kalimat if k and k in s.lower()]
