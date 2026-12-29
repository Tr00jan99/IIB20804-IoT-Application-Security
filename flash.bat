@echo off
TITLE Hibiscus ESP32 Auto-Detect, Reset & Deploy Tool
echo ==================================================================
echo      HIBISCUS ESP32 AUTO-DETECT, RESET & DEPLOY TOOL
echo ==================================================================
powershell -ExecutionPolicy Bypass -File "%~dp0flash.ps1"
pause
