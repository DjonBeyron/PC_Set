# Проверка: действительно ли режим питания Windows переключён. exit 0 = подтверждено.
$key  = 'HKLM:\SYSTEM\CurrentControlSet\Control\Power\User\PowerSchemes'
$now  = (Get-ItemProperty $key -Name ActiveOverlayAcPowerScheme -ErrorAction SilentlyContinue).ActiveOverlayAcPowerScheme
$best = 'ded574b5-45a0-4f42-8737-46345c09c238'
if ($env:PCSET_MODE -eq 'undo') {
  $f = Join-Path $env:PCSET_BACKUP_DIR 'overlay.json'
  $old = $null; if (Test-Path $f) { $old = (Get-Content $f -Raw | ConvertFrom-Json).ac }
  $zero = '00000000-0000-0000-0000-000000000000'
  $ok = (($now -eq $old) -or ((-not $old) -and ((-not $now) -or $now -eq $zero)))
  Write-Output "ожидалось (прежний режим): [$old]; в системе сейчас: [$now]"
} else {
  $ok = ($now -eq $best)
  Write-Output "ожидалось: Best performance ($best); в системе сейчас: [$now]"
}
if ($ok) { Write-Output 'ПОДТВЕРЖДЕНО'; exit 0 } else { Write-Output 'НЕ ПОДТВЕРЖДЕНО'; exit 1 }
