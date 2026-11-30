$script:Passed = 0
$script:Failed = 0

function Test-Case {
    param([string]$Name, [scriptblock]$Body)
    try {
        & $Body
        $script:Passed++
        Write-Host "PASS  $Name"
    } catch {
        $script:Failed++
        Write-Host "FAIL  $Name"
        Write-Host "      $($_.Exception.Message)"
    }
}

function Assert-Equal {
    param($Expected, $Actual)
    if ($Expected -cne $Actual) { throw "expected <$Expected> but got <$Actual>" }
}

function Assert-True {
    param($Cond, [string]$Msg = 'condition was false')
    if (-not $Cond) { throw $Msg }
}

function Assert-Match {
    param([string]$Pattern, $Actual)
    $text = @($Actual) -join "`n"
    if ($text -notmatch $Pattern) { throw "expected match <$Pattern> but got <$text>" }
}

function Complete-Tests {
    Write-Host "$script:Passed passed, $script:Failed failed"
    if ($script:Failed -gt 0) { exit 1 }
    exit 0
}
