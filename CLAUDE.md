# game-macros

Windows 上的遊戲小工具集合。每個工具一個子資料夾，各自有 README（Python 工具另有 `requirements.txt`）：

- `macros/`：可設定的鍵盤／滑鼠巨集（連點、走位、巡邏）。
- `maple-watcher/`：新楓之谷聊天室 OCR 監控，偵測到馬天和喇叭集資時發到 Discord。
- `reminders/`：用工作排程器定時發提醒到 Discord（PowerShell）。

修改某個工具前，先讀它的 README，那裡有用法、設定和已知限制。本檔只記錄 README 沒寫、但在 repo 裡工作需要遵守的規則。整個 repo 只有這一份 CLAUDE.md，工具特有的注意事項寫在最下面的對應段落。

## Repo
- 新工具放在新的子資料夾，不另外建 repo。要建新 repo 前先問使用者。
- 機密（Discord Webhook 網址、身分組 ID 等）放在該工具資料夾的 `.env`，不能出現在任何被 commit 的檔案裡。這個 repo 是公開的。

## Git 與 PR
main 有分支保護，所有修改都透過 PR，由使用者審核並合併。

1. 從最新的 main 開分支：`git switch main && git pull && git switch -c <類型>/<簡短描述>`（例如 `fix/horn-cooldown`、`feat/new-keyword`、`docs/readme`）。
2. 在分支上修改、驗證、commit，可以分成多個 commit。
3. push 分支，用 `gh pr create` 開 PR。PR 說明要寫：改了什麼、為什麼、怎麼驗證的（附指令輸出），以及還沒驗證的部分。
4. 把 PR 連結交給使用者。不要自己合併 PR，不要在本機把分支合併進 main，也不要嘗試繞過分支保護。
5. 使用者合併後：`git switch main && git pull`，刪掉本機分支。

- 一個 PR 只做一件事。審核意見在同一個分支上修改再 push，不另開 PR。
- push 前檢查 diff 和歷史裡沒有 `.env` 的內容、token、email 或本機路徑。
- 不使用 git worktree，一律在主工作目錄切分支。原因：`maple-watcher/watcher.py` 從自己所在的資料夾讀取 `.env` 和 `horn_seen.json`，worktree 裡沒有這些檔案；而且本機背景程式需要能直接用分支的程式碼重啟（見下方 maple-watcher）。

## superpowers
這個 repo 啟用了 superpowers plugin（`.claude/settings.json`）。與它的預設行為不同的地方：

- 設計文件和實作計畫寫在 `docs/superpowers/`（已被 `.gitignore` 排除），不 commit。設計重點寫進 PR 說明。
- 收尾（finishing-a-development-branch）只走「push 並開 PR」。
- 小改動（改文字、調參數、加設定）直接做，不走 brainstorming 流程。

## maple-watcher/
- 測試：在 `maple-watcher/` 裡執行 `python -m unittest discover -s tests`。
- `--dry-run` 不會發到 Discord；`--test-discord` 會真的發一則訊息到頻道。
- `watcher.py` 從自己所在的資料夾讀取或寫入 `.env`、`config.json`、`chat.log`、`horn_seen.json`。其中只有 `config.json` 在 git 裡，其他檔案只存在本機。
- 遊戲擋掉了 PrintWindow 截圖，畫面擷取只能用 Windows Graphics Capture（`windows-capture` 套件）。
- Windows OCR 常有誤讀（已知的例子見 README 的「已知限制」）。調整辨識規則時，要用實際截圖驗證，不要憑猜測。

### 本機背景程式
`install-autostart.ps1` 建立的開機捷徑會用 `pythonw` 在背景執行工作目錄裡的 `watcher.py`，沒有視窗。

- 分支保護只限制 GitHub 上的 main。本機背景程式可以直接用分支的程式碼重啟，不用等 PR 合併。
- 切換分支會改變磁碟上的程式碼，背景程式下次重啟時會跑當時所在分支的版本。用分支重啟時，要告訴使用者本機目前停在哪個分支。
- 同時有多個未合併的 PR 時，可以開一個不 push 的本機整合分支（例如 `local/run-all`），把它們合併進來再重啟。PR 都合併後，切回 main 並 pull，確認 `git diff local/run-all main` 沒有差異，再刪掉整合分支。
- 重啟指令：
  ```powershell
  Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*watcher.py*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
  Start-Process (Join-Path ([Environment]::GetFolderPath('Startup')) 'maple-watcher.lnk')
  ```
  重啟後查看 `maple-watcher/chat.log` 最後幾行，確認有出現「已連接楓之谷視窗」。

## reminders/
- 單元測試：`powershell -NoProfile -ExecutionPolicy Bypass -File reminders\tests\unit-tests.ps1`
- 整合測試：`powershell -NoProfile -ExecutionPolicy Bypass -File reminders\tests\integration-tests.ps1`。會在工作排程器建立再刪除 `\game-macros-reminders-test\`。
