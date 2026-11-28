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
$before = Get-Overlay
$scheme = Get-Scheme
[pscustomobject]@{ overlay = $before; scheme = $scheme } | ConvertTo-Json | Set-Content -Path (Join-Path $env:PCSET_BACKUP_DIR 'saved.json') -Encoding UTF8
Write-Output "Было: режим питания [$before], схема [$scheme]"
$r = Set-Overlay '00000000-0000-0000-0000-000000000000'
Write-Output "Установка режима по умолчанию: код возврата $r"
powercfg /setactive $balanced
$now = Get-Overlay
Write-Output "Стало: режим питания [$now]"
if ($r -ne 0) { exit 1 }
