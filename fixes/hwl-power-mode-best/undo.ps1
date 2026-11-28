$f = Join-Path $env:PCSET_BACKUP_DIR 'overlay.json'
if (-not (Test-Path $f)) { Write-Output 'Нет сохранённого режима'; exit 1 }
$j = Get-Content $f -Raw | ConvertFrom-Json
$old = $j.ac
if (-not $old) { $old = '00000000-0000-0000-0000-000000000000' }
powercfg /overlaysetscheme $old
Write-Output "Возвращён режим питания: $old"
