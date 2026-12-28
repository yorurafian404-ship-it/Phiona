$env:WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS = "--remote-debugging-port=9334"
Start-Process -FilePath "C:\Phiona\OpenJarvis-desktop-v1.0.2\frontend\src-tauri\target\release\phiona-desktop.exe" -WorkingDirectory "C:\Phiona\OpenJarvis-desktop-v1.0.2\frontend\src-tauri\target\release"
for ($i = 0; $i -lt 20; $i++) {
  Start-Sleep -Seconds 2
  try {
    $r = Invoke-WebRequest -UseBasicParsing -Uri "http://127.0.0.1:9334/json/list" -TimeoutSec 3
    if ($r.Content -match "tauri.localhost") { Write-Output "CDP ready"; Write-Output $r.Content; break }
  } catch { }
}
Get-Process phiona-desktop -ErrorAction SilentlyContinue | Select-Object Id, ProcessName, StartTime | Format-Table -AutoSize | Out-String
