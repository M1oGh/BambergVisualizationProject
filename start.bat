@echo off
rem Starts the Bamberg mini-games. Double-click this file.
rem First start: installs uv (a small Python manager) if needed, which then sets up Python and all packages.
cd /d "%~dp0"
title Bamberg mini-games

where uv >nul 2>nul
if %errorlevel% neq 0 (
    if not exist "%USERPROFILE%\.local\bin\uv.exe" (
        echo First start: installing uv ^(needed once, takes a moment^)...
        powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://astral.sh/uv/install.ps1 | iex"
    )
    set "PATH=%USERPROFILE%\.local\bin;%PATH%"
)

where uv >nul 2>nul
if %errorlevel% neq 0 (
    echo.
    echo Could not install uv. Please check your internet connection and try again.
    pause
    exit /b 1
)

echo Preparing Python and packages ^(the first start can take a few minutes^)...
uv run --quiet launcher.py
pause
