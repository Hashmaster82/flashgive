@echo off
setlocal DisableDelayedExpansion
chcp 65001 >nul
cd /d "%~dp0" || exit /b 1
if not exist ".git" goto unavailable
git --version >nul 2>&1 || goto unavailable
set "BRANCH="
for /f "delims=" %%B in ('git symbolic-ref --quiet HEAD') do set "BRANCH=%%B"
if not "%BRANCH%"=="refs/heads/master" goto unavailable
echo Проверка обновлений FlashGive...
git fetch origin refs/heads/master || goto unavailable
git merge-base --is-ancestor FETCH_HEAD HEAD
if not errorlevel 1 goto current
git merge-base --is-ancestor HEAD FETCH_HEAD || goto unavailable
choice /C YN /M "Доступна новая версия. Установить обновление?"
if errorlevel 2 goto launch
if not errorlevel 1 goto launch
git merge --ff-only --no-overwrite-ignore FETCH_HEAD || goto unavailable
echo Обновление установлено.
goto launch

:current
echo Новых обновлений нет.
goto launch

:unavailable
echo Обновление недоступно. Запускаю локальную версию.

:launch
run.bat
