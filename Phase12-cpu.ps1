Get-Process python -ErrorAction SilentlyContinue | Select-Object Id, CPU, WorkingSet64, Threads | ForEach-Object {
  [pscustomobject]@{ Id = $_.Id; CPU = [math]::Round($_.CPU, 1); RAM_MB = [math]::Round($_.WorkingSet64 / 1MB); Threads = $_.Threads.Count }
} | Format-Table -AutoSize | Out-String
$a = Get-Process python -ErrorAction SilentlyContinue | Select-Object Id, CPU
Start-Sleep -Seconds 3
$b = Get-Process python -ErrorAction SilentlyContinue | Select-Object Id, CPU
foreach ($p in $b) {
  $old = ($a | Where-Object { $_.Id -eq $p.Id } | Select-Object -First 1).CPU
  if ($old -eq $null) { $old = 0 }
  Write-Output ("pid " + $p.Id + " cpu-ish pct over 3s: " + [math]::Round((($p.CPU - $old) / 3) * 100, 1))
}
