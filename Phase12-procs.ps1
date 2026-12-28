Get-Process | Where-Object { $_.ProcessName -match 'phiona|jarvis|python|node|ollama|WebView|msedgewebview' } |
  Select-Object Id, ProcessName, StartTime, Path |
  Sort-Object ProcessName | Format-Table -AutoSize | Out-String -Width 400
Write-Output '--- ports ---'
Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue |
  Where-Object { $_.LocalPort -in 8000,8001,5173,11434,9333 } |
  Select-Object LocalAddress, LocalPort, OwningProcess | Format-Table -AutoSize | Out-String -Width 200
