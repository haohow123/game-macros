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

# 寫 log 失敗不能影響發送結果，也不能讓腳本中途中止。
function Write-SafeLog([string]$Message) {
    try { Write-ReminderLog -Path $LogPath -Message $Message } catch { }
}

$url = $null
try {
    if ($Test) {
        $message = '【測試】reminders 連線正常'
    } elseif ($Group -and $Name) {
        $message = Format-ReminderMessage -Group $Group -Name $Name
    } else {
        Write-SafeLog 'ERROR 需要 -Group 和 -Name，或 -Test'
        exit 1
    }

    $url = (Read-DotEnv -Path $EnvPath)['DISCORD_WEBHOOK_URL']
    if ([string]::IsNullOrWhiteSpace($url)) {
        Write-SafeLog 'ERROR 找不到 DISCORD_WEBHOOK_URL（.env）'
        exit 1
    }

    [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
    $body = New-DiscordPayload -Content $message
    $maxAttempts = 3
    $sent = $false
    for ($attempt = 1; $attempt -le $maxAttempts -and -not $sent; $attempt++) {
        try {
            Invoke-RestMethod -Uri $url -Method Post -ContentType 'application/json; charset=utf-8' -Body $body -UseBasicParsing -TimeoutSec 30 | Out-Null
            $sent = $true
        } catch {
            # 錯誤訊息可能含網址，先遮掉再寫 log
            $err = $_.Exception.Message.Replace($url, '<webhook>')
            Write-SafeLog "ERROR 發送失敗（第 $attempt 次）：$message：$err"
            if ($attempt -lt $maxAttempts) { Start-Sleep -Seconds 10 }
        }
    }
    if ($sent) {
        Write-SafeLog "OK $message"
        exit 0
    }
    exit 1
} catch {
    $err = $_.Exception.Message
    if ($url) { $err = $err.Replace($url, '<webhook>') }
    Write-SafeLog "ERROR 未預期的錯誤：$err"
    exit 1
}
