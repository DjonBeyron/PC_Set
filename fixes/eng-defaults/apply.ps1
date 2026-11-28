[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$ErrorActionPreference = 'Stop'
$key = 'HKLM:\SYSTEM\CurrentControlSet\Control\Power\User\PowerSchemes'
$balanced = '381b4222-f694-41f0-9685-ff5bb260df2e'
$zero = '00000000-0000-0000-0000-000000000000'
$ac = (Get-ItemProperty $key -Name ActiveOverlayAcPowerScheme -ErrorAction SilentlyContinue).ActiveOverlayAcPowerScheme
$dc = (Get-ItemProperty $key -Name ActiveOverlayDcPowerScheme -ErrorAction SilentlyContinue).ActiveOverlayDcPowerScheme
$out = (powercfg /getactivescheme) | Out-String
$scheme = $null; if ($out -match '([0-9a-fA-F]{8}-(?:[0-9a-fA-F]{4}-){3}[0-9a-fA-F]{12})') { $scheme = $Matches[1] }
[pscustomobject]@{ overlayAc = $ac; overlayDc = $dc; scheme = $scheme } | ConvertTo-Json | Set-Content -Path (Join-Path $env:PCSET_BACKUP_DIR 'saved.json') -Encoding UTF8
Write-Output "Было: режим AC=[$ac] DC=[$dc], схема [$scheme]"
powercfg /overlaysetscheme $zero
Start-Sleep -Milliseconds 700
$now = (Get-ItemProperty $key -Name ActiveOverlayAcPowerScheme -ErrorAction SilentlyContinue).ActiveOverlayAcPowerScheme
if ($now -and $now -ne $zero) { powercfg /overlaysetscheme OVERLAY_SCHEME_NONE; Start-Sleep -Milliseconds 700 }
powercfg /setactive $balanced
Write-Output 'Установлено: режим по умолчанию, схема Сбалансированная'
