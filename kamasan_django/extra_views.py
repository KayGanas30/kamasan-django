from pathlib import Path

from django.conf import settings
from django.http import HttpResponse
from django.shortcuts import redirect


def login_redirect(request):
    return redirect("/admin/login/")


def logout_redirect(request):
    return redirect("/admin/logout/")


def favicon(request):
    berkas = Path(settings.BASE_DIR) / "static" / "brand" / "kamasan.svg"
    if berkas.exists():
        return HttpResponse(berkas.read_text(encoding="utf-8"), content_type="image/svg+xml")
    return HttpResponse(status=204)


def service_worker(request):
    return HttpResponse("// tidak ada service worker\n", content_type="application/javascript")
