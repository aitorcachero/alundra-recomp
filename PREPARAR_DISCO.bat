@echo off
title Alundra Recompiled - Preparador Universal de Disco
cd /d "%~dp0"
echo ========================================================
echo   Iniciando Preparador de Disco Universal de Alundra
echo ========================================================
echo.
if exist "tools\Alundra_Setup.exe" (
    "tools\Alundra_Setup.exe" %*
) else (
    python "tools\setup_disc.py" %*
)
if %ERRORLEVEL% NEQ 0 (
    echo.
    echo Ocurrio un error preparando el disco.
    pause
) else (
    echo.
    echo Todo listo. Ya puedes abrir Alundra_Launcher.exe
    pause
)
