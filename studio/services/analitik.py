"""Aturan domain: naskah, sitasi, sinkronisasi, dampak, FPIC, simulasi."""
import math
import re
from collections import Counter

STOP = set("yang dan di ke dari untuk pada dalam dengan sebagai oleh atau ini itu juga akan tidak ada adalah para bagi suatu".split())
BAGIAN = [("judul", 10, 25), ("abstrak", 150, 300), ("pendahuluan", 400, 1200),
          ("metode", 300, 1000), ("hasil", 500, 2000), ("pembahasan", 600, 2000),
          ("kesimpulan", 120, 400)]
HAK = [("tanah", ["tanah", "ulayat", "ladang", "ganti rugi"]),
       ("hutan", ["hutan", "kayu", "konsesi"]),
       ("air", ["air", "sungai", "pencemaran"]),
       ("pemukiman", ["rumah", "kampung", "relokasi", "penggusuran"]),
       ("ritual", ["ritual", "upacara", "keramat", "leluhur", "adat"]),
       ("penghidupan", ["nelayan", "berkebun", "berburu", "mata pencaharian"])]
LANGKAH_FPIC = ["Informasi awal", "Konsultasi", "Musyawarah", "Persetujuan", "Dokumentasi"]
BOBOT = {"belum": 0, "proses": 0.5, "selesai": 1}


def _kata(t):
    b = re.sub(r"[^a-zA-ZÀ-ÿ\s-]", " ", (t or "").lower())
    return [k for k in b.split() if len(k) > 3 and k not in STOP]


def _cos(a, b):
    va, vb = Counter(_kata(a)), Counter(_kata(b))
    if not va or not vb:
        return 0.0
    dot = sum(va[k] * vb.get(k, 0) for k in va)
    na = math.sqrt(sum(v * v for v in va.values()))
    nb = math.sqrt(sum(v * v for v in vb.values()))
    return round(dot / (na * nb), 3) if na and nb else 0.0


def nilai_naskah(data):
    hasil, terisi = [], 0
    for kunci, mini, maks in BAGIAN:
        n = len((data.get(kunci) or "").split())
        if n:
            terisi += 1
        status = "kosong" if n == 0 else ("pendek" if n < mini else ("panjang" if n > maks else "wajar"))
        hasil.append({"bagian": kunci, "kata": n, "min": mini, "maks": maks, "status": status})
    return {"bagian": hasil, "skor": round(terisi / len(BAGIAN) * 100, 1)}


def periksa_sitasi(teks):
    baris = [b.strip(" -*•\t") for b in (teks or "").splitlines() if len(b.strip()) > 12]
    tanpa_tahun = [b for b in baris if not re.search(r"\b(19|20)\d{2}\b", b)]
    tanpa_doi = [b for b in baris if not re.search(r"doi|https?://", b, re.I)]
    seen = Counter(re.sub(r"\W+", "", b.lower())[:60] for b in baris)
    duplikat = sorted({b for b in baris if seen[re.sub(r"\W+", "", b.lower())[:60]] > 1})
    n = max(len(baris), 1)
    skor = 100 - min(40, len(tanpa_tahun) / n * 100) - min(30, len(tanpa_doi) / n * 100) - min(20, len(duplikat) / n * 100)
    return {"jumlah": len(baris), "tanpa_tahun": tanpa_tahun[:5], "tanpa_doi": tanpa_doi[:5],
            "duplikat": duplikat[:5], "skor": round(max(skor, 0), 1)}


PASANGAN = [("izin", "larang"), ("boleh", "dilarang"), ("wajib", "tidak wajib"),
            ("pusat", "daerah"), ("melindungi", "mengabaikan")]


def sinkron_regulasi(rows):
    hasil = []
    for i in range(len(rows)):
        for j in range(i + 1, len(rows)):
            a, b = rows[i], rows[j]
            ta = f"{a.judul} {a.ringkasan}".lower()
            tb = f"{b.judul} {b.ringkasan}".lower()
            alasan = [f"{x} ↔ {y}" for x, y in PASANGAN if (x in ta and y in tb) or (y in ta and x in tb)]
            mirip = _cos(ta, tb)
            if alasan:
                status = "bertentangan"
            elif mirip >= 0.55:
                status = "tumpang tindih"
            else:
                continue
            hasil.append({"a": a, "b": b, "status": status, "alasan": alasan, "mirip": mirip})
    hasil.sort(key=lambda x: 0 if x["status"] == "bertentangan" else 1)
    return hasil


