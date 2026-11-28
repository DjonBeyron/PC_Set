@echo off
rem PC SET manual updater. Data folder (data\) is not touched.
rem Usage: UPDATE.bat [branch]   (default: main, then claude/gifted-allen-enz9ef)
cd /d "%~dp0"
echo Folder: %~dp0
echo Version before:
type version.json
echo.
echo Stopping running copies...
powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { $_.Name -match 'python' -and $_.CommandLine -match 'pcset' -and $_.ProcessId -ne $PID } | ForEach-Object { Write-Host ('stop pid ' + $_.ProcessId); Stop-Process -Id $_.ProcessId -Force }"
timeout /t 2 /nobreak >nul
if not exist "%~dp0scripts\update.ps1" ( echo scripts\update.ps1 not found - download it from the repo first & pause & exit /b 1 )
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\update.ps1" %*
if errorlevel 1 ( echo. & echo UPDATE FAILED & pause & exit /b 1 )
echo.
echo Version after:
type version.json
echo.
echo Now run START.bat
pause
