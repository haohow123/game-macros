# maple-watcher

新楓之谷（台版）聊天室監控，偵測到以下訊息時發到 Discord 頻道：

- **馬天**：系統區出現「贊助了特別演出」→ tag 身分組，附系統區截圖。
- **喇叭集資**：喇叭區出現 `horn_keywords`（預設「集資」）→ 不 tag，附喇叭區截圖。
  每一則喇叭只通知一次（用時間戳＋內容判斷是不是同一則，不看 OCR 讀到的 ID）；
  同一個人發的新喇叭每則都會通知。

## 原理

- 用 **Windows Graphics Capture** 擷取楓之谷「獨立聊天室視窗」本身的畫面（被其他視窗蓋住也可以，但不能最小化）。
- 用 Windows 內建 OCR（繁體中文）辨識文字。
- 只讀畫面像素，不碰遊戲程式、記憶體或封包。

## 安裝

需要 Python 3.10+、Windows 10 1903 以上（含繁體中文 OCR，台灣地區的 Windows 預設就有）。

```
pip install -r requirements.txt
```

### 私人資訊：`.env`

複製 `.env.example` 成 `.env`，填入：

| 變數 | 說明 |
|---|---|
| `DISCORD_WEBHOOK_URL` | 頻道設定 → 整合 → Webhook → 複製網址 |
| `DISCORD_MENTION_ROLE_ID` | 馬天通知要 tag 的身分組 ID（開發者模式下右鍵身分組 → 複製 ID），留空則不 tag |

`.env` 已被 `.gitignore` 排除，不要公開。

### 一般設定：`config.json`

| 欄位 | 說明 |
|---|---|
| `attach_screenshot` | 是否附上聊天室截圖 |
| `until` | 監控到哪一天為止（含當天，`YYYY-MM-DD`），過了會自動停止並移除開機自動啟動 |
| `horn_keywords` | 喇叭區要偵測的關鍵字清單 |

## 使用

雙擊 `run.bat`，或：

```
python watcher.py                # 開始監控
python watcher.py --dry-run      # 只印出偵測結果，不發 Discord
python watcher.py --test-discord # 發一則測試訊息
```

- 楓之谷的聊天室要拉出成獨立視窗。
- 啟動時聊天室裡已經有的舊訊息不會發送。
- 同一時間只會有一個 watcher 在跑，重複啟動會自動結束。

### 開機自動啟動

```
powershell -ExecutionPolicy Bypass -File install-autostart.ps1    # 登入 Windows 時在背景啟動（無視窗）
powershell -ExecutionPolicy Bypass -File uninstall-autostart.ps1  # 移除並停止背景程式
```

背景模式會等待楓之谷開啟才開始監控，遊戲關閉後回到等待狀態。
- 所有偵測紀錄寫在 `chat.log`。程式遇到錯誤（例如切角色時聊天室視窗剛好消失）不會停掉，會把錯誤內容記在 `chat.log` 後自動重新連接；同樣的錯誤 10 分鐘內只記一次。
- 按 Ctrl+C 或關掉視窗結束。

## 已知限制

- Windows OCR 對小字的英數 ID 不穩定，所以偵測到訊息後會把 ID 那一行用多種裁切／放大重讀並多數決。仍可能讀錯，附圖可以看到正確名稱。
- 「贊」字經常辨識不出來，所以偵測規則以「助了特別演出」為準。
- 紫底喇叭上的「資」常被讀成「窅」或整個漏掉，關鍵字比對有容錯規則（`KEYWORD_PATTERNS`）。
- 遊戲有時會重建聊天室視窗，程式每 10 秒會重新檢查並自動切換。
