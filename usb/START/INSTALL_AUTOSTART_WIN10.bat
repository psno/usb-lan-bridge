@echo off
chcp 65001 >nul
title Hermes Win10 Autostart Install
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0INSTALL_AUTOSTART_WIN10.ps1"
echo.
pause
