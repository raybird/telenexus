# Runtime 邊界與安全模型

## 📅 建立日期

2026-02-07

最後驗證日期：2026-12-30（主記憶服務的監聽位址，Memoria 3.2.0）；2026-11-12（Moli 網頁讀取一節，issue 0024）；其餘各節見各自的日期。

## 1) 設計目標

- 讓 Agent「看得到必要狀態」，但「碰不到高風險原始碼/部署面」。
- 降低誤寫、誤刪、誤操作對主系統的影響範圍。
- 讓開發與部署都能維持可預測的一致性。

## 2) 資料與目錄分層

### A. Control Plane（orchestrator）

- 主要責任：Telegram、Web API、命令處理、記憶注入、排程、資料庫存取、狀態快照。
- 建議掛載：
  - 可寫：`/app/data`
  - 唯讀：設定檔、skills、文件

目前對應實作：

- `src/main.ts`
- `src/core/message-pipeline.ts`
- `src/core/scheduler.ts`
- `src/web/server.ts`
- `src/services/context-snapshots.ts`

### B. Execution Plane（agent-runner）

- 主要責任：執行 Gemini/Opencode CLI 與 summarize/chat 任務。
- 建議掛載：
  - 可寫：`/app/workspace`
  - 可讀：`/app/workspace/context`
  - 不直接依賴：`/app/src`

目前對應實作：

- `src/runner.ts`
- `src/core/agent.ts`
- `src/core/gemini.ts`
- `src/core/opencode.ts`

補充：

- `DynamicAIAgent` 可以優先呼叫 runner，再 fallback 到 local execution
- runner 具備 timeout、成功率統計、audit log、連續失敗熔斷
- Gemini 任務可序列化，避免 CLI 併發時 session 不穩

### C. Context Plane（context snapshot）

- 路徑：`workspace/context/`
- 更新頻率：啟動/重載事件即時更新 + 週期性刷新（預設 60 秒，可用 `CONTEXT_REFRESH_MS` 調整，最小 10 秒）。
- 內容範例：
  - `runtime-status.md`：服務狀態、版本、provider、模型、時間區。
  - `provider-status.md`：目前 provider/model/timezone 設定快照。
  - `scheduler-status.md`：排程清單與最後載入時間。
  - `error-summary.md`：最近 runtime 錯誤摘要（除錯用途）。
  - `runner-status.md`：runner 成功率、平均耗時、最後請求摘要。
  - `runner-audit.log`：runner request JSONL 稽核軌跡。
  - `system-architecture.md`：高層架構與資料流說明。
  - `operations-policy.md`：允許/禁止操作、執行規範。
  - `memory-status.md`：記憶健康度（運作資料庫與 Memoria 封存）。
  - `memoria-status.md`：Memoria CLI 可用性與最近同步狀態。
  - `prompt-session-status.md`：prompt mode、prompt 長度、memory context 使用量。
  - `memory-intent-status.md`：模型輸出的結構化 memory intent 觀測。

## 3) 權限策略（建議）

- Agent 預設不可寫 `src`、不可直接變更部署檔。
- `workspace` 為唯一可寫區，所有臨時輸出在此生成。
- `skills` 掛載建議唯讀，避免 runtime 被 AI 改寫技能定義。
- 對高風險操作加入白名單（例如僅允許讀取特定 runtime 狀態檔）。

## 4) 目前的實作邊界

- `workspace/context/*.md` 是給 agent 與維護者看的受控觀測面，不等於原始碼掛載。
- Web status 頁與 agent 工作流都以這些快照作為觀測入口。
- `workspace/temp/` 是預期的暫存與檔案輸出區。
- Telegram 自動檔案回傳只允許 `workspace/temp/` 路徑。
- `agent-runner` 負責維持 CLI session continuity；不要把 `telenexus` 容器手動 CLI 狀態誤認為聊天真實狀態。

## 5) Memoria 與長期記憶邊界

