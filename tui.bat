@echo off
title OMEN // Terminal TUI
cd /d "%~dp0"

if exist ".venv\Scripts\activate.bat" (
    echo [*] Activating virtual environment...
    call .venv\Scripts\activate.bat
    python cli.py %*
) else (
    echo [*] Starting OMEN TUI with system Python...
    python cli.py %*
)

pause
