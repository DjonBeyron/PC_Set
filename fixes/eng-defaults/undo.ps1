[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$f = Join-Path $env:PCSET_BACKUP_DIR 'saved.json'
if (-not (Test-Path $f)) { Write-Output 'Нет сохранённого состояния'; exit 1 }
$j = Get-Content $f -Raw | ConvertFrom-Json
$zero = '00000000-0000-0000-0000-000000000000'
$o = $j.overlayAc; if (-not $o) { $o = $zero }
powercfg /overlaysetscheme $o
if ($j.scheme) { powercfg /setactive $j.scheme }
Write-Output "Возвращено: режим [$o], схема [$($j.scheme)]"
