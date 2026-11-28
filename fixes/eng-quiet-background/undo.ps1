[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$f = Join-Path $env:PCSET_BACKUP_DIR 'saved.json'
if (-not (Test-Path $f)) { Write-Output 'Нет сохранённого списка'; exit 1 }
$j = Get-Content $f -Raw | ConvertFrom-Json
foreach ($n in @($j.stopped)) { if ($n) { try { Start-Service -Name $n -ErrorAction Stop; Write-Output "запущена: $n" } catch { Write-Output "не удалось запустить $n : $($_.Exception.Message)" } } }
