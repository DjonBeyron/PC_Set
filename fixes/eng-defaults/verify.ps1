[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$key = 'HKLM:\SYSTEM\CurrentControlSet\Control\Power\User\PowerSchemes'
$zero = '00000000-0000-0000-0000-000000000000'
$now = (Get-ItemProperty $key -Name ActiveOverlayAcPowerScheme -ErrorAction SilentlyContinue).ActiveOverlayAcPowerScheme
$out = (powercfg /getactivescheme) | Out-String
$sch = $null; if ($out -match '([0-9a-fA-F]{8}-(?:[0-9a-fA-F]{4}-){3}[0-9a-fA-F]{12})') { $sch = $Matches[1].ToLower() }
if ($env:PCSET_MODE -eq 'undo') {
  $f = Join-Path $env:PCSET_BACKUP_DIR 'saved.json'
  if (-not (Test-Path $f)) { Write-Output 'нет сохранённого состояния'; exit 1 }
  $j = Get-Content $f -Raw | ConvertFrom-Json
  $o = $j.overlayAc; if (-not $o) { $o = $zero }
  $n = $now; if (-not $n) { $n = $zero }
  $ok = ($n -eq $o) -and ((-not $j.scheme) -or ($sch -eq "$($j.scheme)".ToLower()))
  Write-Output "ожидалось: режим [$o], схема [$($j.scheme)]; в системе: режим [$n], схема [$sch]"
} else {
  $n = $now; if (-not $n) { $n = $zero }
  $ok = ($n -eq $zero) -and ($sch -eq '381b4222-f694-41f0-9685-ff5bb260df2e')
  Write-Output "ожидалось: режим по умолчанию + схема Сбалансированная; в системе: режим [$n], схема [$sch]"
}
if ($ok) { Write-Output 'ПОДТВЕРЖДЕНО'; exit 0 } else { Write-Output 'НЕ ПОДТВЕРЖДЕНО'; exit 1 }
