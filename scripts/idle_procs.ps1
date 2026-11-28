# idle_procs.ps1 — кто грузит процессор в простое: два среза накопленного CPU-времени, разница за N секунд.
param([int]$Seconds = 10)
$ErrorActionPreference = 'SilentlyContinue'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$n = [Environment]::ProcessorCount
function Snap { $h = @{}; Get-Process | ForEach-Object { $k = $_.ProcessName; if ($null -ne $_.CPU) { $h[$k] = [double]$h[$k] + [double]$_.CPU } }; $h }
$a = Snap; Start-Sleep -Seconds $Seconds; $b = Snap
$rows = foreach ($k in $b.Keys) { $d = [double]$b[$k] - [double]$a[$k]; if ($d -gt 0.02) { [ordered]@{ name = $k; cpuPct = [math]::Round(100 * $d / $Seconds / $n, 2) } } }
@($rows | Sort-Object { $_.cpuPct } -Descending | Select-Object -First 12) | ConvertTo-Json -Compress
