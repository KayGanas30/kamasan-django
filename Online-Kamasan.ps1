param([switch]$TanpaBrowser)
$ErrorActionPreference = "SilentlyContinue"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root

$cf = Join-Path $root "cloudflared.exe"
if (-not (Test-Path $cf)) { $cf = "C:\siadik-fh-uncen-v8\cloudflared.exe" }
if (-not (Test-Path $cf)) { Write-Host "cloudflared.exe tidak ditemukan." -ForegroundColor Red; exit 1 }

# 1. Pastikan server Kamasan hidup di 8001
$hidup = $false
try { Invoke-WebRequest "http://127.0.0.1:8001/masuk/" -UseBasicParsing -TimeoutSec 2 | Out-Null; $hidup = $true } catch { }
if (-not $hidup) {
    Write-Host "Menyalakan Kamasan di port 8001..."
    Start-Process -FilePath (Join-Path $root ".venv-django\Scripts\python.exe") `
        -ArgumentList "manage.py","runserver","127.0.0.1:8001","--noreload" `
        -WorkingDirectory $root -WindowStyle Hidden `
        -RedirectStandardOutput (Join-Path $root "server-8001.log") `
        -RedirectStandardError (Join-Path $root "server-8001.err")
    Start-Sleep -Seconds 5
}

# 2. Jalankan tunnel
$log = Join-Path $root "tunnel.log"
Remove-Item $log -ErrorAction SilentlyContinue
Remove-Item (Join-Path $root "tunnel.out") -ErrorAction SilentlyContinue
Write-Host "Membuka tunnel Cloudflare ke http://127.0.0.1:8001 ..."
Start-Process -FilePath $cf `
    -ArgumentList "tunnel","--url","http://127.0.0.1:8001","--no-autoupdate" `
    -WorkingDirectory $root -WindowStyle Hidden `
    -RedirectStandardError $log -RedirectStandardOutput (Join-Path $root "tunnel.out") | Out-Null

# 3. Ambil URL
$url = $null
for ($i = 0; $i -lt 80; $i++) {
    Start-Sleep -Milliseconds 700
    if (Test-Path $log) {
        $isi = Get-Content $log -Raw
        $m = [regex]::Match($isi, "https://[a-z0-9-]+\.trycloudflare\.com")
        if ($m.Success) { $url = $m.Value; break }
    }
}

if ($url) {
    Set-Content -Path (Join-Path $root "tunnel-url.txt") -Value $url -Encoding UTF8
    Write-Host ""
    Write-Host "KAMASAN ONLINE:" -ForegroundColor Green
    Write-Host "  $url/masuk/" -ForegroundColor Yellow
    Write-Host ""
    Write-Host "URL tersimpan di tunnel-url.txt. Matikan dengan Stop-Tunnel.bat."
    if (-not $TanpaBrowser) { Start-Process "$url/masuk/" }
} else {
    Write-Host "Gagal mendapatkan URL tunnel. Isi log terakhir:" -ForegroundColor Red
    if (Test-Path $log) { Get-Content $log -Tail 15 }
    exit 2
}
