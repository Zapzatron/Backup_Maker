@echo off
chcp 65001 >nul
mode con cols=225 lines=40 >nul
cd /d "%~dp0"
title %~n0

if not exist ".venv\Scripts\python.exe" (
    echo Виртуальное окружение не найдено.
    echo Сначала запустите Install.bat.
    pause
    exit /b 1
)

if not exist ".\source\restic_backup_maker.py" (
    echo Файл restic_backup_maker.py не найден.

    pause
    exit /b 1
)

".venv\Scripts\python.exe" ".\source\restic_backup_maker.py" --exit_mode "wait_10_seconds" backup production

if errorlevel 1 (
    echo.
    echo Резервное копирование завершилось с ошибкой.
    pause
    exit /b 1
)

exit /b 0