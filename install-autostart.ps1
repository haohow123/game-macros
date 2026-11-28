# Create a shortcut in the Windows Startup folder that runs the watcher hidden at logon.
# Remove it with uninstall-autostart.ps1 (or delete the shortcut from shell:startup).
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$pyw = Join-Path (Split-Path (Get-Command python).Source) 'pythonw.exe'
$lnk = Join-Path ([Environment]::GetFolderPath('Startup')) 'maple-watcher.lnk'

$s = (New-Object -ComObject WScript.Shell).CreateShortcut($lnk)
$s.TargetPath = $pyw
$s.Arguments = '"' + (Join-Path $here 'watcher.py') + '"'
$s.WorkingDirectory = $here
$s.Description = 'MapleStory chat watcher'
$s.Save()
Write-Host "Created $lnk"
