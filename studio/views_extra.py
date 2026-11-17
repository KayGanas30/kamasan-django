import json

from django.contrib.auth.decorators import login_required, user_passes_test
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.csrf import csrf_exempt

from .models import (AdatDampak, AdatFpic, AdatIstilah, ClientPing, JurnalNaskah, JurnalProfil,
                     PolPeristiwa, PolRegulasi, SidArgumen, SidPerkara, SidPreseden,
                     AIBerkas, AIPotongan, Pengaturan)
from .services import ai, analitik, cerdas, manuskrip as ms, online, pantau, terjemah


# ---------- Jurnal ----------
@login_required
def jurnal(request):
    if request.method == "POST":
        data = {k: request.POST.get(k, "") for k in
                ("judul", "abstrak", "pendahuluan", "metode", "hasil", "pembahasan", "kesimpulan")}
        JurnalNaskah.objects.create(judul=(data["judul"] or "Tanpa judul")[:255], abstrak=data["abstrak"],
                                    isi=json.dumps(data, ensure_ascii=False))
        return redirect("studio:jurnal")
    return render(request, "studio/jurnal.html", {
        "daftar": JurnalNaskah.objects.all()[:20], "profil": JurnalProfil.objects.all()[:10]})


@login_required
def jurnal_detail(request, pk):
    n = get_object_or_404(JurnalNaskah, pk=pk)
    try:
        isi = json.loads(n.isi or "{}")
    except Exception:
        isi = {}
    return render(request, "studio/jurnal_detail.html", {
        "n": n, "nilai": analitik.nilai_naskah(isi),
        "sitasi": analitik.periksa_sitasi(request.GET.get("referensi", ""))})


@login_required
def jurnal_ai(request, pk):
    n = get_object_or_404(JurnalNaskah, pk=pk)
    hasil = ai.ai_tanya(f"Anda penyunting jurnal Q1/Q2. Susun kerangka IMRaD ringkas untuk judul: {n.judul}. "
                        f"Abstrak: {n.abstrak[:800]}. Bahasa Indonesia akademik, tandai klaim tanpa bukti.",
                        provider=request.POST.get("provider", "lokal"), num_predict=500)
    return render(request, "studio/jurnal_ai.html", {"n": n, "hasil": hasil})


# ---------- Politik ----------
@login_required
def politik(request):
    if request.method == "POST":
        if request.POST.get("aksi") == "regulasi":
            PolRegulasi.objects.create(jenis=(request.POST.get("jenis") or "PERDA").upper(),
                                       nomor=request.POST.get("nomor", ""), tahun=request.POST.get("tahun", ""),
                                       judul=request.POST.get("judul", "")[:255],
                                       ringkasan=request.POST.get("ringkasan", ""))
        elif request.POST.get("aksi") == "peristiwa":
            PolPeristiwa.objects.create(tanggal=request.POST.get("tanggal", ""), isu=request.POST.get("isu", "")[:255],
                                        aktor=request.POST.get("aktor", ""), jenis=request.POST.get("jenis", "kebijakan"),
                                        dampak=request.POST.get("dampak", ""))
        return redirect("studio:politik")
    rows = list(PolRegulasi.objects.all())
    return render(request, "studio/politik.html", {
        "regulasi": rows, "konflik": analitik.sinkron_regulasi(rows) if len(rows) > 1 else [],
        "peristiwa": PolPeristiwa.objects.all()[:20]})


# ---------- Adat ----------
@login_required
def adat(request):
    hasil = None
    if request.method == "POST":
        aksi = request.POST.get("aksi")
        if aksi == "istilah":
            AdatIstilah.objects.create(istilah=(request.POST.get("istilah") or "").strip().lower(),
                                       makna=request.POST.get("makna", ""), kategori=request.POST.get("kategori", "umum"))
        elif aksi == "dampak":
            hasil = analitik.analisis_dampak(request.POST.get("kebijakan", ""))
            AdatDampak.objects.create(kebijakan=request.POST.get("kebijakan", ""),
                                      wilayah=request.POST.get("wilayah", ""), skor=hasil["skor"],
                                      rincian=json.dumps(hasil["rincian"], ensure_ascii=False))
        elif aksi == "fpic":
            isi = {l: request.POST.get(f"fpic_{i}", "belum") for i, l in enumerate(analitik.LANGKAH_FPIC)}
            AdatFpic.objects.create(proyek=request.POST.get("proyek", "")[:255],
                                    wilayah=request.POST.get("wilayah", ""), langkah=json.dumps(isi, ensure_ascii=False))
        if not hasil:
            return redirect("studio:adat")
    proyek = []
    for p in AdatFpic.objects.all()[:20]:
        try:
            isi = json.loads(p.langkah or "{}")
        except Exception:
            isi = {}
        proyek.append({"obj": p, **analitik.skor_fpic(isi)})
    return render(request, "studio/adat.html", {
        "istilah": AdatIstilah.objects.all()[:40], "hasil": hasil, "proyek": proyek,
        "langkah": analitik.LANGKAH_FPIC})


