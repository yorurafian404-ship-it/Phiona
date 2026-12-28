$c1 = Get-Process | Select-Object Id, ProcessName, CPU
Start-Sleep -Seconds 3
$c2 = Get-Process | Select-Object Id, ProcessName, CPU
$rows = foreach ($p in $c2) {
  $a = ($c1 | Where-Object { $_.Id -eq $p.Id } | Select-Object -First 1).CPU
  $a = if ($a -eq $null) { 0 } else { $a }
  [pscustomobject]@{ Name = $p.ProcessName; Id = $p.Id; Pct = [math]::Round((($p.CPU - $a) / 3 / $env:NUMBER_OF_PROCESSORS) * 100, 1) }
}
$rows | Sort-Object Pct -Descending | Select-Object -First 10 | Format-Table -AutoSize | Out-String
Write-Output ("logical CPUs: " + $env:NUMBER_OF_PROCESSORS)
