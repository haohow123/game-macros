# 整合測試：對真正的工作排程器操作，但只動測試用資料夾。此檔含中文，必須存成 UTF-8 with BOM。
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$root = Split-Path -Parent $here
. (Join-Path $here 'testing.ps1')

$testFolder = '\game-macros-reminders-test\'
$install = Join-Path $root 'install.ps1'
$uninstall = Join-Path $root 'uninstall.ps1'
$example = Join-Path $root 'reminders.example.json'
$utf8NoBom = New-Object Text.UTF8Encoding $false

$tmp = Join-Path $env:TEMP ("reminders-itest-" + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $tmp | Out-Null
$envFile = Join-Path $tmp '.env'
$logFile = Join-Path $tmp 'reminders.log'
$missingEnv = Join-Path $tmp 'no-such.env'
[IO.File]::WriteAllText($envFile, "DISCORD_WEBHOOK_URL=http://127.0.0.1:9/`n", $utf8NoBom)

function Get-TestTasks {
    try {
        return @(Get-ScheduledTask -TaskPath $testFolder -ErrorAction Stop)
    } catch {
        return @()
    }
}

function Test-FolderExists {
    $svc = New-Object -ComObject Schedule.Service
    $svc.Connect()
    try { $null = $svc.GetFolder($testFolder.TrimEnd('\')); return $true } catch { return $false }
}

function Clear-TestFolder {
    & powershell -NoProfile -ExecutionPolicy Bypass -File $uninstall -TaskFolder $testFolder | Out-Null
}

# 在子程序執行，才拿得到 exit code 和輸出。
function Invoke-Install {
    param([string]$Config = $example, [string]$Env = $envFile, [switch]$DryRun)
    $argList = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $install,
        '-ConfigPath', $Config, '-TaskFolder', $testFolder, '-EnvPath', $Env, '-LogPath', $logFile)
    if ($DryRun) { $argList += '-DryRun' }
    $out = & powershell @argList 2>&1 | ForEach-Object { "$_" }
    return [pscustomobject]@{ Code = $LASTEXITCODE; Output = ($out -join "`n") }
}

function New-Json([string]$Name, [string]$Content) {
    $p = Join-Path $tmp $Name
    [IO.File]::WriteAllText($p, $Content, $utf8NoBom)
    return $p
}

try {
    Clear-TestFolder

    Test-Case 'install creates tasks' {
        Clear-TestFolder
        $r = Invoke-Install
        Assert-Equal 0 $r.Code
        $tasks = Get-TestTasks
        Assert-Equal 4 $tasks.Count
        $cfg = Get-Content -LiteralPath $example -Raw -Encoding UTF8 | ConvertFrom-Json
        $sorted = @($tasks | Sort-Object TaskName)
        Assert-Match '^002 ' $sorted[1].TaskName
        Assert-Equal 'MSFT_TaskWeeklyTrigger' $sorted[1].Triggers[0].CimClass.CimClassName
        for ($i = 0; $i -lt 4; $i++) {
            $next = (Get-ScheduledTaskInfo -TaskPath $testFolder -TaskName $sorted[$i].TaskName).NextRunTime
            Assert-True ($null -ne $next -and $next.Year -gt 2000) "task $i has no NextRunTime"
            Assert-Equal $cfg.reminders[$i].time $next.ToString('HH:mm')
        }
    }

    Test-Case 'reinstall replaces' {
        Clear-TestFolder
        Assert-Equal 0 (Invoke-Install).Code
        Assert-Equal 4 @(Get-TestTasks).Count
        $one = New-Json 'one.json' '{"reminders":[{"group":"g","name":"only","every":"day","time":"09:30"}]}'
        Assert-Equal 0 (Invoke-Install -Config $one).Code
        Assert-Equal 1 @(Get-TestTasks).Count
    }

    Test-Case 'empty list clears tasks and says so' {
        Clear-TestFolder
        Assert-Equal 0 (Invoke-Install).Code
        $empty = New-Json 'empty.json' '{"reminders":[]}'
        $r = Invoke-Install -Config $empty
        Assert-Equal 0 $r.Code
        Assert-Match '沒有提醒，已清空排程' $r.Output
        Assert-Equal 0 @(Get-TestTasks).Count
    }

    Test-Case 'invalid json keeps existing tasks' {
        Clear-TestFolder
        Assert-Equal 0 (Invoke-Install).Code
        $bad = New-Json 'bad.json' '{"reminders":[{"group":"g","name":"n","every":"hourly","time":"25:00"}]}'
        $r = Invoke-Install -Config $bad
        Assert-Equal 1 $r.Code
        Assert-Match '沒有更動任何排程' $r.Output
        Assert-Equal 4 @(Get-TestTasks).Count
    }

    Test-Case 'missing webhook keeps existing tasks' {
        Clear-TestFolder
        Assert-Equal 0 (Invoke-Install).Code
        $r = Invoke-Install -Env $missingEnv
        Assert-Equal 1 $r.Code
        Assert-Equal 4 @(Get-TestTasks).Count
    }

    Test-Case 'dry run changes nothing' {
        Clear-TestFolder
        $r = Invoke-Install -DryRun
        Assert-Equal 0 $r.Code
        Assert-Match '每週三 22:00' $r.Output
        Assert-Equal 0 @(Get-TestTasks).Count
        Assert-True (-not (Test-FolderExists)) 'dry run created the folder'
    }

    Test-Case 'uninstall removes folder' {
        Clear-TestFolder
        Assert-Equal 0 (Invoke-Install).Code
        Assert-Equal 4 @(Get-TestTasks).Count
        & powershell -NoProfile -ExecutionPolicy Bypass -File $uninstall -TaskFolder $testFolder | Out-Null
        Assert-Equal 0 $LASTEXITCODE
        Assert-Equal 0 @(Get-TestTasks).Count
        Assert-True (-not (Test-FolderExists)) 'folder still exists'
        $out = & powershell -NoProfile -ExecutionPolicy Bypass -File $uninstall -TaskFolder $testFolder 2>&1 | ForEach-Object { "$_" }
        Assert-Equal 0 $LASTEXITCODE
        Assert-Match '沒有已安裝的提醒' $out
    }

    Test-Case 'task runs send.ps1' {
        Clear-TestFolder
        if (Test-Path -LiteralPath $logFile) { Remove-Item -LiteralPath $logFile -Force }
        $one = New-Json 'run.json' '{"reminders":[{"group":"測試","name":"連線 失敗","every":"day","time":"09:30"}]}'
        Assert-Equal 0 (Invoke-Install -Config $one).Code
        $task = @(Get-TestTasks)[0]
        $taskArgs = $task.Actions[0].Arguments
        Assert-True ($taskArgs.Contains("-EnvPath `"$envFile`"")) "task args lack temp EnvPath: $taskArgs"
        Assert-True ($taskArgs.Contains("-LogPath `"$logFile`"")) "task args lack temp LogPath: $taskArgs"
        Start-ScheduledTask -TaskPath $testFolder -TaskName $task.TaskName
        $started = Get-Date
        $deadline = $started.AddSeconds(60)
        do {
            Start-Sleep -Milliseconds 500
            $info = Get-ScheduledTaskInfo -TaskPath $testFolder -TaskName $task.TaskName
        } while (((Get-Date) -lt $deadline) -and ($info.LastTaskResult -eq 267009 -or $info.LastTaskResult -eq 267011))
        Write-Host ("      LastTaskResult = {0} after {1:N1}s" -f $info.LastTaskResult, ((Get-Date) - $started).TotalSeconds)
        # conhost --headless 不會把 send.ps1 的 exit code 傳給 LastTaskResult（實測為 0），
        # 所以改看 log：等 send.ps1 的 3 次嘗試都寫進 log，再確認排程已不在執行中。
        $log = ''
        while ((Get-Date) -lt $deadline) {
            if (Test-Path -LiteralPath $logFile) {
                $log = Get-Content -LiteralPath $logFile -Raw -Encoding UTF8
                if (([regex]::Matches($log, '發送失敗')).Count -ge 3) { break }
            }
            Start-Sleep -Milliseconds 500
        }
        Write-Host ("      log complete after {0:N1}s" -f ((Get-Date) - $started).TotalSeconds)
        Start-Sleep -Seconds 2
        $state = (Get-ScheduledTask -TaskPath $testFolder -TaskName $task.TaskName).State
        Assert-True ($state -ne 'Running') "task still running (state $state)"
        Assert-True (Test-Path -LiteralPath $logFile) 'log was not written'
        Assert-Match 'ERROR' $log
        Assert-Match '【測試】連線 失敗' $log
        Assert-Equal 3 ([regex]::Matches($log, '發送失敗')).Count
    }
} finally {
    try { Clear-TestFolder } catch { Write-Host "cleanup failed: $($_.Exception.Message)" }
    Remove-Item -LiteralPath $tmp -Recurse -Force -ErrorAction SilentlyContinue
}

Complete-Tests
