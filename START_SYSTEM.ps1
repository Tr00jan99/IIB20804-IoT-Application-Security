# ==============================================================================
# Master PowerShell Launcher: Campus Facilities IoT Gas Monitoring & Safety System
# ==============================================================================

$Host.UI.RawUI.WindowTitle = "IoT Gas Monitoring & Safety System (UniKL MIIT)"
Set-Location -Path $PSScriptRoot

Write-Host "==============================================================================" -ForegroundColor Cyan
Write-Host "    CAMPUS FACILITIES IOT GAS MONITORING & SAFETY ALERT SYSTEM                " -ForegroundColor Cyan
Write-Host "    Course: IIB20804 IoT Application Security | Faculty: UniKL MIIT          " -ForegroundColor Cyan
Write-Host "==============================================================================" -ForegroundColor Cyan
Write-Host ""

Write-Host "[*] Freeing any background locks on COM10..." -ForegroundColor Yellow
python stop_all.py | Out-Null

Write-Host "[*] Opening Live Real-Time Dashboard in Web Browser..." -ForegroundColor Yellow
Start-Process "http://localhost:5000"

Write-Host "[*] Starting Central Server, Mosquitto MQTT & MySQL Engine..." -ForegroundColor Green
Write-Host ""

python server.py

Write-Host ""
Write-Host "Server stopped. Press Enter to exit..." -ForegroundColor DarkGray
Read-Host
