@echo off
title MASTER LAUNCHER - IOT GAS MONITORING SYSTEM
color 0B
cd /d "%~dp0"

echo ==============================================================================
echo     CAMPUS FACILITIES IOT GAS MONITORING AND SAFETY ALERT SYSTEM
echo     Course: IIB20804 IoT Application Security - UniKL MIIT
echo ==============================================================================
echo.

echo [*] Releasing COM10 port and cleaning background processes...
python stop_all.py >nul 2>&1

echo [*] Launching Tier 2: Mosquitto MQTTS Mutual-TLS Stream Monitor (Cyan Window)...
start "TIER 2: MOSQUITTO MQTTS BROKER (PORT 8885 mTLS)" cmd /k "cd /d %~dp0 && run_mqtt.bat"
ping 127.0.0.1 -n 2 >nul

echo [*] Launching Tier 4: MySQL Real-Time Database Watcher (Gold Window)...
start "TIER 4: MYSQL REALTIME DATABASE WATCHER (PORT 3306)" cmd /k "cd /d %~dp0 && run_db.bat"
ping 127.0.0.1 -n 2 >nul

echo [*] Launching Tier 3: Central Server and Mobius Gateway (Green Window)...
start "TIER 3: CENTRAL SERVER AND MOBIUS GATEWAY (PORT 5000)" cmd /k "cd /d %~dp0 && run_server.bat"
ping 127.0.0.1 -n 3 >nul

echo [*] Opening Live Real-Time Dashboard in Web Browser...
start "" "http://localhost:5000"

echo.
echo ==============================================================================
echo   [SUCCESS] ALL 4 TIERS ARE NOW LAUNCHED, VISIBLE AND SYNCHRONIZED!
echo.
echo   - TIER 1: ESP32 Hardware MQ-7 Sensor + ECDSA-SHA256 Signing (COM10)
echo   - TIER 2: Mosquitto MQTTS Mutual-TLS Broker (Port 8885 - Cyan Window)
echo   - TIER 3: Central X.509 Cert Verifier & Mobius Gateway (Green Window)
echo   - TIER 4: SENSOR DB - MySQL 8.4 Certified Records (Gold Window)
echo   - WEB UI: Live Dashboard + Security Attack Demo (http://localhost:5000)
echo.
echo   To STOP everything cleanly: double-click STOP_SYSTEM.bat
echo ==============================================================================
echo.
pause
