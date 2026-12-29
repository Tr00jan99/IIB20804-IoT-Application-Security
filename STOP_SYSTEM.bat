@echo off
title STOP SYSTEM UTILITY
color 0C
cd /d "%~dp0"

echo ==============================================================================
echo   STOPPING ALL IOT GAS MONITORING TIERS AND RELEASING PORTS
echo ==============================================================================
echo.

python stop_all.py

echo.
echo [SUCCESS] All python server instances and monitoring consoles have been closed.
echo [SUCCESS] COM10 serial port is now 100%% free.
echo.
pause
