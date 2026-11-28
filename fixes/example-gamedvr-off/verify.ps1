$a = (Get-ItemProperty 'HKCU:\System\GameConfigStore' -Name GameDVR_Enabled -ErrorAction SilentlyContinue).GameDVR_Enabled
$b = (Get-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\GameDVR' -Name AppCaptureEnabled -ErrorAction SilentlyContinue).AppCaptureEnabled
if ($env:PCSET_MODE -eq 'undo') {
  $f = Join-Path $env:PCSET_BACKUP_DIR 'saved.json'
  if (-not (Test-Path $f)) { Write-Output 'нет сохранённых значений'; exit 1 }
  $s = Get-Content $f -Raw | ConvertFrom-Json
  $ok = ("$a" -eq "$($s[0].old)") -and ("$b" -eq "$($s[1].old)")
  Write-Output "GameDVR_Enabled=[$a] (было [$($s[0].old)]); AppCaptureEnabled=[$b] (было [$($s[1].old)])"
} else {
  $ok = ($a -eq 0) -and ($b -eq 0)
  Write-Output "GameDVR_Enabled=[$a], AppCaptureEnabled=[$b] (ожидалось 0 и 0)"
}
if ($ok) { Write-Output 'ПОДТВЕРЖДЕНО'; exit 0 } else { Write-Output 'НЕ ПОДТВЕРЖДЕНО'; exit 1 }
