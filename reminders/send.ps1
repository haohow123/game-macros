# 發送一則提醒到 Discord webhook。由排程在隱藏視窗執行，所有結果都寫進 log。
# 此檔含中文，必須存成 UTF-8 with BOM。
param(
    [string]$Group,
    [string]$Name,
    [switch]$Test,
    [string]$EnvPath = (Join-Path $PSScriptRoot '.env'),
    [string]$LogPath = (Join-Path $PSScriptRoot 'reminders.log')
)

. (Join-Path $PSScriptRoot 'lib.ps1')

if ($Test) {
    $message = '【測試】reminders 連線正常'
} elseif ($Group -and $Name) {
    $message = Format-ReminderMessage -Group $Group -Name $Name
} else {
    Write-ReminderLog -Path $LogPath -Message 'ERROR 需要 -Group 和 -Name，或 -Test'
    exit 1
}

$url = (Read-DotEnv -Path $EnvPath)['DISCORD_WEBHOOK_URL']
if ([string]::IsNullOrWhiteSpace($url)) {
    Write-ReminderLog -Path $LogPath -Message 'ERROR 找不到 DISCORD_WEBHOOK_URL（.env）'
    exit 1
}

$body = New-DiscordPayload -Content $message
$maxAttempts = 3
for ($attempt = 1; $attempt -le $maxAttempts; $attempt++) {
    try {
        Invoke-RestMethod -Uri $url -Method Post -ContentType 'application/json; charset=utf-8' -Body $body -UseBasicParsing | Out-Null
        Write-ReminderLog -Path $LogPath -Message "OK $message"
        exit 0
    } catch {
        # 錯誤訊息可能含網址，先遮掉再寫 log
        $err = $_.Exception.Message.Replace($url, '<webhook>')
        Write-ReminderLog -Path $LogPath -Message "ERROR 發送失敗（第 $attempt 次）：$message：$err"
        if ($attempt -lt $maxAttempts) { Start-Sleep -Seconds 10 }
    }
}
exit 1
