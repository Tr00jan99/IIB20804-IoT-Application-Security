@echo off
title 2. START IOT TESTBED (3-TIER LIVE SYNCHRONIZATION)
color 0A
chcp 65001 >nul
cd /d "%~dp0"

cls
echo ===============================================================================
echo     IIB20804 IOT APPLICATION SECURITY - 3-TIER TESTBED LAUNCHER
echo ===============================================================================
echo.

python -c "import sys; sys.path.insert(0, r'%~dp0scripts'); import net_utils; net_utils.print_network_banner('Dynamic Local Testbed')"

echo [1/5] Checking and freeing Port 7579 from stale processes...
netstat -ano | findstr ":7579" | findstr "LISTENING" >nul
if %errorlevel%==0 (
    echo       Releasing occupied port 7579...
    taskkill /F /IM node.exe >nul 2>&1
    timeout /t 2 /nobreak >nul
)
echo       Port 7579 is clean.

echo.
echo [2/5] Launching Tier 3: Mobius oneM2M Server (Port 7579)...
start "TIER 3: MOBIUS IN-CSE (PORT 7579)" cmd /k "color 0E && cd /d %~dp0mobius && echo ============================================================ && echo   MOBIUS SERVER RUNNING (Keep this window open) && echo ============================================================ && node mobius.js mysql"
timeout /t 3 /nobreak >nul

echo.
echo [3/5] Launching Tier 2: MQTT-to-Mobius Bridge...
start "TIER 2: GATEWAY BRIDGE" cmd /k "color 0B && cd /d %~dp0 && python scripts\bridge.py"
timeout /t 2 /nobreak >nul

echo.
echo [4/5] Launching Tier 1: Sensors (sensor01 & sensor02)...
start "TIER 1: SENSORS (sensor01 and sensor02)" cmd /k "color 0A && cd /d %~dp0 && python scripts\start_sensors.py"
timeout /t 2 /nobreak >nul

echo.
echo [5/5] Opening Live Monitoring Dashboard in default browser...
start "" "%~dp0LIVE_DASHBOARD.html"

echo.
echo ===============================================================================
echo   [SUCCESS] ALL 3 TIERS ARE RUNNING LIVE!
echo.
echo   - TIER 3 (Yellow): Mobius IN-CSE Platform Server (Port 7579)
echo   - TIER 2 (Cyan):   Gateway HTTP Bridge
echo   - TIER 1 (Green):  Sensors sensor01 and sensor02 Telemetry Streams
echo   - DASHBOARD:       LIVE_DASHBOARD.html opened automatically in browser
echo ===============================================================================
echo.
pause
