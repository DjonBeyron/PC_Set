$f = Join-Path $env:PCSET_BACKUP_DIR 'saved.json'
if (-not (Test-Path $f)) { Write-Output 'Нет сохранённых значений'; exit 1 }
$j = Get-Content $f -Raw | ConvertFrom-Json
$p = 'HKLM:\SYSTEM\CurrentControlSet\Control\Power\PowerThrottling'
if ($null -eq $j.old) { Remove-ItemProperty -Path $p -Name PowerThrottlingOff -ErrorAction SilentlyContinue; Write-Output 'PowerThrottlingOff: удалено' }
else { Set-ItemProperty -Path $p -Name PowerThrottlingOff -Value ([int]$j.old) -Type DWord; Write-Output "PowerThrottlingOff: $($j.old)" }
if (-not $j.keyExisted) { Remove-Item -Path $p -ErrorAction SilentlyContinue }
