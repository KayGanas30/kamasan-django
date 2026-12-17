from urllib.parse import quote

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render

from . import services

BASE_URL = "/studio/glosarium/kamus-biak/"


@login_required(login_url="/masuk/")
def index(request):
    kata = (request.GET.get("kata") or "").strip()
    arti = (request.GET.get("arti") or "").strip()
    kategori = (request.GET.get("kategori") or "").strip().lower()
    if kategori not in {k for k, _ in services.KATEGORI}:
        kategori = ""
    bahasa = (request.GET.get("bahasa") or "id").strip().lower()
    if bahasa not in services.BAHASA:
        bahasa = "id"

    hasil = services.cari_entri(kata=kata, arti=arti, kategori=kategori, bahasa=bahasa)
    batas_tampil = 250
    jumlah_hasil = len(hasil)
    hasil_tampil = hasil[:batas_tampil]
    return render(request, "kamus_biak/index.html", {
        "judul": "Kamus Bahasa Biak",
        "meta": services.meta(),
        "bahasa": services.BAHASA,
        "bahasa_target": bahasa,
        "bahasa_label": services.label_bahasa(bahasa),
        "kategori_pilihan": services.KATEGORI,
        "kategori_terpilih": kategori,
        "kata": kata,
        "arti": arti,
        "hasil": hasil_tampil,
        "total": services.jumlah_entri(),
        "jumlah_tampil": len(hasil_tampil),
        "jumlah_hasil": jumlah_hasil,
        "terpotong": jumlah_hasil > batas_tampil,
        "ada_pencarian": bool(kata or arti or kategori),
    })


@login_required(login_url="/masuk/")
def tambah(request):
    if request.method != "POST":
        return redirect("kamus_biak:index")

    kata = (request.POST.get("kata_biak") or "").strip()
    arti_id = (request.POST.get("arti_id") or "").strip()
    if not kata or not arti_id:
        messages.error(request, "Kata Biak dan arti Indonesia wajib diisi.")
        return redirect("kamus_biak:index")

    data = {
        "kata_biak": kata,
        "arti_id": arti_id,
        "arti_en": request.POST.get("arti_en", ""),
        "arti_nl": request.POST.get("arti_nl", ""),
        "arti_zh": request.POST.get("arti_zh", ""),
        "arti_ja": request.POST.get("arti_ja", ""),
        "kategori": request.POST.get("kategori", "sehari-hari"),
        "jenis": request.POST.get("jenis", ""),
    }
    try:
        obj, dibuat = services.tambah_entri(data)
    except Exception as exc:  # database terkunci / galat lain: tampilkan pesan ramah
        messages.error(request, f"Gagal menyimpan istilah: {exc}")
        return redirect("kamus_biak:index")

    aksi = "ditambahkan" if dibuat else "diperbarui"
    messages.success(request, f"Istilah '{obj.kata_biak}' {aksi}.")
    return redirect(f"{BASE_URL}?kata={quote(obj.kata_biak)}")
