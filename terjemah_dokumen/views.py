import json
from pathlib import Path

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse
from django.shortcuts import redirect, render

from studio.access import accessible, get_accessible_or_404

from . import services
from .models import RiwayatTerjemahan

BASE_URL = "/studio/glosarium/terjemah-dokumen/"


def _konteks_dasar(request):
    return {
        "judul": "Terjemah Dokumen",
        "bahasa_sumber": services.SUMBER,
        "bahasa_target": services.TARGET,
        "provider_pilihan": services.PROVIDER,
        "maks_mb": services.MAX_UKURAN // (1024 * 1024),
        "maks_halaman": services.MAKS_HALAMAN_PDF,
        "maks_karakter": services.MAKS_KARAKTER,
        "catatan_otomatis": services.CATATAN_OTOMATIS,
        "status_ai": services.status_ai(),
        "riwayat": accessible(RiwayatTerjemahan.objects.all(), request.user)[:25],
        "sumber_terpilih": "auto",
        "target_terpilih": "id",
        "provider_terpilih": "auto",
        "galat": None,
    }


@login_required(login_url="/masuk/")
def index(request):
    konteks = _konteks_dasar(request)
    if request.method != "POST":
        return render(request, "terjemah_dokumen/index.html", konteks)

    sumber = (request.POST.get("bahasa_sumber") or "auto").strip().lower()
    target = (request.POST.get("bahasa_target") or "id").strip().lower()
    provider = (request.POST.get("provider") or "auto").strip().lower()
    if sumber not in {k for k, _ in services.SUMBER}:
        sumber = "auto"
    if target not in services.BAHASA:
        target = "id"
    if provider not in {k for k, _ in services.PROVIDER}:
        provider = "auto"
    konteks.update(sumber_terpilih=sumber, target_terpilih=target,
                   provider_terpilih=provider)

    berkas = request.FILES.get("berkas")
    try:
        if not berkas:
            raise services.TerjemahError(
                "Pilih berkas .docx atau .pdf terlebih dahulu.")
        nama = Path(berkas.name or "dokumen").name[:255]
        services.periksa_unggahan(nama, berkas.size or 0)
        data = berkas.read()
        if len(data) > services.MAX_UKURAN:
            raise services.TerjemahError("Ukuran berkas melebihi batas 10 MB.")

        ekstrak = services.ekstrak_berkas(nama, data)
        cakupan = services.cek_cakupan_kamus(ekstrak["teks"], sumber, target)
        konteks["cakupan"] = cakupan
        hasil = services.terjemahkan_teks(ekstrak["teks"], sumber, target, provider)
        if hasil.get("sama"):
            konteks["galat"] = hasil.get("catatan") or (
                "bahasa sumber dan target sama; terjemahan tidak dilakukan.")
            return render(request, "terjemah_dokumen/index.html", konteks)

        judul = (Path(nama).stem or "Dokumen")[:255]
        sumber_label = (
            f"Deteksi otomatis ({services.label_bahasa(hasil['bahasa_sumber_terdeteksi'])})"
            if sumber == "auto" else services.label_bahasa(sumber)
        )
        meta = {
            "nama_file": nama,
            "sumber_label": sumber_label,
            "target_label": services.label_bahasa(target),
            "bahasa_target": target,
        }
        simpan = services.simpan_ke_disk(
            nama_file_asli=nama, data_asli=data, teks_hasil=hasil["teks"],
            judul=judul, meta=meta,
        )
        rec = RiwayatTerjemahan.objects.create(
            owner=request.user,
            judul=judul,
            nama_file=nama,
            format_file=ekstrak["format"],
            ukuran_file=len(data),
            bahasa_sumber=hasil["bahasa_sumber"],
            bahasa_sumber_terdeteksi=hasil.get("bahasa_sumber_terdeteksi", ""),
            bahasa_target=hasil["bahasa_target"],
            provider=hasil.get("provider_dipakai", ""),
            jumlah_karakter=len(hasil["teks"] or ""),
            teks_asli=ekstrak["teks"],
            teks_hasil=hasil["teks"],
            catatan=hasil.get("catatan", ""),
            cakupan_kamus=json.dumps(cakupan, ensure_ascii=False),
            **simpan,
        )
        messages.success(request, "Terjemahan selesai.")
        return redirect("terjemah_dokumen:detail", pk=rec.pk)
    except services.TerjemahError as exc:
        konteks["galat"] = str(exc)
    except Exception as exc:  # jangan tampilkan jejak internal ke pengguna
        konteks["galat"] = f"Gagal memproses berkas: {exc}"
    return render(request, "terjemah_dokumen/index.html", konteks)


@login_required(login_url="/masuk/")
def detail(request, pk):
    rec = get_accessible_or_404(RiwayatTerjemahan.objects.all(), request.user, pk)
    return render(request, "terjemah_dokumen/detail.html", {
        "r": rec,
        "label_sumber": rec.label_sumber(),
        "label_target": rec.label_target(),
        "provider_label": rec.label_provider(),
        "peringatan": rec.peringatan(),
        "cakupan": rec.cakupan_dict(),
        "catatan_otomatis": services.CATATAN_OTOMATIS,
        "ada_asli": services.jalur_berkas_asli(rec) is not None,
    })


@login_required(login_url="/masuk/")
def unduh(request, pk, fmt):
    rec = get_accessible_or_404(RiwayatTerjemahan.objects.all(), request.user, pk)
    fmt = (fmt or "").lower()
    meta = {
        "nama_file": rec.nama_file,
        "sumber_label": rec.label_sumber(),
        "target_label": rec.label_target(),
        "bahasa_target": rec.bahasa_target,
    }
    if fmt == "txt":
        data = (rec.teks_hasil or "").encode("utf-8")
        return HttpResponse(
            data, content_type="text/plain; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="terjemahan-{rec.pk}.txt"'},
        )
    if fmt == "docx":
        try:
            data = services.buat_docx(rec.judul, rec.teks_hasil, meta)
        except Exception as exc:
            return HttpResponse(f"DOCX gagal dibuat: {exc}", status=503,
                                content_type="text/plain; charset=utf-8")
        return HttpResponse(
            data,
            content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            headers={"Content-Disposition": f'attachment; filename="terjemahan-{rec.pk}.docx"'},
        )
    if fmt == "pdf":
        try:
            data = services.buat_pdf(rec.judul, rec.teks_hasil, meta)
        except Exception as exc:
            return HttpResponse(f"PDF belum tersedia: {exc}", status=503,
                                content_type="text/plain; charset=utf-8")
        return HttpResponse(
            data, content_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="terjemahan-{rec.pk}.pdf"'},
        )
    return HttpResponse("Format tidak dikenal.", status=404,
                        content_type="text/plain; charset=utf-8")


@login_required(login_url="/masuk/")
def unduh_asli(request, pk):
    rec = get_accessible_or_404(RiwayatTerjemahan.objects.all(), request.user, pk)
    jalur = services.jalur_berkas_asli(rec)
    if not jalur:
        return HttpResponse("Berkas asli tidak ditemukan di penyimpanan.", status=404,
                            content_type="text/plain; charset=utf-8")
    ext = Path(rec.nama_file or "").suffix.lower()
    if ext == ".pdf":
        tipe = "application/pdf"
    else:
        tipe = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        ext = ".docx"
    data = jalur.read_bytes()
    return HttpResponse(
        data, content_type=tipe,
        headers={"Content-Disposition": f'attachment; filename="berkas-asli-{rec.pk}{ext}"'},
    )
