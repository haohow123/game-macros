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
        } elseif ($item.time -isnot [string] -or $item.time -cnotmatch '^([01]\d|2[0-3]):[0-5]\d$') {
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
    foreach ($line in (Get-Content -LiteralPath $Path -Encoding UTF8)) {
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
