# Web Console Reference

## 入口與路由

- URL：`http://127.0.0.1:3030`。預設只有這台電腦連得到（issue 0034），見下方「誰連得到」
- Hash routes：`#/chat`（聊天）、`#/schedules`（排程）、`#/models`（模型）、`#/memory`（記憶）、`#/status`（狀態）
- 「設定」：存取 token 與外觀（跟隨系統、淺色、深色），只存在這個瀏覽器。網址帶 `?theme=light` 或 `?theme=dark` 時，那個視窗先用指定的外觀，不影響存下來的選擇；桌面控制程式用它帶入自己的外觀

## 主要 UX 行為

- 聊天：逐步顯示回覆，途中可以按「停止」。停止只結束這一則，不影響正在執行的排程；沒有得到回覆時顯示原因並保留輸入的文字。關閉頁面不等於停止，回覆照常存入記憶。往上捲動或用「跳到日期」查看舊對話
- 排程：頻率選每小時、每天、每週或自訂 cron，儲存前列出接下來三次執行時間。選單無法一字不差還原的 cron 以「自訂」開啟，原字串不變
- 模型：顯示目前有效的模型與來源，可以篩選、搜尋、套用與還原預設。和 Telegram 的 `/set_model` 寫同一個檔，影響網頁聊天、Telegram 與排程的新工作
- 記憶：搜尋、歷史與匯出
- 狀態：先列重點與最近的錯誤，`workspace/context/` 的原始快照預設收合

## Web 相關環境變數

```env
WEB_ENABLED=true
WEB_PORT=3030

# 主機上綁定的位址（Docker 部署）。預設只有這台電腦；0.0.0.0 代表所有網路介面
WEB_PUBLISH_ADDR=127.0.0.1

# 程式監聽的位址。Docker 部署在容器內固定要 0.0.0.0（Compose 的預設值），不用設定；
# 直接在主機執行 npm run dev / start 時預設 127.0.0.1
# WEB_BIND=

# 若設定，/api/* 需帶 Authorization: Bearer <token>
WEB_AUTH_TOKEN=

# true 時：從內網直接連入的請求可略過 token；經過代理轉送的一律要 token
WEB_TRUST_PRIVATE_NETWORK=false

# 除了 localhost 與 IP 位址之外允許的主機名稱，逗號分隔
WEB_ALLOWED_HOSTS=

# Dashboard 告警門檻（error count >= N 顯示紅色告警）
WEB_ALERT_ERROR_THRESHOLD=1

# Runner 成功率低於此值 (%) 顯示橘色告警
WEB_ALERT_RUNNER_SUCCESS_WARN_THRESHOLD=80

# 未設定時預設回退 ALLOWED_USER_ID（與 Telegram 共用記憶與排程）
WEB_USER_ID=
```

## 誰連得到

`/api/*` 依序檢查（`src/web/request-guard.ts`）：

1. 帶有效 token：放行，不再檢查其他條件。
2. 設了 `WEB_AUTH_TOKEN` 但沒帶有效 token：回 401。只有 `WEB_TRUST_PRIVATE_NETWORK=true`、實際連線來源是內網，而且沒有任何代理轉送標頭時才繼續。來源只看連線本身，`X-Forwarded-For` 與 `Host` 不能用來證明自己在內網。
3. 主機名稱必須是 `localhost`、IP 位址或 `WEB_ALLOWED_HOSTS` 登記的名稱，否則回 403。
4. 請求必須來自 Web Console 自己的頁面，其他網站送來的回 403。curl 這類沒有瀏覽器標頭的工具不受影響。

`GET /api/debug/version` 不適用內網免 token。

常見情況：

- 讓區網的其他裝置使用：`.env` 設 `WEB_PUBLISH_ADDR=0.0.0.0` 與 `WEB_AUTH_TOKEN`，執行 `docker compose up -d`，再到那台裝置的「設定」填 token。
- 經反向代理使用：必須設 `WEB_AUTH_TOKEN`。
- 對外開放卻沒有設 token：啟動 log 與頁面上方都會顯示警告。

## API 清單

- `GET /api/health`
- `GET /api/debug/version`（回傳目前容器版本與啟動時間，供除錯）
- `POST /api/chat`
- `POST /api/chat/stream`（SSE: `start` / `status` / `chunk` / `usage`，最後以 `done`、`stopped` 或 `error` 其中一個結束）
  - `start` 帶 `requestId`，供停止使用
  - `done` 帶 `failed: true` 代表 `reply` 是逾時、限流或上游錯誤的說明，不是模型的回答
- `POST /api/chat/stop`：`{ requestId }`，只停止這一則。送出 `stopped` 時這一則已經中止；經 runner 執行時，runner 收到斷線後終止子程序，下一則在 runner 排隊等它收尾，不會同時執行。已經結束的回 404
- `GET /api/memory/stats`
- `GET /api/memory-health`
- `GET /api/memory/recent`
- `GET /api/memory/stream`（SSE: `snapshot` / `update` / `ping`）
- `GET /api/memory/search`
- `GET /api/memory/history?offset=0&limit=20`
- `GET /api/memory/export?format=json|csv`
- `GET /api/schedules`：每筆帶 `nextRun`（毫秒；停用時是 `null`），另有排程使用的 `timezone`
- `POST /api/schedules/preview`：`{ cron }`，回傳接下來三次執行時間，不會建立排程
- `POST /api/schedules`、`PUT /api/schedules/:id`：欄位有問題時回 400，`fields` 逐欄說明
- `DELETE /api/schedules/:id`
- `POST /api/schedules/toggle`
- `POST /api/schedules/reload`
- `POST /api/reflect`
- `GET /api/model`：目前有效的模型與來源（`override`／`base`／`none`）
- `GET /api/models`：`opencode models` 的清單；取不到時回 502 並附原因
- `POST /api/model/apply`：`{ model }`，只接受目前清單裡的模型；`POST /api/model/reset`：移除 override
- `GET /api/status`

