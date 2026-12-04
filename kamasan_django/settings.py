from pathlib import Path
import os as _os

BASE_DIR = Path(__file__).resolve().parent.parent
SECRET_KEY = "kamasan-lokal-jangan-dipakai-di-publik"
DEBUG = True
ALLOWED_HOSTS = ["localhost", "127.0.0.1", "testserver", ".trycloudflare.com", ".ngrok-free.app", ".loca.lt"]
_tambahan_host = _os.environ.get("KAMASAN_ALLOWED_HOSTS", "")
if _tambahan_host:
    ALLOWED_HOSTS += [h.strip() for h in _tambahan_host.split(",") if h.strip()]

CSRF_TRUSTED_ORIGINS = ["https://*.trycloudflare.com", "https://*.ngrok-free.app", "https://*.loca.lt"]
_tambahan_asal = _os.environ.get("KAMASAN_CSRF_ORIGINS", "")
if _tambahan_asal:
    CSRF_TRUSTED_ORIGINS += [o.strip() for o in _tambahan_asal.split(",") if o.strip()]

INSTALLED_APPS = [
    "django.contrib.admin", "django.contrib.auth", "django.contrib.contenttypes",
    "django.contrib.sessions", "django.contrib.messages", "django.contrib.staticfiles",
    "analytics", "studio", "mata_kamasan",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "kamasan_django.middleware.BackupHarianMiddleware",
]

ROOT_URLCONF = "kamasan_django.urls"
TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "DIRS": [],
    "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.request",
        "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages",
    ]},
}]
WSGI_APPLICATION = "kamasan_django.wsgi.application"

# Database: SQLite (bawaan, cocok untuk laptop) atau PostgreSQL (server).
# Aktifkan PostgreSQL dengan variabel lingkungan:
#   KAMASAN_DB_ENGINE=postgres
#   KAMASAN_DB_NAME=kamasan  KAMASAN_DB_USER=kamasan  KAMASAN_DB_PASSWORD=...
#   KAMASAN_DB_HOST=127.0.0.1  KAMASAN_DB_PORT=5432
if _os.environ.get("KAMASAN_DB_ENGINE", "").lower() in ("postgres", "postgresql", "pg"):
    DATABASES = {"default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": _os.environ.get("KAMASAN_DB_NAME", "kamasan"),
        "USER": _os.environ.get("KAMASAN_DB_USER", "kamasan"),
        "PASSWORD": _os.environ.get("KAMASAN_DB_PASSWORD", ""),
        "HOST": _os.environ.get("KAMASAN_DB_HOST", "127.0.0.1"),
        "PORT": _os.environ.get("KAMASAN_DB_PORT", "5432"),
        "CONN_MAX_AGE": 60,
        "OPTIONS": {"connect_timeout": 5},
    }}
else:
    DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": BASE_DIR / "db.sqlite3"}}

AUTH_PASSWORD_VALIDATORS = []
LANGUAGE_CODE = "id"
TIME_ZONE = "Asia/Jayapura"
USE_I18N = True
USE_TZ = True
STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "lib", BASE_DIR / "assets", BASE_DIR / "static"]
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
LOGIN_URL = "/admin/login/"

import os as _os  # noqa: E402
DEEPSEEK_API_KEY = _os.environ.get("DEEPSEEK_API_KEY", "")






