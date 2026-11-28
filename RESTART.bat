@echo off
rem PC SET hard restart: kills ALL running copies (any folder) and starts a fresh one.
cd /d "%~dp0"
net session >nul 2>&1
if %errorlevel% neq 0 (
  powershell -NoProfile -WindowStyle Hidden -Command "Start-Process -FilePath '%~f0' -ArgumentList '%*' -Verb RunAs -WorkingDirectory '%~dp0'"
  exit /b
)
echo Killing all PC SET copies...
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\killall.ps1"
timeout /t 2 /nobreak >nul
call "%~dp0START.bat"