補充：

- cron 採 5 欄位（`minute hour day month weekday`）
- 前端匯出以標頭帶 token 下載，不放進網址；`?token=` 參數仍可用於指令工具
- Status 頁會額外顯示 `memory-status.md`，可用來觀察 archive gap
- `memory-status.md` 與 `GET /api/memory-health` 是同一份報告。`archive.source` 是 `local`（有設定 `MEMORIA_ARCHIVE_DB` / `MEMORIA_HOME`，或預設路徑存在）或 `remote`（官方 Compose 的拆分部署，本服務不讀 memoria 的 volume）；`archive.status` 是 `ok` / `unavailable` / `error`，原因寫在 `archive.detail`。封存沒讀到時，封存統計與 `estimatedGapRecent24h` 是 `null`（markdown 顯示 `unknown`），不是 0
- 本機的運作資料庫（`operational`，`moltbot.db`）也有 `status`（`ok` / `unavailable` 檔案不存在 / `error` 檔案在但讀不了）與 `detail`。不是 `ok` 時，該區塊的數字是 `null`（markdown 顯示 `unknown`），`estimatedGapRecent24h` 也是 `null`。讀不了只寫在報告裡，不記 runtime issue
- 報告只有運作資料庫與封存兩個區塊。`data/memory.db` 的檢索、回填與一致性區塊已隨 issue 0022 移除，`memory.db` 存在時也不讀；`GET /api/memory-backfill/report` 回 404
- `memoria-status.md` 的「Recall Metrics by Version」是聊天召回依 TeleNexus 版本的彙總，資料在 `moltbot.db`，跨重啟累積、保留 30 天；上方的「Recall Telemetry」只有記憶體裡最近 50 筆，重啟就歸零。這一節列出目前版本，以及保留期內最近的前一個版本，用來比較升級前後：
  - `Recalls` 是召回次數，含失敗。它計的是召回，不是訊息：接續的 session 失效、改開新 session 時，同一則訊息會重新組 prompt 而召回兩次。
  - `Hit Rate` 是 Memoria 有回傳結果的比例。
  - `Injected Rate` 是結果實際交給 prompt 組裝的比例：被注入判準丟棄的不算，包括信心低於 `MEMORIA_RECALL_MIN_CONFIDENCE`，以及內容 token 不到 2 個（issue 0019）。
  - `Degraded Rate` 是語意索引退回字面召回的比例。
  - 三個比例的分母都是成功的召回次數，失敗另列。成功少於 20 次時顯示 `unknown` 並附 n，不顯示成 0%；讀取資料庫失敗時顯示 `Status: error` 與原因。
  - 遷移舊記憶的時間點不會自動標出，請以升級後的版本為界比較。
- `workspace/context/` 的各個 snapshot 各自產生、各自寫入：其中一個失敗時它保留上一次的內容，其他照常更新。某個 snapshot 由成功轉為失敗時記一次 `context-snapshot:<檔名>` runtime issue（會出現在 `error-summary.md`），持續失敗不重複記，恢復時 log 印一行「已恢復更新」。這個訊號預設不會推 Telegram 告警：ErrorAlerter 要同一個 scope 在時間窗內累積到門檻（預設 10 分鐘 3 次），而每個 snapshot 每次轉為失敗只記 1 筆。整個 context 目錄寫不進去時（例如權限錯誤），`error-summary.md` 本身也不會更新，要看服務 log 的 `[System] Failed to write context snapshot`，或 `runtime_issues` 資料表

## 前端實作摘要（Plain Vanilla）

- 純 HTML/CSS/JavaScript（無建置框架）
- ES6 Modules
- 每個頁面只建立一次，切換時顯示或隱藏，所以串流與輸入到一半的內容會保留
- 不載入任何外部資源；CSP 只允許自己的檔案，並禁止被其他網站嵌入
- 伺服器回傳的文字以 `utils/dom.js` 的 `el()` 寫入；只有對話內容經 `utils/markdown.js` 跳脫後轉成 HTML

主要目錄：

```text
src/web/public/app/
├── main.js          # 啟動、路由、設定與全域警示
├── styles.css       # 樣式與深淺色
├── services/        # 資料存取層
├── views/           # 頁面渲染與互動
└── utils/           # 共用工具（cron.js、format.js、markdown.js 是純函式，有單元測試）
```

## Build Metadata（可選）

若希望 `/api/debug/version` 回傳實際 git SHA 與 build time，可在 build 時注入：

```bash
APP_GIT_SHA=$(git rev-parse --short HEAD) \
APP_BUILD_TIME=$(date -u +%Y-%m-%dT%H:%M:%SZ) \
docker compose up -d --build
```

或直接使用已自動化腳本（依情境分流）：

```bash
# 日常最快（不 build）
npm run docker:up

# 有程式碼變更需要重建 telenexus
npm run docker:up:build

# 需要 /api/debug/version 帶入 gitSha/buildTime
npm run docker:up:meta
```

相容別名：`npm run docker:up:telenexus`（等同 `docker:up:meta`）。
