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
$f = Join-Path $env:PCSET_BACKUP_DIR 'saved.json'
if (-not (Test-Path $f)) { Write-Output 'Нет сохранённого состояния'; exit 1 }
$j = Get-Content $f -Raw | ConvertFrom-Json
$o = $j.overlay; if (-not $o) { $o = $zero }
$r = Set-Overlay $o
if ($j.scheme) { powercfg /setactive $j.scheme }
Write-Output "Возвращено: режим [$o], схема [$($j.scheme)], код $r"
if ($r -ne 0) { exit 1 }
