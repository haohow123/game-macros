# 依 reminders.json 在工作排程器建立提醒排程（會先清掉資料夾裡舊的排程）。
# 此檔含中文，必須存成 UTF-8 with BOM。
param(
    [string]$ConfigPath = (Join-Path $PSScriptRoot 'reminders.json'),
    [switch]$DryRun,
    [string]$TaskFolder = '\game-macros-reminders\',
    [string]$EnvPath = (Join-Path $PSScriptRoot '.env'),
    [string]$LogPath = (Join-Path $PSScriptRoot 'reminders.log')
)

. (Join-Path $PSScriptRoot 'lib.ps1')

$folderName = $TaskFolder.Trim('\')
if ([string]::IsNullOrWhiteSpace($folderName)) {
    Write-Host '錯誤：TaskFolder 不能是根目錄。沒有更動任何排程。'
    exit 1
}

# 1. 讀檔與驗證
try {
    $config = Read-ReminderConfig -Path $ConfigPath
} catch {
    Write-Host $_.Exception.Message
    Write-Host '沒有更動任何排程。'
    exit 1
}
$errors = @(Test-ReminderConfig -Config $config)
if ($errors.Count -gt 0) {
    foreach ($e in $errors) { Write-Host $e }
    Write-Host '沒有更動任何排程。'
    exit 1
}
$reminders = @($config.reminders)

# 2. 檢查 webhook
if (-not $DryRun) {
    try {
        $url = (Read-DotEnv -Path $EnvPath)['DISCORD_WEBHOOK_URL']
    } catch {
        Write-Host "無法讀取 .env：$($_.Exception.Message)"
        Write-Host '沒有更動任何排程。'
        exit 1
    }
    if ([string]::IsNullOrWhiteSpace($url)) {
        Write-Host "在 $EnvPath 找不到 DISCORD_WEBHOOK_URL，請先建立 .env（見 .env.example）。"
        Write-Host '沒有更動任何排程。'
        exit 1
    }
}

# 3. DryRun
if ($DryRun) {
    for ($i = 0; $i -lt $reminders.Count; $i++) {
        $r = $reminders[$i]
        Write-Host ('{0}  {1}' -f (Get-ReminderTaskName -Index ($i + 1) -Reminder $r), (Format-ReminderSchedule -Reminder $r))
    }
    exit 0
}

# 4. 先把所有排程名稱和 XML 都建好並確認能解析（此時還沒刪任何東西）
try {
    $userId = "$env:USERDOMAIN\$env:USERNAME"
    $sendScript = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot 'send.ps1')).Path
    $xmlArgs = @{}
    if ($PSBoundParameters.ContainsKey('EnvPath')) { $xmlArgs.EnvPath = $EnvPath }
    if ($PSBoundParameters.ContainsKey('LogPath')) { $xmlArgs.LogPath = $LogPath }

    $names = @()
    $xmls = @()
    for ($i = 0; $i -lt $reminders.Count; $i++) {
        $r = $reminders[$i]
        $names += Get-ReminderTaskName -Index ($i + 1) -Reminder $r
        $xml = New-ReminderTaskXml -Reminder $r -SendScript $sendScript -UserId $userId @xmlArgs
        [xml]$xml | Out-Null
        $xmls += $xml
    }
} catch {
    Write-Host "安裝失敗：$($_.Exception.Message)"
    Write-Host '沒有更動任何排程。'
    exit 1
}

# 5. 清掉舊排程，再依序建立
$oldRemoved = $false
try {
    $svc = New-Object -ComObject Schedule.Service
    $svc.Connect()
    try {
        $folder = $svc.GetFolder('\').GetFolder($folderName)
        foreach ($t in @($folder.GetTasks(1))) { $folder.DeleteTask($t.Name, 0); $oldRemoved = $true }
    } catch [System.IO.FileNotFoundException] {
        # 資料夾還不存在，Register-ScheduledTask 會建立
    }

    for ($i = 0; $i -lt $names.Count; $i++) {
        $oldRemoved = $true
        Register-ScheduledTask -TaskPath $TaskFolder -TaskName $names[$i] -Xml $xmls[$i] -ErrorAction Stop | Out-Null
    }
} catch {
    Write-Host "安裝失敗：$($_.Exception.Message)"
    if ($oldRemoved) { Write-Host '舊的排程可能已被清掉，請修正問題後重新執行 install.ps1。' }
    exit 1
}

if ($names.Count -eq 0) {
    Write-Host '沒有提醒，已清空排程。'
    exit 0
}

# 6. 顯示結果
foreach ($n in $names) {
    $info = Get-ScheduledTaskInfo -TaskPath $TaskFolder -TaskName $n
    Write-Host ('{0}  下次執行：{1}' -f $n, $info.NextRunTime)
}
exit 0
