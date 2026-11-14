@echo off
setlocal EnableExtensions
chcp 65001 >nul
cd /d "%~dp0"
echo.
echo  ============================================
echo   PEMASANG KAMASAN - sekali klik
echo  ============================================
echo.
set "OTOMATIS="
if /i "%~1"=="otomatis" set "OTOMATIS=1"
set "VPY=.venv-django\Scripts\python.exe"
if exist "%VPY%" (
  echo [1/5] Lingkungan Python sudah ada - dilewati.
  goto :pustaka
)
set "PY="
where python >nul 2>&1 && set "PY=python"
if not defined PY where py >nul 2>&1 && set "PY=py -3"
if not defined PY (
  echo [GAGAL] Python tidak ditemukan. Unduh di https://www.python.org/downloads/
  pause & exit /b 1
)
for /f "delims=" %%v in ('%PY% --version 2^>^&1') do echo [1/5] Python: %%v
%PY% -c "import sys; sys.exit(0 if sys.version_info[:2] >= (3,10) else 1)"
if errorlevel 1 ( echo [GAGAL] Butuh Python 3.10+. & pause & exit /b 1 )
echo [2/5] Membuat lingkungan...
%PY% -m venv .venv-django
if errorlevel 1 ( echo [GAGAL] Gagal membuat venv. & pause & exit /b 1 )
:pustaka
echo [3/5] Memasang pustaka (butuh internet)...
"%VPY%" -m pip install --upgrade pip --quiet --disable-pip-version-check
"%VPY%" -m pip install -r requirements_django.txt --quiet --disable-pip-version-check
if errorlevel 1 ( echo [GAGAL] Pemasangan pustaka gagal. & pause & exit /b 1 )
echo [4/5] Menyiapkan database...
"%VPY%" manage.py migrate --noinput
if errorlevel 1 ( echo [GAGAL] Migrasi gagal. & pause & exit /b 1 )
echo [5/5] Akun admin...
if defined OTOMATIS (
  set "KAMASAN_ADMIN_USER=admin"
  set "KAMASAN_ADMIN_PASS=Kamasan#2026"
) else (
  set /p KAMASAN_ADMIN_USER=Nama pengguna [admin]: 
  if not defined KAMASAN_ADMIN_USER set "KAMASAN_ADMIN_USER=admin"
  set /p KAMASAN_ADMIN_PASS=Sandi [Kamasan#2026]: 
  if not defined KAMASAN_ADMIN_PASS set "KAMASAN_ADMIN_PASS=Kamasan#2026"
)
"%VPY%" scripts\siapkan_admin.py
echo.
echo  SELESAI. Buka: Jalankan-Kamasan.bat
if not defined OTOMATIS pause
exit /b 0