def analisis_dampak(teks):
    t = (teks or "").lower()
    rincian, total = [], 0
    for nama, kunci in HAK:
        kena = [k for k in kunci if k in t]
        if kena:
            total += 2 if nama in ("tanah", "hutan", "pemukiman") else 1
        rincian.append({"hak": nama, "kena": bool(kena), "kata": kena,
                        "tingkat": "tinggi" if len(kena) >= 2 else ("sedang" if kena else "rendah")})
    skor = min(100, total * 12)
    status = "risiko tinggi" if skor >= 60 else ("risiko sedang" if skor >= 25 else "risiko rendah")
    saran = []
    if any(r["hak"] == "tanah" and r["kena"] for r in rincian):
        saran.append("Pastikan peta wilayah adat dan bukti kepemilikan kolektif dilampirkan.")
    if any(r["hak"] == "pemukiman" and r["kena"] for r in rincian):
        saran.append("Sertakan rencana relokasi yang disepakati, bukan sepihak.")
    if any(r["hak"] == "ritual" and r["kena"] for r in rincian):
        saran.append("Lindungi situs keramat; libatkan pemangku adat sejak awal.")
    if not saran:
        saran.append("Lakukan konsultasi awal dengan pemangku adat.")
    saran.append("Wajibkan persetujuan FPIC sebelum izin diterbitkan.")
    return {"skor": skor, "status": status, "rincian": rincian, "saran": saran}


def skor_fpic(isi):
    nilai = sum(BOBOT.get(isi.get(l, "belum"), 0) for l in LANGKAH_FPIC)
    persen = round(nilai / len(LANGKAH_FPIC) * 100, 1)
    status = "memenuhi" if persen >= 100 else ("berjalan" if persen >= 50 else "belum layak")
    return {"persen": persen, "status": status,
            "langkah": [{"nama": l, "status": isi.get(l, "belum")} for l in LANGKAH_FPIC]}


def simulasi(argumen, preseden):
    skor = {"Penggugat": 0.0, "Tergugat": 0.0}
    for a in argumen:
        n = int(getattr(a, "bobot", 0) or 0)
        if a.jenis in ("dalil", "bukti"):
            skor[a.pihak] += n * (1.5 if a.jenis == "bukti" else 1.0)
        elif a.jenis == "bantahan":
            lawan = "Tergugat" if a.pihak == "Penggugat" else "Penggugat"
            skor[lawan] -= n * 0.5
            skor[a.pihak] += n * 0.5
    arah = 0.0
    for p in preseden:
        amar = (getattr(p, "amar", "") or "").lower()
        bobot = getattr(p, "skor", 0) or 0
        if "mengabulkan" in amar or "dikabulkan" in amar:
            arah += 1 * bobot
        elif "menolak" in amar:
            arah -= 1 * bobot
    skor["Penggugat"] += arah * 3
    skor["Tergugat"] -= arah * 3
    p, t = max(skor["Penggugat"], 0.1), max(skor["Tergugat"], 0.1)
    total = p + t
    skenario = [{"nama": "Dikabulkan", "peluang": round(p / total * 100, 1)},
                {"nama": "Ditolak", "peluang": round(t / total * 100, 1)},
                {"nama": "Dikabulkan sebagian",
                 "peluang": round(max(100 - (p / total * 100) - (t / total * 100), 0) + 10, 1)}]
    jml = sum(s["peluang"] for s in skenario) or 1
    for s in skenario:
        s["peluang"] = round(s["peluang"] / jml * 100, 1)
    skenario.sort(key=lambda x: x["peluang"], reverse=True)
    return {"skor": skor, "skenario": skenario,
            "peluang": {"Dikabulkan": skenario[0]["peluang"],
                        "Ditolak": next((s["peluang"] for s in skenario if s["nama"] == "Ditolak"), 0.0)}}
