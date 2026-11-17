@echo off
setlocal
chcp 65001 >nul
echo Menghentikan Kamasan (port 8001)...
powershell -NoProfile -Command "Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" | Where-Object { $_.CommandLine -match 'kamasan-analytics-main' -and $_.CommandLine -match 'runserver' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }"
echo Selesai. Port 8001 dilepas.
if /i not "%~1"=="otomatis" pause
