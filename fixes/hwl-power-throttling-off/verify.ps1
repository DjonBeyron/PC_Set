# Проверка значения PowerThrottlingOff в реестре. (Само ограничение снимается после перезагрузки.)
$p = 'HKLM:\SYSTEM\CurrentControlSet\Control\Power\PowerThrottling'
$now = (Get-ItemProperty -Path $p -Name PowerThrottlingOff -ErrorAction SilentlyContinue).PowerThrottlingOff
if ($env:PCSET_MODE -eq 'undo') {
  $f = Join-Path $env:PCSET_BACKUP_DIR 'saved.json'
  $old = $null; if (Test-Path $f) { $old = (Get-Content $f -Raw | ConvertFrom-Json).old }
  $ok = ("$now" -eq "$old")
  Write-Output "ожидалось: [$old]; в реестре: [$now]"
} else {
  $ok = ($now -eq 1)
  Write-Output "ожидалось: 1; в реестре: [$now]. Действует после перезагрузки."
}
if ($ok) { Write-Output 'ПОДТВЕРЖДЕНО'; exit 0 } else { Write-Output 'НЕ ПОДТВЕРЖДЕНО'; exit 1 }
