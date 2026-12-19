# Импорт скачанных модов на сайт.
# Ищет в папке «Загрузки» архивы, имена которых совпадают с файлами из каталога (имена берутся с сайтов-источников),
# копирует их в files\<id-мода>\, проверяет Защитником Windows и обновляет js\local-files.js.
# После этого кнопка «Скачать» на сайте отдаёт файл прямо с сайта.
#
#   powershell -ExecutionPolicy Bypass -File tools\import-downloads.ps1            # один раз
#   powershell -ExecutionPolicy Bypass -File tools\import-downloads.ps1 -Watch     # следить за «Загрузками», пока окно открыто
#   powershell -ExecutionPolicy Bypass -File tools\import-downloads.ps1 -From D:\mods
param(
  [string]$From = (Join-Path $env:USERPROFILE "Downloads"),
  [switch]$Watch,
  [switch]$NoScan
)
$ErrorActionPreference = "Stop"
$root  = Split-Path -Parent $PSScriptRoot
$files = Join-Path $root "files"
$out   = Join-Path $root "js\local-files.js"
if (-not (Test-Path $files)) { New-Item -ItemType Directory -Path $files | Out-Null }

# --- имя файла -> id мода (из data\catalog-full.json)
function Get-NameMap {
  $json = [IO.File]::ReadAllText((Join-Path $root "data\catalog-full.json"), [Text.Encoding]::UTF8)
  $map = @{}
  foreach ($m in ($json | ConvertFrom-Json)) {
    $gh = @(); if ($m.gh -and $m.gh.assets) { $gh = @($m.gh.assets) }
    foreach ($f in @($m.files) + @($m.filesRu) + $gh) {
      if ($f -and $f.name) {
        $k = $f.name.ToLower()
        if (-not $map.ContainsKey($k)) { $map[$k] = $m.id }
        # запасной ключ: метка времени и номер из имени файла libertycity / vgtimes (…_1797638405_142321.zip)
        if ($k -match '_(\d{9,})_(\d+)\.[a-z0-9]+$') { $sk = "#" + $matches[1] + "_" + $matches[2]; if (-not $map.ContainsKey($sk)) { $map[$sk] = $m.id } }
      }
    }
  }
  return $map
}

# --- Cloudflare R2: собранный файл сразу уезжает туда, автосборка сайта его подхватит (tools\sync_r2_index.py)
$cfgPath = Join-Path $root "publish.json"
$cfg = if (Test-Path $cfgPath) { [IO.File]::ReadAllText($cfgPath, [Text.Encoding]::UTF8) | ConvertFrom-Json } else { $null }
$useR2 = $cfg -and $cfg.r2_public_url
$indexPath = Join-Path $root "data\r2-index.json"

function Send-R2([string]$id, [string]$file) {
  if (-not $useR2) { return }
  $name = Split-Path $file -Leaf
  Write-Host "    -> Cloudflare R2: $id/$name" -ForegroundColor DarkCyan
  & npx --yes wrangler@latest r2 object put "$($cfg.r2_bucket)/$id/$name" --file "$file" --content-type "application/octet-stream" --content-disposition "attachment; filename=""$name""" --remote | Out-Null
  if ($LASTEXITCODE -ne 0) { Write-Host "    ! не удалось выложить в R2 (выполни один раз: npx wrangler login)" -ForegroundColor Red; return }
  $index = @{}
  if (Test-Path $indexPath) { ([IO.File]::ReadAllText($indexPath) | ConvertFrom-Json).PSObject.Properties | ForEach-Object { $index[$_.Name] = @($_.Value) } }
  if (-not $index.ContainsKey($id)) { $index[$id] = @() }
  if ($index[$id] -notcontains $name) { $index[$id] = @($index[$id]) + $name }
  [IO.File]::WriteAllText($indexPath, ($index | ConvertTo-Json -Depth 3 -Compress), (New-Object Text.UTF8Encoding($false)))
  & npx --yes wrangler@latest r2 object put "$($cfg.r2_bucket)/index.json" --file "$indexPath" --content-type "application/json" --cache-control "no-cache" --remote | Out-Null
}

