# reminders

用 Windows 工作排程器定時發提醒到 Discord 頻道。訊息格式為 `【群組】名稱`，例如 `【楓之谷】每日任務`。不 tag 身分組，也不記錄是否完成。

## 需求

Windows 10/11。不用裝任何東西，只用內建的 Windows PowerShell，不需要管理員權限。

## 設定

### 私人資訊：`.env`

複製 `.env.example` 成 `.env`，填入：

| 變數 | 說明 |
|---|---|
| `DISCORD_WEBHOOK_URL` | 頻道設定 → 整合 → Webhook → 複製網址 |

`.env` 已被 `.gitignore` 排除，不要公開。

### 提醒清單：`reminders.json`

複製 `reminders.example.json` 成 `reminders.json` 再修改。格式是一個 `reminders` 陣列，每筆提醒的欄位如下：

| 欄位 | 必填 | 說明 |
|---|---|---|
| `group` | 是 | 群組，訊息開頭的 `【】` 內容 |
| `name` | 是 | 提醒名稱。`group` 加 `name` 不能與其他筆重複 |
| `every` | 是 | `day`（每天）、`week`（每週）、`month`（每月） |
| `time` | 是 | `HH:mm`，24 小時制，本機時間 |
| `weekday` | `every=week` 時必填 | `mon` `tue` `wed` `thu` `fri` `sat` `sun` 其中之一。只接受單一值，要多天就寫多筆 |
| `day` | `every=month` 時必填 | 1 到 31 的整數，或 `"last"`（每月最後一天） |

- `group` 和 `name` 不可包含 `\ / : * ? " < > |`（它們會變成排程名稱），不可包含控制字元（換行、tab 等），也不可以 `-` 開頭（會被當成命令列參數）。
- 出現上表以外的欄位會視為錯誤（用來抓 `weekdays` 這類拼錯）。
- `day` 填 29、30、31 時，沒有那一天的月份會直接跳過（工作排程器的原生行為）。要每月月底提醒請用 `"last"`。

範例：

```json
{
  "reminders": [
    { "group": "楓之谷", "name": "每日任務", "every": "day", "time": "22:00" },
    { "group": "楓之谷", "name": "每週 Boss", "every": "week", "weekday": "wed", "time": "22:00" },
    { "group": "楓之谷", "name": "月初領獎勵", "every": "month", "day": 1, "time": "12:00" },
    { "group": "楓之谷", "name": "月底結算", "every": "month", "day": "last", "time": "12:00" }
  ]
}
```

## 使用

以下指令都要在 `reminders/` 資料夾裡執行（先 `cd reminders`）：

```
powershell -ExecutionPolicy Bypass -File install.ps1            # 依 reminders.json 建立排程
powershell -ExecutionPolicy Bypass -File install.ps1 -DryRun    # 只列出會建立的排程，不更動任何東西、不讀 .env
powershell -ExecutionPolicy Bypass -File send.ps1 -Test         # 發一則測試訊息到 .env 的 webhook
powershell -ExecutionPolicy Bypass -File uninstall.ps1          # 刪除所有提醒排程
```

- `send.ps1 -Test` 會真的發一則 `【測試】reminders 連線正常` 到頻道。
- `install.ps1` 每次都會先清掉資料夾裡舊的排程再依 json 重建。json 或 `.env` 有錯時會印出錯誤並結束（exit code 1），原本的排程不動。
- 排程放在工作排程器的 `\game-macros-reminders\` 資料夾，可以用「工作排程器」（`taskschd.msc`）查看。排程名稱格式是 `序號 群組 名稱`。
- 排程以目前登入的使用者身分執行，不存密碼。

## 注意事項

- **改了 `reminders.json` 要重跑 `install.ps1`**，排程不會自動更新。
- **把 repo 資料夾搬到別處要重跑 `install.ps1`**，排程裡記的是 `send.ps1` 的路徑。
- **要登入 Windows 才會發**。沒登入、關機或睡眠時不會發，**錯過的提醒不補發**。
- 發送失敗會重試，最多 3 次，間隔 10 秒。
- 紀錄寫在 `reminders.log`（與腳本同一個資料夾，不進 git），每行開頭是時間，接著是 `<時間> OK …` 或 `<時間> ERROR …`。
- 工作排程器裡的「上次執行結果」通常是 0，即使 Discord 發送失敗也一樣（排程透過 `conhost --headless` 隱藏視窗執行，不會傳回 exit code）。要確認有沒有發出去，請看 `reminders.log`。

## 測試

見 `CLAUDE.md` 的 reminders/ 段落。
