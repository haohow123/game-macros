# game-macros

使用者自己的 Windows 遊戲小工具集合。每個工具一個子資料夾，各自有 README 和 `requirements.txt`。整個 repo 只有這一份 CLAUDE.md，工具特有的注意事項寫在最下面的對應段落。

## 回答方式
用繁體中文，用白話解釋。使用者熟悉遊戲，但對 git 和程式不熟。工具選最簡單能用的。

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

## 工作流程
- **小改動**（改文字、調參數、加關鍵字）直接開分支做，做完開 PR。
- **較大的任務**（新工具、新功能、跨多個檔案、需求不清楚）：先問清楚需求，提出計畫，等使用者確認後再動手。
- 同一個問題修正兩次還不對，就停下來重新整理問題和假設，不要繼續疊補丁。

## 驗證
- 每次修改都要有實際執行的檢查（測試、執行指令、跑範例資料）。回報時附上證據，例如指令輸出，不要只說「完成了」。沒驗證到的部分要明講。
- 使用者提供的截圖、範例、實際遇到的錯誤案例，要存進該工具的測試固定資料，之後修改時先跑一次，避免修好一個又弄壞另一個。
- 同一類錯誤出現第二次，就改成測試、lint 或 hook 這種自動檢查，不要只在說明文字裡多加一行。

## 修 bug
先重現問題 → 列出幾個可能原因 → 用實際證據逐一排除 → 修完後用原本的案例再驗證一次。

## maple-watcher/
新楓之谷聊天室 OCR 監控，偵測到馬天和喇叭集資時發到 Discord。

- **背景程式直接執行工作目錄裡的 `watcher.py`**。它由開機啟動的捷徑以 `pythonw` 執行，沒有視窗。
  - 切換分支會改變磁碟上的程式碼，所以平常要讓本機停在 main。
  - 在分支上測試請用 `--dry-run`，不要重啟背景程式。
  - PR 合併、切回 main 並 pull 之後，才重啟背景程式：
    ```powershell
    Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*watcher.py*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
    Start-Process (Join-Path ([Environment]::GetFolderPath('Startup')) 'maple-watcher.lnk')
    ```
    重啟後查看 `maple-watcher/chat.log` 最後幾行，確認有出現「已連接楓之谷視窗」。
- `.env`（Webhook 網址、身分組 ID）、`chat.log`、`cooldown.json` 只存在本機，不進 git。
- 遊戲擋掉了 PrintWindow 截圖，只能用 Windows Graphics Capture（`windows-capture` 套件）。
- 遊戲會重建聊天室視窗，hwnd 會改變，程式每 10 秒會重新尋找。
- Windows OCR 很不穩定：「資」常被讀成「窅」或整個漏掉，英數 ID 容易讀錯（所以會把那一行用多種方式重讀，再多數決）。調整辨識規則時，要用實際截圖驗證，不要憑猜測。
- `--dry-run` 不會發到 Discord，`--test-discord` 會真的發一則訊息到頻道。
