@echo off
title TIER 2: MOSQUITTO MQTTS STREAM MONITOR (PORT 8885 mTLS)
color 0B
cd /d "%~dp0"

echo ==============================================================================
echo   TIER 2: MOSQUITTO MQTTS MUTUAL-TLS STREAM MONITOR (PORT 8885)
echo ==============================================================================
echo.

python mqtt_monitor.py
echo.
pause
