import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import django

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "kamasan_django.settings")
django.setup()

from django.contrib.auth import get_user_model  # noqa: E402

User = get_user_model()
if User.objects.filter(is_superuser=True).exists():
    print("Admin sudah ada - tidak dibuat ulang.")
else:
    username = os.environ.get("KAMASAN_ADMIN_USER", "admin")
    password = os.environ.get("KAMASAN_ADMIN_PASS", "Kamasan#2026")
    User.objects.create_superuser(username=username, email="admin@kamasan.local", password=password)
    print(f"ADMIN DIBUAT -> pengguna: {username} | sandi: {password}")
    print("Segera ganti sandi setelah login pertama.")
