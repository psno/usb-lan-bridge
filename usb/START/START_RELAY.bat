@echo off
title Hermes USB Bridge - Generic Relay
setlocal enabledelayedexpansion
set KIT=%~dp0..\
set TOKEN=CHANGE_ME_INTERNAL_TOKEN
set CFG=%KIT%controller.txt

echo ==========================================
echo Hermes USB Bridge - Generic Relay Mode
echo Any Win7 / Win10 / Win11 PC: office PC,
echo colleague laptop, whiteboard OPS, etc.
echo ==========================================
echo.

if not exist "%CFG%" goto ASK
set /p ARCH=<"%CFG%"
if "%ARCH%"=="" goto ASK
echo Saved controller: %ARCH%
set /p CHANGE="Use this controller? [y/N]: "
if /i "%CHANGE%"=="y" goto RUN

:ASK
set /p ARCH="Controller IP (LAN IP of the PC/phone running bridge_server): "
if "%ARCH%"=="" goto ASK
echo %ARCH%>"%CFG%"
echo Saved to %CFG%

:RUN
echo.
echo Controller: %ARCH%
echo Token: %TOKEN%
echo Logs: %KIT%logs
echo.

echo [1/2] Self-test...
"%KIT%py38\python.exe" "%KIT%bridge_agent.py" %TOKEN% %ARCH% --selftest

echo.
echo [2/2] Start agent (keep this window open)...
"%KIT%py38\python.exe" "%KIT%bridge_agent.py" %TOKEN% %ARCH%

echo.
echo Bridge stopped. Press any key...
pause >nul
