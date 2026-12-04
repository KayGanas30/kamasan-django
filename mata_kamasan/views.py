"""Halaman MATA KAMASAN: percakapan dengan AI lokal yang berpijak pada konstitusi FH Uncen."""

from __future__ import annotations

from datetime import datetime

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404, JsonResponse
from django.shortcuts import redirect, render

from . import memori, persona

KUNCI = "mata_chat"
BATAS_GILIRAN = 12


def _riwayat(request) -> list[dict]:
    return list(request.session.get(KUNCI) or [])


def _simpan(request, giliran: dict) -> None:
    daftar = [giliran] + _riwayat(request)
    request.session[KUNCI] = daftar[:BATAS_GILIRAN]
    request.session.modified = True


@login_required(login_url="/masuk/")
def index(request):
    return render(request, "mata_kamasan/index.html", {
        "judul": "MATA KAMASAN",
        "status": persona.status(),
        "berkas": persona.daftar_berkas(),
        "contoh": persona.CONTOH,
        "riwayat": _riwayat(request),
        "memori": memori.ambil(request.user),
        "memori_terisi": memori.terisi(memori.ambil(request.user)),
    })


@login_required(login_url="/masuk/")
def tanya(request):
    if request.method != "POST":
        return redirect("/mata/")
    pertanyaan = (request.POST.get("pertanyaan") or "").strip()
    provider = request.POST.get("provider") or "lokal"
    if provider not in ("lokal", "deepseek"):
        provider = "lokal"
    model = (request.POST.get("model") or "").strip()
    if not pertanyaan:
        messages.error(request, "Tulis pertanyaan terlebih dahulu.")
        return redirect("/mata/")

    hasil = persona.tanya(pertanyaan, provider=provider, riwayat=_riwayat(request),
                          model=model, memori=memori.ambil(request.user))
    if not hasil.get("ok"):
        messages.error(request, hasil.get("pesan", "AI lokal tidak merespons."))
        return redirect("/mata/")

    _simpan(request, {
        "tanya": pertanyaan,
        "jawab": hasil.get("jawaban", ""),
        "model": hasil.get("model", ""),
        "provider": hasil.get("provider", provider),
        "rujukan": hasil.get("rujukan", []),
        "waktu": datetime.now().strftime("%H:%M"),
    })
    memori.catat(request.user, pertanyaan, hasil.get("jawaban", ""))
    return redirect("/mata/")


@login_required(login_url="/masuk/")
def simpan_memori(request):
    if request.method != "POST":
        return redirect("/mata/")
    memori.set_profil(request.user, {
        "judul": request.POST.get("judul", ""),
        "jurnal": request.POST.get("jurnal", ""),
        "bidang": request.POST.get("bidang", ""),
        "tahap": request.POST.get("tahap", ""),
        "catatan": request.POST.get("catatan", ""),
    })
    messages.success(request, "Memori kerja disimpan. Sesi berikutnya akan memakainya.")
    return redirect("/mata/")


@login_required(login_url="/masuk/")
def hapus_memori(request):
    if request.method != "POST":
        return redirect("/mata/")
    memori.hapus(request.user)
    messages.info(request, "Memori kerja dihapus.")
    return redirect("/mata/")


@login_required(login_url="/masuk/")
def reset(request):
    request.session.pop(KUNCI, None)
    messages.info(request, "Percakapan dibersihkan.")
    return redirect("/mata/")


@login_required(login_url="/masuk/")
def berkas(request, nama: str):
    isi = persona.baca_berkas(nama)
    if not isi:
        raise Http404("Berkas tidak terdaftar.")
    return render(request, "mata_kamasan/berkas.html", {
        "judul": dict((n, j) for n, j in persona.KONSTITUSI).get(nama, nama),
        "nama": nama,
        "isi": isi,
    })


@login_required(login_url="/masuk/")
def indeks(request):
    if request.method != "POST":
        return redirect("/mata/")
    info = persona.indeks_ke_studio()
    messages.success(
        request,
        f"{info['berkas']} dokumen konstitusi dimasukkan ke indeks AI Studio "
        f"({info['potongan']} potongan).",
    )
    return redirect("/mata/")


@login_required(login_url="/masuk/")
def status_json(request):
    return JsonResponse(persona.status())
