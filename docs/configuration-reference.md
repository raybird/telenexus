# Configuration Reference

最後驗證日期：2026-12-30（Memoria 召回的斷詞來源，Memoria 3.2.0）；2026-12-09（`MEMORIA_RECALL_TOP_K`，issue 0033）；2026-11-17（model 切換與模型面板兩節，issue 0030）；2026-11-12（OpenCode 網頁閱讀一節，issue 0024）；其餘各節見各自的日期。

## OpenCode 網頁閱讀與工作專屬 MCP

2026-10-04：OpenCode 聊天（串流／非串流、local／runner）沿用 webfetch 讀普通公開網頁；JS 正文才使用內建 `telenexus_browser` MCP。映像固定 Chrome DevTools MCP 1.10.1、Chrome 154.0.8037.92，不在每次工作下載套件。摘要路徑不額外注入此工具。

2026-11-12（issue 0024）：`web-reading` 技能在 webfetch 與 `telenexus_browser` 之間加了一層 `telenexus-moli-fetch`（`scripts/moli-fetch.sh`），用映像內建的 Moli 1.1.23 讀取 JS 渲染後的正文。它不是 MCP，模型以 bash 執行，只接受一個 http／https 網址。參數全部寫死，沒有設定旋鈕：Markdown 輸出、`--wait domstable --timeout 10000`、`--fail`、`--block-private-networks`、30 秒硬逾時。Moli 讀不到時（結束碼非 0 或沒有所需正文）才開 Chrome。內網封鎖只套用在 Moli，被擋的網址照常可以退回 Chrome。模型不一定會載入技能，所以 `src/prompt/builder.ts` 在 full／compact／minimal 三種聊天提示詞都加了一段【網頁讀取】，寫明這個順序；排程任務的提示詞沒有加。

- `OPENCODE_CONFIG_CONTENT` 支援 JSON／JSONC 物件；工作 env 合併 MCP，不改寫持久 OpenCode 設定或認證。既有 memory／自訂 MCP 保留。
- inline 設定沒有定義 `mcp-memory-libsql` 時，工作 env 一律帶它的停用條目（已退役，見「已退役：mcp-memory-libsql 與記憶回填」）。
- `telenexus_browser` 是內建命名空間；若 inline 設定已明確定義同名 entry，保留自訂設定並記 `browser.custom-config-preserved`，不承諾自訂 entry 的內建收尾保障。持久設定的同名 entry 不屬此 inline 保留判斷，請避免命名衝突。
- 每個工作使用獨立臨時 root／profile；內建 launcher 負責 EOF／信號／子程序退出的收尾。`TELENEXUS_BROWSER_AUDIT_FILE` 是產品內部注入的 `APP_PROJECT_DIR/data/browser-lifecycle.jsonl` 路徑，不是新增的使用者設定旋鈕。
- 清理失敗寫入該 JSONL（只記錯誤碼與程序身份，不記 URL／token）；無自動輪替，維護者需依部署的 log 保存政策管理。記錄存在代表需要查核，不代表清理成功。
- runner 連線在回覆完成前中斷會取消工作；使用者取消不再觸發 local fallback。映像不再安裝 agent-browser，舊全域 close 與 `AGENT_BROWSER_ARGS` 已退役；升級的技能保留／備份政策見安裝指南，不代表正式部署已切換。

## 推薦基線（單人使用）

```env
RUNNER_ENDPOINT=http://agent-runner:8787
SCHEDULE_USE_RUNNER=true

# 聊天流量（可先 10，再逐步提高）
CHAT_USE_RUNNER_PERCENT=100
CHAT_USE_RUNNER_ONLY_USERS=your_telegram_user_id

# runner 安全
RUNNER_SHARED_SECRET=change_this_to_a_long_random_secret

# runner 穩定性
RUNNER_FAILURE_THRESHOLD=3
RUNNER_COOLDOWN_MS=60000
RUNNER_SERIALIZE_GEMINI=true
RUNNER_ZOMBIE_WARN_THRESHOLD=8

# 排程任務逾時保險（防止下游卡死）
SCHEDULE_TASK_TIMEOUT_MS=900000

# 錯誤告警（推送至 ALLOWED_USER_ID）
ERROR_ALERT_THRESHOLD=3
ERROR_ALERT_WINDOW_MS=600000
ERROR_ALERT_COOLDOWN_MS=1800000

# context 快照刷新
CONTEXT_REFRESH_MS=60000
```

備註：若未設定 `CHAT_USE_RUNNER_ONLY_USERS`，系統會預設使用 `ALLOWED_USER_ID`。

## ai-config.yaml（model 切換）

最後驗證日期：2026-11-17（issue 0029、0030）。

模型可以用 Telegram 指令或手機模型面板即時切換，無須重啟服務。兩者都寫 `data/ai-config.override.yaml`，`ai-config.yaml` 維持唯讀；有效模型是 override 蓋過 `ai-config.yaml` 的結果，由 `src/core/config-loader.ts` 一處合併：

| 指令 | 說明 |
|------|------|
| `/model` | 顯示目前有效的模型與來源（override 或 `ai-config.yaml`） |
| `/models` | 列出 `opencode models` 的模型（最多顯示 40 個）；列出不代表可以呼叫，認證與額度沒有經過測試 |
| `/models opencode` | 篩選特定 provider 的模型（如 `opencode`、`nvidia`） |
| `/set_model <model-id>` | 寫入 override，下一則訊息立即生效 |
| `/reset_model` | 清除 override，回到 `ai-config.yaml` |
| `/panel`、`/panel_close` | 開啟或關閉手機模型面板，見下一節 |

