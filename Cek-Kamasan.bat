@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
echo === PEMERIKSAAN KAMASAN ===
if not exist ".venv-django\Scripts\python.exe" ( echo [X] Lingkungan belum dibuat & goto :akhir )
".venv-django\Scripts\python.exe" manage.py check
if errorlevel 1 ( echo [X] Konfigurasi bermasalah ) else ( echo [OK] Konfigurasi sehat )
".venv-django\Scripts\python.exe" -c "import os,django;os.environ.setdefault('DJANGO_SETTINGS_MODULE','kamasan_django.settings');django.setup();from django.contrib.auth import get_user_model as g;print('[OK] admin:',g().objects.filter(is_superuser=True).count())"
:akhir
if /i not "%~1"=="otomatis" pause
