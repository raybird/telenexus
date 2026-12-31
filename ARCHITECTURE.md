## 架構概覽

最後驗證日期：2026-11-17（模型面板與 tunnel-manager 相關條目，issue 0030）；2026-11-12（網頁閱讀相關條目，issue 0024）。

TeleNexus 目前是一套本地 AI control plane，而不是單純的 Telegram bot。

系統主要由四層組成：

- 互動層：Telegram Bot、Web Console、模型面板（Telegram Mini App，經按需開啟的 Quick Tunnel）
- 協調層：訊息管線、命令路由、記憶注入、排程
- 執行層：本地 provider 執行與 `agent-runner`
- 觀測層：`workspace/context/` 狀態快照、runner audit、memory intent / prompt telemetry、**錯誤事件持久化 (`runtime_issues` 表) 與 Telegram 主動告警**

## 核心模組

### 入口與協調

- `src/main.ts`
  - 啟動 Telegram connector、MemoryManager、Scheduler、MemoriaSyncBridge、Web server
  - 建立聊天 prompt builder，決定 chat / scheduler 是否改走 runner
  - 以 `startPinnedStatus()` 啟動釘選訊息：訂閱 event-bus 更新，並在 context 快照計時器每輪檢查 24 小時錯誤數
  - `PANEL_ENABLED` 時啟動面板伺服器與 `PanelController`；Telegram 初始化後先 `boot()`（停掉殘留 Tunnel、還原選單），再開始輪詢 Tunnel 狀態與閒置計時
- `src/core/message-pipeline.ts`
  - 一般聊天主流程
  - 處理 queue、thinking placeholder、附件合併、prompt 準備、AI 回覆正規化、記憶落盤
  - 串流回覆透過 `TelegramStreamRenderer`，finalize 輸出 MarkdownV2 格式
  - 回合結果帶 `replyParts`（以 tool-calls 結束的 step 文字為過程、最後一個 step 為結論，issue 0028）時，`toFoldedReply()` 逐段移除 SEND_FILE 與 MEMORY_INTENT，交給 `Connector.sendFoldedReply()` 以結論在前、過程摺疊的版面送出；儲存、摘要與 Memoria 同步仍用全文
- `src/core/command-router.ts`
  - 處理 `/new`、`/abort`、排程類指令、檔案回傳等命令流
  - dispatch 前諮詢 `InteractionGuard`，多步驟流程中封鎖非白名單指令
- `src/core/execution-queue.ts`
  - Per-user 優先佇列（high / normal / low），確保同一用戶串行執行
  - `cancel(userId)` 中止當前任務並傳遞 `AbortSignal` 到底層 spawn 子程序
- `src/core/message-pipeline-preflight.ts`
  - 命令前置處理、queue 提示、active agent 選擇

### Provider 與執行層

- `src/core/config-loader.ts`
  - `loadAiConfig()` 合併 `ai-config.yaml` + `data/ai-config.override.yaml`
  - telenexus 與 agent-runner 共用同一份邏輯，消除 override 不一致問題
- `src/core/agent.ts`
  - `DynamicAIAgent` 會在每次請求時讀取 `ai-config.yaml`（透過 config-loader）
  - 以 Opencode 作為唯一 AI 執行後端
  - 可優先走 runner，並在 runner 失敗時 fallback 到本地執行
  - 內建 runner circuit breaker、passthrough command 改寫
- `src/core/opencode.ts`
  - 封裝 Opencode CLI 呼叫；stream / non-stream 路徑均透過 `opencode-event-parser` 解析事件
  - 聊天工作 env 合併固定 Chrome DevTools MCP，不覆寫持久設定；公開網頁先 webfetch，JS 正文先用 `telenexus-moli-fetch`，讀不到才按需使用工作專屬瀏覽器
- `scripts/browser-mcp-launcher.mjs`
  - 工作專屬 MCP／Chrome／臨時 profile 所有權與退出收尾；容器 init 回收退出的孤兒，沒有全域 browser close
- `scripts/moli-fetch.sh`（映像內為 `telenexus-moli-fetch`）
  - 2026-11-12（issue 0024）：JS 正文的第一選擇。以固定參數呼叫內建 Moli、封鎖內網、30 秒硬逾時、自己的暫存目錄與獨立 session 的清理程序；結束碼非 0 或讀不到所需正文時才改用 Chrome MCP
