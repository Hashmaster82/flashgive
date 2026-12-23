@echo off
setlocal DisableDelayedExpansion
chcp 65001 >nul
cd /d "%~dp0" || exit /b 1
set "PY=venv\Scripts\python.exe"
if exist "%PY%" goto dependencies
echo Создание окружения FlashGive...
python -m venv venv || goto failed

:dependencies
"%PY%" -c "import PIL.ImageTk, reportlab, openpyxl, qrcode, defusedxml; assert int(PIL.__version__.split('.')[0]) >= 9" 2>nul
if not errorlevel 1 goto launch
echo Установка библиотек FlashGive...
"%PY%" -m pip install --disable-pip-version-check -r requirements.txt || goto failed

:launch
"%PY%" flashgive.py
if not errorlevel 1 exit /b 0

:failed
echo Не удалось запустить FlashGive. Подробности выше.
pause
exit /b 1
