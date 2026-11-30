# game-macros

使用者自己的 Windows 遊戲小工具集合。每個工具一個子資料夾，各自有 README 和 `requirements.txt`。整個 repo 只有這一份 CLAUDE.md，工具特有的注意事項寫在最下面的對應段落。

## 回答方式
用繁體中文回答。

## Repo 結構
- 所有遊戲工具都放在這個 repo，**新工具開一個新的子資料夾**，不要另外建 repo。要建新 repo 一定先問。
- 機密（token、Webhook 網址等）放在該工具資料夾裡的 `.env`，不能出現在任何會被 commit 的檔案裡。

## 開發一律用 GitHub flow
main 有分支保護，不能直接 push，所有修改都要經過使用者審核的 PR。
1. 從最新的 main 開一個新分支：`git switch main && git pull && git switch -c <類型>/<簡短描述>`（例如 `fix/horn-cooldown`、`feat/new-keyword`、`docs/readme`）。
2. 在分支上修改、驗證、commit，可以分好幾個 commit。
3. push 分支，用 `gh pr create` 開 PR。PR 說明要寫：改了什麼、為什麼、怎麼驗證的（附指令輸出），以及還沒驗證到的部分。
4. **把 PR 連結給使用者審核，由使用者合併。**不要自己合併 PR，也不要嘗試繞過分支保護。
5. 使用者合併後：`git switch main && git pull`，刪掉本機分支。
- 一個 PR 只做一件事。審核意見要在同一個分支上修改再 push，不要另開 PR。
- push 前檢查 diff 和歷史裡沒有 `.env` 的內容、token、email 或本機路徑。

## maple-watcher/
新楓之谷聊天室 OCR 監控，偵測到馬天和喇叭集資時發到 Discord。

- **背景程式直接執行工作目錄裡的 `watcher.py`**。它由開機啟動的捷徑以 `pythonw` 執行，沒有視窗。
  - 分支保護只限制 GitHub 上的 main。本機的背景程式可以直接用修正分支的程式碼重啟，不用等 PR 合併。
  - 切換分支會改變磁碟上的程式碼，背景程式下次重啟時會跑當時所在分支的版本。用分支重啟時，要跟使用者說明本機停在哪個分支。
  - 同時有好幾個修正 PR 還沒合併時，可以開一個不 push 的本機整合分支（例如 `local/run-all`），把它們合併進來再重啟。PR 都合併後，切回 main 並 pull，確認 `git diff local/run-all main` 沒有差異，再刪掉整合分支。
  - 重啟背景程式：
    ```powershell
    Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*watcher.py*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
    Start-Process (Join-Path ([Environment]::GetFolderPath('Startup')) 'maple-watcher.lnk')
    ```
    重啟後查看 `maple-watcher/chat.log` 最後幾行，確認有出現「已連接楓之谷視窗」。
- `.env`（Webhook 網址、身分組 ID）、`chat.log`、`horn_seen.json`（已發過的喇叭）只存在本機，不進 git。
- 遊戲擋掉了 PrintWindow 截圖，只能用 Windows Graphics Capture（`windows-capture` 套件）。
- 遊戲會重建聊天室視窗，hwnd 會改變，程式每 10 秒會重新尋找。
- Windows OCR 很不穩定：「資」常被讀成「窅」或整個漏掉，英數 ID 容易讀錯（所以會把那一行用多種方式重讀，再多數決）。調整辨識規則時，要用實際截圖驗證，不要憑猜測。
- `--dry-run` 不會發到 Discord，`--test-discord` 會真的發一則訊息到頻道。
