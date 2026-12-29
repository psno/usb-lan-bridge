@echo off
chcp 65001 >nul
title Hermes USB Bridge - Win10
setlocal
set KIT=%~dp0
set TOKEN=CHANGE_ME_INTERNAL_TOKEN
set ARCH=CONTROLLER_HOST

echo ==========================================
echo Hermes USB Bridge (Win10 / UTF-8 + logs)
echo Arch: %ARCH%
echo Logs: %KIT%logs
echo ==========================================
echo.

echo [1/2] Self-test (writes logs\selftest.txt)...
"%KIT%py38\python.exe" "%KIT%bridge_agent.py" %TOKEN% %ARCH% --selftest

echo.
echo [2/2] Start agent (keep this window open)...
"%KIT%py38\python.exe" "%KIT%bridge_agent.py" %TOKEN% %ARCH%

echo.
echo Bridge stopped. Press any key...
pause >nul