- `src/core/opencode-event-parser.ts`
  - 共用 `interpretEvent()` dispatch table；兩條路徑從同一份 schema 取 text / statusText / stats，以及上游 `error` 事件的狀態碼（`upstreamError`）
- `src/core/cli-agent-base.ts`
  - stream 生命週期基底；偵測空輸出類型（`no_events` / `tool_only` / `text_filtered_out`）並採對應策略
  - 上游回 `error` 事件的回合由 `buildUpstreamErrorResult()` 轉成 `upstream-error` 失敗，串流與非串流共用
  - 監聽 `options.signal`（`AbortSignal`），收到 abort 時 kill spawn 子程序並回傳 `⏹️ 任務已被使用者中止`
- `src/telegram/render/markdown-v2.ts`
  - 以 `remark-parse` AST walking 將 Markdown 轉成 MarkdownV2 entities
  - 輸出自動 escape 特殊字元；`chunkMarkdownV2` 於 4096 字元邊界切分，保留 code block 完整
- `src/telegram/render/folded-reply.ts`
  - `buildFoldedMessages()`：聊天與排程共用的摺疊版面。過程收進可展開引言（第一行 `**>過程`、段落之間空一個引言行、結尾 `||`）；超過 4096 字時結論照 `chunkMarkdownV2` 切段，過程另起一或多則完整引言
  - 帶過程的訊息附原文組成的純文字版本，`TelegramConnector` 遇 parse error 時改送它，不露出引言標記
- `src/runner.ts`
  - `agent-runner` HTTP 服務
  - 接收 `/run` 任務，實際執行 chat / summarize
  - 維護 runner audit 與 runner status
  - 回覆完成前的 HTTP 斷線會中止工作，連同 client AbortSignal 傳遞，使用者取消不轉 local fallback

### 記憶與長期脈絡

- `src/core/memory.ts`
  - SQLite 訊息儲存、history、summary、search、schedule source of truth
- `src/prompt/builder.ts`
  - 建立 full / compact prompt
  - 組 recent history、SAR anchors、semantic summaries
  - Full mode 時額外注入 `systemSummary`（系統狀態）與 `skillsHint`（技能索引）
  - 2026-11-12（issue 0024）：full／compact／minimal 都帶【網頁讀取】順序（webfetch → `telenexus-moli-fetch` → `telenexus_browser`），模型沒載入 `web-reading` 技能時也看得到
- `src/core/prompt-build.ts`
  - 決定 full / compact / minimal prompt 模式
  - 控制 compact prompt 是否注入 memory context
- `src/core/memoria-sync.ts`
  - 對話成功後背景 POST 到 Memoria HTTP 服務 (`/v1/remember` @ `MEMORIA_ENDPOINT`)
  - hook queue 保留為離線重試緩衝;POST 失敗的 payload 留存待重灌
- `src/core/memoria-recall.ts`、`src/core/memoria-recall-query.ts`
  - 聊天召回：問句先拿掉疑問詞與虛詞再送 `/v1/recall`
  - Compose 預設 `MEMORIA_RECALL_MODE=vector`，融合多語語意與字面搜尋；索引未就緒時走字面搜尋，查詢失敗時維持可觀測的字面降級
  - 注入判準是 confidence 達 `MEMORIA_RECALL_MIN_CONFIDENCE`，而且第一筆 snippet 含 2 個以上內容 token（issue 0019）
- `docker/memoria-entrypoint.mjs`
  - 監督 HTTP 服務及序列背景索引工作：官方 payload builder → 本機低負載 vector ingest → 成功後提交獨立游標；`MEMORIA_VECTOR_ENABLED=0` 時只跑 HTTP 服務
  - 歷史索引與新對話增量均保存在既有 Memoria 資料掛載；模型與依賴在映像建置時預載，執行時不下載
