@echo off
chcp 936 >nul
title Hermes USB Bridge - Hotspot / Tailscale
setlocal
set KIT=%~dp0
set TOKEN=CHANGE_ME_INTERNAL_TOKEN
set /p ARCH=Enter Arch IP (hotspot gateway e.g. 192.168.137.1, replace with your controller IP): 

echo ==========================================
echo Hermes USB Bridge (Win7 / GBK + logs)
echo Target bridge: %ARCH%:18080
echo Logs: %KIT%logs
echo ==========================================
echo.

echo [1/2] Self-test...
"%KIT%py38\python.exe" "%KIT%bridge_agent.py" %TOKEN% %ARCH% --selftest

echo.
echo [2/2] Start agent (keep this window open)...
"%KIT%py38\python.exe" "%KIT%bridge_agent.py" %TOKEN% %ARCH%

echo.
echo Bridge stopped. Press any key...
pause >nul
