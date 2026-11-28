# update.ps1 — ручное обновление PC SET. Без параметра пробует main, затем ветку разработки.
param([string]$Branch = '')
$ErrorActionPreference = 'Stop'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$root = Split-Path -Parent $PSScriptRoot
$list = if ($Branch) { @($Branch) } else { @('main', 'claude/gifted-allen-enz9ef') }
$z = Join-Path $env:TEMP 'pcset_upd.zip'; $d = Join-Path $env:TEMP 'pcset_upd'
$ok = $null
foreach ($b in $list) {
  try {
    Write-Host "Пробую ветку $b ..."
    Invoke-WebRequest -UseBasicParsing "https://codeload.github.com/DjonBeyron/PC_Set/zip/refs/heads/$b" -OutFile $z
    $ok = $b; break
  } catch { Write-Host "  недоступна: $($_.Exception.Message)" }
}
if (-not $ok) { throw 'Не удалось скачать ни одну ветку (проверьте интернет / доступ к github.com)' }
if (Test-Path $d) { Remove-Item $d -Recurse -Force }
Expand-Archive -Force $z $d
$src = (Get-ChildItem $d | Select-Object -First 1).FullName
Get-ChildItem $src | Where-Object { $_.Name -notin 'data', 'runtime', 'reports', '.git' } | ForEach-Object { Copy-Item $_.FullName -Destination $root -Recurse -Force }
foreach ($sub in 'pcset', 'ui', 'scripts', 'bench') {   # убрать файлы, которых нет в новой версии
  $t = Join-Path $root $sub; $s2 = Join-Path $src $sub
  if (Test-Path $t) { Get-ChildItem $t -Recurse -File | Where-Object { $_.FullName -notmatch '__pycache__' } | ForEach-Object {
      $rel = $_.FullName.Substring($t.Length); if (-not (Test-Path (Join-Path $s2 $rel))) { Remove-Item $_.FullName -Force; Write-Host "удалён устаревший: $sub$rel" } } }
}
Write-Host "Готово. Ветка: $ok"
