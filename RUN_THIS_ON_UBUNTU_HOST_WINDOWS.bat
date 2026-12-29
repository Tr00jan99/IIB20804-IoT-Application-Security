@echo off
title BRIDGE UBUNTU GATEWAY (192.168.135.152) TO HOTSPOT LAN
color 0A

:: Check for Administrator privileges
net session >nul 2>&1
if %errorLevel% neq 0 (
    color 0C
    echo ============================================================================
    echo   [ERROR] SILA RIGHT-CLICK FAIL INI DAN PILIH "Run as administrator"!
    echo ============================================================================
    pause
    exit /b 1
)

set VM_IP=192.168.135.152

echo ============================================================================
echo   OPENING GATEWAY BRIDGE TO ubunturaVM (%VM_IP%)
echo   Ports: 8883 (MQTTS), 8443 (oneM2M nginx), 3000 (Grafana), 1880 (Node-RED)
echo ============================================================================
echo.

for %%P in (8883 8443 3000 1880 22) do (
    netsh interface portproxy delete v4tov4 listenaddress=0.0.0.0 listenport=%%P >nul 2>&1
    netsh interface portproxy add v4tov4 listenaddress=0.0.0.0 listenport=%%P connectaddress=%VM_IP% connectport=%%P
    echo   [+] Forwarded Port %%P  ---^>  %VM_IP%:%%P
)

powershell -NoProfile -Command "New-NetFirewallRule -DisplayName 'Allow_ubunturaVM_Lab7_Gateway' -Direction Inbound -Action Allow -Protocol TCP -LocalPort 8883,8443,3000,1880,22 -ErrorAction SilentlyContinue | Out-Null; New-NetFirewallRule -DisplayName 'Allow_ICMP_Ping_Lab7' -Direction Inbound -Action Allow -Protocol ICMPv4 -ErrorAction SilentlyContinue | Out-Null"

echo.
echo ============================================================================
echo   [SUCCESS] BRIDGE AKTIF! BERIKAN IP WIFI DI BAWAH KEPADA LAPTOP SENSOR:
echo ============================================================================
powershell -NoProfile -Command "Get-NetIPAddress -AddressFamily IPv4 | Where-Object { $_.IPAddress -notlike '127.*' -and $_.IPAddress -notlike '169.254.*' } | Select-Object InterfaceAlias, IPAddress | Format-Table -AutoSize"
echo ============================================================================
echo   Laptop ESP32 Sensor Node akan AUTO-CONNECT ke port 8883 dalam masa 3 saat!
echo ============================================================================
pause
