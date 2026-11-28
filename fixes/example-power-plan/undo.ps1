$bk = $env:PCSET_BACKUP_DIR
$f = Join-Path $bk 'previous_scheme.txt'
if (-not (Test-Path $f)) { Write-Output 'Нет сохранённой схемы'; exit 1 }
$g = (Get-Content $f -Raw).Trim()
powercfg /setactive $g
Write-Output "Возвращена схема $g"
