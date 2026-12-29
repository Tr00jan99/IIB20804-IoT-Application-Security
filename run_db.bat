@echo off
title TIER 4: MYSQL REALTIME DATABASE WATCHER (PORT 3306)
color 0E
cd /d "%~dp0"

echo ==============================================================================
echo   TIER 4: MYSQL 8.4 REALTIME DATABASE WATCHER (PORT 3306)
echo ==============================================================================
echo.

python db_watcher.py
echo.
pause
