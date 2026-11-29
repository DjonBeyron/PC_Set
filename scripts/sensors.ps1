# sensors.ps1 — живые датчики. Печатает JSON-строку раз в секунду. Параметры: -LhmDir <папка с LibreHardwareMonitorLib.dll>
param([string]$LhmDir = '', [int]$Interval = 1000)
$ErrorActionPreference = 'SilentlyContinue'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$comp = $null; $lhmOk = $false; $lhmErr = $null
if ($LhmDir -and (Test-Path (Join-Path $LhmDir 'LibreHardwareMonitorLib.dll'))) {
  try {
    Get-ChildItem $LhmDir -Filter *.dll | ForEach-Object { try { [void][System.Reflection.Assembly]::LoadFrom($_.FullName) } catch {} }
    $comp = New-Object LibreHardwareMonitor.Hardware.Computer
    foreach ($p in 'IsCpuEnabled','IsGpuEnabled','IsMemoryEnabled','IsMotherboardEnabled','IsStorageEnabled','IsControllerEnabled','IsBatteryEnabled','IsPsuEnabled') {
      try { $comp.$p = $true } catch {}
    }
    $comp.Open(); $lhmOk = $true
  } catch { $lhmErr = $_.Exception.Message }
}
$nv = Get-Command nvidia-smi.exe -ErrorAction SilentlyContinue
function Walk($hw, $list) {
  $hw.Update()
  foreach ($s in $hw.Sensors) {
    if ($null -ne $s.Value) { [void]$list.Add([ordered]@{ hw=$hw.Name; hwType=[string]$hw.HardwareType; type=[string]$s.SensorType; name=$s.Name; value=[math]::Round([double]$s.Value,2); min=$s.Min; max=$s.Max }) }
  }
  foreach ($sub in $hw.SubHardware) { Walk $sub $list }
}
$script:prevCpu = @{}; $script:prevAt = $null; $ncpu = [Environment]::ProcessorCount
function Get-TopProcs {
  $now = Get-Date; $cur = @{}
  foreach ($p in (Get-Process)) { if ($null -ne $p.CPU) { $cur[$p.ProcessName] = [double]$cur[$p.ProcessName] + [double]$p.CPU } }
  $res = @()
  if ($script:prevAt) {
    $dt = ($now - $script:prevAt).TotalSeconds
    if ($dt -gt 0.3) { foreach ($k in $cur.Keys) { $d = $cur[$k] - [double]$script:prevCpu[$k]; if ($d -gt 0.02) { $res += [ordered]@{ n = $k; p = [math]::Round(100 * $d / $dt / $ncpu, 1) } } } }
  }
  $script:prevCpu = $cur; $script:prevAt = $now
  return @($res | Sort-Object { $_.p } -Descending | Select-Object -First 3)
}
while ($true) {
  $o = [ordered]@{ t=(Get-Date).ToString('s'); lhm=$lhmOk; lhmError=$lhmErr }
  $list = New-Object System.Collections.ArrayList
  if ($lhmOk) { foreach ($hw in $comp.Hardware) { Walk $hw $list } }
  $o.sensors = $list
  $tp = Get-TopProcs; if ($tp.Count) { $o.top = $tp }
  if ($nv) {
    $q = & $nv.Source --query-gpu=temperature.gpu,utilization.gpu,clocks.gr,clocks.mem,power.draw,power.limit,fan.speed,memory.used,clocks_throttle_reasons.active,clocks_throttle_reasons.hw_thermal_slowdown,clocks_throttle_reasons.sw_thermal_slowdown,clocks_throttle_reasons.sw_power_cap,clocks_throttle_reasons.hw_power_brake_slowdown --format=csv,noheader,nounits 2>$null
    if ($q) { $o.nvidia = "$q" }
  }
  try {
    $pi = Get-CimInstance Win32_PerfFormattedData_Counters_ProcessorInformation -Filter "Name='_Total'"
    if ($pi) { $o.perf = [ordered]@{ performancePct=$pi.PercentProcessorPerformance; utilityPct=$pi.PercentProcessorUtility; loadPct=$pi.PercentProcessorTime; limitPct=$pi.PercentPerformanceLimit; freqMHz=$pi.ProcessorFrequency } }
    $tz = @(Get-CimInstance Win32_PerfFormattedData_Counters_ThermalZoneInformation | ForEach-Object { [ordered]@{ name=$_.Name; passiveLimit=$_.PercentPassiveLimit; reasons=$_.ThrottleReasons; tempC=[math]::Round($_.Temperature - 273.15, 1) } })
    if ($tz.Count) { $o.thermal = $tz }
  } catch {}
  if (-not $lhmOk) {
    $tz = @(Get-CimInstance -Namespace root\wmi MSAcpi_ThermalZoneTemperature | ForEach-Object { [math]::Round($_.CurrentTemperature/10-273.15,1) })
    if ($tz.Count) { $o.acpiTempC = $tz }
  }
  $o | ConvertTo-Json -Depth 5 -Compress
  [Console]::Out.Flush()
  Start-Sleep -Milliseconds $Interval
}
