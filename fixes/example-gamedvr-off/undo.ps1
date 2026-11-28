$f = Join-Path $env:PCSET_BACKUP_DIR 'saved.json'
if (-not (Test-Path $f)) { Write-Output 'Нет сохранённых значений'; exit 1 }
foreach ($i in (Get-Content $f -Raw | ConvertFrom-Json)) {
  if ($null -eq $i.old) { Remove-ItemProperty -Path $i.path -Name $i.name -ErrorAction SilentlyContinue; Write-Output "$($i.name): удалено" }
  else { Set-ItemProperty -Path $i.path -Name $i.name -Value ([int]$i.old) -Type DWord; Write-Output "$($i.name): $($i.old)" }
}