範例：
```
/set_model nvidia/deepseek-ai/deepseek-v4-flash
/set_model opencode/big-pickle
```

- `DynamicAIAgent` 每次呼叫時重新讀取合併後的設定，因此切換後新的聊天與排程立即生效，進行中的任務不受影響
- 模型 ID 必須是 `provider/model` 形式，不含空白與控制字元（`isModelId()`，`src/core/model-config.ts`）；面板另外要求 ID 在目前的 `opencode models` 清單內
- override 以暫存檔加 rename 寫入，寫入失敗時原本的設定不變
- 換模型前用 `npm run models:probe` 實測，見 `CLAUDE.md` 的 Model health check

## 模型面板（/panel，issue 0030）

最後驗證日期：2026-11-17。

`/panel` 請 `tunnel-manager` 服務開一個 Cloudflare Quick Tunnel，網址就緒且從外部確認連得到面板後，把私聊輸入框旁的選單按鈕設成「模型設定」Mini App。面板可以篩選 provider、搜尋、看完整 ID 與目前有效的模型和來源，並套用或恢復預設。只有 `ALLOWED_USER_ID` 能在私聊使用。

入口在下列情況關閉，同時停掉 Tunnel、作廢面板登入、還原選單：
- 30 分鐘沒有經過驗證的面板請求；寫入中不會關閉
- `/panel_close`
- Tunnel 中斷：狀態不再是就緒、網址換代，或狀態查詢連續兩次失敗
- telenexus 重新啟動，啟動時會先停掉殘留的 Tunnel

每次開啟的網址都不同，舊網址、舊按鈕與舊登入都會失效，所以一律從選單按鈕進入。公開面與授權方式見 `docs/runtime-boundary-and-security.md`。

| 變數 | 服務 | 預設 | 說明 |
|------|------|------|------|
| `PANEL_ENABLED` | telenexus | `true` | `false` 時不啟動面板伺服器，`/panel` 回覆未啟用。`tunnel-manager` 仍會啟動，但不會連外 |
| `PANEL_BIND`、`PANEL_PORT` | telenexus | compose 固定 `0.0.0.0`、`3040` | 面板只在容器網路上監聽，compose 沒有對主機開放這個連接埠；在主機執行時預設 `127.0.0.1` |
| `TUNNEL_MANAGER_URL` | telenexus | `http://tunnel-manager:8790` | tunnel-manager 的內部 API |
| `TUNNEL_KEY_FILE` | 兩者 | `/run/telenexus-tunnel/key` | 內部 API 金鑰，在 `tunnel_key` volume；tunnel-manager 每次啟動重產，telenexus 唯讀掛載、每次呼叫重讀 |
| `TUNNEL_TARGET_URL` | tunnel-manager | `http://telenexus:3040` | Quick Tunnel 轉發的目標，只能是面板連接埠 |
| `TUNNEL_START_TIMEOUT_MS` | tunnel-manager | `60000` | 等網址與外部健康檢查的上限，逾時就不發布入口 |
| `CLOUDFLARED_BIN` | tunnel-manager | `cloudflared` | 映像內建 cloudflared 2026.11.0（釘版並驗 sha256） |

`.env` 只放 `PANEL_ENABLED`；`PANEL_BIND`、`PANEL_PORT` 由 compose 的 `environment:` 固定，寫在 `.env` 蓋不過去。`TUNNEL_*` 也由 compose 設定，`tunnel-manager` 不讀 `.env`。主機要能連到 Cloudflare。

## Web Console 的存取範圍（issue 0034）

| 變數 | 預設 | 說明 |
| --- | --- | --- |
| `WEB_PUBLISH_ADDR` | `127.0.0.1` | Compose 在主機上綁定的位址。`0.0.0.0` 讓其他裝置也連得到，請同時設 `WEB_AUTH_TOKEN` |
| `WEB_AUTH_TOKEN` | 空 | 設了之後 `/api/*` 要帶 token |
| `WEB_TRUST_PRIVATE_NETWORK` | `false` | 設了 token 時，從內網直接連入的請求可以免 token；經過代理轉送的一律要 |
| `WEB_ALLOWED_HOSTS` | 空 | 除了 `localhost` 與 IP 位址之外允許的主機名稱，逗號分隔 |
| `WEB_HOST_PUBLISH_ADDR` | 由 Compose 傳入 | 不用設定。讓容器知道主機上綁的位址，用來判斷要不要顯示警告 |
| `WEB_BIND` | 容器內 `0.0.0.0`、主機執行 `127.0.0.1` | 程式監聽的位址。Docker 部署不用設：改成 `127.0.0.1` 會讓主機連不進容器 |

