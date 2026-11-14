import json
import io

from django.contrib.auth.decorators import login_required, user_passes_test
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from docx import Document

from .models import Manuskrip, ManuskripBagian, Rujukan
from .services import backup, sitasi


def _admin(u):
    return u.is_staff or u.is_superuser


@login_required
@user_passes_test(_admin)
def backup_view(request):
    pesan = None
    if request.method == "POST":
        aksi = request.POST.get("aksi")
        if aksi == "buat":
            pesan = backup.buat_backup("manual")
        elif aksi == "pulihkan":
            pesan = backup.pulihkan(request.POST.get("nama", ""))
    return render(request, "studio/backup.html", {
        "daftar": backup.daftar(), "pesan": pesan, "maks": backup.MAKS})


@login_required
def pustaka_view(request):
    pesan = None
    if request.method == "POST":
        aksi = request.POST.get("aksi")
        if aksi == "doi":
            hasil = sitasi.ambil_doi(request.POST.get("doi", ""))
            if hasil["ok"]:
                d = hasil["data"]
                Rujukan.objects.update_or_create(doi=d["doi"], defaults={
                    "penulis": d["penulis"][:300], "tahun": d["tahun"], "judul": d["judul"][:400],
                    "wadah": d["wadah"][:250], "volume": d["volume"], "nomor": d["nomor"],
                    "halaman": d["halaman"], "url": d["url"][:300]})
                pesan = {"ok": True, "pesan": f"Ditambahkan: {d['judul'][:80]}"}
            else:
                pesan = hasil
        elif aksi == "manual":
            Rujukan.objects.create(penulis=request.POST.get("penulis", "")[:300],
                                   tahun=request.POST.get("tahun", "")[:10],
                                   judul=request.POST.get("judul", "")[:400],
                                   wadah=request.POST.get("wadah", "")[:250],
                                   url=request.POST.get("url", "")[:300])
            pesan = {"ok": True, "pesan": "Rujukan ditambahkan."}
        elif aksi == "hapus":
            Rujukan.objects.filter(pk=request.POST.get("pk")).delete()
            pesan = {"ok": True, "pesan": "Rujukan dihapus."}
        if request.POST.get("aksi") != "doi":
            return redirect("studio:pustaka")
    return render(request, "studio/pustaka.html", {"daftar": Rujukan.objects.all(), "pesan": pesan})


@login_required
def pustaka_docx(request):
    doc = Document()
    doc.styles["Normal"].font.name = "Times New Roman"
    doc.styles["Normal"].font.size = __import__("docx").shared.Pt(11)
    doc.add_heading("Daftar Pustaka (APA)", level=1)
    for r in Rujukan.objects.all():
        p = doc.add_paragraph(r.apa())
        p.paragraph_format.left_indent = __import__("docx").shared.Cm(0.75)
        p.paragraph_format.first_line_indent = __import__("docx").shared.Cm(-0.75)
    buf = io.BytesIO(); doc.save(buf)
    return HttpResponse(buf.getvalue(),
        content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": 'attachment; filename="daftar-pustaka.docx"'})


@login_required
def pustaka_bibtex(request):
    isi = "\n".join(sitasi.ke_bibtex(r) for r in Rujukan.objects.all())
    return HttpResponse(isi, content_type="application/x-bibtex",
                        headers={"Content-Disposition": 'attachment; filename="pustaka.bib"'})


@login_required
def sitasi_otomatis(request, pk, idx):
    m = get_object_or_404(Manuskrip, pk=pk)
    from .services import manuskrip as ms
    if 0 <= idx < len(ms.BAGIAN):
        nama = ms.BAGIAN[idx][0]
        bagian = ManuskripBagian.objects.filter(manuskrip=m, nama=nama).first()
        if bagian:
            bagian.isi = sitasi.ganti_penanda(bagian.isi, list(Rujukan.objects.all()))
            bagian.save()
    return redirect("studio:manuskrip_detail", pk=pk)