### 選用本機 UI

本節設定核對日期：2026-11-02。`memoria-ui` 由 `memory-ui` profile 明確啟用，使用 Linux host network，Memoria UI 僅綁定 `127.0.0.1` 並檢查 Host／Origin；請精確以 `http://127.0.0.1:3918/ui/` 存取，不透過 `localhost`、遠端網址或反向代理公開。此模式沒有對外登入或分享機制，本機使用者可閱讀同一份記憶內容。

UI API 唯讀，啟動要求資料根目錄已初始化；容器根檔案系統設為唯讀、`/tmp` 使用 tmpfs，並以非 root 使用者執行、移除 capabilities、禁止取得新權限。但它與 `memoria` 共用可寫的 `/data` 資料卷，不能把 `read_only: true` 解讀為資料完全不會寫入。首次使用前應備份並由主 `memoria` 執行可重複的 `memoria init`，補齊目錄與資料庫 schema；一般 HTTP 健康檢查不涵蓋 UI 初始化。UI 固定關閉向量背景工作；主服務的 HTTP 同步與召回繼續由原 `memoria` 負責。[啟停與資料卷注意事項](installation.md#memoria-本機記憶-ui)。

### 主記憶服務

- TeleNexus 本身的 SQLite memory 是主對話流程的一級依賴。
- Memoria 自 v2.19 起改為**獨立 HTTP 服務**：以 npm `@raybird.chen/memoria` 在 image build 期安裝,資料落在 `memoria_data` named volume,telenexus 為純 client。
- Memoria 的 HTTP API 沒有認證。3.0.0 起 `serve` 預設只聽 `127.0.0.1`，memoria 映像以 `MEMORIA_HOST=0.0.0.0` 讓 telenexus 從另一個容器連得到，所以 compose 不替 `memoria` 發佈 port，只有同一個 compose 網路內的容器能讀寫。自行加上 `ports:` 等於把整份記憶開放給連得到的人。
- recall 與 sync **都走 HTTP**(`MEMORIA_ENDPOINT`):recall = `POST /v1/recall`、sync = `POST /v1/remember`。telenexus 容器內**不再有 Memoria 原始碼或 CLI**,也不再共享資料目錄,從根本消除過去 recall/sync 兩條路徑的資料 split-brain。
- 語意搜尋為 opt-in：Memoria 映像預載官方本地多語模型，啟用後只在 Memoria 容器內讀取記憶並建立向量，內容不送往雲端 embedding 服務。索引與工作狀態寫入 `/data/.memory/`，暫存 payload 寫入 `/tmp` 並清理；根目錄保持唯讀。背景工作每輪成功後才更新專用游標，與 HTTP 保存分離。
- sync 是背景補強,不可阻塞主聊天;hook-queue 保留為**離線重試緩衝**,memoria 服務短暫不可達時 payload 留存待重灌,不丟記憶。
- `MEMORIA_SYNC_ENABLED=auto` 時,只要設了 `MEMORIA_ENDPOINT`(compose 內預設指向 memoria 服務)即啟用;不可達不停用,交由 queue 重試。
- 問題應分開判讀：
  - `moltbot.db` 問題：會直接影響主對話與排程
  - Memoria 服務問題：主要影響跨 session 長期補強,不應拖垮主流程

## 6) 安全基準檢查清單

- [ ] Agent 無法直接寫入 `src`。
- [ ] Agent 僅可在 `workspace` 內產生或修改檔案。
- [ ] 所有排程變更有事件記錄（誰、何時、做了什麼）。
- [ ] 可清楚區分 `exec` 與 `run` 的操作語意，避免誤操作。
- [ ] 生產與開發環境的關鍵 volume 權限一致。
- [ ] `workspace/context/*.md` 可以在不暴露原始碼的前提下提供足夠觀測資訊。
- [ ] runner token 與 Web auth token 不應硬編碼在 repo 內。
- [ ] 容器以非 root（UID 1000）執行，不以 root 污染 host bind mount（見 §9）。
- [ ] opencode 認證/設定走容器內 named volume，不讀寫 host 帳號家目錄（見 §9）。

## 7) 事件稽核建議

- 記錄項目：`timestamp`, `actor`, `command`, `result`, `target`。
- 最低要求：排程新增/刪除、重載、觸發失敗、CLI timeout、provider 切換。
- 追蹤目的：快速定位「資料已變更但主程序未載入」類事件。

目前已落地的稽核/觀測面包含：

- `runner-audit.log`
- `error-summary.md`
- `prompt-session-status.md`
- `memory-intent-status.md`

## 8) 實務原則

- 可觀測性不等於開放原始碼寫權。
- 先讓 Agent 看摘要與狀態，再按需增補可讀資訊。
- 用流程與邊界保護系統，而不是依賴模型自律。
- 若要人工除錯 session，優先進 `agent-runner`，不要直接在 orchestrator 容器內重建另一條 CLI 脈絡。

## 9) 容器執行身分與帳號隔離（v2.18.0）

目標：讓執行 AI（opencode）的容器**碰不到 host 帳號**、不以 root 污染 host 檔案，並把 runtime 鎖在 workspace。

### 執行身分

- 三個服務（`telenexus` / `agent-runner` / `memoria`）皆以 `node:22-slim` 內建的 **`node` 使用者（UID/GID = 1000）** 執行，刻意對齊 host 的部署帳號（1000）。
- bind mount（`./data`、`./workspace`、`./workspace/Memoria`）寫出的檔案在 host 上即為部署帳號擁有，**不再產生 root-owned 污染**。
- `Dockerfile` 結尾 `USER node` + `HOME=/home/node`；`uv` 改裝 `/usr/local/bin` 讓非 root 也能用 `uvx`（MCP 需要）。

### opencode 認證/設定隔離

- 認證：named volume `opencode_auth` 掛 `/home/node/.local/share/opencode`，**不讀 host `~/.local/share/opencode`**。
- 全域設定：named volume `opencode_config` 掛 `/home/node/.config/opencode`，**持久化**「agent 內部安裝的 skill」與全域設定，重建不消失。
- builtin skills（2026-12-02 起，issue 0032）：`scripts/sync-skills.mjs` 只在 `OPENCODE_SKILLS_DIRS` 的第一個目標（專案層 `/app/workspace/.opencode/skills`）建 symlink 指向唯讀的 `/app/skills/{name}`，不再複製；opencode 的優先順序是專案層 > `skills.paths` > 全域層，專案層的 link 蓋過全域層留下的舊副本。與已出貨版本相同的舊副本在兩個目標都移到 `retired-skills/`。bot 可寫 workspace，但 link 的目標是唯讀掛載，改不到內建技能本身。

### 其他放行旗標

- `OPENCODE_YOLO` 預設 `1`（全自動放行），可在 `.env` 設 `0` 收緊。
- 2026-10-04：Chrome DevTools MCP 使用明確的 `--no-sandbox`／`--disable-dev-shm-usage`；固定版本在受限測試環境無可用原生 sandbox，不把原因泛化成非 root 一律需要此旗標。舊 `AGENT_BROWSER_ARGS` 不再使用。

### 首次切換到非 root 的一次性遷移

1. host 既有 root 檔案改 owner：`sudo chown -R 1000:1000 data workspace`。
2. opencode 認證 volume 改 owner（否則 `auth.json` 600/root → node 讀不到、需重登）：
   `docker run --rm -v <project>_opencode_auth:/v alpine chown -R 1000:1000 /v`

### 可攜性:PUID/PGID（v2.19 build args → v2.21 runtime entrypoint）

- `PUID`/`PGID` 改為 **runtime 環境變數**(預設 1000):容器以 root 啟動 `scripts/docker-entrypoint.sh`,先 `usermod`/`groupmod` remap 內建 `node` 使用者、修正 bind mount 頂層與 opencode named volume 的擁有權,再以 `gosu` 降權執行。改為 runtime 的原因是 GHCR 預建映像無法在 build 時對齊 host 帳號。
- `./setup.sh`(原始碼安裝)與 `scripts/install.sh`(一鍵安裝)都會自動以 `id -u` / `id -g` 填入 `.env`,讓非 1000 的 host 帳號也能無痛跑 bind mount,**免手動 chown**。
- `memoria` 不做 remap:資料只在 named volume,無 host UID 問題,維持 build 時的 `USER node` + `read_only`。

### Tier 2 容器硬化（v2.19）

- 三服務皆加 `security_opt: [no-new-privileges:true]` 與 `cap_drop: [ALL]`（issue 0030 新增的 `tunnel-manager` 也是）;`telenexus`/`agent-runner`/`tunnel-manager` 另 `cap_add` entrypoint UID 對齊所需的最小集合(`CHOWN`/`SETUID`/`SETGID`/`FOWNER`/`DAC_OVERRIDE`——`gosu` 是降權不是提權,與 no-new-privileges 相容)，再加 `KILL`：PID 1 是以 root 執行的 init（tini），主程序已降成 node，root 送訊號給不同 UID 的程序需要它，沒有它 `docker stop` 時 tini 回報 `Operation not permitted` 並直接結束，主程序收不到 SIGTERM（issue 0031，2026-11-17）。範圍只在容器的 PID namespace 內。容器裡以 root 執行的有 init、entrypoint、compose 的 healthcheck 與 `docker exec` 預設的 session；降權後的 node 程序（含 opencode 與它的 bash 工具）有效 capability 為空，拿不到 `KILL`。容器內的 root 本來就有 `SETUID`，可以先切成 node 再送訊號，所以 `KILL` 增加的能力很小。`memoria` 維持 cap_drop ALL 無 cap_add。
- `memoria` 服務可寫面僅 `/data` volume,已上完整 `read_only: true` + `tmpfs: [/tmp]`。
- `telenexus` / `agent-runner` 的 `read_only` 仍待可寫路徑稽核(opencode/uvx/npm cache、context 快照寫入點等)後再逐一開白名單,目前未啟用。

### 子程序回收

2026-11-17（issue 0031）：`docker stop` 的 SIGTERM 要經 init 轉送才到得了主程序，需要上一節的 `KILL`。telenexus 的映像預設命令是 `npm start`，npm 把訊號轉給 `sh -c`，而 dash 不會再轉給子程序，所以 `package.json` 的 `start`、`start:runner` 最後一段用 `exec node …` 讓 node 取代 sh。v2.40.0 及更早的映像，兩個服務停止時都不會執行收尾。現在停止時 telenexus 會停排程、`terminateAllChildren()`、關閉 Web Console 與面板伺服器（伺服器關閉最多等 3 秒），agent-runner 會收掉子程序並關閉 HTTP server；收尾跑不完時仍由 Docker 在寬限期後強制終止。已建立的正式容器要重建才會套用。

2026-10-04：開發與 release Compose 的 `telenexus`／`agent-runner` 設定 `init: true`，dev overlay 繼承此設定；保留 runner 的 `pids_limit: 1024`。容器 init 負責回收被收養且已退出的子程序，不能代替工作專屬瀏覽器收尾，也不能關閉仍存活的孤兒 Chrome。此設定變更不會自動重建既有正式容器；維護者需另行核准部署時機。

2026-10-04：新增工作專屬 Chrome DevTools MCP launcher，使用獨立 `/tmp/tnb-*` root／profile、PID 與 starttime 追蹤；只關閉該工作資源，不使用全域 close，不暴露 CDP port、不掛載宿主 browser profile。EOF／SIGTERM／SIGINT／MCP 退出後收尾預算 12 秒；容器 init 回收退出的孤兒。真產品測試以退出後 15 秒的 live／Z／profile／root 為判準。

Chrome 使用 `--no-sandbox`／`--disable-dev-shm-usage`，沒有放寬容器非 root、cap-drop 或 no-new-privileges；**這不是啟用 Chrome sandbox，也不是安全執行任意網站程式碼的保證**。指引僅涵蓋公開唯讀閱讀，認證、表單提交與跨回合 state 不在本期承諾。映像已移除舊 agent-browser，既有正式服務不會自動套用此變更。

launcher 自身若被 SIGKILL 無法執行清理；PID/starttime 檢查不是 pidfd 的原子保障。清理失敗會嘗試寫入產品 data 目錄的 `browser-lifecycle.jsonl`（0600），包含錯誤碼、臨時 root 及剩餘程序身份，不包含 URL／憑證／完整 argv；寫入失敗另記 stderr，不能宣稱已保存。紀錄沒有自動輪替，依部署保存政策管理；禁止以文字回答成功或僅 init=true 取代資源驗收。

2026-10-05：runner／容器終止與單一工作收尾是不同驗收層。Docker stop 先傳遞 SIGTERM，deadline 後強制終止不能保證 application finally 或 audit 執行；容器 teardown 的程序終態須由宿主 PID/starttime 與 cgroup 查核，不以 docker exec 失敗判零。`init` 回收已退出孤兒，不負責刪除 profile；強制終止可能保留 `/tmp/tnb-*` 於已停止容器的可寫層，停止不等於 unlink。現有 runner Compose 未將 `/tmp` 持久化掛載，重建容器與保留／重啟原容器的檔案語意不同；若自訂掛載 `/tmp`，本期不承諾自動清除持久化 profile，也不刪除使用者 volumes。

### Moli 網頁讀取（issue 0024）

2026-11-12：JS 正文先由 `telenexus-moli-fetch`（`/usr/local/bin`，原始碼 `scripts/moli-fetch.sh`）呼叫映像內建的 Moli 1.1.23（`/opt/telenexus/moli`，release tarball 以 sha256 驗證，不在 PATH）。Moli 是 Rust 寫的獨立瀏覽器核心，執行頁面的 JavaScript，跟 Chrome 一樣沒有原生 sandbox，**不是安全執行任意網站程式碼的保證**。

- 只接受一個 http／https 網址；`file:`、`data:`、其他 scheme 與額外參數由 wrapper 擋下，不啟動 Moli。清掉 `MOLI_*` 環境變數，避免改變固定參數。
- `--block-private-networks`：直接指向 loopback、RFC1918、link-local（含 `169.254.169.254`）的網址，以及解析到這些位址的服務名稱（例如 `memoria`），2026-11-12 實測都會被拒絕。轉址、頁面 JavaScript 發出的子請求與 DNS rebinding 沒有驗證過。
- 這不是 TeleNexus 的內網安全邊界，只是讓 Moli 這一層少碰內網：webfetch、`telenexus_browser`（Chrome）與模型在 YOLO 模式下的 bash 都沒有這層限制，依 issue 0024 的決定，被 Moli 擋下的網址照常可以由 Chrome 讀取。
- 沒帶 `--profile-dir` 時，Moli 把 cookie、IndexedDB、OPFS 寫在 `TMPDIR/moli-storage-*`，被訊號中斷時不會清掉。wrapper 把 `HOME`／`TMPDIR` 指到自己的 `/tmp/tnm-*`，結束時刪除；另起一個獨立 session、不持有 stdout／stderr 的清理程序，處理 wrapper 與 Moli 一起被 SIGKILL 的情況。
- 收尾：30 秒硬逾時（`timeout --foreground`，再 5 秒 SIGKILL），wrapper 啟動後 45 秒內不留下 moli 程序或暫存目錄。Moli 是單一程序。
- 使用者取消回合時，runner 只終止 opencode；bash 工具裡的 wrapper 收不到訊號，會被收養到 pid 1 繼續執行，由 Moli 自己的 10 秒逾時（最壞是 30 秒硬逾時）結束並清掉暫存目錄。這段時間 Moli 仍在讀那個公開網址，但結果不會送給任何人（issue 0024 步驟 6 實測）。

### 模型面板與 Quick Tunnel（issue 0030）

2026-11-17：`/panel` 會開一個公開的 `trycloudflare.com` 網址。這是 TeleNexus 唯一由系統主動建立的對外入口，邊界如下。

**公開面只有面板。** Quick Tunnel 只轉發到 telenexus 容器內的面板專用連接埠 3040，不是 Web Console 的 3030。面板伺服器（`src/web/panel-server.ts`）只回應下列路徑，其餘一律 404：

- `/panel/health`：只回服務名稱
- `/panel/` 靜態頁
- `/panel-api/login`
- 需要憑證的 `state`、`models`、`apply`、`reset`

登入失敗一律只回 `unauthorized`，不說是簽章、過期、白名單還是沒設定，原因只記在 telenexus 的 log。

Web Console 的頁面與 `/api/*` 不在這個伺服器上，所以 `WEB_AUTH_TOKEN`、`WEB_TRUST_PRIVATE_NETWORK` 怎麼設都不影響公開面。3040 沒有對主機開放，只在容器網路上。

**授權。**

- 登入：Mini App 送出 Telegram 的 `initData`，伺服器以 Bot Token 導出的 HMAC 驗證，條件如下；通過後換發一個隨機的 Bearer 憑證：
  - `auth_date` 在 10 分鐘內，未來最多容忍 60 秒
  - 使用者必須是 `ALLOWED_USER_ID`
- 憑證：
  - 只存在 telenexus 的記憶體。網址換代、入口關閉或 telenexus 重啟時全部作廢。
  - 只接受 `Authorization` 標頭，不接受網址參數，因為網址會留在 Tunnel 與瀏覽器紀錄裡。
- 其他：
  - 授權不看來源 IP、`X-Forwarded-For` 或 `Host`。
  - 未登入時，任何 `/panel-api/*` 路徑都回 401，不透露路徑是否存在。
  - 只有在私聊由管理員輸入 `/panel` 才會開 Tunnel，選單按鈕也只設在那個私聊。
- 寫入：只接受格式正確、而且在當下 `opencode models` 清單內的模型 ID，寫的是 `data/ai-config.override.yaml`。

**入口的生命週期。** 網址就緒且從外部確認連得到面板，才設選單按鈕；設定失敗就停掉 Tunnel。下列情況會停掉 Tunnel、作廢憑證、還原選單：

- 30 分鐘沒有經過驗證的請求，寫入中不算閒置
- `/panel_close`
- Tunnel 中斷或網址換代
- telenexus 啟動時

**tunnel-manager 容器。** 它是唯一能開公開網址的容器，所以邊界比其他服務窄：

- 不讀 `.env`，沒有 Bot Token、`ALLOWED_USER_ID` 或 runner 密鑰
- 不掛 `data/`、`workspace/`、Docker socket
- 沒有 `ports:`，不是 privileged，不用 host 網路
- `no-new-privileges`、`cap_drop: ALL`，主程序以 node 執行

它與 telenexus 只共用 `tunnel_key` volume：金鑰在 tunnel-manager 每次啟動時重新產生，檔案權限 0600；telenexus 以唯讀掛載，agent-runner 不掛。內部 API（8790）同樣只在容器網路上，沒有金鑰一律 401。cloudflared 版本釘在映像內，安裝時驗 sha256。

**已知限制。**

- Quick Tunnel 是 Cloudflare 的免費服務，沒有 SLA，網址由 Cloudflare 隨機產生。開著的期間，任何知道網址的人都能看到面板頁的靜態內容與 `/panel/health`；讀設定與改設定都要通過上面的授權。
- telenexus 的 opencode 以 YOLO 模式執行，它的 bash 讀得到唯讀掛載的金鑰，也讀得到 Bot Token。模型可以請 tunnel-manager 開 Tunnel，但開出來的仍然只有需要 `initData` 的面板，與 Bot Token 本來就暴露在同一個容器裡的風險相同。
- 停止容器時：tunnel-manager 收到 SIGTERM 會收掉 cloudflared。telenexus 的關閉流程不還原選單按鈕，由下次啟動的 `boot()` 停掉殘留的 Tunnel 並還原。

### Web Console 的存取範圍（issue 0034）

2026-12-30：Compose 預設把 Web Console 綁在主機的 `127.0.0.1`。在這之前綁所有網路介面，區網裡任何裝置都能操作。

- **能做的事等於使用者本人**：聊天會執行 opencode 的工具，所以連得到 Web Console 又通過檢查的人，權限等同 `ALLOWED_USER_ID`。
- **內網只看實際連線來源**。帶有代理轉送標頭的請求不算內網，一律要 token。Docker Desktop、rootless Docker 或經 userland proxy 轉送時，外部連線在容器裡看起來可能來自內網，所以連接埠可以從網際網路連到時不要開 `WEB_TRUST_PRIVATE_NETWORK`。
- **其他網站不能借用使用者的瀏覽器**：沒帶有效 token 的請求會核對主機名稱（防 DNS rebinding）與請求出處（防跨站請求）。
- **沒有設 token 時，同一台電腦上的所有程式與帳號都能操作**。多人共用的主機請設 `WEB_AUTH_TOKEN`。
- 頁面以 CSP 限制只能載入自己的檔案，並禁止被其他網站嵌入。

### 桌面控制程式（issue 0035）

2026-12-30：控制程式在主機上以登入桌面的使用者執行，不開連接埠，也不把 Docker socket 掛進容器。

- **權限來自 Docker**：能使用 Docker 的帳號本來就等同主機的 root，控制程式沒有增加權限。
- **只操作安裝時指定的部署**：每次操作前核對 `docker-compose.yml` 使用 TeleNexus 映像，而且同名專案的容器屬於這個目錄。不執行會移除容器、volume 或映像的命令。
- **工作查詢不對外**：telenexus 的 `3041` 只聽容器自己的 `127.0.0.1`，只回報數量，由 `docker compose exec` 讀取。
- **升級會執行 GitHub Release 裡的 `install.sh`**，信任範圍和文件裡的 `curl … | bash` 升級相同。
- **下載內容要和 GitHub API 提供的 SHA-256 相符**（issue 0036，2026-12-31）：一行指令、更新桌面程式，以及升級前取得的 `install.sh` 與 Compose 檔都一樣，不符或拿不到就停止；只取用正式 release，不用草稿、預發布版或開發分支。這能擋住傳輸中損毀或被調包的檔案，擋不住 GitHub 帳號或 release 本身被竄改，因為雜湊和檔案來自同一個地方，也沒有另外驗證簽章。
- **套用到部署目錄的檔案沒有核對雜湊**：`install.sh` 會自己再下載一次部署檔，只靠 HTTPS，和在終端機執行它相同。桌面程式不會從部署目錄更新自己；自行執行部署目錄裡的 `desktop/install.sh` 時，用的就是這份沒有核對的內容。
- **開啟視窗時會連線 GitHub 一次**查詢最新版本，只帶 `telenexus-desktop` 這個用戶端名稱，不含部署資訊。
- **總覽只讀取**（issue 0037，2026-12-31）：模型名稱取自 `ai-config.yaml` 與 `data/ai-config.override.yaml` 的 `model`，模型有沒有回應取自 `data/model-health-state.json`（只有狀態、失敗種類、時間與模型名稱），備份清單取自檔名、大小與 `manifest.json`，不開啟備份內容，也不提供刪除。
- **執行紀錄先遮蔽再顯示，不寫到磁碟**（issue 0037～0039，2026-12-31）：以 `docker logs` 讀取，只有切換到該頁、換一個服務或按「重新讀取」時才讀。遮蔽的是 `.env` 與 Compose 設定裡名稱像密碼的值，以及看得出格式的金鑰（Telegram token、`sk-` 等常見供應商的開頭、JWT、`Authorization`、網址裡的密碼，以及這類寫法：`token=…`、`"apiKey":"…"`、`DB_PASS: …`、`--api-key …`）。金鑰前面緊接中文等非英文文字、看不見的控制字元（例如顏色碼、響鈴），或寫成文字的控制字元（例如 JSON 的 `\n`、`\f`、`\u0007`、`\u001b[32m`、`\e[32m`，以及 `\u91d1` 這種文字編號）時也會遮蔽，中間夾著控制字元的設定密碼也是。為了不漏掉金鑰，少數普通文字會被多遮，例如很長的資料夾名稱 `C:\bsk-…`、`使用Bearer authentication`。不在設定裡的密碼，以下情況認不出來：
  - 沒有固定格式，名稱也看不出來；沒有引號且少於 6 個字；內容含空白或引號時，後面的部分可能留下。
  - 前面直接接著其他英文字母或數字，例如 `foosk-…`，和 `task-…` 這類普通文字分不出來。JWT、`Bearer`、`Basic` 與網址裡的密碼，前面是底線時也一樣（`session_eyJ…`）。
  - 金鑰中間被寫成文字的顏色碼切開；或中間被真正的顏色碼切開，前面又接著英文字母或數字。
  - 前面緊接網址編碼（`%0Ask-…`）、`\a` 或單獨的 `\e`、其他工具改寫過的顏色碼（`^[[32m`、`#033[32m`、只剩 `[32m`），或少見的終端機控制碼（切換字元集的 `ESC ( B`、單一字元的 CSI）。
  - 「名稱＝內容」裡的引號或 `&` 寫成編號（`\u0022`、`\u0026`）；或緊接在 `Basic`、`Bearer` 後面，而且內容有引號（`Basic password="…"`）。

  設定裡的密碼也有兩種情況認不出來：中間被寫成文字的顏色碼切開（`web-\u001b[31msecret`）；或密碼含有引號、反斜線或中文，而紀錄把它寫成 JSON，寫法因此改變。

  聊天編號與訊息片段不是密碼，不會遮蔽。所以頁面會提醒分享前先確認。
- **備份是未加密的完整資料**，包含 `.env` 與 OpenCode 登入資料，目錄 0700、檔案 0600。`upgrade.log`、進度檔與畫面上的錯誤內容使用和執行紀錄相同的遮蔽，並拿掉顏色碼（issue 0039，2026-12-31）；差別是只認得 `.env` 裡的密碼，不含另外寫在 Compose 設定裡的。

### dev/prod 模式說明

- 開發模式以 `npm run docker:dev` 啟動：在 `docker-compose.yml` 上疊 `docker-compose.dev.yml`，把 `telenexus`/`agent-runner` 切到 Dockerfile 的 `dev` stage（`npm run dev` + tsx watch + 唯讀掛載 `./src`）。只用 `docker-compose.yml` 就是 production 路徑。
- dev 與正式是同一個 `base` stage 上的兩個映像：系統套件、全域 CLI 與 entrypoint 相同；dev 多了 devDependencies，沒有編譯後的 `dist/`。
- 安全硬化（非 root、`cap_drop`、`no-new-privileges`、volume 隔離）來自 `docker-compose.yml` 與共用的 entrypoint，dev override 只多了唯讀的原始碼掛載，兩模式**一致生效**。
- `docker-compose.override.yml` 保留給個人的本機設定（已列入 `.gitignore`）；存在時會被不帶 `-f` 的 `docker compose up` 自動合併。
