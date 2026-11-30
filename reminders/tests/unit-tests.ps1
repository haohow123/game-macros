$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$root = Split-Path -Parent $here
. (Join-Path $here 'testing.ps1')
. (Join-Path $root 'lib.ps1')

$tmp = Join-Path $env:TEMP ("reminders-test-" + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $tmp | Out-Null
$utf8NoBom = New-Object Text.UTF8Encoding $false

function Get-Errors([string]$Json) {
    $p = Join-Path $tmp ([guid]::NewGuid().ToString('N') + '.json')
    [IO.File]::WriteAllText($p, $Json, $utf8NoBom)
    return @(Test-ReminderConfig (Read-ReminderConfig -Path $p))
}

function Item([string]$Extra) {
    '{"group":"g","name":"n","every":"day","time":"22:00"' + $Extra + '}'
}

try {
    Test-Case 'example json passes' {
        $errs = @(Test-ReminderConfig (Read-ReminderConfig -Path (Join-Path $root 'reminders.example.json')))
        Assert-Equal 0 $errs.Count
    }
    Test-Case 'empty list passes' {
        Assert-Equal 0 (Get-Errors '{"reminders":[]}').Count
    }
    Test-Case 'missing reminders key' {
        Assert-Match '設定檔：' (Get-Errors '{}')
    }
    Test-Case 'missing name' {
        Assert-Match '第 1 項：name' (Get-Errors '{"reminders":[{"group":"g","every":"day","time":"22:00"}]}')
    }
    Test-Case 'bad time' {
        foreach ($t in '25:00', '7:05', '07:5') {
            Assert-Match '第 1 項：time' (Get-Errors ('{"reminders":[{"group":"g","name":"n","every":"day","time":"' + $t + '"}]}'))
        }
    }
    Test-Case 'bad weekday' {
        Assert-Match '第 1 項：weekday' (Get-Errors '{"reminders":[{"group":"g","name":"n","every":"week","time":"22:00","weekday":"wednesday"}]}')
    }
    Test-Case 'bad day' {
        foreach ($d in '0', '32', '"first"') {
            Assert-Match '第 1 項：day' (Get-Errors ('{"reminders":[{"group":"g","name":"n","every":"month","time":"12:00","day":' + $d + '}]}'))
        }
        foreach ($d in '"last"', '31') {
            Assert-Equal 0 (Get-Errors ('{"reminders":[{"group":"g","name":"n","every":"month","time":"12:00","day":' + $d + '}]}')).Count
        }
    }
    Test-Case 'unknown field' {
        Assert-Match 'weekdays' (Get-Errors '{"reminders":[{"group":"g","name":"n","every":"week","time":"22:00","weekday":"wed","weekdays":"wed"}]}')
    }
    Test-Case 'field not for this type' {
        Assert-Match '第 1 項：weekday' (Get-Errors ('{"reminders":[' + (Item ',"weekday":"wed"') + ']}'))
    }
    Test-Case 'duplicate' {
        Assert-Match '第 2 項：' (Get-Errors ('{"reminders":[' + (Item '') + ',' + (Item '') + ']}'))
    }
    Test-Case 'forbidden char' {
        Assert-Match '第 1 項：name' (Get-Errors '{"reminders":[{"group":"g","name":"a/b","every":"day","time":"22:00"}]}')
        Assert-Match '第 1 項：name' (Get-Errors '{"reminders":[{"group":"g","name":"a\"b","every":"day","time":"22:00"}]}')
    }
    Test-Case 'forbidden char each' {
        foreach ($c in '\', '/', ':', '*', '?', '"', '<', '>', '|') {
            foreach ($field in 'group', 'name') {
                $o = [ordered]@{ group = 'g'; name = 'n'; every = 'day'; time = '22:00' }
                $o[$field] = "a${c}b"
                $json = (@{ reminders = @($o) } | ConvertTo-Json -Depth 5)
                Assert-Match "第 1 項：$field" (Get-Errors $json)
            }
        }
    }
    Test-Case 'control chars in group and name rejected' {
        foreach ($esc in '\n', '\t', '\r', '\u0001') {
            foreach ($field in 'group', 'name') {
                $o = @{ group = 'g'; name = 'n' }
                $o[$field] = "a${esc}b"
                $json = '{"reminders":[{"group":"' + $o.group + '","name":"' + $o.name + '","every":"day","time":"22:00"}]}'
                Assert-Match "第 1 項：$field" (Get-Errors $json)
            }
        }
    }
    Test-Case 'time with trailing newline rejected' {
        Assert-Match '第 1 項：time' (Get-Errors '{"reminders":[{"group":"g","name":"n","every":"day","time":"22:00\n"}]}')
    }
    Test-Case 'group and name cannot start with dash' {
        foreach ($field in 'group', 'name') {
            $o = [ordered]@{ group = 'g'; name = 'n'; every = 'day'; time = '22:00' }
            $o[$field] = '-Test'
            Assert-Match "第 1 項：$field" (Get-Errors (@{ reminders = @($o) } | ConvertTo-Json -Depth 5))
        }
        Assert-Equal 0 (Get-Errors '{"reminders":[{"group":"g","name":"a-b","every":"day","time":"22:00"}]}').Count
    }
    Test-Case 'assert-equal is case sensitive' {
        $threw = $false
        try { Assert-Equal 'abc' 'ABC' } catch { $threw = $true }
        Assert-True $threw 'Assert-Equal accepted different case'
    }
    Test-Case 'error points to the right item' {
        $errs = Get-Errors ('{"reminders":[' + (Item '') + ',{"group":"g","name":"m","every":"day","time":"22:00"},{"group":"g","name":"x","every":"day","time":"99:99"}]}')
        Assert-True ($errs.Count -gt 0) 'expected errors'
        foreach ($e in $errs) { Assert-Match '^第 3 項' $e }
    }
    Test-Case 'bad json throws' {
        $p = Join-Path $tmp 'bad.json'
        [IO.File]::WriteAllText($p, '{', $utf8NoBom)
        $msg = ''
        try { Read-ReminderConfig -Path $p | Out-Null } catch { $msg = $_.Exception.Message }
        Assert-Match '不是有效的 JSON' $msg
    }
    Test-Case 'missing file throws' {
        $msg = ''
        try { Read-ReminderConfig -Path (Join-Path $tmp 'nope.json') | Out-Null } catch { $msg = $_.Exception.Message }
        Assert-Match '找不到設定檔' $msg
    }
    Test-Case 'utf8 without BOM' {
        $p = Join-Path $tmp 'utf8.json'
        [IO.File]::WriteAllText($p, '{"reminders":[{"group":"楓之谷","name":"每日任務","every":"day","time":"22:00"}]}', $utf8NoBom)
        $cfg = Read-ReminderConfig -Path $p
        Assert-Equal '楓之谷' $cfg.reminders[0].group
    }
    Test-Case 'dotenv' {
        $p = Join-Path $tmp 'test.env'
        [IO.File]::WriteAllText($p, "# c`r`n`r`nDISCORD_WEBHOOK_URL = `"https://x`"`r`n", $utf8NoBom)
        $e = Read-DotEnv -Path $p
        Assert-Equal 'https://x' $e['DISCORD_WEBHOOK_URL']
        Assert-Equal 0 (Read-DotEnv -Path (Join-Path $tmp 'nope.env')).Count
    }
    Test-Case 'message format' {
        Assert-Equal '【楓之谷】每日任務' (Format-ReminderMessage -Group '楓之谷' -Name '每日任務')
    }
    function NewR([string]$Json) { $Json | ConvertFrom-Json }
    function Get-Xml($r, [string]$Send = 'C:\r\send.ps1') {
        [xml](New-ReminderTaskXml -Reminder $r -SendScript $Send -UserId 'PC\me')
    }

    Test-Case 'task name' {
        Assert-Equal '002 楓之谷 每日任務' (Get-ReminderTaskName -Index 2 -Reminder (NewR '{"group":"楓之谷","name":"每日任務"}'))
    }
    Test-Case 'schedule text' {
        Assert-Equal '每天 22:00' (Format-ReminderSchedule -Reminder (NewR '{"every":"day","time":"22:00"}'))
        Assert-Equal '每週三 22:00' (Format-ReminderSchedule -Reminder (NewR '{"every":"week","time":"22:00","weekday":"wed"}'))
        Assert-Equal '每月 1 號 12:00' (Format-ReminderSchedule -Reminder (NewR '{"every":"month","time":"12:00","day":1}'))
        Assert-Equal '每月最後一天 12:00' (Format-ReminderSchedule -Reminder (NewR '{"every":"month","time":"12:00","day":"last"}'))
    }
    Test-Case 'daily xml' {
        $x = Get-Xml (NewR '{"group":"g","name":"n","every":"day","time":"22:00"}')
        $ns = New-Object Xml.XmlNamespaceManager $x.NameTable
        $ns.AddNamespace('t', $x.DocumentElement.NamespaceURI)
        Assert-True ($null -ne $x.SelectSingleNode('//t:ScheduleByDay', $ns)) 'ScheduleByDay missing'
        Assert-Equal '2000-01-01T22:00:00' $x.SelectSingleNode('//t:StartBoundary', $ns).InnerText
        Assert-Equal 'false' $x.SelectSingleNode('//t:StartWhenAvailable', $ns).InnerText
    }
    Test-Case 'weekly xml' {
        $x = Get-Xml (NewR '{"group":"g","name":"n","every":"week","time":"22:00","weekday":"wed"}')
        $ns = New-Object Xml.XmlNamespaceManager $x.NameTable
        $ns.AddNamespace('t', $x.DocumentElement.NamespaceURI)
        $kids = @($x.SelectSingleNode('//t:DaysOfWeek', $ns).ChildNodes)
        Assert-Equal 1 $kids.Count
        Assert-Equal 'Wednesday' $kids[0].LocalName
    }
    Test-Case 'monthly xml' {
        foreach ($case in @(@('31', '31'), @('"last"', 'Last'))) {
            $x = Get-Xml (NewR ('{"group":"g","name":"n","every":"month","time":"12:00","day":' + $case[0] + '}'))
            $ns = New-Object Xml.XmlNamespaceManager $x.NameTable
            $ns.AddNamespace('t', $x.DocumentElement.NamespaceURI)
            Assert-Equal $case[1] $x.SelectSingleNode('//t:DaysOfMonth/t:Day', $ns).InnerText
            Assert-Equal 12 @($x.SelectSingleNode('//t:Months', $ns).ChildNodes).Count
        }
    }
    Test-Case 'escaping and quoting' {
        $x = Get-Xml (NewR '{"group":"g","name":"A&B <x>","every":"day","time":"22:00"}') 'C:\my repo\reminders\send.ps1'
        $ns = New-Object Xml.XmlNamespaceManager $x.NameTable
        $ns.AddNamespace('t', $x.DocumentElement.NamespaceURI)
        $a = $x.SelectSingleNode('//t:Arguments', $ns).InnerText
        Assert-True ($a.Contains('-File "C:\my repo\reminders\send.ps1"')) "File arg: $a"
        Assert-True ($a.Contains('-Name "A&B <x>"')) "Name arg: $a"
    }
    Test-Case 'env and log passthrough' {
        $r = NewR '{"group":"g","name":"n","every":"day","time":"22:00"}'
        $x = Get-Xml $r
        $ns = New-Object Xml.XmlNamespaceManager $x.NameTable
        $ns.AddNamespace('t', $x.DocumentElement.NamespaceURI)
        Assert-True (-not $x.SelectSingleNode('//t:Arguments', $ns).InnerText.Contains('-EnvPath')) 'unexpected EnvPath'
        $x2 = [xml](New-ReminderTaskXml -Reminder $r -SendScript 'C:\r\send.ps1' -UserId 'PC\me' -EnvPath 'C:\t mp\.env' -LogPath 'C:\t mp\r.log')
        $a = $x2.SelectSingleNode('//t:Arguments', $ns).InnerText
        Assert-True ($a.Contains('-EnvPath "C:\t mp\.env"')) "EnvPath: $a"
        Assert-True ($a.Contains('-LogPath "C:\t mp\r.log"')) "LogPath: $a"
    }
    Test-Case 'payload is utf8' {
        $bytes = New-DiscordPayload -Content '【楓之谷】每日任務'
        Assert-True ($bytes -is [byte[]]) 'expected byte[]'
        Assert-True (-not ($bytes.Length -ge 3 -and $bytes[0] -eq 0xEF -and $bytes[1] -eq 0xBB -and $bytes[2] -eq 0xBF)) 'payload has BOM'
        $obj = [Text.Encoding]::UTF8.GetString($bytes) | ConvertFrom-Json
        Assert-Equal '【楓之谷】每日任務' $obj.content
    }
    Test-Case 'log line' {
        $p = Join-Path $tmp 'log-test.log'
        Write-ReminderLog -Path $p -Message '測試'
        $lines = @(Get-Content -LiteralPath $p -Encoding UTF8)
        Assert-Equal 1 $lines.Count
        Assert-Match '^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d 測試$' $lines[0]
    }
    Test-Case 'send without webhook' {
        $log = Join-Path $tmp 'send.log'
        & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $root 'send.ps1') -Test -EnvPath (Join-Path $tmp 'no.env') -LogPath $log | Out-Null
        Assert-Equal 1 $LASTEXITCODE
        Assert-Match 'ERROR 找不到 DISCORD_WEBHOOK_URL' (Get-Content -LiteralPath $log -Raw -Encoding UTF8)
    }
    Test-Case 'send logs unexpected errors' {
        $envFile = Join-Path $tmp 'locked.env'
        [IO.File]::WriteAllText($envFile, 'DISCORD_WEBHOOK_URL=http://127.0.0.1:9/', $utf8NoBom)
        $log = Join-Path $tmp 'unexpected.log'
        $fs = [IO.File]::Open($envFile, 'Open', 'ReadWrite', 'None')
        try {
            & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $root 'send.ps1') -Test -EnvPath $envFile -LogPath $log | Out-Null
            $code = $LASTEXITCODE
        } finally { $fs.Dispose() }
        Assert-Equal 1 $code
        Assert-Match 'ERROR 未預期的錯誤' (Get-Content -LiteralPath $log -Raw -Encoding UTF8)
    }
    Test-Case 'ps1 with non-ascii has BOM' {
        foreach ($f in Get-ChildItem -Path $root -Recurse -Filter *.ps1) {
            $bytes = [IO.File]::ReadAllBytes($f.FullName)
            $hasHigh = $false
            foreach ($b in $bytes) { if ($b -gt 0x7F) { $hasHigh = $true; break } }
            if ($hasHigh) {
                Assert-True ($bytes.Length -ge 3 -and $bytes[0] -eq 0xEF -and $bytes[1] -eq 0xBB -and $bytes[2] -eq 0xBF) "$($f.Name) has non-ASCII but no BOM"
            }
        }
    }
} finally {
    Remove-Item -Recurse -Force $tmp -ErrorAction SilentlyContinue
}

Complete-Tests
