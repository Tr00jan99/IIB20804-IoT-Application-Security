@echo off
title 1. AUTOMATED ENVIRONMENT SETUP BOT
color 0B
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
cd /d "%~dp0"

:: Check for administrative rights (UAC auto-elevation with /k to stay open)
net session >nul 2>&1
if %errorlevel% neq 0 (
    echo ===============================================================================
    echo   [ELEVATION REQUIRED] Requesting Administrator Privileges for Setup...
    echo ===============================================================================
    powershell -Command "Start-Process cmd -ArgumentList '/k cd /d `\"%~dp0`\" && call `\"%~f0`\"' -Verb RunAs"
    exit /b
)

echo.
echo ===============================================================================
echo   STARTING AUTOMATED ENVIRONMENT SETUP BOT
echo ===============================================================================
echo.

python "%~dp0scripts\auto_installer.py"

echo.
echo ===============================================================================
echo   [DONE] Environment configuration completed!
echo   Press any key to close this window.
echo ===============================================================================
pause
