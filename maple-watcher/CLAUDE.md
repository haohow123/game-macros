# maple-watcher

新楓之谷聊天室 OCR 監控，偵測到馬天和喇叭集資時發到 Discord。功能說明見 README.md。

## 回答方式
用繁體中文，用白話解釋。使用者熟悉遊戲，但對 git 和程式不熟。

## 這個專案特有的事
- 背景程式由開機啟動的捷徑以 `pythonw` 執行，沒有視窗。**改完 `watcher.py` 一定要重啟**，不然跑的還是舊版：
  ```powershell
  Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*watcher.py*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
  Start-Process (Join-Path ([Environment]::GetFolderPath('Startup')) 'maple-watcher.lnk')
  ```
  重啟後查看 `chat.log` 最後幾行，確認有出現「已連接楓之谷視窗」。
- Webhook 網址和身分組 ID 放在 `.env`，不能出現在任何會被 commit 的檔案裡。
- 遊戲擋掉了 PrintWindow 截圖，只能用 Windows Graphics Capture（`windows-capture` 套件）。
- Windows OCR 很不穩定：「資」常被讀成「窅」或整個漏掉，英數 ID 容易讀錯。調整辨識規則時，要用實際截圖驗證，不要憑猜測。
- 用 `--dry-run` 測試，不會發到 Discord。`--test-discord` 會真的發一則訊息到頻道。

## 工作流程
- **小改動**（改訊息文字、調參數、加關鍵字）直接做。
- **較大的改動**（新的偵測類型、改辨識邏輯、跨多個函式）：先問清楚需求，提出計畫，等使用者確認後再動手。
- 同一個問題修正兩次還不對，就停下來重新整理問題和假設，不要繼續疊補丁。

## 驗證
- 每次修改都要有實際執行的檢查，回報時附上證據（指令輸出），沒驗證到的部分要明講。
- 使用者提供的截圖和遇到的錯誤案例，要存成測試的固定資料，之後修改辨識邏輯時先跑一次，避免修好一個又弄壞另一個。
- 同一類錯誤出現第二次，就改成自動檢查，不要只在說明裡加一行。

## 修 bug
先重現（找到出問題的截圖或 `chat.log` 紀錄）→ 列出幾個可能原因 → 用證據逐一排除 → 修完後用原本的案例再驗證一次。

## Git
- 每完成一個能正常運作的修改就 commit 並 push。
- push 前檢查 diff 裡沒有 `.env` 的內容、token 或本機路徑。
