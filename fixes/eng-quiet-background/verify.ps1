[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$f = Join-Path $env:PCSET_BACKUP_DIR 'saved.json'
if (-not (Test-Path $f)) { Write-Output 'нет сохранённого списка'; exit 1 }
$names = @((Get-Content $f -Raw | ConvertFrom-Json).stopped) | Where-Object { $_ }
$bad = @()
foreach ($n in $names) { $s = (Get-Service -Name $n -ErrorAction SilentlyContinue).Status
  if ($env:PCSET_MODE -eq 'undo') { if ($s -ne 'Running') { $bad += "$n=$s" } } else { if ($s -ne 'Stopped') { $bad += "$n=$s" } } }
$want = if ($env:PCSET_MODE -eq 'undo') { 'Running' } else { 'Stopped' }
Write-Output "служб в списке: $($names.Count); ожидалось [$want]; не в ожидаемом состоянии: [$($bad -join ', ')]"
if ($bad.Count -eq 0) { Write-Output 'ПОДТВЕРЖДЕНО'; exit 0 } else { Write-Output 'НЕ ПОДТВЕРЖДЕНО'; exit 1 }
