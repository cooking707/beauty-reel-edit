# Reel edit kit - one-shot setup for Windows.
# Run:  powershell -NoProfile -ExecutionPolicy Bypass -File C:\reel\beauty-reel-edit\setup\setup.ps1
# Safe to run again: every step skips work that is already done.
# This file is ASCII only on purpose (Windows PowerShell 5.1 misreads non-ASCII scripts).

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$Root   = 'C:\reel'
$Kit    = Split-Path -Parent $PSScriptRoot
$ZipId  = '1-4dl7tDyuKYsp23Yx4qTFQYF5qdFD34-'
$ZipUrl = "https://drive.usercontent.google.com/download?id=$ZipId&export=download&confirm=t"

function Step($m) { Write-Host ""; Write-Host "=== $m ===" }
function Refresh-Path {
  $env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' + [Environment]::GetEnvironmentVariable('Path', 'User')
}
# Run an external program without letting its stderr warnings stop the script; judge by exit code only.
function Native([scriptblock]$Block, [string]$What, [switch]$NoThrow) {
  $old = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
  try { & $Block; $code = $LASTEXITCODE } finally { $ErrorActionPreference = $old }
  if (-not $NoThrow -and $code -ne 0) { throw "$What failed (exit $code)" }
}

# The auto-edit folder has a Korean name; find it by its contents instead of typing the name.
$Auto = (Get-ChildItem -Path $Kit -Directory | Where-Object { Test-Path (Join-Path $_.FullName 'pipeline\make.py') } | Select-Object -First 1).FullName
if (-not $Auto) { throw "auto-edit folder (with pipeline\make.py) not found under $Kit" }

Step '1/7 folders'
New-Item -ItemType Directory -Force -Path $Root, (Join-Path $Root 'jobs') | Out-Null
Write-Host "kit: $Kit"

Step '2/7 Python 3.11 and FFmpeg'
function Find-Python {
  $cands = @(
    (Join-Path $env:LOCALAPPDATA 'Programs\Python\Python311\python.exe'),
    'C:\Program Files\Python311\python.exe'
  )
  foreach ($c in $cands) { if (Test-Path $c) { return $c } }
  if (Get-Command py -ErrorAction SilentlyContinue) {
    $old = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
    $p = & py -3.11 -c "import sys; print(sys.executable)" 2>$null; $code = $LASTEXITCODE
    $ErrorActionPreference = $old
    if ($code -eq 0 -and $p) { return ([string]$p).Trim() }
  }
  return $null
}
$Py = Find-Python
if (-not $Py) {
  Write-Host 'installing Python 3.11 ...'
  Native { winget install -e --id Python.Python.3.11 --scope user --silent --accept-package-agreements --accept-source-agreements } 'winget python' -NoThrow
  Refresh-Path
  $Py = Find-Python
  if (-not $Py) { throw 'Python 3.11 install did not finish. Install it from python.org (3.11, tick "Add to PATH") and run again.' }
}
Write-Host "python: $Py"
if (-not (Get-Command ffmpeg -ErrorAction SilentlyContinue)) {
  Write-Host 'installing FFmpeg ...'
  Native { winget install -e --id Gyan.FFmpeg --silent --accept-package-agreements --accept-source-agreements } 'winget ffmpeg' -NoThrow
  Refresh-Path
  if (-not (Get-Command ffmpeg -ErrorAction SilentlyContinue)) { throw 'ffmpeg not on PATH yet. Close and reopen the terminal, then run again.' }
}
Write-Host ('ffmpeg: ' + (Get-Command ffmpeg).Source)

