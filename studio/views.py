import json

from django.contrib.auth.decorators import login_required
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render

from .models import JurnalNaskah, Manuskrip, ManuskripBagian, ManuskripTerjemahan
from .services import ai, cepat, kemiripan, manuskrip as ms


@login_required
def hub(request):
    return render(request, "studio/hub.html", {
        "n_manuskrip": Manuskrip.objects.count(), "n_jurnal": JurnalNaskah.objects.count(),
        "ai_lokal": ai.status_lokal(), "ai_deepseek": ai.status_deepseek()})


@login_required
def mulai(request):
    if request.method == "POST":
        teks = request.POST.get("naskah", "")
        m = Manuskrip.objects.create(
            judul=((request.POST.get("judul") or "").strip() or "Tanpa judul")[:255],
            target=request.POST.get("target", "")[:150], profil=request.POST.get("profil", "fh"),
            bahan=teks[:20000], data_csv=request.POST.get("data_csv", ""),
            kata_kunci=cepat.kata_kunci_dari(teks)[:255])
        for nama, isi in cepat.pecah(teks).items():
            ManuskripBagian.objects.create(manuskrip=m, nama=nama, isi=isi)
        return redirect("studio:mulai_hasil", pk=m.pk)
    return render(request, "studio/mulai.html", {"profil": ms.PROFIL})


@login_required
def mulai_hasil(request, pk):
    m = get_object_or_404(Manuskrip, pk=pk)
    isi = {b.nama: b.isi for b in m.bagian.all()}
    total = sum(len(v.split()) for v in isi.values())
    kep = ms.periksa_kepatuhan(m.judul, isi.get("Abstract", ""), m.kata_kunci, total, m.profil)
    mirip = kemiripan.periksa(" ".join(isi.values())) if total >= 20 else None
    return render(request, "studio/mulai_hasil.html", {
        "m": m, "isi": isi, "kepatuhan": kep, "mirip": mirip, "total_kata": total,
        "profil": ms.PROFIL.get(m.profil, ms.PROFIL["fh"])})


@login_required
def manuskrip_list(request):
    return render(request, "studio/manuskrip.html", {"daftar": Manuskrip.objects.all()[:30],
                                                     "profil": ms.PROFIL})


@login_required
def manuskrip_detail(request, pk):
    m = get_object_or_404(Manuskrip, pk=pk)
    isi = {b.nama: b.isi for b in m.bagian.all()}
    total = sum(len(v.split()) for v in isi.values())
    parts = [{"idx": i, "nama": n, "panjang": pj, "isi": isi.get(n, "")}
             for i, (n, pj) in enumerate(ms.BAGIAN)]
    return render(request, "studio/manuskrip_detail.html", {
        "m": m, "daftar_bagian": parts, "langs": ms.LANGS,
        "kepatuhan": ms.periksa_kepatuhan(m.judul, isi.get("Abstract", ""), m.kata_kunci, total, m.profil),
        "profil": ms.PROFIL.get(m.profil, ms.PROFIL["fh"]),
        "ai_lokal": ai.status_lokal(), "ai_deepseek": ai.status_deepseek()})


@login_required
def simpan(request, pk):
    m = get_object_or_404(Manuskrip, pk=pk)
    for i, (nama, _) in enumerate(ms.BAGIAN):
        isi = request.POST.get(f"isi_{i}")
        if isi is not None and isi.strip():
            ManuskripBagian.objects.update_or_create(manuskrip=m, nama=nama, defaults={"isi": isi.strip()})
    return redirect("studio:manuskrip_detail", pk=pk)


@login_required
def tulis_bagian(request, pk, idx):
    m = get_object_or_404(Manuskrip, pk=pk)
    if 0 <= idx < len(ms.BAGIAN):
        nama, panjang = ms.BAGIAN[idx]
        hasil = ai.ai_tanya(ms.prompt_bagian(m.judul, m.target, m.bahan, nama, panjang),
                            provider=request.POST.get("provider", "lokal"),
                            num_predict=max(400, panjang * 2))
        if hasil.get("ok"):
            ManuskripBagian.objects.update_or_create(manuskrip=m, nama=nama, defaults={"isi": hasil["jawaban"]})
    return redirect("studio:manuskrip_detail", pk=pk)


@login_required
def ekspor(request, pk, fmt, lang="en"):
    m = get_object_or_404(Manuskrip, pk=pk)
    isi = {b.nama: b.isi for b in m.bagian.all()}
    if lang not in ("en", "id"):
        ter = {t.nama: t.isi for t in m.terjemahan.filter(lang=lang) if t.isi.strip()}
        isi.update(ter)
    nama = "".join(c if c.isalnum() else "_" for c in m.judul)[:40] or "manuskrip"
    if fmt == "docx":
        return HttpResponse(ms.docx_bytes(m.judul, m.target, isi, lang, m.profil),
                            content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                            headers={"Content-Disposition": f'attachment; filename="{nama}-{lang}.docx"'})
    if fmt == "pdf":
        return HttpResponse(ms.pdf_bytes(m.judul, m.target, isi, lang), content_type="application/pdf",
                            headers={"Content-Disposition": f'attachment; filename="{nama}-{lang}.pdf"'})
    if fmt == "xlsx":
        data = ms.xlsx_bytes(m.data_csv)
        if not data:
            return HttpResponse("Data CSV kosong.", status=400)
        return HttpResponse(data,
                            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                            headers={"Content-Disposition": f'attachment; filename="{nama}-statistik.xlsx"'})
    return HttpResponse("Format tidak dikenal", status=400)


@login_required
def kemiripan_view(request):
    hasil = None
    teks = ""
    if request.method == "POST":
        teks = request.POST.get("teks", "")
        hasil = kemiripan.periksa(teks)
    return render(request, "studio/kemiripan.html", {"hasil": hasil, "teks": teks})


@login_required
def template(request):
    return render(request, "studio/template.html", {"profil": ms.PROFIL})


@login_required
def template_docx(request, kode="fh"):
    p = ms.PROFIL.get(kode, ms.PROFIL["fh"])
    kosong = {n: "" for n, _ in ms.BAGIAN}
    data = ms.docx_bytes("JUDUL ARTIKEL", p["nama"], kosong, "en", kode)
    return HttpResponse(data,
                        content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                        headers={"Content-Disposition": f'attachment; filename="Template-{kode}.docx"'})


