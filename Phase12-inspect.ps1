Get-CimInstance Win32_Process | Where-Object { $_.Name -match 'python|Phiona|jarvis|msedgewebview|node' } |
  Select-Object ProcessId, ParentProcessId, Name, CommandLine |
  Format-List | Out-String -Width 500
Write-Output '--- phiona exes ---'
$paths = @(
  "$env:LOCALAPPDATA\Programs\Phiona",
  "$env:LOCALAPPDATA\Programs\phiona",
  "$env:ProgramFiles\Phiona",
  "C:\Phiona\OpenJarvis-desktop-v1.0.2\frontend\src-tauri\target\release",
  "C:\Phiona\OpenJarvis-desktop-v1.0.2\frontend\src-tauri\target\debug",
  "$env:LOCALAPPDATA\phiona"
)
foreach ($p in $paths) {
  if (Test-Path $p) {
    Write-Output "== $p"
    Get-ChildItem $p -Filter *.exe -ErrorAction SilentlyContinue | Select-Object Name, Length, LastWriteTime | Format-Table -AutoSize | Out-String
    Get-ChildItem $p -Filter *.exe -Recurse -Depth 2 -ErrorAction SilentlyContinue | Select-Object FullName, Length, LastWriteTime | Format-Table -AutoSize | Out-String -Width 300
  }
}
Write-Output '--- start menu shortcuts ---'
Get-ChildItem "$env:APPDATA\Microsoft\Windows\Start Menu\Programs","$env:ProgramData\Microsoft\Windows\Start Menu\Programs","$env:USERPROFILE\Desktop" -Filter *hiona* -Recurse -ErrorAction SilentlyContinue | Select-Object FullName | Format-Table -AutoSize | Out-String -Width 300
