@echo off
chcp 65001 >nul
cd /d "%~dp0"
rem Ручное обновление PC SET без самого приложения (если встроенное обновление не работает).
rem Скачивает последнюю версию ветки и заменяет файлы; папка data\ (история, токен) не трогается.
powershell -NoProfile -WindowStyle Hidden -Command "Get-CimInstance Win32_Process | Where-Object { $_.Name -match 'python' -and $_.CommandLine -match '-m pcset' -and $_.ProcessId -ne $PID } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }" >nul 2>&1
timeout /t 2 /nobreak >nul
set "BR=%~1"
if "%BR%"=="" set "BR=main"
echo Обновляю PC SET из ветки %BR% ...
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
 "$ErrorActionPreference='Stop'; [Net.ServicePointManager]::SecurityProtocol='Tls12'; $z=Join-Path $env:TEMP 'pcset_upd.zip'; $d=Join-Path $env:TEMP 'pcset_upd';" ^
 "Invoke-WebRequest -UseBasicParsing 'https://codeload.github.com/DjonBeyron/PC_Set/zip/refs/heads/%BR%' -OutFile $z;" ^
 "if(Test-Path $d){Remove-Item $d -Recurse -Force}; Expand-Archive -Force $z $d; $src=(Get-ChildItem $d | Select-Object -First 1).FullName;" ^
 "Get-ChildItem $src | Where-Object { $_.Name -notin 'data','runtime','reports','.git' } | ForEach-Object { Copy-Item $_.FullName -Destination '%~dp0' -Recurse -Force };" ^
 "Write-Host 'Готово.'"
if errorlevel 1 ( echo Не удалось обновить. & pause & exit /b 1 )
echo Версия: & type version.json
pause
