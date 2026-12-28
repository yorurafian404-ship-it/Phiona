$ErrorActionPreference = 'Stop'
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$src = 'C:\Phiona\OpenJarvis-desktop-v1.0.2'
$backup = "C:\Phiona\Phase16-Backup-$stamp"
$project = Join-Path $backup 'project'
$release = Join-Path $backup 'release'
$userdata = Join-Path $backup 'user-data'
New-Item -ItemType Directory -Force -Path $project, $release, $userdata | Out-Null

# Full source and build tree, excluding reproducible heavy caches.
$excludeDirs = @(
  (Join-Path $src '.venv'),
  (Join-Path $src 'frontend\node_modules'),
  (Join-Path $src 'frontend\src-tauri\target'),
  (Join-Path $src '.pytest_cache')
)
$roboArgs = @($src, $project, '/E', '/COPY:DAT', '/R:2', '/W:1', '/NP', '/NFL', '/NDL', '/NJH', '/NJS', '/XD') + $excludeDirs + @('/LOG:' + (Join-Path $backup 'robocopy-project.log'))
& robocopy @roboArgs | Out-Null
$roboExit = $LASTEXITCODE
if ($roboExit -ge 8) { throw "robocopy project failed with exit $roboExit" }

# Release exe is excluded with target/, so copy it explicitly.
Copy-Item (Join-Path $src 'frontend\src-tauri\target\release\phiona-desktop.exe') (Join-Path $release 'phiona-desktop.exe') -Force

# App settings, conversations and voice settings live in WebView2 local storage.
$localStorage = 'C:\Users\Hp\AppData\Local\com.phiona.desktop\EBWebView\Default\Local Storage'
if (Test-Path $localStorage) {
  $dest = Join-Path $userdata 'com.phiona.desktop\EBWebView\Default\Local Storage'
  New-Item -ItemType Directory -Force -Path $dest | Out-Null
  Copy-Item (Join-Path $localStorage '*') $dest -Recurse -Force
} else {
  Write-Output 'WARN: WebView local storage path not found'
}

# Reference baseline files from Phase 15.
$refDir = Join-Path $backup 'reference'
New-Item -ItemType Directory -Force -Path $refDir | Out-Null
foreach ($f in @('Phase15-bench-results.json','Phase15-smoke.py','Phase15-accept.py','Phase15-probe.py')) {
  $p = Join-Path 'C:\Phiona' $f
  if (Test-Path $p) { Copy-Item $p (Join-Path $refDir $f) -Force }
}

# Manifest and metadata.
$files = Get-ChildItem $backup -Recurse -File -Force | Where-Object { $_.Name -ne 'manifest-sha256.txt' -and $_.Name -ne 'backup-info.json' }
$lines = foreach ($f in $files) {
  $rel = $f.FullName.Substring($backup.Length + 1)
  $hash = (Get-FileHash $f.FullName -Algorithm SHA256).Hash
  "$hash  $rel"
}
$lines | Set-Content (Join-Path $backup 'manifest-sha256.txt') -Encoding UTF8
$totalMB = [math]::Round((($files | Measure-Object Length -Sum).Sum) / 1MB, 2)
$info = [ordered]@{
  created = (Get-Date).ToString('o')
  source = $src
  backup = $backup
  file_count = $files.Count
  total_mb = $totalMB
  robocopy_exit = $roboExit
  app_running_at_backup = [bool](Get-Process phiona-desktop -ErrorAction SilentlyContinue)
  webview_runtime = (Get-ItemProperty 'HKLM:\SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}' -ErrorAction SilentlyContinue).pv
  excluded = @('.venv', 'frontend\node_modules', 'frontend\src-tauri\target', '.pytest_cache')
  exe_sha256 = (Get-FileHash (Join-Path $release 'phiona-desktop.exe') -Algorithm SHA256).Hash
}
$info | ConvertTo-Json -Depth 4 | Set-Content (Join-Path $backup 'backup-info.json') -Encoding UTF8
Write-Output "BACKUP=$backup"
Write-Output "FILES=$($files.Count) SIZE_MB=$totalMB ROBOCOPY=$roboExit"