# ---------- Sidang ----------
@login_required
def sidang(request):
    hasil = None
    if request.method == "POST":
        aksi = request.POST.get("aksi")
        if aksi == "perkara":
            SidPerkara.objects.create(nomor=request.POST.get("nomor", ""), judul=request.POST.get("judul", "")[:255],
                                      pokok=request.POST.get("pokok", ""), pasal=request.POST.get("pasal", ""))
        elif aksi == "argumen":
            SidArgumen.objects.create(perkara_id=int(request.POST.get("perkara_id") or 0),
                                      pihak=request.POST.get("pihak", "Penggugat"),
                                      jenis=request.POST.get("jenis", "dalil"), isi=request.POST.get("isi", ""),
                                      bobot=max(1, min(int(request.POST.get("bobot") or 3), 5)))
        elif aksi == "simulasi":
            pk = int(request.POST.get("perkara_id") or 0)
            hasil = analitik.simulasi(SidArgumen.objects.filter(perkara_id=pk), list(SidPreseden.objects.all()))
            hasil["perkara"] = SidPerkara.objects.filter(pk=pk).first()
        if not hasil:
            return redirect("studio:sidang")
    return render(request, "studio/sidang.html", {"perkara": SidPerkara.objects.all()[:20], "hasil": hasil})


# ---------- Cerdas & Online ----------
@login_required
def cerdas_view(request):
    hasil = konteks = None
    info = None
    if request.method == "POST":
        if request.POST.get("aksi") == "indeks":
            info = cerdas.indeks_folder(request.POST.get("folder", ""))
        else:
            q = request.POST.get("pertanyaan", "").strip()
            konteks = cerdas.cari(q)
            bahan = "\n\n".join(f"[{k['judul']}] {k['teks'][:700]}" for k in konteks)
            hasil = ai.ai_tanya(f"KONTEKS:\n{bahan}\n\nPERTANYAAN: {q}", provider=request.POST.get("provider", "lokal"))
    return render(request, "studio/cerdas.html", {
        "hasil": hasil, "konteks": konteks, "info": info,
        "n_berkas": AIBerkas.objects.count(), "n_potongan": AIPotongan.objects.count(),
        "ai_lokal": ai.status_lokal(), "ai_deepseek": ai.status_deepseek()})


@login_required
def online_view(request):
    if request.method == "POST" and request.POST.get("aksi") == "sakelar":
        request.session["mode_online"] = not request.session.get("mode_online", False)
        return redirect("studio:online")
    aktif = bool(request.session.get("mode_online", False))
    hasil = jawaban = None
    if request.method == "POST" and request.POST.get("aksi") == "cari" and aktif:
        riset = online.riset(request.POST.get("q", ""))
        if riset["ok"]:
            hasil = riset["hasil"]
            jawaban = ai.ai_tanya(riset["prompt"], provider=request.POST.get("provider", "deepseek"))
        else:
            jawaban = {"ok": False, "pesan": riset["pesan"]}
    return render(request, "studio/online.html", {"aktif": aktif, "hasil": hasil, "jawaban": jawaban,
                                                  "deepseek": ai.status_deepseek()})


# ---------- Terjemahan ----------
@login_required
def terjemah_bagian(request, pk, idx, lang):
    from .models import Manuskrip, ManuskripBagian, ManuskripTerjemahan
    m = get_object_or_404(Manuskrip, pk=pk)
    if 0 <= idx < len(ms.BAGIAN) and lang in terjemah.BAHASA:
        nama = ms.BAGIAN[idx][0]
        asli = ManuskripBagian.objects.filter(manuskrip=m, nama=nama).first()
        if asli and asli.isi.strip():
            hasil = terjemah.terjemahkan(asli.isi, lang, request.POST.get("provider", "lokal"), m.judul)
            if hasil.get("ok"):
                ManuskripTerjemahan.objects.update_or_create(manuskrip=m, lang=lang, nama=nama,
                                                             defaults={"isi": hasil["jawaban"]})
    return redirect("studio:manuskrip_detail", pk=pk)


