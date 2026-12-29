@echo off
cd /d "%~dp0"
if exist "Alundra_Launcher.exe" (
    start "" "Alundra_Launcher.exe"
    exit /b
)
if exist "Alundra_Recompiled.exe" (
    set PSX_HLE_SCHEDULER=1
    start "" "Alundra_Recompiled.exe" --no-launcher
    exit /b
)
exit /b
