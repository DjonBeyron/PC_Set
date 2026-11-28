[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$q = powercfg /query SCHEME_CURRENT SUB_PROCESSOR PROCTHROTTLEMAX | Out-String
$hex = @([regex]::Matches($q, '0x[0-9a-fA-F]{8}') | ForEach-Object { $_.Value })
if ($hex.Count -lt 2) { Write-Output 'не удалось прочитать параметр'; exit 1 }
$now = [Convert]::ToInt32($hex[$hex.Count - 2], 16)
if ($env:PCSET_MODE -eq 'undo') {
  $f = Join-Path $env:PCSET_BACKUP_DIR 'saved.json'; $old = $null
  if (Test-Path $f) { $old = (Get-Content $f -Raw | ConvertFrom-Json).acOld }
  $ok = ("$now" -eq "$old"); Write-Output "ожидалось прежнее [$old]; в системе: [$now]"
} else { $ok = ($now -eq 99); Write-Output "ожидалось 99; в системе: [$now]" }
if ($ok) { Write-Output 'ПОДТВЕРЖДЕНО'; exit 0 } else { Write-Output 'НЕ ПОДТВЕРЖДЕНО'; exit 1 }
