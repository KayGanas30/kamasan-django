import io
import json

from django.contrib.auth.decorators import login_required
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render

from .models import AnalysisHistory, KamusIstilah
from .services import extraction as ex, reporting


def _baca(f):
    nama = (f.name or "").lower()
    data = f.read()
    if nama.endswith(".pdf"):
        from PyPDF2 import PdfReader
        return "\n".join((p.extract_text() or "") for p in PdfReader(io.BytesIO(data)).pages)
    if nama.endswith(".docx"):
        from docx import Document
        return "\n".join(p.text for p in Document(io.BytesIO(data)).paragraphs)
    return data.decode("utf-8", errors="replace")


@login_required
def index(request):
    riwayat = AnalysisHistory.objects.all()[:20]
    kamus = KamusIstilah.objects.all()
    if request.method == "POST":
        berkas = request.FILES.get("berkas")
        teks = _baca(berkas) if berkas else (request.POST.get("teks") or "")
        if not teks.strip():
            return render(request, "analytics/index.html", {"riwayat": riwayat, "kamus": kamus, "galat": "Berkas/teks kosong."})
        kalimat = ex.pecah_kalimat(teks)
        kamus_kata = {k.istilah.lower() for k in kamus}
        token_per = [ex.tokenisasi(k, kamus_kata) for k in kalimat]
        semua = [t for baris in token_per for t in baris]
        rec = AnalysisHistory.objects.create(
            judul=(request.POST.get("judul") or (berkas.name if berkas else "Teks tempel"))[:255],
            jumlah_kalimat=len(kalimat), jumlah_kata=len(semua),
            konsep=json.dumps(ex.ekstrak_konsep(token_per), ensure_ascii=False),
            relasi=json.dumps(ex.hitung_pmi(semua), ensure_ascii=False), teks=teks[:2_000_000])
        return redirect("analytics:detail", pk=rec.pk)
    return render(request, "analytics/index.html", {"riwayat": riwayat, "kamus": kamus})


@login_required
def detail(request, pk):
    rec = get_object_or_404(AnalysisHistory, pk=pk)
    konsep, relasi = rec.konsep_list(), rec.relasi_list()
    q = (request.GET.get("q") or "").strip()
    konteks = ex.cari_konteks(ex.pecah_kalimat(rec.teks or ""), q) if q else []
    nodes = [{"id": k["konsep"], "label": k["konsep"], "value": k["skor"]} for k in konsep]
    ids = {n["id"] for n in nodes}
    edges = [{"from": r["kata_a"], "to": r["kata_b"], "value": r["frekuensi"]}
             for r in relasi if r["kata_a"] in ids and r["kata_b"] in ids]
    return render(request, "analytics/detail.html", {
        "rec": rec, "konsep": konsep, "relasi": relasi, "q": q, "konteks": konteks,
        "nodes": json.dumps(nodes, ensure_ascii=False), "edges": json.dumps(edges, ensure_ascii=False)})


@login_required
def ekspor(request, pk, fmt):
    rec = get_object_or_404(AnalysisHistory, pk=pk)
    konsep, relasi = rec.konsep_list(), rec.relasi_list()
    nama = "".join(c if c.isalnum() else "_" for c in rec.judul)[:40] or "analisis"
    if fmt == "md":
        return HttpResponse(reporting.ke_markdown(rec.judul, konsep, relasi), content_type="text/markdown",
                            headers={"Content-Disposition": f'attachment; filename="{nama}.md"'})
    if fmt == "html":
        return HttpResponse(reporting.ke_html(rec.judul, konsep, relasi), content_type="text/html")
    if fmt == "docx":
        buf = io.BytesIO(); reporting.ke_docx(rec.judul, konsep, relasi).save(buf)
        return HttpResponse(buf.getvalue(),
                            content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                            headers={"Content-Disposition": f'attachment; filename="{nama}.docx"'})
    return HttpResponse("Format tidak dikenal", status=400)


@login_required
def kamus_tambah(request):
    if request.method == "POST":
        istilah = (request.POST.get("istilah") or "").strip().lower()
        if istilah:
            KamusIstilah.objects.update_or_create(istilah=istilah, defaults={
                "makna": request.POST.get("makna", "")[:255], "kategori": request.POST.get("kategori", "umum")[:50]})
    return redirect("analytics:index")


@login_required
def kamus_hapus(request, pk):
    KamusIstilah.objects.filter(pk=pk).delete()
    return redirect("analytics:index")
