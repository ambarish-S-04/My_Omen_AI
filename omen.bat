@echo off
title OMEN // Autonomous Personal AI Companion & OS Operator
cd /d "%~dp0"

if exist ".venv\Scripts\activate.bat" (
    echo [*] Activating virtual environment...
    call .venv\Scripts\activate.bat
    python omen.py %*
) else (
    echo [*] Starting OMEN with system Python...
    python omen.py %*
)

pause
