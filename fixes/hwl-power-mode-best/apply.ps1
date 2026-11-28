$ErrorActionPreference = 'Stop'
$bk  = $env:PCSET_BACKUP_DIR
$key = 'HKLM:\SYSTEM\CurrentControlSet\Control\Power\User\PowerSchemes'
$ac = (Get-ItemProperty $key -Name ActiveOverlayAcPowerScheme -ErrorAction SilentlyContinue).ActiveOverlayAcPowerScheme
$dc = (Get-ItemProperty $key -Name ActiveOverlayDcPowerScheme -ErrorAction SilentlyContinue).ActiveOverlayDcPowerScheme
[pscustomobject]@{ ac = $ac; dc = $dc } | ConvertTo-Json | Set-Content -Path (Join-Path $bk 'overlay.json') -Encoding UTF8
Write-Output "Прежний режим питания: AC=[$ac] DC=[$dc]"
$best = 'ded574b5-45a0-4f42-8737-46345c09c238'
powercfg /overlaysetscheme $best
Start-Sleep -Seconds 1
$now = (Get-ItemProperty $key -Name ActiveOverlayAcPowerScheme -ErrorAction SilentlyContinue).ActiveOverlayAcPowerScheme
Write-Output "Режим питания сейчас: AC=[$now]"
if ($now -ne $best) { Write-Output 'Windows не принял режим (на этом ноутбуке он может быть недоступен).'; exit 1 }
Write-Output 'OK: Best performance'
