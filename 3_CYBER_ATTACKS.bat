@echo off
title 3. CYBER ATTACK & EXPLOITATION BOT
color 0C
chcp 65001 >nul
cd /d "%~dp0"

python "%~dp0scripts\bot_attacks.py"

echo.
pause
