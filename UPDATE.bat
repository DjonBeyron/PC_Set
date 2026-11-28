@echo off
rem PC SET manual updater + hard restart. Data folder (data\) is not touched.
rem Usage: UPDATE.bat [branch]   (default: main, then claude/gifted-allen-enz9ef)
cd /d "%~dp0"
net session >nul 2>&1
if %errorlevel% neq 0 (
  powershell -NoProfile -WindowStyle Hidden -Command "Start-Process -FilePath '%~f0' -ArgumentList '%*' -Verb RunAs -WorkingDirectory '%~dp0'"
  exit /b
)
echo Folder: %~dp0
echo Version before:
type version.json
echo.
echo Killing all PC SET copies...
if exist "%~dp0scripts\killall.ps1" powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\killall.ps1"
timeout /t 2 /nobreak >nul
if not exist "%~dp0scripts\update.ps1" ( echo scripts\update.ps1 not found - download it from the repo first & pause & exit /b 1 )
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\update.ps1" %*
if errorlevel 1 ( echo. & echo UPDATE FAILED & pause & exit /b 1 )
echo.
echo Version after:
type version.json
echo.
echo Starting PC SET...
call "%~dp0START.bat"
timeout /t 5 >nul
