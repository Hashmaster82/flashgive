@echo off
chcp 65001 >nul
title FlashGive - Запуск

echo ====================================
echo  FlashGive - Учёт USB флешек
echo ====================================
echo.

REM Проверка наличия Python
python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo [ОШИБКА] Python не найден!
    echo.
    echo Установите Python с https://www.python.org/
    echo.
    pause
    exit /b 1
)

REM Проверка наличия Git
git --version >nul 2>&1
if %errorlevel% neq 0 (
    echo [ПРЕДУПРЕЖДЕНИЕ] Git не найден - пропускаем проверку обновлений
    echo.
    goto :install_deps
)

REM Проверка, инициализирован ли Git-репозиторий
if not exist ".git" (
    echo [ИНИЦИАЛИЗАЦИЯ] Настройка Git-репозитория...
    git init
    git remote add origin https://github.com/Hashmaster82/flashgive.git
    echo [OK] Репозиторий настроен
    echo.
)

REM Проверка обновлений
echo [ПРОВЕРКА] Поиск обновлений...
git fetch origin main 2>nul

REM Сравнение локальной и удалённой версии
git rev-parse HEAD >nul 2>&1
if %errorlevel% equ 0 (
    for /f %%i in ('git rev-parse HEAD') do set LOCAL=%%i
    for /f %%i in ('git rev-parse origin/main') do set REMOTE=%%i
    
    if not "!LOCAL!"=="!REMOTE!" (
        echo [ОБНОВЛЕНИЕ] Найдена новая версия!
        echo.
        choice /C YN /M "Установить обновление?"
        if !errorlevel! equ 1 (
            echo.
            echo [УСТАНОВКА] Загрузка обновлений...
            git reset --hard origin/main
            echo [OK] Программа обновлена до последней версии
            echo.
        ) else (
            echo [ПРОПУСК] Обновление отменено
            echo.
        )
    ) else (
        echo [OK] Установлена последняя версия
        echo.
    )
) else (
    echo [ИНФО] Первый запуск - загрузка файлов...
    git pull origin main
    echo [OK] Файлы загружены
    echo.
)

:install_deps
REM Проверка и установка зависимостей
echo [ПРОВЕРКА] Установка необходимых библиотек...
python -m pip install --upgrade pip --quiet
python -m pip install pillow reportlab --quiet

if %errorlevel% neq 0 (
    echo [ОШИБКА] Не удалось установить зависимости
    echo.
    pause
    exit /b 1
)

echo [OK] Все зависимости установлены
echo.

REM Проверка наличия файла программы
if not exist "flashgive.py" (
    echo [ОШИБКА] Файл flashgive.py не найден!
    echo.
    pause
    exit /b 1
)

REM Запуск программы
echo [ЗАПУСК] Загрузка FlashGive...
echo.
python flashgive.py

REM После закрытия программы окно консоли автоматически закроется
exit
