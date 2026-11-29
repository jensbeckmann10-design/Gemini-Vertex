@echo off
chcp 65001 >nul
set PYTHONUTF8=1
cd /d "%~dp0"
title Auto-Toolbat - KI-1 Navigator, Stammbaum ^& CSV-Direkteintrag

where p >nul 2>nul
if %ERRORLEVEL% EQU 0 (
    p auto-Toolbat_Physik.py %*
) else (
    python auto-Toolbat_Physik.py %*
)