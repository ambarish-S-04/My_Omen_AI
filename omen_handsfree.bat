@echo off
title OMEN // Hands-Free Voice Mode
cd /d "%~dp0"

if exist ".venv\Scripts\activate.bat" (
    echo [*] Activating environment...
    call .venv\Scripts\activate.bat
    python omen.py --voice
) else (
    echo [*] Starting OMEN in Hands-Free Voice Mode with system Python...
    python omen.py --voice
)

pause