檢查順序與常見情況見 [Web Console Reference](./web-console-reference.md#誰連得到)。

## ai-config.yaml（passthrough_commands）

可在 `ai-config.yaml` 設定要直通給底層 CLI/Agent 的 slash 指令：

```yaml
passthrough_commands:
  - /compress
  - /compact
  - /clear
```

補充：

- 若未設定，系統預設使用上述三個指令
- 命中白名單時，主程式會將原始指令直接送給底層 CLI
- passthrough 流程不會額外套 TeleNexus 摘要/上下文包裝
- 一般對話的記憶檢索由 TeleNexus 在分派前統一注入，與 provider hook 解耦

## Timezone

- 系統時區以容器環境變數 `TZ` 為唯一來源（預設 `Asia/Taipei`）
- `ai-config.yaml` 不再建議設定 `timezone`

## Runner Session Context（重要）

目前預設聊天流量走 `agent-runner`（`CHAT_USE_RUNNER_PERCENT=100`）。
若要手動除錯並接續同一條 CLI context，請優先進 `agent-runner`。

```bash
# Gemini（接續 session）
docker compose exec agent-runner sh -lc "cd /app/workspace && gemini -r"

# Opencode（接續聊天 session；id 在 data/chat-session-state.json）
docker compose exec agent-runner sh -lc "cd /app/workspace && opencode run -s <session id>"
```

補充：

- 一般使用不需要手動進容器
- `/new` 會讓下一則一般對話訊息強制使用新 session，回合結束後綁定改為新 session
- 聊天以 `-s` 接續每位使用者自己綁定的 session（`data/chat-session-state.json`），不用 `-c`：`-c` 接的是最後被更新的 session，排程與健康探針都會搶走它。綁定的 session 不存在時自動改開新 session，並記 `chat-session:missing` runtime issue。細節見 `docs/cli-session-integration.md`
- 在 `telenexus` 容器手動執行 CLI，可能與 runner 實際脈絡不一致
- `RUNNER_SERIALIZE_GEMINI=true`（預設）：在 runner 內序列化 Gemini 任務，降低併發導致的 `SIGKILL` 風險
- `RUNNER_ZOMBIE_WARN_THRESHOLD=8`（預設）：寫入 `runner-status.md` 的殭屍進程告警門檻

## opencode session 保留期清理

最後驗證：2026-10-18（issue 0014：在資料庫複本上實測回收後截斷 WAL）。

opencode 把每次執行的對話與工具輸出存進 `opencode.db`，自己不會清理。TeleNexus 另外保存對話紀錄，不會讀取舊的 opencode session，所以每小時清理一次。只清理 TeleNexus 執行 opencode 的目錄（專案目錄 `APP_PROJECT_DIR`，未設定時為工作目錄，以及其下的 `workspace`；容器內是 `/app` 與 `/app/workspace`）裡的 session。在主機上執行時 `opencode.db` 是使用者全域的，其他目錄的 session 不會被碰到，但在這個 repo 目錄裡自己開的 opencode session 仍在範圍內。

- `OPENCODE_SESSION_RETENTION_ENABLED`（預設 `true`）：設為 `false` 時完全不刪除。
- `OPENCODE_SESSION_RETENTION_DAYS`（預設 `30`）：刪除最後更新早於這個天數的 session；0 或無效值視為 30。
- 每次最多刪 100 個頂層 session，最舊的優先；子 session 會隨父 session 一起刪除。單次刪除約 0.8 秒。
- 綁定中的聊天 session（`data/chat-session-state.json`）不論多舊都保留；這個檔案毀損或讀取失敗時跳過該次清理。檔案不存在則視為沒有綁定，前提是執行清理的服務與 telenexus 共用 `data/`（compose 部署是共用的）。
- 可回收頁數達總頁數兩成、執行清理的服務沒有任務，而且全庫最近 5 分鐘沒有任何 session 更新時，以 `VACUUM` 回收空間，一天最多一次。後一個條件涵蓋另一個服務的任務與健康探針，因為兩個服務寫的是同一份資料庫。`VACUUM` 期間會暫時多佔約一份資料庫大小的磁碟空間。
- 回收後同一輪以 `PRAGMA wal_checkpoint(TRUNCATE)` 把 WAL 檔截斷為 0：WAL 模式下 `VACUUM` 會把整個新資料庫寫進 WAL，不截斷的話 WAL 會一直維持在約一份資料庫的大小。有其他連線正在讀取時截斷不會成功，之後每一輪在沒有任務時重試，直到成功一次為止，重試期間不再 `VACUUM`。待重試的狀態只在記憶體裡，服務重啟後要等下一次回收才會再截斷。重試和回收一樣排在刪除之後，綁定狀態讀不到或查詢失敗而提前結束的那一輪不會重試。截斷時若有其他連線在讀，它最多會等 5 秒（opencode 連線的 `busy_timeout`），這段期間新的寫入也要等；重試前已確認沒有任務、全庫 5 分鐘內沒有 session 更新，所以很少碰上。
- `agent-runner` 只要在跑就會清理；`telenexus` 只在沒有設定 `RUNNER_ENDPOINT` 時清理。所以 compose 部署把 `RUNNER_ENDPOINT` 留空時，兩個服務會同時清理；刪除時回 `Session not found` 會視為已刪除，不算失敗。
- 失敗記為 runtime issue：`opencode-retention:protected-ids`、`opencode-retention:query`、`opencode-retention:delete`、`opencode-retention:vacuum`、`opencode-retention:wal-truncate`，下一輪會再試。
- 模型健康檢查的探針結束後會刪除自己建立的 session；刪除失敗記為 `model-health:probe-session-delete`，不影響探測結果。

**升級後的第一輪**：服務啟動一小時後開始，會刪除所有早於保留期的舊 session（積壓的部分每小時 100 個，逐步清完）。要保留舊 session 時，升級前設 `OPENCODE_SESSION_RETENTION_ENABLED=false`。

## Memoria 自動同步

TeleNexus 會在每次成功對話後，背景呼叫 Memoria HTTP `POST /v1/remember` 保存對話及合格的記憶意圖。

可調整環境變數：

```env
MEMORIA_SYNC_ENABLED=auto
MEMORIA_ENDPOINT=http://memoria:3917
MEMORIA_SYNC_TIMEOUT_MS=20000
MEMORIA_HOOK_QUEUE_ENABLED=false
MEMORIA_HOOK_QUEUE_FILE=/app/data/memoria-hook-queue.jsonl
MEMORIA_HOOK_FLUSH_SIGNAL=/app/data/memoria-hook-flush.signal
MEMORIA_HOOK_QUEUE_POLL_MS=5000
```

說明：

- `MEMORIA_SYNC_ENABLED=auto`：有設定 HTTP endpoint 時啟用
- `MEMORIA_SYNC_ENABLED=on`：強制啟用 HTTP 同步
- `MEMORIA_SYNC_ENABLED=off`：完全停用同步
- 同步失敗只記錄 warning，不會中斷主對話流程
- `MEMORIA_HOOK_QUEUE_ENABLED=false`（預設）：走 hook-free 模式，只靠 TeleNexus pipeline 同步
- 設為 `true` 才會啟用 hook queue 輪詢，通常只在需要相容舊流程時使用

## Memoria 本機記憶 UI

本節設定核對日期：2026-11-02。

| 設定 | 預設 | 說明 |
|---|---|---|
| Compose profile | `memory-ui`（未啟用） | 明確啟用後才啟動 `memoria-ui`；操作方式見[安裝指南](installation.md#memoria-本機記憶-ui) |
| `MEMORIA_UI_PORT` | `3918` | UI 在 Linux 主機 `127.0.0.1` 上的監聽埠；修改後需重新執行 `up` 套用 |

`MEMORIA_UI_PORT` 由 Compose 傳入 UI 容器的 `MEMORIA_PORT`，不更動主記憶服務的 `3917` 或 TeleNexus 的 `MEMORIA_ENDPOINT`。UI 使用 host network，沒有 Docker `ports` 映射，網址必須精確使用 `http://127.0.0.1:<埠>/ui/`，不支援 `localhost`、遠端主機名稱或反向代理。

同一 Compose 專案內，UI 與 `memoria` 共用 `memoria_data:/data`；有自訂掛載時應同步調整。首次使用 UI 前需備份資料並執行 `docker compose exec -T memoria memoria init --json`；HTTP 健康不代表 UI 所需目錄已初始化。UI 固定 `MEMORIA_VECTOR_ENABLED=0`，不啟動另一份向量索引工作。介面 API 唯讀，但共用資料卷並非唯讀掛載。CPU 上限為 `0.25` 核、記憶體上限 `512m`。

## Memoria 召回

```env
MEMORIA_RECALL_ENABLED=auto
MEMORIA_ENDPOINT=http://memoria:3917
MEMORIA_RECALL_MODE=vector
# MEMORIA_RECALL_TIMEOUT_MS=
MEMORIA_RECALL_TOP_K=5
MEMORIA_RECALL_MIN_CONFIDENCE=0.2
MEMORIA_VECTOR_ENABLED=1
MEMORIA_VECTOR_TIMEOUT_MS=15000
# MEMORIA_VECTOR_MAX_DISTANCE=
MEMORIA_VECTOR_SYNC_INTERVAL_MS=60000
MEMORIA_EMBED_BATCH=2
MEMORIA_VECTOR_BATCH_PAUSE_MS=1000
```

- Compose 預設 `MEMORIA_RECALL_MODE=vector`，融合多語語意與字面搜尋；`hybrid` 只用樹狀／字面搜尋。不走 Compose 時程式預設是 `hybrid`，因為下面的索引守門只在 Memoria 映像內。未設定 `MEMORIA_RECALL_TIMEOUT_MS` 時，hybrid 預設 1,500ms，vector 預設 20,000ms，後者大於向量查詢的 15,000ms，讓 Memoria 有時間退回字面結果；vector 模式設得更低時仍以 20,000ms 為準，否則 TeleNexus 先放棄，連字面結果都拿不到。Compose 未設定時傳空值，規則相同；召回是在送出模型前等待的，這個值就是每回合最多多等的時間。
- `MEMORIA_VECTOR_ENABLED=1` 由映像內的 `docker/memoria-vector-recall.mjs` 回答查詢。首次全量索引完成前它直接回空，不載入模型，聊天走字面搜尋、不加延遲，也不算降級；完成後自動改走語意查詢，不必重啟。這段期間沒有樹狀索引，要等語意查詢接手。最近一次索引失敗時查詢回報失敗，路由是 `vector_unavailable`，會進降級告警，聊天仍有字面結果。
- 要完全關閉語意搜尋，同時設 `MEMORIA_VECTOR_ENABLED=0` 與 `MEMORIA_RECALL_MODE=hybrid`。只設前者時不跑索引也不載模型，但聊天維持 `vector` 模式：沒有樹狀索引，逾時也是 20,000ms。
- 語意查詢每次都開新 process 載入模型，回覆前要等它完成。2026-11-02 在 0.5 CPU 容器實測，每次約 3 秒，最慢 6.1 秒；持續寫入向量時中位數約 4.2 秒，最慢 10.8 秒；要避開這段延遲就設 `MEMORIA_RECALL_MODE=hybrid`。實測見[預設啟用紀錄](memoria-semantic-rollout.md#預設啟用2026-11-02)。
- `MEMORIA_VECTOR_MAX_DISTANCE`（預設 `0.145`，cosine 距離）：超過這個距離的語意結果不採用。Memoria 的向量結果沒有信心值，下方的注入判準擋不掉，所以在查詢端過濾。英文查中文記憶的距離通常超過預設值，這類查詢只會留下字面結果；要放寬前先用自己的語料驗證無關問句。
- Memoria 映像包含官方多語模型與依賴，執行時仍維持唯讀根目錄。啟用向量後，索引位於既有資料掛載的 `/data/.memory/vectors.db`；首次背景建置歷史聊天記憶，之後每 60 秒增量更新，期間 HTTP 服務持續可用。`MEMORIA_EMBED_BATCH` 預設 2，每批成功交易寫入後休息 `MEMORIA_VECTOR_BATCH_PAUSE_MS`（預設 1,000ms）；模型在同一程序只載入一次，推論使用單執行緒。0.5 CPU 下每千筆約 11 分鐘，進度持續保存。
- 只有聊天記憶建向量。排程報告（`scheduler:` scope 的 session、記憶節點與決策）不建，因為聊天召回只查 `user:<id>`，它們從不會被召回；內容仍完整保存在 Memoria 與 `moltbot.db`。向量庫不建 DiskANN 索引，查詢是精確掃描。2.37.0 之前建好的索引與排程向量，會在升級後第一輪背景工作移除並重寫檔案，見[向量瘦身紀錄](memoria-semantic-rollout.md#向量瘦身2026-11-03)。
- 背景向量工作使用獨立的 `telenexus-vector` 游標，只有成功嵌入後才推進；失敗會留下狀態並於下一輪重試。狀態檔為 `/data/.memory/vector-worker-status.json`。若本地向量庫遺失，即使原有游標仍在，也會使用全新目標重建完整索引；重建中止時以持久標記要求下次繼續全量重試。
- Compose 對整個 Memoria 容器設定 0.5 CPU／4 GiB 上限，CPU 配額等於單一核心約 50%，涵蓋 HTTP、查詢與索引程序；不是主機總 CPU 的 50%。這是時間區間內的用量上限，瞬間排程仍可能有短暫波動。
- `/data/.memory/vector-ingest-progress.json` 記錄當輪總量、已完成與跳過數，不含記憶正文。重啟會核對向量庫中的 kind／text，跳過已成功保存且內容未變的實體；中途失敗不提交整輪游標，重試仍保留各批已完成的向量。更換模型時需重建向量庫，不能沿用文字相同的舊模型向量。
- 全量／增量索引就緒後，執行 `docker compose exec -e LIBSQL_URL=file:/data/.memory/vectors.db memoria memoria doctor --json`，確認向量覆蓋率 `missing=0`；再用 `mode:vector` 驗證路由出現 `vector` 或 `hybrid_vector`。無關問句走 `keyword` 是正常結果，代表沒有足夠接近的語意結果。`exec` 不會自動繼承 entrypoint 對子程序補上的環境值，因此需明確傳入向量路徑。健康端點通過只證明 HTTP／SQLite 可用。
- `MEMORIA_RECALL_TOP_K`（預設 `5`，範圍 1～100）：每次召回向 Memoria 要的筆數。Memoria 1.41.1 起 `top_k` 超過 100 會回 400，所以超過 100 時改送 100，並記一行 `recall_top_k_clamped` 警告；解析不出正整數時用預設值 5（例如 `1.5` 取整數部分送 1）。
- `MEMORIA_RECALL_MIN_CONFIDENCE`（預設 `0.2`，範圍 0～1，`0` = 停用整個注入判準）：召回結果要同時符合兩個條件才注入 prompt，否則改用本機語意摘要（2026-10-21 起，issue 0019）：
  - `confidence` 不低於此值。
  - 第一筆 snippet 至少含 2 個問句裡的內容 token；純數字的 token 不算。
  - 送給 Memoria 的問句會先拿掉疑問詞與虛詞（「什麼」「怎麼」「多少」「的」「嗎」等，清單在 `src/core/memoria-recall-query.ts`）。所以 `confidence` 是這些內容詞出現在第一筆結果裡的比例，Memoria 的召回紀錄存的也是改寫後的問句。整句都是功能詞時改送原句，而且不注入。
  - 原因：Memoria 的 `confidence` 把疑問詞也算進覆蓋率。舊記憶遷移後語料變多，短的無關問句只要碰巧命中「什麼」「怎麼」這類窗格就超過門檻。
  - 量測：在遷移後的資料副本上，無關問句的注入率從 47% 降到 6%（17 題中 1 題），相關問句的命中率不變（`docs/issues/issue-0019/evidence/step2-criteria.md`）。
  - 已知限制：
    - 兩個一般詞碰巧同時出現，例如「小時」，仍會注入。
    - 只看 Memoria 回傳的前 200 字 snippet。
    - token 的切法複製自 Memoria 1.36.1，2026-12-30 核對與 3.2.0 相同；升級 Memoria 時要確認切法沒變。
    - 拿掉功能詞後只剩 1 個內容 token 的問句，例如只問一個英文名稱或一個 2 字詞，在字面路由上一律不注入。
    - 只拿掉中文的疑問詞與虛詞；英文的 what、how、the 等照樣算 token。
    - 設為 `0` 只停用注入判準，送出的問句仍然會改寫，所以只改這個設定無法完全回到 issue 0019 之前的行為。
  - `confidence` 為 null（該路由無法判斷）時照常注入。
  - 被擋下時，`memoria_recall` 事件帶 `dropped_low_confidence: true`、`min_confidence`、`matched_tokens` 與 `min_matched_tokens`。這次召回沒有被使用，因此不回報 UFL outcome。
- 召回指標：每次聊天召回（成功或失敗）都在 `moltbot.db` 的 `memoria_recall_events` 寫一筆，欄位是時間、TeleNexus 版本、scope 種類、`ok`、`route_mode`、命中數、是否因信心過低丟棄、是否注入、是否降級、latency；不存問句、snippet 與使用者 ID。保留 30 天，啟動時與之後每 6 小時清理。寫入失敗不影響聊天，只在 log 印 `[recall-metrics]` 開頭的 warn。彙總呈現在 `memoria-status.md` 的「Recall Metrics by Version」，判讀見 `docs/web-console-reference.md`

## 已退役：mcp-memory-libsql 與記憶回填

最後驗證：2026-10-27（issue 0022）。

`data/memory.db` 這條路已退役：保留期內的 opencode session 沒有任何一次 `mcp-memory-libsql` 工具呼叫，回填也從未寫入正式部署。長期記憶由 Memoria 負責。

- **MCP**：
  - 映像不再安裝 `mcp-memory-libsql`。
  - TeleNexus 交給 opencode 的 `OPENCODE_CONFIG_CONTENT` 一律帶一個停用條目 `{"type":"local","command":["mcp-memory-libsql"],"enabled":false}`。這個條目會和 `workspace/.opencode/opencode.json` 合併，所以舊部署留在那裡的設定不會再啟動，也不會讓 `npx` 每輪去 npm 下載。
  - 新安裝本來就沒有這份設定，帶著停用條目也不會出錯。
- **回填**：worker、`npm run memory:backfill:*`、`GET /api/memory-backfill/report` 都已移除，`MEMORY_BACKFILL_*` 不再有作用。`MEMORY_BACKFILL_ENABLED` 還是開著時，服務啟動會 warn 一行。
- **prompt**：
  - 知識管理段落的標題不再寫「你有 MCP Memory 工具」。
  - `ai-config.example.yaml` 的 `memory_policy_lines` 改成和程式預設相同的條列。
  - 2026-03-29 起程式內建的預設條列就不提工具了，但 v2.32.0 以前的範例仍點名 `create_entities`、`create_relations`、`search_entities`，從範例複製的 `ai-config.yaml` 也一樣。`ai-config.yaml` 的條列和那三行舊範例一字不差（每行去掉頭尾空白後比對）時，TeleNexus 改用預設條列，服務啟動時 warn 一行。改過任何一個字，就照使用者的條列使用。
- **健康報告**：`memory-status.md` 只剩運作資料庫（`moltbot.db`）與封存兩個區塊，見 `docs/web-console-reference.md`。
- **既有檔案**：`data/memory.db`、`data/memory-backfill-checkpoint.json`、`data/memory-backfill-report.json` 原地保留，TeleNexus 不再讀寫。需要時可以用 sqlite 自行讀取，表名是 `entities`、`observations`、`relations`。

升級不需要手動步驟：

- `.env` 裡的 `MEMORY_BACKFILL_*` 可以順手刪掉；
- `workspace/.opencode/opencode.json` 的 `mcp` 區塊留著也沒關係，會被停用；
- `ai-config.yaml` 裡舊範例的 `memory_policy_lines` 會自動改用預設條列，想讓啟動的 warn 消失，就把這段刪掉。

想繼續用 `mcp-memory-libsql`，就在 `.env` 的 `OPENCODE_CONFIG_CONTENT` 寫完整條目。inline 設定自己定義了這個鍵時，TeleNexus 保留原樣、不加停用條目：

```env
OPENCODE_CONFIG_CONTENT={"mcp":{"mcp-memory-libsql":{"type":"local","command":["npx","-y","mcp-memory-libsql"],"enabled":true,"environment":{"LIBSQL_URL":"file:../data/memory.db"}}}}
```

映像不再內建這個套件，所以容器每次重建後，第一次執行時 `npx` 會從 npm 下載。

**升級前確認有沒有在用**：在部署目錄執行下面的命令（唯讀），它會算出 opencode 保留的 session 裡 `mcp-memory-libsql` 工具的呼叫次數與最後一次時間。opencode session 預設只保留 30 天，見上方 `OPENCODE_SESSION_RETENTION_DAYS`。次數是 0 就可以直接升級；不是 0 的話，照上一段在 `OPENCODE_CONFIG_CONTENT` 設定。

```bash
docker compose exec -T telenexus node - <<'EOF'
const Database = require('/app/node_modules/better-sqlite3');
const db = new Database(process.env.HOME + '/.local/share/opencode/opencode.db', { readonly: true });
console.log(db.prepare(`SELECT COUNT(*) AS calls, datetime(MAX(time_created) / 1000, 'unixepoch') AS last
  FROM part WHERE json_extract(data, '$.type') = 'tool'
  AND json_extract(data, '$.tool') LIKE 'mcp-memory-libsql%'`).get());
EOF
```

輸出 `{ calls: 0, last: null }` 代表保留期內沒有呼叫過。better-sqlite3 不把雙引號當字串，所以 SQL 裡的字串一律用單引號。

## Telegram 檔案回傳

- 一般對話若要觸發檔案回傳，AI 需輸出：`[[SEND_FILE: workspace/temp/檔名 | 可選說明]]`
- 自動檔案回傳只允許 `workspace/temp/` 路徑
- 可用 `/send_file 路徑 | 說明` 手動回傳專案內檔案
- `SEND_FILE_STRICT_TEMP_ONLY=true`：啟用後，連 `/send_file` 也僅允許 `workspace/temp/`

## Telegram 訊息格式

- `TELEGRAM_FORMAT_MODE=auto|plain|html`（預設 `auto`）
- `auto`：偵測 Markdown/HTML 後優先用 `HTML parse_mode`，失敗自動降級純文字
- 超過 Telegram 單訊息長度而分段時，會自動改用純文字送出（避免分段破壞標記）
- `TELEGRAM_TABLE_RENDER_MODE=auto|card|code`（預設 `auto`）
  - `auto`：小表格轉 monospace code table；寬表/長欄位轉比較卡片
  - `card`：所有 Markdown table 一律轉卡片式條列
  - `code`：所有 Markdown table 一律轉 monospace code block

## Telegram 串流與 thinking 顯示

等待底層 agent（opencode）回覆期間，Telegram 私聊會優先使用原生 `sendMessageDraft` 顯示暫時進度；群組、頻道或 API 不支援時，才使用一則「思考中」占位訊息並原地更新。

- `TELEGRAM_STREAMING_ENABLED`（預設 `true`）：啟用串流渲染器；`false` 改用非串流的 thinking 占位（完成後另送完整回覆）
- 編輯節流參數（避免過於頻繁 `editMessage`）：
  - `TELEGRAM_STREAM_EDIT_THROTTLE_MS`（預設 `1000`）
  - `TELEGRAM_STREAM_MIN_DELTA_CHARS`（預設 `40`）
  - `TELEGRAM_STREAM_FORCE_FLUSH_MS`（預設 `2500`）
  - `TELEGRAM_STREAM_EARLY_FLUSH_CHARS`（預設 `120`）
  - `TELEGRAM_STREAM_MAX_EDIT_FAILURES`（預設 `3`，連續編輯失敗達此值即停用串流）
  - `TELEGRAM_STREAM_THINKING_ROTATE_MS`（預設 `3000`，無 reasoning 時的思考語輪播間隔）
  - `TELEGRAM_STREAM_DRAFT_REFRESH_MS`（預設 `20000`，以同一個 draft id 重新送出目前進度，避免 Telegram 暫時草稿過期）
  - `TELEGRAM_STREAM_TYPING_REFRESH_MS`（預設 `4000`，更新 `typing` chat action）

### 純 thinking 模式（預設）

- `TELEGRAM_STREAM_REASONING_MODE`（預設 `true`）：等待期間只把模型的 reasoning（思考）即時更新到占位訊息（`💭 思考中…`），答案**不**漸進顯示；設 `false` 則回到「答案漸進串流（✍️ 回覆中…）」
- `TELEGRAM_STREAM_REASONING_THROTTLE_MS`（預設 `1500`）：思考內容更新節流；首次立即顯示，之後依此間隔
- `TELEGRAM_STREAM_FINALIZE_NEW_MESSAGE`（預設跟隨 `TELEGRAM_STREAM_REASONING_MODE`）：控制 placeholder fallback 的收尾方式。原生 draft 路徑不受此設定影響，完成與失敗時一律用正常 Telegram 訊息送出
- 模型若未輸出 reasoning，會自動退回思考語輪播當作 liveness，再以最終答案收尾

## Telegram API 穩定性

- `TELEGRAM_API_TIMEOUT_MS`（預設 `15000`）
- `TELEGRAM_API_RETRY_COUNT`（預設 `1`）
- `TELEGRAM_API_RETRY_DELAY_MS`（預設 `800`）
- `TELEGRAM_LAUNCH_RETRY_BASE_MS`（預設 `2000`）
- `TELEGRAM_LAUNCH_RETRY_MAX_MS`（預設 `60000`）
- 輪播 placeholder 的 `editMessage` 會使用單一 in-flight 更新，避免舊請求晚到覆蓋最終回覆
- 最終 AI 回覆預設採用 `sendMessage`；為降低重複回覆風險，timeout 可設定為不重試
- Telegram 啟動遇到網路暫時異常（如 `ETIMEDOUT` / `EAI_AGAIN`）會自動退避重試，不會直接結束程序

## Log 降噪與除錯

- `OPENCODE_VERBOSE_STDERR=true|false`（預設 `false`）
- 預設只輸出 opencode stderr 摘要（首行 + 長度）
- 若 stderr 含錯誤關鍵字（error/fatal/failed...）會自動升級輸出
- 需要完整 stderr 時可臨時設 `OPENCODE_VERBOSE_STDERR=true`

## 對話排隊與 Prompt 注入

- `CHAT_FULL_PROMPT_EVERY`（預設 `6`）：每 N 則對話注入一次完整 system prompt，其餘使用 compact prompt
- 聊天請求與 scheduler 任務共用同一條 user execution queue
- queue priority：`chat > chat-summary > scheduler`
- 聊天遇到排隊時會先回覆等待提示，避免和背景任務重疊衝突

## Telegram 圖片接收

- `TELEGRAM_IMAGE_MAX_BYTES`（預設 `20971520`，20MB）
- `IMAGE_ATTACHMENT_PENDING_TTL_MS`（預設 `600000`，10 分鐘）
- 使用者若先只上傳圖片，系統會暫存附件並提示下一則文字；後續文字會自動合併該附件送入 prompt

## 回覆後補充摘要

- `SUMMARY_FOLLOWUP_ENABLED=true|false`（預設 `true`）
- `SUMMARY_FOLLOWUP_MIN_LENGTH`（預設 `500`）：主回覆超過此長度才會背景補一則摘要
- `SUMMARY_FOLLOWUP_MAX_LENGTH`（預設 `320`）：補充摘要最大字數（超出會截斷）
- 補充摘要在主回覆送出後非阻塞執行，不影響首則回覆速度

## 錯誤告警與排程逾時保險

TeleNexus 對 `recordRuntimeIssue(scope, error)` 的呼叫鏈為：

```
recordRuntimeIssue(scope, err)
  ├─ in-memory recentIssues[]          (現有，20 筆上限、60s 去重)
  ├─ IssueStore hook → SQLite `runtime_issues` 表    (retention 7 天，每 6 小時清理)
  └─ ErrorAlerter hook → 滑動視窗計數 → Telegram 推送 (cooldown 避免轟炸)
```

**ErrorAlerter**

- `ERROR_ALERT_THRESHOLD`（預設 `3`）：同 scope 在視窗內出現 N 次即推送
- `ERROR_ALERT_WINDOW_MS`（預設 `600000` = 10 分）：滑動視窗長度
- `ERROR_ALERT_COOLDOWN_MS`（預設 `1800000` = 30 分）：同 scope 至少冷卻 N 毫秒才能再次推送
- 訊息推送對象：`ALLOWED_USER_ID`
- 觸發 scope 範例：`scheduler:task-timeout`、`scheduler:task-failed`、`gemini:rate-limit`、`opencode:rate-limit`

**Schedule task timeout**

- `SCHEDULE_TASK_TIMEOUT_MS`（預設 `1800000` = 30 分）：單一排程任務最長執行時間
- 包覆 `executeTask` 對 agent 的呼叫；逾時會記錄 `scheduler:task-timeout` scope 並送出 `⏱️` 訊息給使用者
- 不替代下游 timeout，是最後一道防呆：runner HTTP timeout 與 process timeout 仍然優先生效

- `RUNNER_REQUEST_TIMEOUT_MS`（預設 `1900000` = 31.7 分）：telenexus 端等待 runner HTTP 回應的上限
- 應設為略大於 runner 端 process timeout（opencode/gemini 均為 1800s = 30 min），讓 process timeout 先觸發
- 低於此值的長任務可能導致 telenexus 判定 runner 失敗並觸發 fallback；2026-10-04 起，回覆完成前的連線中斷會通知 runner 取消原工作，避免原工作繼續執行

**Rate-limit 計數 (`error-summary.md`)**

- `gemini:rate-limit` / `opencode:rate-limit` 被合計顯示為 `Rate-limit Issues (24h)`
- opencode 免費額度用完（上游回 `Free usage limit reached`）同樣快速中止，但記成 `opencode:quota-exhausted`，回覆改為額度說明。這個 scope 不算進 `Rate-limit Issues (24h)`，要看 `Past 24h by Scope (persisted)`。模型健康檢查記成 `model-health:quota-exhausted` 並告警（issue 0023）
- `Past 24h by Scope (persisted)` 區塊跨重啟保留，可看週期性模式

**Pinned 狀態訊息**

- `PINNED_STATUS_ENABLED`（預設 `true`）：啟動時傳送「📌 TeleNexus 狀態」訊息並釘選；設為 `false` 可完全停用
- 節流間隔固定 5000ms；訂閱 `request_done`、`request_error`、`schedule_fire`、`runtime_issue` 事件觸發更新
- 另外跟著 context 快照的計時器（`CONTEXT_REFRESH_MS`）重算錯誤數，只在數字改變時編輯訊息，所以閒置時錯誤超過 24 小時也會從計數中消失，不會每分鐘多一次 Telegram 請求
- 顯示欄位：目前模型、活躍排程數、最近 24h 異常筆數、記憶庫大小、最後請求時間
- `Recent errors (24h)` 是 SQLite `runtime_issues` 最近 24 小時的列數，跨重啟保留。同一個 scope＋訊息在上一次發生後 60 秒內又發生，不另記一列，所以持續反覆的錯誤只算第一次。它和 `error-summary.md` 的 `Past 24h by Scope (persisted)` 是同一個查詢，但那一節只列前 10 個 scope，超過 10 個時各列加總會比這裡少；讀不到資料庫時顯示 `unknown`。v2.33.0 及更早的版本，這裡是記憶體緩衝的條目數（最多 20、不過期、重啟歸零）