- `docker/memoria-vector-ingest.mjs`
  - 沿用官方向量格式與多語模型；單執行緒、每批 2 筆交易寫入、批次間休息，已保存的相同內容在重試時跳過
  - 只索引聊天記憶：`scheduler:` scope 的 session、記憶節點與決策不建向量（聊天召回只查 `user:`）；不建 DiskANN 索引，啟動後第一輪移除舊索引與排程向量並 `VACUUM`
  - 配合容器 0.5 CPU 配額與不含正文的進度檔，避免整批先計算完才寫入而失去續跑進度
- `docker/memoria-vector-recall.mjs`
  - Memoria 的 `MEMORIA_VECTOR_RECALL_CMD`：首次全量索引完成前不載入模型，直接回空；之後以精確掃描取最近的 100 筆，濾掉距離過遠的結果
- `src/prompt/memoria-capability.ts`
  - Memoria 可用時，在 full／compact／minimal 三種聊天模式都要求判斷是否有合格的規則、決策或技巧；沒有則回報 none
- `src/services/memory-health.ts`
  - 記憶健康報告（`memory-status.md`、`/api/memory-health`）：運作資料庫 `moltbot.db` 與 Memoria 封存兩個區塊
  - `data/memory.db`、`mcp-memory-libsql` 與記憶回填已退役（issue 0022），見 `docs/configuration-reference.md`

### 排程與 Web

- `src/core/scheduler.ts`
  - 管理使用者 schedule、系統排程、silence reflection
  - 排程輸出同樣會寫入記憶並可 enqueue Memoria sync
  - 以 `chatStructured()` 執行，結果一律經 `sendFoldedReply()` 以 MarkdownV2 送出，第一行是 `🕐 [排程: 名稱]`；有過程時與聊天相同摺疊
- `src/web/server.ts`
  - 提供 chat、memory、schedule、model、status API
  - 提供 SSE stream 與靜態 Web Console
- `src/web/request-guard.ts`
  - `/api/*` 的存取檢查：token、內網來源、主機名稱與請求出處
- `src/web/model-routes.ts`、`src/web/schedule-input.ts`
  - 模型 API（與面板共用 `model-config.ts`）與排程欄位檢查
- `src/web/public/app/*`
  - 純 vanilla JS 的前端頁面與資料服務

- `src/services/activity-server.ts`
  - 容器內 `127.0.0.1:3041` 回報執行中與排隊中的工作數，給桌面控制程式查詢

### 模型設定與面板（issue 0030）

- `src/core/model-config.ts`
  - `/model`、`/models`、`/set_model`、`/reset_model` 與面板共用的模型設定服務：讀取有效模型與來源（`describeAiConfigModel()`，與 `loadAiConfig()` 同一套合併規則）、列出 `opencode models`、驗證 ID 格式、以暫存檔加 rename 寫入或清除 `data/ai-config.override.yaml`
- `src/web/panel-server.ts`
  - 面板專用的 HTTP 伺服器（容器內 3040），Quick Tunnel 只接這個連接埠，所以它就是整個公開面：`/panel/health`、`/panel/` 靜態頁（`src/web/panel-public/`）、`/panel-api/login` 與需要憑證的 `state`、`models`、`apply`、`reset`；其餘一律 404，Web Console 的頁面與 `/api/*` 不在這裡
- `src/web/panel-auth.ts`
  - 驗 Telegram Mini App 的 `initData`（以 Bot Token 導出的 HMAC、10 分鐘有效、只接受 `ALLOWED_USER_ID`），換發只存在記憶體的 Bearer 憑證
- `src/services/panel-controller.ts`
  - 入口的生命週期：`/panel` 請 tunnel-manager 開 Tunnel，網址就緒且通過外部健康檢查後，才把私聊的選單按鈕設成 Mini App；網址換代時作廢所有憑證；Tunnel 中斷、30 分鐘沒有經過驗證的請求（寫入中不算）或 `/panel_close` 時關閉 Tunnel、作廢憑證、還原選單
- `src/tunnel/tunnel-client.ts`
  - telenexus 呼叫 tunnel-manager 內部 API 的客戶端，每次呼叫重讀共用 volume 裡的金鑰
