"""Indeks berkas lokal + pencarian konteks (RAG ringan)."""
import re
from pathlib import Path

from studio.models import AIBerkas, AIPotongan

EKSTENSI = {".txt", ".md", ".pdf", ".docx", ".csv", ".json"}
BATAS = 300


def _baca(path):
    ext = path.suffix.lower()
    try:
        if ext == ".pdf":
            from PyPDF2 import PdfReader
            return "\n".join((p.extract_text() or "") for p in PdfReader(str(path)).pages[:40])
        if ext == ".docx":
            from docx import Document
            return "\n".join(p.text for p in Document(str(path)).paragraphs)
        return path.read_text(encoding="utf-8", errors="replace")
    except Exception:
        return ""


def potong(teks, ukuran=900, tumpang=150):
    bersih = re.sub(r"[ \t]+", " ", teks).strip()
    if not bersih:
        return []
    hasil, i = [], 0
    while i < len(bersih) and len(hasil) < 40:
        hasil.append(bersih[i:i + ukuran]); i += ukuran - tumpang
    return hasil


def indeks_folder(folder):
    akar = Path(folder)
    if not akar.exists() or not akar.is_dir():
        return {"ok": False, "pesan": "Folder tidak ditemukan."}
    nb = np = 0
    for p in akar.rglob("*"):
        if nb >= BATAS:
            break
        if not p.is_file() or p.suffix.lower() not in EKSTENSI:
            continue
        teks = _baca(p)
        if len(teks.strip()) < 80:
            continue
        rec, _ = AIBerkas.objects.update_or_create(path=str(p), defaults={
            "judul": p.name, "ekstensi": p.suffix.lower(), "ukuran": p.stat().st_size})
        rec.potongan.all().delete()
        for i, bagian in enumerate(potong(teks)):
            AIPotongan.objects.create(berkas=rec, urut=i, teks=bagian); np += 1
        nb += 1
    return {"ok": True, "berkas": nb, "potongan": np, "total": AIBerkas.objects.count()}


def cari(q, batas=4):
    kata = re.findall(r"\w{4,}", (q or "").lower())[:8]
    if not kata:
        return []
    hasil = []
    for p in AIPotongan.objects.select_related("berkas").all()[:5000]:
        skor = sum(p.teks.lower().count(k) for k in kata)
        if skor:
            hasil.append({"skor": skor, "teks": p.teks, "judul": p.berkas.judul})
    hasil.sort(key=lambda x: x["skor"], reverse=True)
    return hasil[:batas]
