# Remove the auto-start shortcut and stop any running background watcher.
$lnk = Join-Path ([Environment]::GetFolderPath('Startup')) 'maple-watcher.lnk'
if (Test-Path $lnk) { Remove-Item $lnk; Write-Host "Removed $lnk" } else { Write-Host "No shortcut found" }
Get-CimInstance Win32_Process -Filter "Name='pythonw.exe'" |
    Where-Object { $_.CommandLine -like '*watcher.py*' } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force; Write-Host "Stopped PID $($_.ProcessId)" }
