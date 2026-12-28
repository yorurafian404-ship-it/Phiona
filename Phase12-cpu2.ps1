$ports = 8000, 8004
foreach ($p in $ports) {
  $c = Get-NetTCPConnection -State Listen -LocalPort $p -ErrorAction SilentlyContinue | Select-Object -First 1
  if ($c) { Write-Output ("port $p pid " + $c.OwningProcess) }
}
$procs = Get-Process | Where-Object { $_.ProcessName -match 'python|ollama|phiona' } | Select-Object Id, ProcessName, CPU, WorkingSet64
$procs | Format-Table -AutoSize | Out-String
$before = @{}; foreach ($p in $procs) { $before[$p.Id] = $p.CPU }
Start-Sleep -Seconds 3
$after = Get-Process | Where-Object { $before.ContainsKey($_.Id) } | Select-Object Id, ProcessName, CPU
foreach ($p in $after) {
  $d = $p.CPU - $before[$p.Id]
  Write-Output ($p.ProcessName + " " + $p.Id + " cpu% " + [math]::Round($d / 3 * 100, 1))
}
