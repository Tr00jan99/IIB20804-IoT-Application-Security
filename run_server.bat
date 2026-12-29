@echo off
title TIER 3: CENTRAL SERVER AND MYSQL REALTIME ENGINE (PORT 5000)
color 0A
cd /d "%~dp0"

echo ==============================================================================
echo   TIER 3: CENTRAL SERVER AND MYSQL DATABASE ENGINE (PORT 5000)
echo ==============================================================================
echo.

python server.py
echo.
pause
