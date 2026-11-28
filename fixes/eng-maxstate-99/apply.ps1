[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$ErrorActionPreference = 'Stop'
$q = powercfg /query SCHEME_CURRENT SUB_PROCESSOR PROCTHROTTLEMAX | Out-String
$hex = @([regex]::Matches($q, '0x[0-9a-fA-F]{8}') | ForEach-Object { $_.Value })
if ($hex.Count -lt 2) { Write-Output 'Параметр недоступен на этом ПК'; exit 1 }
$old = [Convert]::ToInt32($hex[$hex.Count - 2], 16)
[pscustomobject]@{ acOld = $old } | ConvertTo-Json | Set-Content -Path (Join-Path $env:PCSET_BACKUP_DIR 'saved.json') -Encoding UTF8
Write-Output "Максимальное состояние CPU (сеть): $old -> 99"
powercfg /setacvalueindex SCHEME_CURRENT SUB_PROCESSOR PROCTHROTTLEMAX 99
if ($LASTEXITCODE -ne 0) { Write-Output 'powercfg отказал'; exit 1 }
powercfg /setactive SCHEME_CURRENT
