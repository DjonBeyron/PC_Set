# collect.ps1 — сбор данных о ПК. Печатает один JSON в stdout. PowerShell 5.1+
$ErrorActionPreference = 'SilentlyContinue'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
function Try-Run($sb) { try { & $sb } catch { $null } }
function Reg($path, $name) { try { (Get-ItemProperty -Path $path -Name $name -ErrorAction Stop).$name } catch { $null } }
$script:total = 12; $script:i = 0
function Step($t) { $script:i++; Write-Output ("##P|{0}|{1}" -f [int](100 * ($script:i - 1) / $script:total), $t); [Console]::Out.Flush() }
function Arr($x) { if ($null -eq $x) { ,@() } else { ,@($x) } }

$r = [ordered]@{}
Add-Type -AssemblyName System.Windows.Forms -ErrorAction SilentlyContinue
$os  = Get-CimInstance Win32_OperatingSystem
$cs  = Get-CimInstance Win32_ComputerSystem
$bios= Get-CimInstance Win32_BIOS
$bb  = Get-CimInstance Win32_BaseBoard
$cpu = @(Get-CimInstance Win32_Processor)

Step 'Windows и система'
$r.os = [ordered]@{
  caption=$os.Caption; version=$os.Version; build=$os.BuildNumber; arch=$os.OSArchitecture
  displayVersion=(Reg 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion' 'DisplayVersion')
  ubr=(Reg 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion' 'UBR')
  installDate=$os.InstallDate.ToString('s'); lastBoot=$os.LastBootUpTime.ToString('s')
  uptimeHours=[math]::Round(((Get-Date)-$os.LastBootUpTime).TotalHours,1)
  freePhysMB=[math]::Round($os.FreePhysicalMemory/1024); totalVisibleMB=[math]::Round($os.TotalVisibleMemorySize/1024)
}
$r.system = [ordered]@{
  manufacturer=$cs.Manufacturer; model=$cs.Model; systemType=$cs.SystemType; pcSystemType=$cs.PCSystemType
  totalRamGB=[math]::Round($cs.TotalPhysicalMemory/1GB,1); hypervisorPresent=$cs.HypervisorPresent
  biosVendor=$bios.Manufacturer; biosVersion=$bios.SMBIOSBIOSVersion; biosDate=$(if($bios.ReleaseDate){$bios.ReleaseDate.ToString('yyyy-MM-dd')})
  boardVendor=$bb.Manufacturer; boardModel=$bb.Product
  isLaptop=[bool](Get-CimInstance Win32_Battery)
}
Step 'Процессор'
$r.cpu = @($cpu | ForEach-Object { [ordered]@{
  name=$_.Name.Trim(); manufacturer=$_.Manufacturer; cores=$_.NumberOfCores; threads=$_.NumberOfLogicalProcessors
  maxClockMHz=$_.MaxClockSpeed; currentClockMHz=$_.CurrentClockSpeed; l2KB=$_.L2CacheSize; l3KB=$_.L3CacheSize
  socket=$_.SocketDesignation; virtualization=$_.VirtualizationFirmwareEnabled; arch=$_.Architecture; loadPct=$_.LoadPercentage } })

Step 'Оперативная память'
# --- RAM
$mem = @(Get-CimInstance Win32_PhysicalMemory)
$r.ram = [ordered]@{
  totalGB=[math]::Round($cs.TotalPhysicalMemory/1GB,1)
  slotsTotal=(Get-CimInstance Win32_PhysicalMemoryArray | Measure-Object -Property MemoryDevices -Sum).Sum
  modules=@($mem | ForEach-Object { [ordered]@{
    bank=$_.BankLabel; slot=$_.DeviceLocator; capacityGB=[math]::Round($_.Capacity/1GB,1); speedMHz=$_.Speed
    configuredMHz=$_.ConfiguredClockSpeed; manufacturer=($_.Manufacturer+'').Trim(); part=($_.PartNumber+'').Trim()
    smbiosType=$_.SMBIOSMemoryType; formFactor=$_.FormFactor; voltageMV=$_.ConfiguredVoltage } })
}

Step 'Видеокарта'
# --- GPU
$gpus = @(Get-CimInstance Win32_VideoController)
$vramMap = @{}
Get-ChildItem 'HKLM:\SYSTEM\ControlSet001\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}' -ErrorAction SilentlyContinue | ForEach-Object {
  $p = Get-ItemProperty $_.PSPath -ErrorAction SilentlyContinue
  if ($p.DriverDesc -and $p.'HardwareInformation.qwMemorySize') { $vramMap[$p.DriverDesc] = [math]::Round([double]$p.'HardwareInformation.qwMemorySize'/1GB,1) }
}
$r.gpu = @($gpus | ForEach-Object { [ordered]@{
  name=$_.Name; vendor=$_.AdapterCompatibility; driverVersion=$_.DriverVersion
  driverDate=$(if($_.DriverDate){$_.DriverDate.ToString('yyyy-MM-dd')}); vramGB=$(if($vramMap.ContainsKey($_.Name)){$vramMap[$_.Name]}else{[math]::Round($_.AdapterRAM/1GB,1)})
  resolution=("{0}x{1}" -f $_.CurrentHorizontalResolution,$_.CurrentVerticalResolution); refreshHz=$_.CurrentRefreshRate; status=$_.Status } })
$nv = Get-Command nvidia-smi.exe -ErrorAction SilentlyContinue
if ($nv) {
  $q = & $nv.Source --query-gpu=name,driver_version,memory.total,pcie.link.gen.current,pcie.link.gen.max,pcie.link.width.current,pcie.link.width.max,power.limit,clocks.max.graphics,clocks.max.memory --format=csv,noheader,nounits 2>$null
  $r.nvidiaSmi = @($q)
}

Step 'Накопители и SMART'
# --- Диски
$pd = @(Get-PhysicalDisk)
$r.disks = @($pd | ForEach-Object {
  $d = $_
  $rel = $null; try { $rel = $d | Get-StorageReliabilityCounter } catch {}
  [ordered]@{ name=$d.FriendlyName; media=[string]$d.MediaType; bus=[string]$d.BusType; sizeGB=[math]::Round($d.Size/1GB)
    health=[string]$d.HealthStatus; operational=[string]$d.OperationalStatus; spindle=$d.SpindleSpeed
    tempC=$rel.Temperature; wearPct=$rel.Wear; powerOnHours=$rel.PowerOnHours; readErrors=$rel.ReadErrorsTotal; writeErrors=$rel.WriteErrorsTotal }
})
$r.volumes = @(Get-Volume | Where-Object { $_.DriveLetter } | ForEach-Object { [ordered]@{
  letter=[string]$_.DriveLetter; label=$_.FileSystemLabel; fs=$_.FileSystem; sizeGB=[math]::Round($_.Size/1GB,1); freeGB=[math]::Round($_.SizeRemaining/1GB,1) } })
$r.systemDrive = $env:SystemDrive

Step 'Мониторы, сеть, батарея'
# --- Экран / сеть / батарея
$r.monitors = @(Get-CimInstance -Namespace root\wmi WmiMonitorID | ForEach-Object {
  [ordered]@{ name=(($_.UserFriendlyName | Where-Object {$_ -ne 0} | ForEach-Object {[char]$_}) -join ''); manufacturer=(($_.ManufacturerName | Where-Object {$_ -ne 0} | ForEach-Object {[char]$_}) -join ''); year=$_.YearOfManufacture } })
$r.network = @(Get-NetAdapter -Physical | ForEach-Object { [ordered]@{ name=$_.Name; desc=$_.InterfaceDescription; status=[string]$_.Status; linkSpeed=$_.LinkSpeed; driver=$_.DriverVersion } })
$bat = Get-CimInstance Win32_Battery
if ($bat) {
  $st = Get-CimInstance -Namespace root\wmi BatteryStaticData
  $fc = Get-CimInstance -Namespace root\wmi BatteryFullChargedCapacity
  $design = ($st | Select-Object -First 1).DesignedCapacity; $full = ($fc | Select-Object -First 1).FullChargedCapacity
  $r.battery = [ordered]@{ chargePct=$bat.EstimatedChargeRemaining; status=$bat.BatteryStatus; designMWh=$design; fullMWh=$full
    wearPct=$(if($design -and $full){[math]::Round(100-100*$full/$design,1)}); onAC=([System.Windows.Forms.SystemInformation]::PowerStatus.PowerLineStatus -eq 'Online') }
}
$r.onAC = ([System.Windows.Forms.SystemInformation]::PowerStatus.PowerLineStatus -eq 'Online')

Step 'Драйверы и проблемные устройства'
# --- Драйверы / проблемные устройства
$r.problemDevices = @(Get-PnpDevice -PresentOnly | Where-Object { $_.Status -in 'Error','Degraded' } | Select-Object -First 40 | ForEach-Object {
  [ordered]@{ name=$_.FriendlyName; class=$_.Class; status=[string]$_.Status; problem=$_.Problem; instance=$_.InstanceId.Split('\')[0] } })
$r.keyDrivers = @(Get-CimInstance Win32_PnPSignedDriver | Where-Object { $_.DeviceClass -in 'DISPLAY','NET','SYSTEM','MEDIA','BLUETOOTH','HDC','SCSIADAPTER' -and $_.DeviceName } |
  Select-Object -First 80 | ForEach-Object { [ordered]@{ device=$_.DeviceName; cls=$_.DeviceClass; vendor=$_.Manufacturer; version=$_.DriverVersion; date=$(if($_.DriverDate){$_.DriverDate.ToString('yyyy-MM-dd')}) } })

Step 'Настройки Windows (питание, игры, защита)'
# --- Настройки Windows, влияющие на скорость
$pp = (powercfg /getactivescheme) 2>$null
$plans = @((powercfg /list) 2>$null | Where-Object { $_ -match 'GUID' })
$def = $null; try { $def = Get-MpComputerStatus } catch {}
$av = @(Get-CimInstance -Namespace root\SecurityCenter2 AntiVirusProduct | ForEach-Object { $_.displayName })
$pf = @(Get-CimInstance Win32_PageFileSetting | ForEach-Object { [ordered]@{ name=$_.Name; initialMB=$_.InitialSize; maxMB=$_.MaximumSize } })
$pfu = @(Get-CimInstance Win32_PageFileUsage | ForEach-Object { [ordered]@{ name=$_.Name; allocMB=$_.AllocatedBaseSize; usedMB=$_.CurrentUsage } })
$trim = (fsutil behavior query DisableDeleteNotify) 2>$null
$r.settings = [ordered]@{
  activePowerPlan = "$pp"; powerPlans = $plans
  gameMode = (Reg 'HKCU:\Software\Microsoft\GameBar' 'AutoGameModeEnabled')
  gameDvr  = (Reg 'HKCU:\System\GameConfigStore' 'GameDVR_Enabled')
  appCaptureEnabled = (Reg 'HKCU:\Software\Microsoft\Windows\CurrentVersion\GameDVR' 'AppCaptureEnabled')
  hags = (Reg 'HKLM:\SYSTEM\CurrentControlSet\Control\GraphicsDrivers' 'HwSchMode')
  visualFx = (Reg 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\VisualEffects' 'VisualFXSetting')
  transparency = (Reg 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Themes\Personalize' 'EnableTransparency')
  powerThrottlingOff = (Reg 'HKLM:\SYSTEM\CurrentControlSet\Control\Power\PowerThrottling' 'PowerThrottlingOff')
  vbs = (Reg 'HKLM:\SYSTEM\CurrentControlSet\Control\DeviceGuard' 'EnableVirtualizationBasedSecurity')
  hvci = (Reg 'HKLM:\SYSTEM\CurrentControlSet\Control\DeviceGuard\Scenarios\HypervisorEnforcedCodeIntegrity' 'Enabled')
  fastStartup = (Reg 'HKLM:\SYSTEM\CurrentControlSet\Control\Session Manager\Power' 'HiberbootEnabled')
  hibernateEnabled = (Reg 'HKLM:\SYSTEM\CurrentControlSet\Control\Power' 'HibernateEnabled')
  pagefileAuto = $cs.AutomaticManagedPagefile; pagefiles = $pf; pagefileUsage = $pfu
  trimDisabled = "$trim"
  defenderRealtime = $def.RealTimeProtectionEnabled; defenderSigAgeDays = $def.AntivirusSignatureAge
  defenderExclusions = @((Get-MpPreference).ExclusionPath | Where-Object { $_ }).Count
  antivirus = $av
  pendingReboot = [bool]((Test-Path 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Component Based Servicing\RebootPending') -or (Test-Path 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\WindowsUpdate\Auto Update\RebootRequired'))
  gpuPreferences = @((Get-ItemProperty 'HKCU:\Software\Microsoft\DirectX\UserGpuPreferences' -ErrorAction SilentlyContinue).PSObject.Properties | Where-Object { $_.Name -notlike 'PS*' } | Select-Object -First 30 | ForEach-Object { "$($_.Name)=$($_.Value)" })
  secureBoot = $(try { Confirm-SecureBootUEFI } catch { $null })
  activation = $(try { (Get-CimInstance SoftwareLicensingProduct -Filter "PartialProductKey IS NOT NULL AND Name LIKE 'Windows%'" | Select-Object -First 1).LicenseStatus } catch { $null })
}
Step 'Службы'
$svcNames = 'SysMain','WSearch','DiagTrack','WerSvc','wuauserv','BITS','TrustedInstaller','MpsSvc','Spooler'
$r.services = @(Get-CimInstance Win32_Service | Where-Object { $svcNames -contains $_.Name } | ForEach-Object { [ordered]@{ name=$_.Name; state=$_.State; startMode=$_.StartMode } })
$r.autoServicesNonMs = @(Get-CimInstance Win32_Service | Where-Object { $_.StartMode -eq 'Auto' -and $_.PathName -notmatch 'Windows\\|system32|SysWOW64|Microsoft' } | Select-Object -First 60 | ForEach-Object { $_.DisplayName }).Count

Step 'Автозагрузка и процессы'
# --- Автозагрузка и процессы
$r.startup = @(Get-CimInstance Win32_StartupCommand | Select-Object -First 80 | ForEach-Object { [ordered]@{ name=$_.Name; command=$_.Command; location=$_.Location } })
$procs = Get-Process | Where-Object { $_.ProcessName -ne 'Idle' }
$r.topProcesses = [ordered]@{
  byMemory = @($procs | Sort-Object WorkingSet64 -Descending | Select-Object -First 15 | ForEach-Object { [ordered]@{ name=$_.ProcessName; memMB=[math]::Round($_.WorkingSet64/1MB); cpuSec=[math]::Round([double]$_.CPU,1) } })
  byCpuTime = @($procs | Sort-Object CPU -Descending | Select-Object -First 15 | ForEach-Object { [ordered]@{ name=$_.ProcessName; memMB=[math]::Round($_.WorkingSet64/1MB); cpuSec=[math]::Round([double]$_.CPU,1) } })
  count = @($procs).Count
}
# мгновенная загрузка по процессам (1 сек)
Step 'Нагрузка по процессам (замер 1 с)'
# счётчики через CIM (не зависят от языка Windows)
try {
  $null = Get-CimInstance Win32_PerfFormattedData_PerfProc_Process; Start-Sleep -Seconds 1
  $n = [Environment]::ProcessorCount
  $r.topProcesses.liveCpu = @(Get-CimInstance Win32_PerfFormattedData_PerfProc_Process | Where-Object { $_.Name -notin '_Total','Idle' } | Sort-Object PercentProcessorTime -Descending | Select-Object -First 10 | ForEach-Object { [ordered]@{ name=$_.Name; cpuPct=[math]::Round($_.PercentProcessorTime/$n,1) } })
} catch {}
try {
  $pi = Get-CimInstance Win32_PerfFormattedData_Counters_ProcessorInformation -Filter "Name='_Total'"
  $r.cpuPerf = [ordered]@{ performancePct=$pi.PercentProcessorPerformance; utilityPct=$pi.PercentProcessorUtility; timePct=$pi.PercentProcessorTime }
} catch {}
Step 'Питание, установленное ПО, экран, термозоны'
function PQ($sub, $set) { try { $q = powercfg /query SCHEME_CURRENT $sub $set | Out-String; $h = @([regex]::Matches($q, '0x[0-9a-fA-F]{8}') | ForEach-Object { [Convert]::ToInt32($_.Value, 16) }); if ($h.Count -ge 2) { [ordered]@{ ac = $h[$h.Count - 2]; dc = $h[$h.Count - 1] } } } catch { $null } }
$r.powerSettings = [ordered]@{
  overlayAc = (Reg 'HKLM:\SYSTEM\CurrentControlSet\Control\Power\User\PowerSchemes' 'ActiveOverlayAcPowerScheme')
  overlayDc = (Reg 'HKLM:\SYSTEM\CurrentControlSet\Control\Power\User\PowerSchemes' 'ActiveOverlayDcPowerScheme')
  boostMode = (PQ 'SUB_PROCESSOR' 'PERFBOOSTMODE'); epp = (PQ 'SUB_PROCESSOR' 'PERFEPP'); maxState = (PQ 'SUB_PROCESSOR' 'PROCTHROTTLEMAX')
  minState = (PQ 'SUB_PROCESSOR' 'PROCTHROTTLEMIN'); coolingPolicy = (PQ 'SUB_PROCESSOR' 'SYSCOOLPOL'); aspm = (PQ 'SUB_PCIEXPRESS' 'ASPM')
}
$r.installedApps = @(Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*','HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*','HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*' -ErrorAction SilentlyContinue |
  Where-Object { $_.DisplayName } | ForEach-Object { ("$($_.DisplayName) $($_.DisplayVersion)").Trim() } | Sort-Object -Unique)
$r.defenderExclusionPaths = @((Get-MpPreference).ExclusionPath | Where-Object { $_ })
$r.screens = @([System.Windows.Forms.Screen]::AllScreens | ForEach-Object { [ordered]@{ primary = $_.Primary; width = $_.Bounds.Width; height = $_.Bounds.Height; bpp = $_.BitsPerPixel } })
$r.thermalZones = @(Get-CimInstance Win32_PerfFormattedData_Counters_ThermalZoneInformation | ForEach-Object { [ordered]@{ name = $_.Name; tempC = [math]::Round($_.Temperature - 273.15, 1); passiveLimitPct = $_.PercentPassiveLimit; throttleReasons = $_.ThrottleReasons } })
try { $pi2 = Get-CimInstance Win32_PerfFormattedData_Counters_ProcessorInformation -Filter "Name='_Total'"; $r.cpuPerf.performanceLimitPct = $pi2.PercentPerformanceLimit; $r.cpuPerf.frequencyMHz = $pi2.ProcessorFrequency } catch {}
$r.collectedAt = (Get-Date).ToString('s')
"##JSON|" + ($r | ConvertTo-Json -Depth 6 -Compress)
