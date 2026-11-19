@echo off
setlocal
chcp 65001 >nul
echo Menghentikan tunnel Kamasan (cloudflared -> 8001)...
powershell -NoProfile -Command "Get-CimInstance Win32_Process -Filter \"Name='cloudflared.exe'\" | Where-Object { $_.CommandLine -match '127.0.0.1:8001' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }"
echo Selesai. URL tunnel tidak lagi aktif.
if /i not "%~1"=="otomatis" pause