@login_required
def terjemah_semua(request, pk, lang):
    from .models import Manuskrip, ManuskripBagian, ManuskripTerjemahan
    m = get_object_or_404(Manuskrip, pk=pk)
    if lang not in terjemah.BAHASA:
        return redirect("studio:manuskrip_detail", pk=pk)
    provider = request.POST.get("provider", "lokal")
    for nama, _ in ms.BAGIAN:
        asli = ManuskripBagian.objects.filter(manuskrip=m, nama=nama).first()
        if not (asli and asli.isi.strip()):
            continue
        hasil = terjemah.terjemahkan(asli.isi, lang, provider, m.judul)
        if hasil.get("ok"):
            ManuskripTerjemahan.objects.update_or_create(manuskrip=m, lang=lang, nama=nama,
                                                         defaults={"isi": hasil["jawaban"]})
    return redirect("studio:manuskrip_detail", pk=pk)


@login_required
def glosarium_view(request):
    return render(request, "studio/glosarium.html", {
        "glosarium": terjemah.GLOSARIUM, "bahasa": terjemah.BAHASA,
        "kunci": ["zh", "ja", "ko"]})


# ---------- Pantau (admin) ----------
def _admin(u):
    return u.is_staff or u.is_superuser


@login_required
@user_passes_test(_admin)
def pantau_view(request):
    if request.method == "POST":
        Pengaturan.setel("hub_url", request.POST.get("hub_url", ""))
        Pengaturan.setel("hub_token", request.POST.get("hub_token", ""))
        Pengaturan.setel("hub_aktif", "1" if request.POST.get("hub_aktif") else "0")
        if request.POST.get("kirim"):
            hasil = pantau.kirim_ping(user=request.user.username)
            return render(request, "studio/pantau.html", {"pings": ClientPing.objects.all()[:50],
                                                          "konfig": pantau.konfigurasi(), "kirim": hasil})
        return redirect("studio:pantau")
    return render(request, "studio/pantau.html", {"pings": ClientPing.objects.all()[:50],
                                                  "konfig": pantau.konfigurasi()})


@csrf_exempt
def api_ping(request):
    if request.method != "POST":
        return JsonResponse({"ok": False}, status=405)
    token = Pengaturan.ambil("hub_token", "")
    if token and request.headers.get("X-Ping-Token") != token:
        return JsonResponse({"ok": False, "pesan": "token salah"}, status=403)
    try:
        data = json.loads(request.body or b"{}")
    except Exception:
        data = {}
    ClientPing.objects.create(nama=(data.get("nama") or "")[:150], user=(data.get("user") or "")[:100],
                              versi=(data.get("versi") or "")[:30],
                              ip=request.META.get("REMOTE_ADDR", "")[:60])
    return JsonResponse({"ok": True, "diterima": ClientPing.objects.count()})



@login_required
@user_passes_test(lambda u: u.is_staff or u.is_superuser)
def deepseek_view(request):
    from .models import Pengaturan
    hasil = None
    if request.method == "POST":
        aksi = request.POST.get("aksi")
        if aksi == "simpan":
            kunci = (request.POST.get("kunci") or "").strip()
            if kunci:
                Pengaturan.setel("deepseek_key", kunci)
            Pengaturan.setel("deepseek_model", (request.POST.get("model") or "deepseek-chat").strip())
            hasil = {"ok": True, "pesan": "Pengaturan DeepSeek disimpan."}
        elif aksi == "hapus":
            Pengaturan.setel("deepseek_key", "")
            hasil = {"ok": True, "pesan": "Kunci DeepSeek dihapus dari aplikasi."}
        elif aksi == "uji":
            hasil = ai.uji_deepseek()
    kunci = ai.kunci_deepseek()
    tersamar = (kunci[:6] + "…" + kunci[-4:]) if len(kunci) > 12 else ("tersimpan" if kunci else "")
    return render(request, "studio/deepseek.html", {
        "status": ai.status_deepseek(), "tersamar": tersamar, "hasil": hasil,
        "model": ai.model_deepseek()})


@login_required
def beranda(request):
    return redirect("/studio/")
