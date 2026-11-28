# maple-watcher

新楓之谷聊天室 OCR 監控，偵測到馬天和喇叭集資時發到 Discord。功能說明見 README.md，共用的工作原則見 repo 最上層的 CLAUDE.md。

## 改完一定要重啟背景程式
背景程式由開機啟動的捷徑以 `pythonw` 執行，沒有視窗。改完 `watcher.py` 不重啟的話，跑的還是舊版：
```powershell
Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*watcher.py*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
Start-Process (Join-Path ([Environment]::GetFolderPath('Startup')) 'maple-watcher.lnk')
```
重啟後查看 `chat.log` 最後幾行，確認有出現「已連接楓之谷視窗」。

## 已知陷阱
- Webhook 網址和身分組 ID 在 `.env`，`chat.log` 和 `cooldown.json` 是本機狀態，三個都不進 git。
- 遊戲擋掉了 PrintWindow 截圖，只能用 Windows Graphics Capture（`windows-capture` 套件）。
- 遊戲會重建聊天室視窗，hwnd 會改變，程式每 10 秒會重新尋找。
- Windows OCR 很不穩定：「資」常被讀成「窅」或整個漏掉，英數 ID 容易讀錯（所以會把那一行用多種方式重讀，再多數決）。調整辨識規則時，要用實際截圖驗證，不要憑猜測。
- `--dry-run` 不會發到 Discord，`--test-discord` 會真的發一則訊息到頻道。
- 修 bug 時，先找到出問題的截圖或 `chat.log` 紀錄當作重現案例。