Step '3/7 sound effects and fonts (download)'
$sfxDir  = Join-Path $Root 'sfx'
$fontDir = Join-Path $Root 'fonts'
$haveSfx = (Test-Path $sfxDir) -and ((Get-ChildItem $sfxDir -Recurse -File | Measure-Object).Count -ge 140)
if (-not $haveSfx) {
  $zip = Join-Path $env:TEMP 'reel_materials.zip'
  Write-Host 'downloading materials (about 110 MB) ...'
  Invoke-WebRequest -Uri $ZipUrl -OutFile $zip -UseBasicParsing
  if ((Get-Item $zip).Length -lt 100MB) { throw 'materials download looks incomplete (Google Drive may have blocked it). Open the Drive link from Discord, download the materials zip by hand, unzip it into C:\reel (sfx and fonts folders) and run again.' }
  Expand-Archive -Path $zip -DestinationPath $Root -Force
  Remove-Item $zip -Force
}
Write-Host ('sfx files: ' + (Get-ChildItem $sfxDir -Recurse -File | Measure-Object).Count)

Step '4/7 install fonts (current user)'
$userFonts = Join-Path $env:LOCALAPPDATA 'Microsoft\Windows\Fonts'
New-Item -ItemType Directory -Force -Path $userFonts | Out-Null
$reg = 'HKCU:\Software\Microsoft\Windows NT\CurrentVersion\Fonts'
if (-not (Test-Path $reg)) { New-Item -Path $reg -Force | Out-Null }
foreach ($f in Get-ChildItem $fontDir -File | Where-Object { $_.Extension -match '^\.(ttf|otf)$' }) {
  $dst = Join-Path $userFonts $f.Name
  if (-not (Test-Path $dst)) { Copy-Item $f.FullName $dst -Force }
  $kind = if ($f.Extension -match 'otf') { '(OpenType)' } else { '(TrueType)' }
  New-ItemProperty -Path $reg -Name ($f.BaseName + ' ' + $kind) -Value $dst -PropertyType String -Force | Out-Null
  Write-Host "font: $($f.Name)"
}

Step '5/7 python packages (large download, can take a while)'
$venv = Join-Path $Auto '.venv'
$VPy  = Join-Path $venv 'Scripts\python.exe'
if (-not (Test-Path $VPy)) { Native { & $Py -m venv $venv } 'venv' }
[Environment]::SetEnvironmentVariable('PYTHONUTF8', '1', 'User')
$env:PYTHONUTF8 = '1'
Native { & $VPy -m pip install --upgrade pip --quiet } 'pip upgrade'
Native { & $VPy -m pip install -r (Join-Path $Auto 'requirements.txt') } 'pip install'

Step '6/7 settings (config.json)'
$capcut = Join-Path $env:LOCALAPPDATA 'CapCut\User Data\Projects\com.lveditor.draft'
if (-not (Test-Path $capcut)) { Write-Host "WARNING: CapCut draft folder not found at $capcut . Ask the user for CapCut > Settings > Draft location and fix capcut_projects_dir in config.json." }
$cfg = [ordered]@{
  sfx_dir             = 'C:/reel/sfx'
  font_dir            = 'C:/reel/fonts'
  capcut_projects_dir = '%LOCALAPPDATA%/CapCut/User Data/Projects/com.lveditor.draft'
  jobs_dir            = 'C:/reel/jobs'
  whisper_model       = 'large-v3'
  asr                 = 'auto'
}
$cfgPath = Join-Path $Auto 'config.json'
if (-not (Test-Path $cfgPath)) {
  [IO.File]::WriteAllText($cfgPath, ($cfg | ConvertTo-Json), (New-Object Text.UTF8Encoding $false))
}
Write-Host "config: $cfgPath"

Step '7/7 models (download) and check'
Native { & $VPy (Join-Path $PSScriptRoot 'prefetch.py') } 'prefetch'

$skill = Join-Path $env:USERPROFILE '.claude\skills\reel-edit'
New-Item -ItemType Directory -Force -Path $skill | Out-Null
Copy-Item (Join-Path $PSScriptRoot 'reel-edit\SKILL.md') (Join-Path $skill 'SKILL.md') -Force
Write-Host "skill: $skill"

Write-Host ''
Write-Host 'SETUP_DONE'
