from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth import get_user_model, update_session_auth_hash
from django.contrib.auth.forms import PasswordChangeForm
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib.contenttypes.models import ContentType
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.shortcuts import redirect, render
from django.utils.crypto import get_random_string
from django.utils.http import url_has_allowed_host_and_scheme

from kamasan_django.access import profil_pengguna
from studio.access import grantable_models
from studio.forms_accounts import AdminCreateUserForm, RegistrationForm
from studio.models import DataAccess, UserProfile

User = get_user_model()


def _primary_key(model, value):
    try:
        return model._meta.pk.to_python(value)
    except (ValidationError, TypeError, ValueError):
        return None


def _klien(request):
    """Alamat IP klien walau aplikasi di belakang Cloudflare Tunnel."""
    return (request.META.get("HTTP_CF_CONNECTING_IP")
            or request.META.get("HTTP_X_FORWARDED_FOR", "").split(",")[0].strip()
            or request.META.get("REMOTE_ADDR", ""))


def masuk(request):
    if request.user.is_authenticated:
        return redirect("/studio/")
    galat = None
    if request.method == "POST":
        nama = (request.POST.get("username") or "").strip()
        sandi = request.POST.get("password") or ""
        kunci = "kamasan:gagal:%s:%s" % (_klien(request), nama.lower())
        gagal = cache.get(kunci, 0) or 0
        batas = getattr(settings, "KAMASAN_BATAS_GAGAL_MASUK", 5)
        jeda = getattr(settings, "KAMASAN_JEDA_GAGAL_MASUK", 300)
        if gagal >= batas:
            galat = "Terlalu banyak percobaan masuk. Tunggu beberapa menit lalu coba lagi."
        else:
            user = authenticate(request, username=nama, password=sandi)
            if user is not None:
                cache.delete(kunci)
                login(request, user)
                tujuan = request.POST.get("next") or request.GET.get("next") or "/studio/"
                if not url_has_allowed_host_and_scheme(
                        tujuan, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
                    tujuan = "/studio/"
                return redirect(tujuan)
            cache.set(kunci, gagal + 1, jeda)
            galat = "Nama pengguna atau sandi salah."
    return render(request, "studio/masuk.html", {"galat": galat,
                                                  "next": request.GET.get("next", "/studio/")})


def daftar(request):
    if request.user.is_authenticated:
        return redirect("/studio/")
    if not getattr(settings, "PENDAFTARAN_TERBUKA", False):
        return render(request, "studio/daftar.html", {"form": None, "tutup": True})
    form = RegistrationForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Akun berhasil dibuat. Silakan masuk.")
        return redirect("/masuk/")
    return render(request, "studio/daftar.html", {"form": form, "tutup": False})


def keluar(request):
    logout(request)
    return redirect("/masuk/")


@login_required
def ganti_sandi(request):
    profil = profil_pengguna(request.user)
    form = PasswordChangeForm(request.user, request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        profil.must_change_password = False
        profil.save(update_fields=["must_change_password"])
        update_session_auth_hash(request, user)
        messages.success(request, "Sandi berhasil diganti.")
        return redirect("/studio/")
    return render(request, "studio/ganti_sandi.html", {"form": form})


def _superuser(user):
    return user.is_superuser


@login_required
@user_passes_test(_superuser)
def kelola_pengguna(request):
    form = AdminCreateUserForm()
    temporary_password = ""
    error = None

    if request.method == "POST":
        aksi = request.POST.get("aksi")
        if aksi == "buat":
            form = AdminCreateUserForm(request.POST)
            if form.is_valid():
                user = form.save()
                messages.success(request, f"Akun {user.username} dibuat; pengguna wajib mengganti sandi saat masuk.")
                form = AdminCreateUserForm()
            else:
                error = "Periksa kembali data akun baru."
        elif aksi in ("ubah", "reset", "nonaktifkan", "aktifkan"):
            target_id = _primary_key(User, request.POST.get("user_id"))
            target = User.objects.filter(pk=target_id).first() if target_id is not None else None
            if target is None:
                error = "Pengguna tidak ditemukan."
            elif target.is_superuser:
                error = "Akun superuser tidak dapat diubah dari halaman ini."
            elif aksi == "ubah":
                role = request.POST.get("role", "")
                if role not in dict(UserProfile.ROLE_CHOICES):
                    error = "Tupoksi tidak dikenal."
                else:
                    target.is_active = request.POST.get("is_active") == "1"
                    target.save(update_fields=["is_active"])
                    profil = profil_pengguna(target)
                    profil.role = role
                    profil.save(update_fields=["role"])
                    messages.success(request, f"Akun {target.username} diperbarui.")
            elif aksi == "nonaktifkan":
                target.is_active = False
                target.save(update_fields=["is_active"])
                messages.success(request, f"Akun {target.username} dinonaktifkan.")
            elif aksi == "aktifkan":
                target.is_active = True
                target.save(update_fields=["is_active"])
                messages.success(request, f"Akun {target.username} diaktifkan.")
            elif aksi == "reset":
                temporary_password = get_random_string(20)
                target.set_password(temporary_password)
                target.save(update_fields=["password"])
                profil = profil_pengguna(target)
                profil.must_change_password = True
                profil.save(update_fields=["must_change_password"])
        elif aksi == "bagikan":
            model = grantable_models().get(request.POST.get("model", ""))
            recipient_id = _primary_key(User, request.POST.get("recipient"))
            recipient = User.objects.filter(
                pk=recipient_id, is_active=True, is_superuser=False).first() \
                if recipient_id is not None else None
            permission = request.POST.get("permission", DataAccess.VIEW)
            object_id = _primary_key(model, request.POST.get("object_id")) if model else None
            if model is None or recipient is None:
                error = "Pilih data dan pengguna aktif yang valid."
            elif permission not in dict(DataAccess.PERMISSION_CHOICES):
                error = "Jenis akses tidak dikenal."
            elif object_id is None or not model._default_manager.filter(pk=object_id).exists():
                error = "Data yang akan dibagikan tidak ditemukan."
            else:
                content_type = ContentType.objects.get_for_model(model)
                DataAccess.objects.update_or_create(
                    content_type=content_type,
                    object_id=str(object_id),
                    user=recipient,
                    defaults={"permission": permission,
                              "granted_by": request.user},
                )
                messages.success(request, f"Akses data dibagikan kepada {recipient.username}.")
        elif aksi == "cabut":
            grant_id = _primary_key(DataAccess, request.POST.get("grant_id"))
            if grant_id is None:
                error = "Akses berbagi tidak ditemukan."
            else:
                DataAccess.objects.filter(pk=grant_id).delete()
                messages.success(request, "Akses berbagi dicabut.")
        else:
            error = "Aksi tidak dikenal."

    grants = DataAccess.objects.select_related("content_type", "user", "granted_by").order_by("-dibuat")
    users = list(User.objects.order_by("username"))
    for account in users:
        profil_pengguna(account)
    return render(request, "studio/kelola_pengguna.html", {
        "form": form,
        "users": users,
        "roles": UserProfile.ROLE_CHOICES,
        "grants": grants,
        "model_choices": [(key, model._meta.verbose_name) for key, model in grantable_models().items()],
        "recipients": User.objects.filter(is_active=True, is_superuser=False).order_by("username"),
        "temporary_password": temporary_password,
        "error": error,
    })
