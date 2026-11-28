$ErrorActionPreference = 'Stop'
$p = 'HKLM:\SYSTEM\CurrentControlSet\Control\Power\PowerThrottling'
$existed = Test-Path $p
if (-not $existed) { New-Item -Path $p -Force | Out-Null }
$old = (Get-ItemProperty -Path $p -Name PowerThrottlingOff -ErrorAction SilentlyContinue).PowerThrottlingOff
[pscustomobject]@{ keyExisted = $existed; old = $old } | ConvertTo-Json | Set-Content -Path (Join-Path $env:PCSET_BACKUP_DIR 'saved.json') -Encoding UTF8
Set-ItemProperty -Path $p -Name PowerThrottlingOff -Value 1 -Type DWord
Write-Output "PowerThrottlingOff: [$old] -> 1 (нужна перезагрузка)"
