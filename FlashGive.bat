@echo off
chcp 65001 >nul
title FlashGive - Учёт USB флешек

cd /d "%~dp0"

python flashgive.py

if %errorlevel% neq 0 (
    echo.
    echo Ошибка запуска! Убедитесь, что установлены:
    echo   1. Python (python.org)
    echo   2. Библиотека Pillow: pip install Pillow
    echo.
    pause
)
