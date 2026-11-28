[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
Add-Type -TypeDefinition @'
using System; using System.Runtime.InteropServices;
public static class PcsetPower {
  [DllImport("powrprof.dll")] public static extern uint PowerSetActiveOverlayScheme(Guid g);
  [DllImport("powrprof.dll")] public static extern uint PowerGetActualOverlayScheme(out Guid g);
}
'@
function Get-Overlay { $g = [Guid]::Empty; $r = [PcsetPower]::PowerGetActualOverlayScheme([ref]$g); if ($r -eq 0) { return $g.ToString() } else { return $null } }
function Set-Overlay([string]$id) { $r = [PcsetPower]::PowerSetActiveOverlayScheme([Guid]$id); Start-Sleep -Milliseconds 600; return $r }
function Get-Scheme { $o = (powercfg /getactivescheme) | Out-String; if ($o -match '([0-9a-fA-F]{8}-(?:[0-9a-fA-F]{4}-){3}[0-9a-fA-F]{12})') { return $Matches[1].ToLower() } else { return $null } }
$zero = '00000000-0000-0000-0000-000000000000'
$balanced = '381b4222-f694-41f0-9685-ff5bb260df2e'
$now = Get-Overlay
$sch = Get-Scheme
if ($env:PCSET_MODE -eq 'undo') {
  $f = Join-Path $env:PCSET_BACKUP_DIR 'saved.json'
  if (-not (Test-Path $f)) { Write-Output 'нет сохранённого состояния'; exit 1 }
  $j = Get-Content $f -Raw | ConvertFrom-Json
  $o = $j.overlay; if (-not $o) { $o = $zero }
  $ok = ($now -eq $o) -and ((-not $j.scheme) -or ($sch -eq "$($j.scheme)".ToLower()))
  Write-Output "ожидалось (прежнее): режим [$o], схема [$($j.scheme)]; в системе: режим [$now], схема [$sch]"
} else {
  $want = '00000000-0000-0000-0000-000000000000'
  $ok = ($now -eq $want)
  if ($ok) { $ok = ($sch -eq $balanced) }
  Write-Output "ожидалось: режим [$want] + схема Сбалансированная; в системе: режим [$now], схема [$sch]"
}
if ($ok) { Write-Output 'ПОДТВЕРЖДЕНО'; exit 0 } else { Write-Output 'НЕ ПОДТВЕРЖДЕНО'; exit 1 }
