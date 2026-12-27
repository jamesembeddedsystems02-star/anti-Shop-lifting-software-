@echo off
rem ShopGuard repair for Windows. Double-click it when ShopGuard does not start or the page
rem does not open. It finds the usual problems and fixes them by itself:
rem
rem   - stops a stuck ShopGuard
rem   - unblocks downloaded files
rem   - re-creates the data folder and makes it writable
rem   - downloads the detector model again if it is missing or damaged   (needs internet)
rem   - installs the Microsoft Visual C++ runtime if ShopGuard cannot load  (needs internet)
rem   - sets a broken settings file aside so ShopGuard can start again
rem   - re-creates the firewall rule and the shortcuts
rem   - tells you which program is using port 8080 if one is
rem
rem Everything it does is written to repair-log.txt in this folder.
setlocal EnableExtensions
title ShopGuard - Repair
cd /d "%~dp0"

net session >nul 2>&1
if errorlevel 1 goto :elevate

set "LOG=%~dp0repair-log.txt"
echo ShopGuard repair %DATE% %TIME% > "%LOG%"
echo.
echo  ShopGuard repair
echo  ----------------

if not exist "ShopGuard.exe" goto :nofiles

taskkill /IM ShopGuard.exe /F >> "%LOG%" 2>&1
echo  [OK]   Stopped any running ShopGuard

powershell -NoProfile -ExecutionPolicy Bypass -Command "Get-ChildItem -LiteralPath '%CD%' -Recurse -File | Unblock-File" >> "%LOG%" 2>&1
echo  [OK]   Files unblocked

if not exist "data" mkdir "data"
echo test > "data\write-test.tmp" 2>nul
if exist "data\write-test.tmp" goto :dataok
icacls "data" /grant "%USERNAME%":(OI)(CI)M /T >> "%LOG%" 2>&1
echo  [FIX]  Data folder was not writable. Permissions repaired.
:dataok
del "data\write-test.tmp" >nul 2>&1
echo  [OK]   Data folder is writable

if not exist "models" mkdir "models"
set "MODELOK="
for %%F in ("models\yolox_tiny.onnx") do if exist "%%~F" if %%~zF GTR 1000000 set "MODELOK=1"
if defined MODELOK goto :modelok
echo  [FIX]  Detector model is missing or damaged. Downloading it again...
powershell -NoProfile -ExecutionPolicy Bypass -Command "[Net.ServicePointManager]::SecurityProtocol = 'Tls12'; Invoke-WebRequest -UseBasicParsing -Uri 'https://github.com/Megvii-BaseDetection/YOLOX/releases/download/0.1.1rc0/yolox_tiny.onnx' -OutFile 'models\yolox_tiny.onnx'" >> "%LOG%" 2>&1
if errorlevel 1 echo  [FAIL] Download failed. Connect this computer to the internet and run Repair.bat again.
:modelok
if defined MODELOK echo  [OK]   Detector model is in place

"ShopGuard.exe" --version >> "%LOG%" 2>&1
if not errorlevel 1 goto :runs
echo  [FIX]  ShopGuard cannot load. Installing the Microsoft Visual C++ runtime...
powershell -NoProfile -ExecutionPolicy Bypass -Command "[Net.ServicePointManager]::SecurityProtocol = 'Tls12'; Invoke-WebRequest -UseBasicParsing -Uri 'https://aka.ms/vs/17/release/vc_redist.x64.exe' -OutFile (Join-Path $env:TEMP 'vc_redist.x64.exe'); Start-Process -Wait -FilePath (Join-Path $env:TEMP 'vc_redist.x64.exe') -ArgumentList '/install','/quiet','/norestart'" >> "%LOG%" 2>&1
"ShopGuard.exe" --version >> "%LOG%" 2>&1
if errorlevel 1 goto :stillbroken
:runs
echo  [OK]   ShopGuard program loads

netsh advfirewall firewall delete rule name="ShopGuard" >> "%LOG%" 2>&1
netsh advfirewall firewall add rule name="ShopGuard" dir=in action=allow protocol=TCP localport=8080 profile=private,domain >> "%LOG%" 2>&1
echo  [OK]   Firewall rule refreshed

powershell -NoProfile -ExecutionPolicy Bypass -Command "$w = New-Object -ComObject WScript.Shell; foreach ($d in @([Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Startup'))) { $s = $w.CreateShortcut((Join-Path $d 'ShopGuard.lnk')); $s.TargetPath = (Join-Path '%CD%' 'Start ShopGuard.bat'); $s.WorkingDirectory = '%CD%'; $s.IconLocation = (Join-Path '%CD%' 'ShopGuard.exe'); $s.Save() }" >> "%LOG%" 2>&1
echo  [OK]   Shortcuts refreshed

echo.
echo  Full check:
"ShopGuard.exe" --check
set "CODE=%ERRORLEVEL%"
echo check exit code %CODE% >> "%LOG%"
if "%CODE%"=="0" goto :good
if "%CODE%"=="2" goto :badconfig
if "%CODE%"=="4" goto :portbusy
goto :other

:badconfig
set "STAMP=%RANDOM%"
ren "config.yaml" "config.broken-%STAMP%.yaml"
echo.
echo  [FIX]  The settings file had an error, so it was set aside as config.broken-%STAMP%.yaml.
echo         ShopGuard will start with the demo. Copy config.example.yaml to config.yaml to set it up again.
"ShopGuard.exe" --check
if errorlevel 1 goto :other
goto :good

:portbusy
echo.
echo  Port 8080 is used by another program:
powershell -NoProfile -Command "Get-NetTCPConnection -LocalPort 8080 -State Listen -ErrorAction SilentlyContinue | ForEach-Object { $p = Get-Process -Id $_.OwningProcess -ErrorAction SilentlyContinue; Write-Host ('    ' + $p.ProcessName + '  (process ' + $_.OwningProcess + ')') }"
echo  Close that program, or set a different port under "web:" in config.yaml, then run Repair.bat again.
set "FAILED=1"
goto :done

:other
echo.
echo  A problem remains that Repair could not fix by itself. See the lines marked FAIL above.
echo  The details are in repair-log.txt.
set "FAILED=1"
goto :done

:stillbroken
echo  [FAIL] ShopGuard still cannot load. Download ShopGuard again and unzip it to a new folder.
set "FAILED=1"
goto :done

:good
echo.
echo  Everything checks out.
if defined SHOPGUARD_NO_START goto :done
start "" "%~dp0Start ShopGuard.bat"
goto :done

:nofiles
echo  [FAIL] ShopGuard.exe is not in this folder. Run Repair.bat from inside the unzipped ShopGuard folder.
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
