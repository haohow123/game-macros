# 提醒工具的純函式。只用 Windows PowerShell 5.1 內建功能。
# 此檔含中文，必須存成 UTF-8 with BOM。

function Read-ReminderConfig {
    param([Parameter(Mandatory)][string]$Path)
    if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) {
        throw "找不到設定檔：$Path"
    }
    $raw = Get-Content -LiteralPath $Path -Raw -Encoding UTF8
    try {
        return ($raw | ConvertFrom-Json)
    } catch {
        throw "設定檔不是有效的 JSON：$($_.Exception.Message)"
    }
}

function Test-ReminderConfig {
    param([Parameter(Mandatory)]$Config)
    $errors = New-Object System.Collections.Generic.List[string]

    if ($null -eq $Config -or $Config -isnot [psobject] -or -not ($Config.PSObject.Properties.Name -contains 'reminders')) {
        $errors.Add('設定檔：缺少 reminders 陣列')
        return $errors.ToArray()
    }
    $items = $Config.reminders
    if ($null -eq $items) { $items = @() }
    if ($items -isnot [array]) {
        $errors.Add('設定檔：reminders 必須是陣列')
        return $errors.ToArray()
    }

    $allowed = 'group', 'name', 'every', 'time', 'weekday', 'day'
    $weekdays = 'mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun'
    $forbidden = '[\\/:*?"<>|]'
    $seen = @{}

    for ($i = 0; $i -lt $items.Count; $i++) {
        $n = $i + 1
        $item = $items[$i]
        if ($null -eq $item -or $item -isnot [System.Management.Automation.PSCustomObject]) {
            $errors.Add("第 $n 項：必須是物件")
            continue
        }
        $props = @($item.PSObject.Properties.Name)

        foreach ($p in $props) {
            if ($allowed -notcontains $p) { $errors.Add("第 $n 項：$p 不是允許的欄位") }
        }

        foreach ($f in 'group', 'name') {
            if ($props -notcontains $f) {
                $errors.Add("第 $n 項：$f 必填")
            } elseif ($item.$f -isnot [string] -or [string]::IsNullOrWhiteSpace($item.$f)) {
                $errors.Add("第 $n 項：$f 必須是非空字串")
            } elseif ($item.$f -match $forbidden) {
                $errors.Add("第 $n 項：$f 不可包含 \ / : * ? `" < > |")
            } elseif ($item.$f -match '[\x00-\x1F]') {
                $errors.Add("第 $n 項：$f 不可包含控制字元（換行、tab 等）")
            } elseif ($item.$f.StartsWith('-')) {
                $errors.Add("第 $n 項：$f 不可以 - 開頭")
            }
        }

        $every = $null
        if ($props -notcontains 'every') {
            $errors.Add("第 $n 項：every 必填")
        } elseif ($item.every -isnot [string] -or @('day', 'week', 'month') -cnotcontains $item.every) {
            $errors.Add("第 $n 項：every 必須是 day、week 或 month")
        } else {
            $every = $item.every
        }

        if ($props -notcontains 'time') {
            $errors.Add("第 $n 項：time 必填")
        } elseif ($item.time -isnot [string] -or $item.time -cnotmatch '^([01]\d|2[0-3]):[0-5]\d\z') {
            $errors.Add("第 $n 項：time 格式必須是 HH:mm（24 小時制）")
        }

        if ($every -eq 'week') {
            if ($props -notcontains 'weekday') {
                $errors.Add("第 $n 項：weekday 必填（every=week）")
            } elseif ($item.weekday -isnot [string] -or $weekdays -cnotcontains $item.weekday) {
                $errors.Add("第 $n 項：weekday 必須是 mon tue wed thu fri sat sun 其中之一")
            }
        } elseif ($props -contains 'weekday' -and $every) {
            $errors.Add("第 $n 項：weekday 只能用在 every=week")
        }

        if ($every -eq 'month') {
            if ($props -notcontains 'day') {
                $errors.Add("第 $n 項：day 必填（every=month）")
            } else {
                $d = $item.day
                $isInt = ($d -is [int] -or $d -is [long])
                if (-not (($isInt -and $d -ge 1 -and $d -le 31) -or ($d -is [string] -and $d -ceq 'last'))) {
                    $errors.Add("第 $n 項：day 必須是 1 到 31 的整數或 `"last`"")
                }
            }
        } elseif ($props -contains 'day' -and $every) {
            $errors.Add("第 $n 項：day 只能用在 every=month")
        }

        if ($item.group -is [string] -and $item.name -is [string]) {
            $key = $item.group + [char]0 + $item.name
            if ($seen.ContainsKey($key)) {
                $errors.Add("第 $n 項：group 加 name 與第 $($seen[$key]) 項重複")
            } else {
                $seen[$key] = $n
            }
        }
    }
    return $errors.ToArray()
}

function Read-DotEnv {
    param([Parameter(Mandatory)][string]$Path)
    $result = @{}
    if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) { return $result }
    foreach ($line in (Get-Content -LiteralPath $Path -Encoding UTF8 -ErrorAction Stop)) {
        $t = $line.Trim()
        if ($t -eq '' -or $t.StartsWith('#')) { continue }
        $idx = $t.IndexOf('=')
        if ($idx -lt 1) { continue }
        $key = $t.Substring(0, $idx).Trim()
        $val = $t.Substring($idx + 1).Trim()
        if ($val.Length -ge 2 -and (($val[0] -eq '"' -and $val[-1] -eq '"') -or ($val[0] -eq "'" -and $val[-1] -eq "'"))) {
            $val = $val.Substring(1, $val.Length - 2).Trim()
        }
        $result[$key] = $val
    }
    return $result
}

function Format-ReminderMessage {
    param([Parameter(Mandatory)][string]$Group, [Parameter(Mandatory)][string]$Name)
    return "【$Group】$Name"
}

function Get-ReminderTaskName {
    param([Parameter(Mandatory)][int]$Index, [Parameter(Mandatory)]$Reminder)
    return ('{0:000} {1} {2}' -f $Index, $Reminder.group, $Reminder.name)
}

function Format-ReminderSchedule {
    param([Parameter(Mandatory)]$Reminder)
    switch ($Reminder.every) {
        'day' { return "每天 $($Reminder.time)" }
        'week' {
            $zh = @{ mon = '一'; tue = '二'; wed = '三'; thu = '四'; fri = '五'; sat = '六'; sun = '日' }
            return "每週$($zh[$Reminder.weekday]) $($Reminder.time)"
        }
        'month' {
            if ($Reminder.day -eq 'last') { return "每月最後一天 $($Reminder.time)" }
            return "每月 $($Reminder.day) 號 $($Reminder.time)"
        }
    }
}

function New-ReminderTaskXml {
    param(
        [Parameter(Mandatory)]$Reminder,
        [Parameter(Mandatory)][string]$SendScript,
        [Parameter(Mandatory)][string]$UserId,
        [string]$EnvPath = '',
        [string]$LogPath = ''
    )
    $start = "2000-01-01T$($Reminder.time):00"
    switch ($Reminder.every) {
        'day' {
            $schedule = '<ScheduleByDay><DaysInterval>1</DaysInterval></ScheduleByDay>'
        }
        'week' {
            $en = @{ mon = 'Monday'; tue = 'Tuesday'; wed = 'Wednesday'; thu = 'Thursday'; fri = 'Friday'; sat = 'Saturday'; sun = 'Sunday' }
            $schedule = "<ScheduleByWeek><WeeksInterval>1</WeeksInterval><DaysOfWeek><$($en[$Reminder.weekday]) /></DaysOfWeek></ScheduleByWeek>"
        }
        'month' {
            $day = if ($Reminder.day -eq 'last') { 'Last' } else { [string]$Reminder.day }
            $months = (('January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December') | ForEach-Object { "<$_ />" }) -join ''
            $schedule = "<ScheduleByMonth><DaysOfMonth><Day>$day</Day></DaysOfMonth><Months>$months</Months></ScheduleByMonth>"
        }
    }

    $cmdArgs = "--headless powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -File `"$SendScript`" -Group `"$($Reminder.group)`" -Name `"$($Reminder.name)`""
    if ($EnvPath) { $cmdArgs += " -EnvPath `"$EnvPath`"" }
    if ($LogPath) { $cmdArgs += " -LogPath `"$LogPath`"" }
    $argsXml = [Security.SecurityElement]::Escape($cmdArgs)
    $userXml = [Security.SecurityElement]::Escape($UserId)

    return @"
<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.3" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <Triggers>
    <CalendarTrigger>
      <StartBoundary>$start</StartBoundary>
      <Enabled>true</Enabled>
      $schedule
    </CalendarTrigger>
  </Triggers>
  <Principals>
    <Principal id="Author">
      <UserId>$userXml</UserId>
      <LogonType>InteractiveToken</LogonType>
      <RunLevel>LeastPrivilege</RunLevel>
    </Principal>
  </Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <StartWhenAvailable>false</StartWhenAvailable>
    <ExecutionTimeLimit>PT5M</ExecutionTimeLimit>
    <Enabled>true</Enabled>
  </Settings>
  <Actions Context="Author">
    <Exec>
      <Command>conhost.exe</Command>
      <Arguments>$argsXml</Arguments>
    </Exec>
  </Actions>
</Task>
"@
}

function New-DiscordPayload {
    param([Parameter(Mandatory)][string]$Content)
    $json = @{ content = $Content } | ConvertTo-Json -Compress
    return ,(New-Object System.Text.UTF8Encoding $false).GetBytes($json)
}

function Write-ReminderLog {
    param([Parameter(Mandatory)][string]$Path, [Parameter(Mandatory)][string]$Message)
    $line = '{0} {1}{2}' -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $Message, [Environment]::NewLine
    [IO.File]::AppendAllText($Path, $line, (New-Object System.Text.UTF8Encoding $false))
}
