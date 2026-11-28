# killall.ps1 — жёстко завершает ВСЕ копии PC SET (из любых папок), их фоновые датчики и всё, что держит порты 8765-8784.
param([int]$ExcludePid = 0)
$ErrorActionPreference = 'SilentlyContinue'
$me = $PID
$n = 0
Get-CimInstance Win32_Process | Where-Object {
  $_.ProcessId -ne $me -and $_.ProcessId -ne $ExcludePid -and (
    ($_.Name -match '^pythonw?\.exe$' -and $_.CommandLine -match '(^|\s)-m\s+pcset(\s|$)') -or
    ($_.Name -match '^powershell(\.exe)?$' -and $_.CommandLine -match 'scripts\\sensors\.ps1') -or
    ($_.Name -match '^pcbench' )
  )
} | ForEach-Object { Write-Host ("kill pid {0} {1}" -f $_.ProcessId, $_.Name); Stop-Process -Id $_.ProcessId -Force; $n++ }
# порты приложения: гасим только python-процессы
Get-NetTCPConnection -State Listen | Where-Object { $_.LocalPort -ge 8765 -and $_.LocalPort -le 8784 -and $_.OwningProcess -ne $ExcludePid } | ForEach-Object {
  $p = Get-Process -Id $_.OwningProcess
  if ($p -and $p.ProcessName -match '^pythonw?$') { Write-Host ("free port {0}: pid {1}" -f $_.LocalPort, $p.Id); Stop-Process -Id $p.Id -Force; $n++ }
}
Write-Host "closed: $n"