function Test-Defender([string]$path) {
  if ($NoScan) { return "не проверялся" }
  $mp = Join-Path $env:ProgramFiles "Windows Defender\MpCmdRun.exe"
  if (-not (Test-Path $mp)) { return "Защитник не найден" }
  & $mp -Scan -ScanType 3 -File $path -DisableRemediation | Out-Null
  switch ($LASTEXITCODE) { 0 { "чисто" } 2 { "НАЙДЕНА УГРОЗА" } default { "проверка не удалась ($LASTEXITCODE)" } }
}

function Update-LocalFiles {
  $map = [ordered]@{}
  Get-ChildItem $files -Directory | ForEach-Object {
    $id = $_.Name; $dir = $_.FullName
    $list = @(Get-ChildItem $dir -File -Recurse | Sort-Object LastWriteTime -Descending |
      ForEach-Object { "files/" + $id + "/" + ($_.FullName.Substring($dir.Length + 1) -replace '\\', '/') })
    if ($list.Count) { $map[$id] = $list }
  }
  $json = if ($map.Count) { $map | ConvertTo-Json -Depth 3 -Compress } else { "{}" }
  $text = "// Генерируется tools\import-downloads.ps1. Не редактируй руками.`nwindow.LOCAL_FILES = $json;`n"
  [IO.File]::WriteAllText($out, $text, (New-Object Text.UTF8Encoding($false)))
  return $map.Count
}

function Import-One([IO.FileInfo]$f, $names) {
  $clean = ($f.Name -replace ' \(\d+\)(?=\.[^.]+$)', '').ToLower()
  $id = $names[$clean]
  if (-not $id -and $clean -match '_(\d{9,})_(\d+)\.[a-z0-9]+$') { $id = $names["#" + $matches[1] + "_" + $matches[2]] }
  if (-not $id) { return $false }
  $destDir = Join-Path $files $id
  $dest = Join-Path $destDir ($f.Name -replace ' \(\d+\)(?=\.[^.]+$)', '')
  if ((Test-Path $dest) -and ((Get-Item $dest).Length -eq $f.Length)) { return $false }
  New-Item -ItemType Directory -Force -Path $destDir | Out-Null
  Copy-Item $f.FullName $dest -Force
  $vt = Test-Defender $dest
  $color = if ($vt -eq "НАЙДЕНА УГРОЗА") { "Red" } else { "Green" }
  Write-Host ("  + {0}  ->  files\{1}   [{2}]" -f $f.Name, $id, $vt) -ForegroundColor $color
  if ($vt -eq "НАЙДЕНА УГРОЗА") {
    Remove-Item $dest -Force
    Write-Host "    файл удалён с сайта, проверь его сам" -ForegroundColor Red
    return $false
  }
  Send-R2 $id $dest
  return $true
}

$names = Get-NameMap
Write-Host "Каталог: $($names.Count) файлов модов. Ищу в $From" -ForegroundColor Cyan
$n = 0
if (Test-Path $From) {
  Get-ChildItem $From -File -Recurse -ErrorAction SilentlyContinue | ForEach-Object { if (Import-One $_ $names) { $n++ } }
}
$mods = Update-LocalFiles
Write-Host "Новых файлов: $n. На сайте файлы у $mods мод(ов)." -ForegroundColor Green

if ($Watch) {
  Write-Host "Слежу за $From — качай моды кнопкой на сайте, они сами появятся. Ctrl+C — выход." -ForegroundColor Yellow
  $seen = @{}
  while ($true) {
    Start-Sleep -Seconds 3
    $new = 0
    Get-ChildItem $From -File -Recurse -Depth 2 -ErrorAction SilentlyContinue |
      Where-Object { $_.Extension -notin ".crdownload", ".part", ".tmp" -and -not $seen.ContainsKey($_.FullName + $_.Length) } |
      ForEach-Object {
        $seen[$_.FullName + $_.Length] = 1
        try { if (Import-One $_ $names) { $new++ } } catch { }
      }
    if ($new) { $mods = Update-LocalFiles; Write-Host "  обновлено: файлы у $mods мод(ов). Обнови страницу сайта." -ForegroundColor Green }
  }
}
