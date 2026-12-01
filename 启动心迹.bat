@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"

if not exist ".venv\Scripts\pythonw.exe" (
    echo.
    echo HeartTrace is not set up yet. Running first-time setup...
    echo.
    powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\setup.ps1"
    if errorlevel 1 (
        echo.
        echo Setup failed. Please run scripts\setup.ps1 manually and check the messages.
        pause
        exit /b 1
    )
)

start "" "%~dp0.venv\Scripts\pythonw.exe" "%~dp0main.py"
exit /b 0
