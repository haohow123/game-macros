# 刪除提醒排程資料夾裡所有排程，再刪掉資料夾。
# 此檔含中文，必須存成 UTF-8 with BOM。
param(
    [string]$TaskFolder = '\game-macros-reminders\'
)

$name = $TaskFolder.Trim('\')
if ([string]::IsNullOrWhiteSpace($name)) {
    Write-Host '錯誤：TaskFolder 不能是根目錄。'
    exit 1
}

try {
    $svc = New-Object -ComObject Schedule.Service
    $svc.Connect()
    $root = $svc.GetFolder('\')
    try {
        $folder = $root.GetFolder($name)
    } catch [System.IO.FileNotFoundException] {
        Write-Host '沒有已安裝的提醒'
        exit 0
    }
    $count = 0
    foreach ($t in @($folder.GetTasks(1))) {
        $folder.DeleteTask($t.Name, 0)
        $count++
    }
    $root.DeleteFolder($name, 0)
    Write-Host "已刪除 $count 個提醒排程與資料夾 $TaskFolder"
    exit 0
} catch {
    Write-Host "錯誤：$($_.Exception.Message)"
    exit 1
}