- `src/tunnel-manager.ts`、`src/tunnel/tunnel-manager.ts`、`src/tunnel/tunnel-api.ts`
  - 獨立的 `tunnel-manager` 服務（同一個主映像、不同命令）：管理 cloudflared 子程序（停止／啟動中／就緒／失敗）、從輸出取得網址、確認外部能連到面板才算就緒；內部 API（`/tunnel/start`、`status`、`stop`）以每次啟動重新產生的金鑰認證

### 可觀測性

- `src/services/event-bus.ts`
  - `emitEvent(type, payload)` — 同步 append NDJSON 到 `workspace/context/events.jsonl`
  - 日期跨越時自動 rotate 為 `events-YYYY-MM-DD.jsonl`；保留 7 天
  - 提供 in-process pub/sub hooks 給 event-projector 即時觸發
- `src/services/event-projector.ts`
  - 訂閱 event-bus；在 `schedule_*` / `runtime_issue` / `request_done` 等事件時立即觸發 context snapshot
  - 取代純輪詢，讓關鍵 markdown 快照即時更新
- `src/services/context-snapshots.ts`
  - 定期（`CONTEXT_REFRESH_MS`，預設 60s）或由 event-projector 觸發，寫出 runtime/provider/scheduler/error/memory/memoria/prompt session 快照
- `src/services/prompt-session-telemetry.ts`
  - 記錄 prompt 長度、memory 注入量、prompt mode
- `src/services/memory-intent-telemetry.ts`
  - 記錄模型輸出的 `[[MEMORY_INTENT:...]]` 結構化觀測
- `src/services/issue-store.ts`
  - 將 `recordRuntimeIssue` 事件寫入 SQLite `runtime_issues` 表（7 天保留、每 6h 清理）
  - 提供 `Past 24h by Scope` 與 `Rate-limit Issues (24h)` 給 `error-summary.md`
- `src/services/recall-metrics-store.ts`
  - 將每次聊天召回的結果寫入 SQLite `memoria_recall_events` 表（30 天保留、啟動時與每 6h 清理；不存問句、內容與使用者 ID）
  - 提供依版本彙總的召回指標給 `memoria-status.md` 的 `Recall Metrics by Version`
- `src/services/error-alerter.ts`
  - 滑動視窗統計 per scope 錯誤頻率，超過閾值即推 Telegram 給 `ALLOWED_USER_ID`
  - 環境變數：`ERROR_ALERT_THRESHOLD` / `ERROR_ALERT_WINDOW_MS` / `ERROR_ALERT_COOLDOWN_MS`
- `src/services/chat-session-store.ts`
  - 每位使用者的聊天 opencode session 綁定，存於 `data/chat-session-state.json`；只有 telenexus 寫入，Telegram 與 Web Console 的 pipeline 共用同一個實例；opencode session 保留期清理唯讀讀取它，保護綁定中的 session
  - 聊天以 `-s <id>` 接續綁定的 session，不用 `-c`（`-c` 接的是最後被更新的 session，排程與健康探針都會搶走它）
- `src/services/opencode-session-retention.ts`
  - 每小時刪除最後更新早於保留期（`OPENCODE_SESSION_RETENTION_DAYS`，預設 30 天）的頂層 opencode session，每次最多 100 個、最舊的優先；綁定中的聊天 session 一律保留，綁定狀態檔讀不到就跳過該次清理
  - 只清理 TeleNexus 執行 opencode 的目錄（專案目錄與其下的 `workspace`）裡的 session；在主機上執行時，其他專案的 session 不受影響
  - 一律經 opencode 的 CLI（`opencode db` 只讀查詢、`opencode session delete`、`opencode db VACUUM`、`opencode db "PRAGMA wal_checkpoint(TRUNCATE)"`）；可回收頁數達兩成、本服務沒有任務、全庫最近 5 分鐘沒有 session 更新時回收空間，一天最多一次；回收後截斷 WAL，沒成功就在之後閒置的輪次重試
  - agent-runner 一律執行，telenexus 只在沒有 `RUNNER_ENDPOINT` 時執行；兩邊同時清理時，`Session not found` 視為已刪除
- `src/services/interaction-guard.ts`
  - Per-user in-memory 多步驟互動狀態；`start / getState / isCommandAllowed / clear`
  - `CommandRouter` dispatch 前諮詢；`/abort` 自動 clear
