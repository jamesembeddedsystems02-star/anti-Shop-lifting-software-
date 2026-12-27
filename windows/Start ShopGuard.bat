@echo off
rem Starts ShopGuard and opens its page. If it is already running, only opens the page.
setlocal EnableExtensions
title ShopGuard
cd /d "%~dp0"

tasklist /FI "IMAGENAME eq ShopGuard.exe" 2>nul | find /I "ShopGuard.exe" >nul
if not errorlevel 1 goto :already

start "" /min cmd /c "ping -n 8 127.0.0.1 >nul & start http://localhost:8080"
echo  ShopGuard is running. Keep this window open. Close it to stop ShopGuard.
echo.
"ShopGuard.exe"
if not errorlevel 1 goto :eof
echo.
echo  ShopGuard stopped with an error. Run Repair.bat in this folder.
pause
goto :eof

:already
start "" http://localhost:8080
