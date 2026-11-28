@echo off
chcp 65001 >nul
cd /d "%~dp0"
rem Ручное обновление PC SET без самого приложения. Данные (data\) не трогаются.
rem Использование: UPDATE.bat            (пробует main, затем ветку разработки)
rem                UPDATE.bat имя-ветки
powershell -NoProfile -WindowStyle Hidden -Command "Get-CimInstance Win32_Process | Where-Object { $_.Name -match 'python' -and $_.CommandLine -match '-m pcset' -and $_.ProcessId -ne $PID } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }" >nul 2>&1
timeout /t 2 /nobreak >nul
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\update.ps1" %*
if errorlevel 1 ( echo. & echo Не удалось обновить. & pause & exit /b 1 )
echo. & echo Версия: & type version.json
echo. & echo Теперь запустите START.bat
pause
