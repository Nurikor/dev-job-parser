@echo off
chcp 65001 >nul
cd /d "%~dp0"

title dev-job-parser — Веб-интерфейс

set "PYTHON_BIN="
if exist ".venv\Scripts\python.exe" (
    set "PYTHON_BIN=.venv\Scripts\python.exe"
) else (
    where python >nul 2>nul
    if %errorlevel%==0 (
        set "PYTHON_BIN=python"
    ) else (
        where py >nul 2>nul
        if %errorlevel%==0 (
            set "PYTHON_BIN=py"
        )
    )
)

if "%PYTHON_BIN%"=="" (
    echo [!] Ошибка: интерпретатор Python не найден.
    echo [i] Установите Python 3.10+ с сайта https://www.python.org/downloads/ и добавьте его в PATH.
    echo.
    pause
    exit /b 1
)

echo [*] Запуск веб-интерфейса dev-job-parser...
"%PYTHON_BIN%" main.py --serve --open

echo.
echo [i] Сервер dev-job-parser завершил работу.
pause
