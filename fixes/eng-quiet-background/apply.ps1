[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$names = @('WSearch','SysMain','DiagTrack','wuauserv','BITS','PresentMonService')
$stopped = @()
foreach ($n in $names) {
  $s = Get-Service -Name $n -ErrorAction SilentlyContinue
  if ($s -and $s.Status -eq 'Running') {
    try { Stop-Service -Name $n -Force -ErrorAction Stop; $stopped += $n; Write-Output "остановлена: $n" } catch { Write-Output "не удалось остановить $n : $($_.Exception.Message)" }
  } else { Write-Output "не была запущена: $n" }
}
[pscustomobject]@{ stopped = $stopped } | ConvertTo-Json | Set-Content -Path (Join-Path $env:PCSET_BACKUP_DIR 'saved.json') -Encoding UTF8
