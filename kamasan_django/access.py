from django.http import HttpResponseForbidden
from django.shortcuts import redirect

from studio.models import UserProfile


ROLE_PATHS = {
    "penulis": (
        "/studio/mulai", "/studio/manuskrip", "/studio/template", "/studio/glosarium",
        "/studio/pustaka", "/studio/kemiripan", "/mata",
    ),
    "analis": (
        "/analytics", "/studio/politik", "/studio/adat", "/studio/sidang",
        "/studio/cerdas", "/studio/online", "/studio/glosarium", "/mata",
    ),
    "pengelola_jurnal": (
        "/studio/jurnal", "/studio/manuskrip", "/studio/template", "/studio/pustaka",
        "/studio/glosarium", "/studio/kemiripan",
    ),
    "reviewer": (
        "/studio/manuskrip", "/studio/template", "/studio/glosarium",
    ),
}


def profil_pengguna(user):
    profile, _ = UserProfile.objects.get_or_create(user=user)
    return profile


def boleh_mengakses(role, path):
    if path == "/studio/" or path.startswith("/akun/"):
        return True
    for prefix in ROLE_PATHS.get(role, ()):
        if path == prefix or path.startswith(prefix + "/"):
            return True
    return False


class TupoksiMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if not request.user.is_authenticated:
            return self.get_response(request)

        profile = profil_pengguna(request.user)
        request.kamasan_profile = profile

        if profile.must_change_password and request.path not in (
                "/akun/ganti-sandi/", "/keluar/"):
            return redirect("ganti_sandi")

        if request.user.is_superuser:
            return self.get_response(request)

        if request.path.startswith(("/studio/backup/", "/studio/deepseek/", "/studio/pantau/",
                                   "/akun/kelola/", "/akun/berbagi/")):
            return HttpResponseForbidden("Fitur ini hanya untuk admin utama.")

        if request.path.startswith("/admin/"):
            return HttpResponseForbidden("Django Admin hanya untuk admin utama.")

        if request.path.startswith("/studio/") or request.path.startswith("/analytics/") \
                or request.path.startswith("/mata/"):
            if not boleh_mengakses(profile.role, request.path):
                return HttpResponseForbidden("Modul ini tidak termasuk tupoksi akun Anda.")
            if profile.role == "reviewer" and request.method not in ("GET", "HEAD", "OPTIONS"):
                return HttpResponseForbidden("Akun reviewer hanya memiliki akses baca.")

        return self.get_response(request)


def akses_template(request):
    if not getattr(request, "user", None) or not request.user.is_authenticated:
        return {"kamasan_role": "", "kamasan_role_label": "", "kamasan_paths": ()}
    profile = getattr(request, "kamasan_profile", None) or profil_pengguna(request.user)
    paths = ROLE_PATHS.get(profile.role, ())
    if request.user.is_superuser:
        paths = tuple(dict.fromkeys(path for role_paths in ROLE_PATHS.values() for path in role_paths))
    return {
        "kamasan_role": profile.role,
        "kamasan_role_label": "Admin Utama" if request.user.is_superuser else profile.get_role_display(),
        "kamasan_paths": paths,
    }