- `src/services/pinned-status-manager.ts`
  - 訂閱 event-bus，維護一則釘選狀態訊息（model、排程數、異常數、記憶庫大小）
  - 節流 5s 避免 flood；`PINNED_STATUS_ENABLED=false` 可停用
- `src/services/pinned-status.ts`
  - `countRecentErrors()`：`runtime_issues` 最近 24 小時的列數，與 `error-summary.md`「Past 24h by Scope (persisted)」同一個查詢；讀不到時回傳 null，釘選訊息顯示 `unknown`
  - `startPinnedStatus()`：事件更新延到 microtask 才計算，才算得到剛寫入的 runtime issue；`refresh()` 只在錯誤數改變時更新，閒置時錯誤過期也會往下掉

## 主要資料流

### 1. 一般聊天

1. 使用者從 Telegram 或 Web Console 發送訊息
2. 訊息被轉成 `UnifiedMessage`
3. `CommandRouter` 先諮詢 `InteractionGuard`（封鎖多步驟流程中的非白名單指令），再處理命令型輸入；未命中才進一般聊天
4. `message-pipeline` 寫入 user message，決定 prompt mode，並讀取該使用者綁定的聊天 session
5. `buildPrompt` 視情況注入 memory context 與 Memoria capability hint；接續綁定的 session 時不放「近期對話」
6. `DynamicAIAgent` 依 `ai-config.yaml` 選 provider，並決定走 runner 或 local；以 `-s` 接續綁定的 session，綁定的 session 不存在時改開新 session 重跑
7. 回覆經正規化後送回 connector（有過程時結論在前、過程摺疊），並持久化到記憶；綁定更新為這一回合的 session
8. 成功回合可觸發 memory intent telemetry、prompt session telemetry、Memoria sync

### 2. 排程任務

1. `Scheduler` 從 SQLite 載入啟用中的 schedules
2. Cron 觸發後組裝排程 prompt
3. 任務透過同一個 `AIAgent` 介面執行，可配置為 local 或 runner
4. 輸出以 MarkdownV2 送到 connector（有過程時與聊天相同摺疊），並以全文同步寫入 memory / Memoria

### 3. Web Console

1. 使用者從 `#/chat`、`#/schedules`、`#/models`、`#/memory`、`#/status` 操作
2. 前端呼叫 `src/web/server.ts` 提供的 `/api/*`，先經 `request-guard.ts` 檢查
3. Web chat 走與 Telegram 相同的 message pipeline；停止時以 `src/core/turn-control.ts` 只結束這一則，不動同一位使用者的排程
4. Status 頁直接讀取 `workspace/context/*.md` 的結構化快照

### 4. 模型面板

1. 管理員在私聊輸入 `/panel`，`CommandRouter` 交給 `PanelController.open()`
2. telenexus 經內部 API 請 `tunnel-manager` 啟動 cloudflared；網址就緒且外部能連到 `/panel/health` 後回傳
3. `PanelController` 作廢舊憑證，把私聊的選單按鈕設成指向新網址的 Mini App「模型設定」
4. Mini App 以 `initData` 登入換得憑證，經同源的 `/panel-api/*` 讀取設定與清單、套用或恢復預設；寫入走 `model-config.ts`，新的聊天與排程讀到同一個值
5. 閒置 30 分鐘、Tunnel 中斷或 `/panel_close` 時，停掉 Tunnel、作廢憑證、還原選單

### 5. 桌面控制程式（issue 0035、0036、0037）

