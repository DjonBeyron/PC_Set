$ErrorActionPreference = 'Stop'
$bk = $env:PCSET_BACKUP_DIR
$out = (powercfg /getactivescheme) | Out-String
if ($out -match '([0-9a-fA-F]{8}-(?:[0-9a-fA-F]{4}-){3}[0-9a-fA-F]{12})') { $cur = $Matches[1] } else { throw 'не удалось определить активную схему' }
Set-Content -Path (Join-Path $bk 'previous_scheme.txt') -Value $cur -Encoding ASCII
Write-Output "Прежняя схема: $cur"
$ultimate = 'e9a42b02-d5df-448d-aa00-03f14749eb61'
$high     = '8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c'
$list = powercfg /list
if ($list -notmatch $ultimate) { powercfg /duplicatescheme $ultimate | Out-Null }
$list = powercfg /list
if ($list -match $ultimate) { $target = $ultimate } else { $target = $high }
powercfg /setactive $target
Write-Output "Активирована схема: $target"
