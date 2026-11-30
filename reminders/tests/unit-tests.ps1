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
