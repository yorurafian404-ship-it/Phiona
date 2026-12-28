wevtutil qe Application "/q:*[System[(Level=2)]]" /c:8 /rd:true /f:text | Select-String -Pattern "phiona|webview|Faulting|Description" -Context 0,2 | Select-Object -First 40 | Out-String -Width 300
