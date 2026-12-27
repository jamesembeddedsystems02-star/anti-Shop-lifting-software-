@echo off
rem Removes what Install.bat added: the shortcuts and the firewall rule, and stops ShopGuard.
rem Your alerts, clips and settings stay in this folder. Delete the folder to remove them too.
setlocal EnableExtensions
title ShopGuard - Uninstall
cd /d "%~dp0"

net session >nul 2>&1
if errorlevel 1 goto :elevate

taskkill /IM ShopGuard.exe /F >nul 2>&1
netsh advfirewall firewall delete rule name="ShopGuard" >nul 2>&1
powershell -NoProfile -ExecutionPolicy Bypass -Command "foreach ($d in @([Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Startup'))) { Remove-Item -LiteralPath (Join-Path $d 'ShopGuard.lnk') -ErrorAction SilentlyContinue }"
echo.
echo  ShopGuard was removed from the Desktop, from Windows start-up and from the firewall.
echo  Your alerts, clips and settings are still in this folder.
echo.
if not defined SHOPGUARD_NO_PAUSE pause
exit /b 0

:elevate
powershell -NoProfile -ExecutionPolicy Bypass -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
exit /b
