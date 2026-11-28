@echo off
setlocal EnableExtensions
chcp 65001 >nul
cd /d "%~dp0"
title PC SET

rem --- права администратора (нужны для датчиков и исправлений) ---
net session >nul 2>&1
if %errorlevel% neq 0 (
  echo Запрашиваю права администратора...
  powershell -NoProfile -WindowStyle Hidden -Command "Start-Process -FilePath '%~f0' -Verb RunAs -WorkingDirectory '%~dp0'"
  exit /b
)

rem --- закрыть старую копию приложения, если она ещё работает
powershell -NoProfile -WindowStyle Hidden -Command "Get-CimInstance Win32_Process | Where-Object { $_.Name -match 'python' -and $_.CommandLine -match '-m pcset' -and $_.ProcessId -ne $PID } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }" >nul 2>&1

rem --- Python: встроенный (portable) или системный ---
set "PY=%~dp0runtime\python\python.exe"
if exist "%PY%" goto :run

for %%P in (python.exe) do set "SYSPY=%%~$PATH:P"
if defined SYSPY (
  "%SYSPY%" -c "import sys;sys.exit(0 if sys.version_info>=(3,8) else 1)" >nul 2>&1
  if not errorlevel 1 ( set "PY=%SYSPY%" & goto :run )
)

echo Скачиваю портативный Python (около 10 МБ, один раз)...
set "PYVER=3.12.8"
set "PYARCH=amd64"
if /i "%PROCESSOR_ARCHITECTURE%"=="ARM64" set "PYARCH=arm64"
set "ZIP=%TEMP%\pcset_python.zip"
powershell -NoProfile -ExecutionPolicy Bypass -Command "[Net.ServicePointManager]::SecurityProtocol='Tls12'; Invoke-WebRequest -UseBasicParsing 'https://www.python.org/ftp/python/%PYVER%/python-%PYVER%-embed-%PYARCH%.zip' -OutFile '%ZIP%'; Expand-Archive -Force '%ZIP%' '%~dp0runtime\python'"
if not exist "%~dp0runtime\python\python.exe" (
  echo Не удалось скачать Python. Установите Python 3.8+ с python.org и запустите снова.
  pause & exit /b 1
)
rem разрешаем импорт пакета pcset из корня проекта
for %%F in ("%~dp0runtime\python\python*._pth") do (
  > "%%F" echo python312.zip
  >> "%%F" echo .
  >> "%%F" echo ..\..
)

:run
rem запуск без окна консоли (pythonw), всё остальное — только в окне приложения
set "PYW=%PY:python.exe=pythonw.exe%"
if not exist "%PYW%" set "PYW=%PY%"
start "" "%PYW%" -m pcset
endlocal
exit /b
