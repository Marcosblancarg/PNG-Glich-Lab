@echo off
setlocal
cd /d "%~dp0"
title GLITCH_CORE STUDIO v2.0 - Web GUI Launcher
echo ========================================================
echo   GLITCH_CORE STUDIO v2.0 - 16:9 Web GUI Launcher
echo ========================================================
echo.

where py >nul 2>nul
if %errorlevel%==0 (
    echo Iniciando servidor v2.0 con Python...
    start "" /b cmd /c "timeout /t 2 /nobreak >nul & start http://127.0.0.1:8000"
    py -3 app.py
    goto end
)

where python >nul 2>nul
if %errorlevel%==0 (
    echo Iniciando servidor v2.0 con Python...
    start "" /b cmd /c "timeout /t 2 /nobreak >nul & start http://127.0.0.1:8000"
    python app.py
    goto end
)

echo Error: No se encontro Python en tu sistema.
pause

:end
