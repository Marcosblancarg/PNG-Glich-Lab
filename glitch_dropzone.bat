@echo off
setlocal EnableExtensions
title Glitch Art Dropzone

set "SCRIPT_DIR=%~dp0"
set "SCRIPT=%SCRIPT_DIR%glitch_art.py"

if not exist "%SCRIPT%" (
    echo Error: glitch_art.py not found next to this batch file.
    echo.
    echo Make sure glitch_art.py is in the same folder as glitch_dropzone.bat
    pause
    exit /b 1
)

if "%~1"=="" (
    echo Glitch Art Dropzone
    echo.
    echo Drag and drop an image file onto this batch file.
    pause
    exit /b 1
)

set "PYCMD="
set "PYARGS="

where py >nul 2>nul
if %errorlevel%==0 (
    py -3 --version >nul 2>nul
    if %errorlevel%==0 (
        set "PYCMD=py"
        set "PYARGS=-3"
    )
)

if not defined PYCMD (
    where python >nul 2>nul
    if %errorlevel%==0 (
        set "PYCMD=python"
    )
)

if not defined PYCMD (
    echo Error: Python was not found.
    echo.
    echo Install Python 3 and make sure it is added to PATH.
    pause
    exit /b 1
)

echo Running: %PYCMD% %PYARGS% "%SCRIPT%" %*
%PYCMD% %PYARGS% "%SCRIPT%" %*

if errorlevel 1 (
    echo.
    echo Glitch process reported an error.
    pause
)

endlocal
