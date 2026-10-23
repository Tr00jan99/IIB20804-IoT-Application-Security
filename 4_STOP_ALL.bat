@echo off
title STOP ALL IOT TESTBED PROCESSES
color 0C
chcp 65001 >nul
cd /d "%~dp0"

echo ===============================================================================
echo   SHUTTING DOWN ALL BACKGROUND TESTBED PROCESSES...
echo ===============================================================================
echo.

taskkill /F /IM node.exe >nul 2>&1
taskkill /F /FI "WINDOWTITLE eq TIER*" >nul 2>&1

echo [OK] All Mobius, Bridge, and Sensor processes have been safely terminated.
echo.
timeout /t 2 >nul
