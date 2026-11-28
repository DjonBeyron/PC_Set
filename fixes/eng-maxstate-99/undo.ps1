[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$f = Join-Path $env:PCSET_BACKUP_DIR 'saved.json'
if (-not (Test-Path $f)) { Write-Output 'Нет сохранённого значения'; exit 1 }
$j = Get-Content $f -Raw | ConvertFrom-Json
powercfg /setacvalueindex SCHEME_CURRENT SUB_PROCESSOR PROCTHROTTLEMAX ([int]$j.acOld)
powercfg /setactive SCHEME_CURRENT
Write-Output "Максимальное состояние CPU (сеть) возвращено: $($j.acOld)"
