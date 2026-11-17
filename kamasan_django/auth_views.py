from django.contrib.auth import authenticate, login, logout
from django.shortcuts import redirect, render


def masuk(request):
    if request.user.is_authenticated:
        return redirect("/studio/")
    galat = None
    if request.method == "POST":
        nama = (request.POST.get("username") or "").strip()
        sandi = request.POST.get("password") or ""
        user = authenticate(request, username=nama, password=sandi)
        if user is not None:
            login(request, user)
            tujuan = request.POST.get("next") or request.GET.get("next") or "/studio/"
            if not tujuan.startswith("/"):
                tujuan = "/studio/"
            return redirect(tujuan)
        galat = "Nama pengguna atau sandi salah."
    return render(request, "studio/masuk.html", {"galat": galat,
                                                  "next": request.GET.get("next", "/studio/")})


def keluar(request):
    logout(request)
    return redirect("/masuk/")
