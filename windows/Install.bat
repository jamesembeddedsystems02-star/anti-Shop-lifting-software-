@echo off
rem ShopGuard installer for Windows. Double-click it. It needs no answers from you,
rem apart from the one Windows permission prompt.
rem
rem What it does:
rem   1. checks that the download is complete
rem   2. removes the "downloaded from the internet" block from the files
rem   3. creates the data folder
rem   4. lets phones on the shop network reach ShopGuard (firewall rule for port 8080)
rem   5. puts a ShopGuard shortcut on the Desktop and makes it start with Windows
rem   6. checks that ShopGuard runs on this computer
rem   7. starts ShopGuard and opens its page
setlocal EnableExtensions
title ShopGuard - Install
cd /d "%~dp0"

net session >nul 2>&1
if errorlevel 1 goto :elevate

echo.
echo  ShopGuard installer
echo  -------------------
set "LOG=%~dp0install-log.txt"
echo ShopGuard install %DATE% %TIME% > "%LOG%"

if not exist "ShopGuard.exe" goto :nofiles
if not exist "models\yolox_tiny.onnx" goto :nofiles
echo  [OK]   All files are here

powershell -NoProfile -ExecutionPolicy Bypass -Command "Get-ChildItem -LiteralPath '%CD%' -Recurse -File | Unblock-File" >> "%LOG%" 2>&1
echo  [OK]   Files unblocked

if not exist "data" mkdir "data"
echo  [OK]   Data folder ready

netsh advfirewall firewall delete rule name="ShopGuard" >> "%LOG%" 2>&1
netsh advfirewall firewall add rule name="ShopGuard" dir=in action=allow protocol=TCP localport=8080 profile=private,domain >> "%LOG%" 2>&1
if errorlevel 1 goto :fwfail
echo  [OK]   Phones on the shop network can reach ShopGuard
goto :shortcuts
:fwfail
echo  [WARN] Could not add the firewall rule. ShopGuard still works on this computer.

:shortcuts
powershell -NoProfile -ExecutionPolicy Bypass -Command "$w = New-Object -ComObject WScript.Shell; foreach ($d in @([Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Startup'))) { $s = $w.CreateShortcut((Join-Path $d 'ShopGuard.lnk')); $s.TargetPath = (Join-Path '%CD%' 'Start ShopGuard.bat'); $s.WorkingDirectory = '%CD%'; $s.IconLocation = (Join-Path '%CD%' 'ShopGuard.exe'); $s.Save() }" >> "%LOG%" 2>&1
if errorlevel 1 goto :scfail
echo  [OK]   Desktop shortcut created, and ShopGuard will start with Windows
goto :selftest
:scfail
echo  [WARN] Could not create the shortcuts. Start ShopGuard with "Start ShopGuard.bat".

:selftest
echo.
echo  Checking that ShopGuard runs on this computer...
"ShopGuard.exe" --check
if errorlevel 1 goto :checkfail
echo.
echo  Installation finished.
powershell -NoProfile -Command "$ip = (Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue | Where-Object { $_.IPAddress -notlike '127.*' -and $_.IPAddress -notlike '169.254.*' } | Select-Object -First 1).IPAddress; if ($ip) { Write-Host ('  On this computer:  http://localhost:8080'); Write-Host ('  From a phone:      http://' + $ip + ':8080') }"
if defined SHOPGUARD_NO_START goto :done
start "" "%~dp0Start ShopGuard.bat"
goto :done

:checkfail
echo.
echo  ShopGuard reported a problem. Run Repair.bat in this folder, it fixes most of them by itself.
set "FAILED=1"
goto :done

:nofiles
echo  [FAIL] ShopGuard.exe or the models folder is missing.
echo         Unzip the whole download first, then run Install.bat from inside the unzipped folder.
set "FAILED=1"
goto :done

:elevate
echo  Asking Windows for permission...
powershell -NoProfile -ExecutionPolicy Bypass -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
exit /b

:done
echo.
if not defined SHOPGUARD_NO_PAUSE pause
if defined FAILED exit /b 1
exit /b 0
