$bk = $env:PCSET_BACKUP_DIR
$items = @(
  @{p='HKCU:\System\GameConfigStore'; n='GameDVR_Enabled'},
  @{p='HKCU:\Software\Microsoft\Windows\CurrentVersion\GameDVR'; n='AppCaptureEnabled'}
)
$saved = @()
foreach ($i in $items) {
  if (-not (Test-Path $i.p)) { New-Item -Path $i.p -Force | Out-Null }
  $old = (Get-ItemProperty -Path $i.p -Name $i.n -ErrorAction SilentlyContinue).($i.n)
  $saved += [pscustomobject]@{ path=$i.p; name=$i.n; old=$old }
  Set-ItemProperty -Path $i.p -Name $i.n -Value 0 -Type DWord
  Write-Output "$($i.p)\$($i.n): $old -> 0"
}
$saved | ConvertTo-Json | Set-Content -Path (Join-Path $bk 'saved.json') -Encoding UTF8
