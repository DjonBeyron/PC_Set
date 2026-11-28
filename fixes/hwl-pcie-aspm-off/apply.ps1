$ErrorActionPreference = 'Stop'
$q = powercfg /query SCHEME_CURRENT SUB_PCIEXPRESS ASPM | Out-String
$hex = @([regex]::Matches($q, '0x[0-9a-fA-F]{8}') | ForEach-Object { $_.Value })
if ($hex.Count -lt 2) { Write-Output 'Не удалось прочитать текущее значение ASPM (параметр скрыт на этом ноутбуке)'; exit 1 }
$acOld = [Convert]::ToInt32($hex[$hex.Count - 2], 16)
[pscustomobject]@{ acOld = $acOld } | ConvertTo-Json | Set-Content -Path (Join-Path $env:PCSET_BACKUP_DIR 'saved.json') -Encoding UTF8
Write-Output "ASPM (от сети): $acOld -> 0"
powercfg /setacvalueindex SCHEME_CURRENT SUB_PCIEXPRESS ASPM 0
if ($LASTEXITCODE -ne 0) { Write-Output 'powercfg отказал'; exit 1 }
powercfg /setactive SCHEME_CURRENT
