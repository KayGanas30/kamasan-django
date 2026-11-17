@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
if not exist ".venv-django\Scripts\python.exe" ( echo Jalankan Pasang-Kamasan.bat dulu. & pause & exit /b 1 )
start "" cmd /c "timeout /t 3 >nul & start "" http://127.0.0.1:8001/"
".venv-django\Scripts\python.exe" manage.py runserver 127.0.0.1:8001