1. `desktop/telenexus_desktop/` 執行在主機上，不在容器裡。視窗只負責顯示與確認：`app.py` 是視窗與操作的確認，`overview.py`、`updates.py`、`log_view.py`、`settings.py` 是四個頁面，`operation.py` 是前兩頁共用的進度，`logs.py` 讀取並遮蔽執行紀錄，`config.py` 記住管理的部署與外觀，`theme.py` 與 `style.css` 是配色與字型。`deployment.py` 以部署目錄執行 `docker compose`
2. 停止或升級前，`Deployment.work()` 以 `docker compose exec` 讀 telenexus 的 `127.0.0.1:3041/activity`（`src/services/activity-server.ts`，佇列數量）與 runner `/health` 的 `activeRuns`；查不到就是無法判斷，不當成閒置
3. 操作由 `worker.py` 在自己的 session 執行，持有檔案鎖並寫進度檔；視窗每秒讀進度檔，所以關閉視窗不影響操作
4. `upgrade.py` 依序下載、停止、備份、檢查備份、執行目標版本的 `scripts/install.sh --upgrade`、核對健康與版本；`_recover()` 接住停止服務之後的所有例外：部署檔沒動過就恢復服務，動過就提供 `restore.sh`
5. `installer.py` 是安裝與更新桌面程式的唯一流程，一行指令（`scripts/install-desktop.sh`）、部署目錄的 `desktop/install.sh`、視窗的更新與服務升級後的更新都走它：比較版本、以新版執行一次 `--check`、兩個目錄一次對調。版本來自打包時寫入的 `desktop/VERSION`，沒有版本視為最舊
6. 更新後，視窗正常結束再以同一個程序換成新版；升級服務前的更新會帶 `--upgrade`，新視窗接著顯示升級確認

## Prompt 與記憶策略

目前 prompt 並不是每輪都塞完整上下文，而是依訊息型態切換：

- `full`
  - 週期性注入完整 prompt 與 memory context
  - 額外注入 `【系統狀態】`（活躍排程數、最近 15 分鐘異常筆數、記憶庫大小）與 `【可用技能索引】`（來自 `workspace/context/skills-summary.md`）
- `compact`
  - 後續對話的輕量 prompt
  - 只有在問題明顯需要歷史規則、決策、設定時才注入 memory context
- `minimal`
  - 短 follow-up，避免不必要膨脹
- `passthrough`
  - slash command 直接傳遞給底層 CLI，不包裝 TeleNexus prompt

長期記憶則由兩段組成：

- TeleNexus 自己的 SQLite memory / SAR retrieval
- 可選的 Memoria CLI 背景同步與長期補強

## Runner 模式

目前實作支援 chat 與 scheduler 分開決定是否走 runner：

- `CHAT_USE_RUNNER_PERCENT`
  - 控制聊天有多少比例改走 runner
- `CHAT_USE_RUNNER_ONLY_USERS`
  - 控制聊天 runner 白名單
- `SCHEDULE_USE_RUNNER`
  - 控制排程是否固定走 runner

Compose 另有 `tunnel-manager`（模型面板的 Quick Tunnel）與 `memoria` 兩個輔助服務；`tunnel-manager` 不讀 `.env`、不掛 data，與 telenexus 只共用一個存放內部 API 金鑰的 volume（telenexus 唯讀，agent-runner 不掛）。

`DynamicAIAgent` 在 runner 模式下具備：

- HTTP `/run` 呼叫
- timeout 控制
- 連續失敗計數與 cooldown
- 失敗後 fallback 到 local
- `/compress` 與 `/compact` 對 Opencode 的 passthrough 轉換

## Context Snapshot

目前真正提供給 agent 與維護者看的系統狀態，不是直接暴露 `src/`，而是由 orchestrator 寫出這些檔案：

- `workspace/context/runtime-status.md`
- `workspace/context/provider-status.md`
- `workspace/context/scheduler-status.md`
- `workspace/context/error-summary.md`
- `workspace/context/memory-status.md`
- `workspace/context/memoria-status.md`
- `workspace/context/prompt-session-status.md`
- `workspace/context/memory-intent-status.md`
- `workspace/context/runner-status.md`
- `workspace/context/runner-audit.log`

## 擴充建議

- 新增 provider：實作 `AIAgent` 介面並接入 `DynamicAIAgent`
- 新增命令：擴充 `CommandRouter`
- 新增 Web 視圖：在 `src/web/public/app/views/` 與對應 service 擴充
- 新增記憶治理規則：優先補 `summary metadata`、SAR ranking

## 文件對照

- 專案首頁與定位：`README.md`
- 配置與 runner/session：`docs/configuration-reference.md`
- Web Console：`docs/web-console-reference.md`
- 記憶系統與 SAR：`docs/summary-aware-retrieval-plan.md`
- runtime 邊界與模型面板的公開面：`docs/runtime-boundary-and-security.md`
