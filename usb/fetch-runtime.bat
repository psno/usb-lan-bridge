@echo off
chcp 65001 >nul
echo === Fetch Python 3.8.10 embed x64 runtime ===
echo 1. Download: https://www.python.org/ftp/python/3.8.10/python-3.8.10-embed-amd64.zip
echo 2. Extract all files into the usb\py38\ folder next to this script
echo 3. Create usb\py38\python38._pth with these 5 lines:
echo    python38.zip
echo    .
echo    Lib
echo    site-packages
echo    import site
echo.
echo (OpenSSH ssh.exe is optional; only needed for manual fallback.)
pause
