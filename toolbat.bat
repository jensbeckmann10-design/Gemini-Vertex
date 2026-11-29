@echo off
chcp 65001 >nul
set PYTHONUTF8=1
cd /d "%~dp0"
title Toolbat - Eintrag.py ^& automatische KI-Eintrag1..N Slots

echo [Aktives Applet]: Eintrag.py
for %%F in (KI-Eintrag*.py) do echo [Erkannter KI-Slot]: %%F

where p >nul 2>nul
if %ERRORLEVEL% EQU 0 (
    if "%~1"=="" p auto-Toolbat_Physik.py --uebersicht
    p Toolbat_Physik.py %*
) else (
    if "%~1"=="" python auto-Toolbat_Physik.py --uebersicht
    python Toolbat_Physik.py %*
)
pause
