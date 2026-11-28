$out = (powercfg /getactivescheme) | Out-String
$now = $null; if ($out -match '([0-9a-fA-F]{8}-(?:[0-9a-fA-F]{4}-){3}[0-9a-fA-F]{12})') { $now = $Matches[1].ToLower() }
if ($env:PCSET_MODE -eq 'undo') {
  $f = Join-Path $env:PCSET_BACKUP_DIR 'previous_scheme.txt'
  $old = $null; if (Test-Path $f) { $old = (Get-Content $f -Raw).Trim().ToLower() }
  $ok = ($now -eq $old)
  Write-Output "ожидалась прежняя схема [$old]; активна [$now]"
} else {
  $ok = ($now -eq 'e9a42b02-d5df-448d-aa00-03f14749eb61') -or ($now -eq '8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c')
  Write-Output "активная схема [$now] (ожидалась Ultimate/High performance)"
}
if ($ok) { Write-Output 'ПОДТВЕРЖДЕНО'; exit 0 } else { Write-Output 'НЕ ПОДТВЕРЖДЕНО'; exit 1 }
