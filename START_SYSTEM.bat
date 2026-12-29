@echo off
title MASTER LAUNCHER - IOT GAS MONITORING AND UBUNTU GRAFANA BRIDGE
color 0B
cd /d "%~dp0"

echo ==============================================================================
echo     CAMPUS FACILITIES IOT GAS MONITORING AND SAFETY ALERT SYSTEM
echo     Course: IIB20804 IoT Application Security - UniKL MIIT
echo ==============================================================================
echo.

echo [*] Ensuring local X.509 PKI certificates are provisioned...
if not exist "certs\ca.crt" (
    python generate_certs.py
)

echo [*] Releasing COM port locks and cleaning stale background processes...
python stop_all.py >nul 2>&1

:: Silently ensure inbound firewall rule for Port 5000 if running elevated
netsh advfirewall firewall show rule name="IoT_Gas_Server_5000" >nul 2>&1 || netsh advfirewall firewall add rule name="IoT_Gas_Server_5000" dir=in action=allow protocol=TCP localport=5000 >nul 2>&1

echo [*] Launching Tier 2: Mosquitto MQTTS Mutual-TLS Stream Monitor (Cyan Window)...
start "TIER 2: MOSQUITTO MQTTS BROKER (PORT 8885 mTLS)" cmd /k "cd /d %~dp0 && run_mqtt.bat"
ping 127.0.0.1 -n 2 >nul

echo [*] Launching Tier 4: SENSOR DB - MySQL Real-Time Watcher (Gold Window)...
start "TIER 4: MYSQL REALTIME DATABASE WATCHER (PORT 3306)" cmd /k "cd /d %~dp0 && run_db.bat"
ping 127.0.0.1 -n 2 >nul

echo [*] Launching Tier 3: Central X.509 Verifier AND Auto Ubuntu-Grafana Bridge (Green Window)...
start "TIER 3: CENTRAL SERVER, X.509 VERIFIER AND UBUNTU GRAFANA AUTO-BRIDGE (PORT 5000)" cmd /k "cd /d %~dp0 && run_server.bat"
ping 127.0.0.1 -n 3 >nul

echo [*] Opening Live Galaxy Real-Time Dashboard in Web Browser...
start "" "http://localhost:5000"

echo.
echo ==============================================================================
echo   [SUCCESS] ALL TIERS AND UBUNTU GRAFANA AUTO-BRIDGE ARE NOW LIVE!
echo.
echo   - TIER 1: ESP32 Hardware MQ-7 Sensor + ECDSA-SHA256 Signing (Auto COM)
echo   - TIER 2: Mosquitto MQTTS Mutual-TLS Broker (Port 8885 - Cyan Window)
echo   - TIER 3: Central X.509 Verifier + Ubuntu Grafana Auto-Streamer (Green)
echo   - TIER 4: SENSOR DB - MySQL 8.4 Unlimited Records (Gold Window)
echo   - UBUNTU: Auto-discovers and streams mTLS (:8883/:8443) to Grafana (:3000)
echo   - WEB UI: Live Dashboard (http://localhost:5000)
echo.
echo   To STOP everything cleanly: double-click STOP_SYSTEM.bat
echo ==============================================================================
echo.
pause
