# 安裝與升級指南

> 最後更新：2026-12-31

TeleNexus 提供兩種安裝方式：**一鍵安裝**（下載預建映像，推薦）與**從原始碼安裝**（開發用，見 README）。本文說明一鍵安裝的機制、升級與回滾。

## 機制總覽

- 每次 release（`v*` tag）由 GitHub Actions 預建兩個映像推到 GHCR：
  - `ghcr.io/raybird/telenexus`（主服務、agent-runner、tunnel-manager 共用）
  - `ghcr.io/raybird/telenexus-memoria`（記憶服務）
- Release 同時附上 `telenexus-docker-<版本>.tar.gz` **部署 bundle**，內含：
  `docker-compose.yml`（映像已釘版）、`.env.example`、`ai-config.example.yaml`、`bot/AGENTS.md`、`skills/`、`scripts/install.sh`、`desktop/`（[桌面控制程式](#桌面控制程式linux)，打包時寫入版本 `desktop/VERSION`）。release 另外附上一行指令用的 `install-desktop.sh`
- `install.sh` 把 bundle 解到當前目錄並初始化使用者狀態；啟動只需 `docker compose pull`，**本機不需要 Node.js、不需要建置**

### 檔案所有權劃分

| 類別 | 檔案 | 升級時 |
|---|---|---|
| 部署檔（release 擁有） | `docker-compose.yml`、`skills/`、`bot/AGENTS.md`、`desktop/`、`*.example*` | 隨 bundle 覆蓋更新；`skills/` 整個換掉 |
| 使用者狀態（永不觸碰） | `.env`、`ai-config.yaml`、`data/`、`workspace/`、named volumes | 完整保留 |

## 安裝

```bash
mkdir telenexus && cd telenexus
curl -fsSL https://raw.githubusercontent.com/raybird/telenexus/main/scripts/install.sh | bash
```

腳本流程：檢查 Docker / Compose v2 → 解析最新版本 → 下載並解壓 bundle → 建立 `.env`（自動寫入目前帳號的 `PUID`/`PGID`）與 `ai-config.yaml` → 詢問是否立即 `docker compose pull && up -d`。

安裝後：

```bash
# 1. 編輯 .env,至少填入
#    TELEGRAM_TOKEN=<bot token>
#    ALLOWED_USER_ID=<你的 Telegram user id>
# 2. 啟動
docker compose pull && docker compose up -d
# 3. 首次登入 opencode (認證存在 named volume,重建不消失)
docker compose exec telenexus opencode auth login
# 4. 健康檢查
curl -sf -o /dev/null http://localhost:3030/ && echo OK
```

## 桌面控制程式（Linux）

在 GNOME 桌面用視窗查看服務狀態、啟動、停止、重新啟動、備份後升級，以及開啟 Web Console。以 Ubuntu 26.04 驗收，需要 libadwaita 1.6 以上（Ubuntu 24.10、Debian 13 起）。

在任何目錄執行一行指令，不需要 `sudo`：

```bash
curl -fsSL https://github.com/raybird/telenexus/releases/latest/download/install-desktop.sh | bash
```

它會找出這台電腦上的 TeleNexus 部署（服務停止中、或還沒有桌面程式的舊版也可以），安裝最新正式版的桌面程式與圖示，不會更動部署與服務。有兩個以上的部署時會請你選，也可以直接指定：

```bash
curl -fsSL https://github.com/raybird/telenexus/releases/latest/download/install-desktop.sh | bash -s -- ~/telenexus
```

完成後從應用程式選單開啟「TeleNexus」。缺少套件時會顯示要安裝的命令。部署目錄移動過的話，在視窗的「設定」選擇新的位置，或再執行一次並在最後加上新的位置。從原始碼建置的版本不能用它管理。

移除時執行下面的命令，服務、資料與備份都不會動：

```bash
bash ~/.local/share/telenexus-desktop/install.sh --remove
```

沒有網路時，可以在部署目錄執行 `bash desktop/install.sh`，安裝部署檔裡附的版本。已安裝的比較新時會保留較新的。例外是 v2.46.0 的部署目錄：那一版的腳本不比較版本，會換回沒有自我更新的舊版，再執行一次上面的一行指令就能恢復。

**更新桌面程式**：桌面程式和服務分開更新。開啟視窗時會向 GitHub 查一次最新正式版，有新版就顯示橫幅，按「更新」才會下載，完成後自動重新開啟視窗，服務不會中斷。更新失敗或中途中斷時，原本的版本仍可使用。v2.46.0 的桌面程式沒有這個功能，要先執行一次上面的一行指令。

視窗左側可以切換四個頁面，視窗變窄時會收起來，按左上角的返回鍵切換：

- **總覽**：整體狀態、各服務執行多久、執行中與排隊中的工作數、目前模型、最近的備份，以及啟動、停止與開啟主控台。服務最近一次檢查模型失敗時，會標示原因與開始的時間（服務要 v2.50.0 以上，預設每小時檢查一次）：「沒有回應」、「額度用完」、「使用量受限」，或「服務需要更新」。「服務需要更新」是服務內附的 opencode 太舊而被上游拒絕，換模型不一定有用，要更新服務。按「更換」會開到主控台的模型頁。工作數約每 30 秒更新一次，其他約 5 秒。
- **更新與備份**：服務與桌面程式的版本、檢查更新、升級進度，以及升級時建立的備份。每份備份都可以開啟資料夾或複製退回命令；標示「不完整」的不能用來退回。
- **執行紀錄**：一個或全部服務最近的紀錄（每個服務最多 500 行），可以重新讀取與複製。服務停止後仍看得到；升級會重建容器，之前的紀錄就不在了。密碼與 token 會遮蔽，但對話相關的內容（例如聊天編號）不會，分享前請先看過。
- **設定**：外觀選擇跟隨系統、淺色或深色，選淺色或深色時，從這裡開啟的主控台也會使用（服務要 v2.50.0 以上）；改成管理另一個部署資料夾，原本那個部署的服務不會停止；桌面程式的版本與專案網址。

讀不到的項目會顯示「無法取得」，不影響其他內容。顏色固定使用和 Web Console 相同的藍綠色。

**停止、重新啟動或升級前**會先查有沒有聊天或排程正在執行。有的話先提醒，預設是取消；繼續的話那些工作會中斷，不會自動重跑。舊版服務沒有提供這項資訊，會顯示無法判斷。

**升級的步驟**：下載新版本、停止服務、備份、檢查備份可以讀取、套用新版本、確認每個服務都健康且版本正確。

- 備份放在 `backups/<時間>-<原版本>-to-<新版本>/`，只有目前使用者可以讀取，內容是部署檔、`.env`、`ai-config.yaml`、`data/`，以及 Memoria 與 OpenCode 的 volume。`workspace/` 不會更動，所以不在備份裡。
- 備份含有 token 與登入資料，不要分享。同一個資料夾的 `upgrade.log` 會遮蔽密碼與 token，範圍和執行紀錄大致相同，分享前請先看過。
- 舊備份不會自動刪除，需要空間時自行清理。
- 套用新版本之前失敗，會恢復成升級前的狀態，沒完成的備份會刪除，只留紀錄。套用之後失敗**不會自動退回**，畫面會顯示退回的命令 `bash <備份資料夾>/restore.sh`，之後也能在「更新與備份」複製。它會先停止服務，再還原設定與資料；升級之後新增的對話與記憶會一起退回，當時的 `data/` 會改名保留在部署目錄。這個命令中斷了可以再執行一次，部署檔壞掉時也能用。
- 升級途中可以切換到總覽查看服務，但不能開始另一個操作。也可以關閉視窗，升級會在背景做完。請不要關機或登出。

桌面程式比目標版本舊時，會先更新它並重新開啟視窗，再請你確認升級，這樣備份與升級用的是最新的流程。更新失敗時可以選擇用現在的版本繼續，預設是取消。

**啟動**會一併啟動開過的選用服務，例如 `memoria-ui`。還有服務在執行時，不會重建它們，所以改過 `.env` 後請用「重新啟動」套用。自己從 Compose 檔移除的舊服務不會被停止或啟動。

## Memoria 本機記憶 UI

本節設定核對日期：2026-11-03。v2.36.0 起的 bundle 包含 `memoria-ui`；更早的部署要先升級，可用 `docker compose --profile memory-ui config --services` 確認。

UI 是 Linux Docker Engine 上選擇啟用的本機記憶工作台，預設不隨三個核心服務啟動。它使用 host network，僅監聽 `127.0.0.1`。在既有部署目錄、沿用相同 Compose 專案名稱及 override 執行，才能共用原本的 `memoria_data`。若曾自訂 `memoria` 的資料掛載，也要讓 `memoria-ui` 掛載同一份資料；換目錄或專案名稱可能會建立另一個空資料卷。

首次啟用 UI 前，先備份既有 Memoria 資料，並確認資料根目錄已完整初始化。`memoria init` 可重複執行，會補齊目錄與資料庫 schema，不會清空記憶；它仍可能升級 schema，因此備份不可省略。HTTP 健康正常只代表記憶服務可回應，不代表 UI 所需的目錄已齊備。

```bash
# 含 memoria-ui 的預建映像部署；已健康運行的 memoria 可略過這行
docker compose up -d --wait memoria
# 從原始碼首次建置時，上行改用 docker compose up -d --build --wait memoria

# 在同一份資料卷補齊初始化，再啟動 UI
docker compose exec -T memoria memoria init --json
docker compose --profile memory-ui up -d --wait --no-deps memoria-ui
# 從原始碼建置 UI 時，上行加上 --build

# 查看狀態與啟動記錄
docker compose --profile memory-ui ps memoria-ui
docker compose --profile memory-ui logs --tail=100 memoria-ui
curl -fsS http://127.0.0.1:3918/ui/ > /dev/null
```

確認 `memoria` 已健康且初始化成功後，使用上面的 `--no-deps` 可避免重新建立既有依賴服務。一般 `docker compose --profile memory-ui up -d memoria-ui` 則會處理 `memoria` 依賴並等待它健康，適用於已完成初始化的環境；它不會代替 `memoria init`。

在執行 Docker 的同一台主機上開啟 **http://127.0.0.1:3918/ui/**。請精確使用 `127.0.0.1`，不要改成 `localhost`；UI 會檢查 Host／Origin。若埠已占用，在 `.env` 設 `MEMORIA_UI_PORT=3919`，重新執行上述 `up`，網址也改成 `http://127.0.0.1:3919/ui/`。此模式不提供遠端存取，請勿放到反向代理或對外公開。

UI 可瀏覽決策、技能、Session 與記憶摘要。介面 API 是唯讀，UI 啟動要求資料根目錄已初始化；容器的 `read_only: true` 只保護根檔案系統，與主 `memoria` 共用的 `/data` 資料卷仍可寫。UI 關閉向量背景工作，不改動主 `memoria` 的語意索引設定。詳細參數與邊界見[設定參考](configuration-reference.md#memoria-本機記憶-ui)及[安全邊界](runtime-boundary-and-security.md#5-memoria-與長期記憶邊界)。

若 UI log 出現 `Memory is not initialized. Run memoria init with the intended MEMORIA_HOME first.`，先確認 `memoria` 與 `memoria-ui` 的資料掛載一致、備份資料，再執行上面的 `docker compose exec -T memoria memoria init --json` 及 UI `up`。既有健康的主記憶服務不需重啟。

只關閉 UI、保留記憶服務與資料：

```bash
docker compose --profile memory-ui stop memoria-ui
# 需要移除已停止的 UI 容器時
docker compose --profile memory-ui rm -f memoria-ui
```

不需要執行 `down -v`；它會刪除整個專案的 named volumes。

### 隔離實測紀錄

2026-11-02：使用 `ghcr.io/raybird/telenexus-memoria:v2.35.1`（digest `sha256:1b1c220bad1ba4ef87288ddfbe9eb7ebc491324562ae77960122039cfd6a9885`），從原 Compose 抽取 `memoria` 與 `memoria-ui` 兩個服務，以獨立專案、新資料卷、UI 埠 `43918` 並關閉向量工作測試；未啟動 bot／runner，也未使用正式記憶資料。

- 新空資料卷的主記憶 HTTP 健康，但 UI 因未初始化退出；執行 `memoria init --json` 後，兩容器均達 healthy。
- 由主服務 HTTP remember 寫入測試 Session，UI 列表可見；HTML、JS、CSS 與關鍵字搜尋均回傳 200。
- UI 的 POST remember 回傳 405；錯誤 Host、Origin 與跨站請求回傳 403。由容器 `/proc/net/tcp` 確認 UI 僅監聽 `127.0.0.1`。

以上為容器與 HTTP／API 實測，未進行瀏覽器視覺驗證，也不代表正式記憶資料已驗收。測試容器、網路與資料卷已清除，測試映像保留。

## 升級

```bash
cd <部署目錄>
curl -fsSL https://raw.githubusercontent.com/raybird/telenexus/main/scripts/install.sh | bash -s -- --upgrade
```

`--upgrade` 會重新下載最新 bundle 覆蓋部署檔（`.env`、`ai-config.yaml`、`data/`、`workspace/` 完整保留），然後 `docker compose pull` 拉新映像並 `--force-recreate` 換上。

### Web Console 預設只開放本機（issue 0034）

升級到含 issue 0034 的版本後，Web Console 只有安裝的那台電腦連得到，`http://127.0.0.1:3030` 照常使用。**原本從手機或其他電腦開啟的人，升級後會連不到**，要在 `.env` 加上：

```env
WEB_PUBLISH_ADDR=0.0.0.0
WEB_AUTH_TOKEN=<自訂的長字串>
```

再執行 `docker compose up -d`，並在那台裝置的「設定」填入 token。以自訂主機名稱（例如 `nexus.lan`）開啟而且不帶 token 時，要另外登記 `WEB_ALLOWED_HOSTS`。經反向代理使用時必須設 token。`.env` 裡舊的 `WEB_BIND=0.0.0.0` 可以留著，不影響對外開放的範圍。

### 內建技能與 bot 指引檔（issue 0032）

適用含 issue 0032 的版本。內建技能不再複製到 workspace：啟動時在 `workspace/.opencode/skills/` 為每個內建技能建 symlink，指向容器內唯讀的 `/app/skills/{name}`（部署目錄的 `skills/`），內建技能永遠是 bundle 的版本。從主機看，這些 link 指向容器路徑，在主機上是斷的，屬正常現象。

- **升級時 `skills/` 整個換掉**：`install.sh --upgrade`（或 `--force`）先確認目前目錄的 `docker-compose.yml` 是 TeleNexus 部署、bundle 含 `skills/`，再清空 `skills/` 的內容後解壓。目錄本身保留，執行中的容器在拉映像期間仍讀得到內建技能。bundle 已移除的技能（例如 `agent-browser`、`tao-of-opencode`）不會留下。
- **舊副本退役**：`workspace/.opencode/skills/` 與全域層 `~/.config/opencode/skills/` 裡，與某個已出貨版本完全相同的副本移到上層的 `retired-skills/{name}-{版本}`（log `Retired builtin …`），專案層再換成 link。內建技能移除後留下、指向 `/app/skills` 的斷 link 會刪掉；已退役的技能名稱一律不建 link。
- **客製內容保留**：內容改過、多了檔案或目錄、目錄裡有 symlink、指向別處的 link、或 `retired-skills/` 已有同名備份時，原地保留並警告「它取代了內建版本；請人工比對 /app/skills/{name}」（全域層的寫「專案層的內建版本優先」）。要改用內建版本，把那個目錄移走後重啟即可。名稱與內建技能不同的技能（自行安裝或 bot 建立的）完全不動。
- **bot 指引檔**：compose 掛的是 `bot/AGENTS.md`。舊部署根目錄的 `AGENTS.md` 升級後不再被掛載，留在原處，可自行刪除；要調整 bot 的指引請改 `bot/AGENTS.md`，下次升級會被 bundle 覆蓋。
- **記憶與排程 CLI**：映像內建 `telenexus-memory`、`telenexus-scheduler`，在容器內任何目錄都能執行，例如 `docker compose exec agent-runner telenexus-scheduler list`。

### 模型面板與 tunnel-manager（issue 0030）

升級到含 issue 0030 的版本後，compose 多一個 `tunnel-manager` 服務與 `tunnel_key` named volume，`up -d` 會一起建立，不需要改 `.env`：
- `/panel` 預設啟用，`.env` 沒有 `PANEL_ENABLED` 時視為 `true`。
- `tunnel-manager` 平時只在容器網路上待命，不連外，也不對主機開任何連接埠。
- 只有在 Telegram 私聊由管理員輸入 `/panel`，它才向 Cloudflare 開一個 Quick Tunnel，所以主機要能連到 Cloudflare。

不想用時在 `.env` 加 `PANEL_ENABLED=false` 再 `docker compose up -d`。這樣 `/panel` 只會回覆未啟用；`tunnel-manager` 仍會跑，但不會被叫去開 Tunnel。要連服務都不跑，可以 `docker compose stop tunnel-manager`，但下次 `up -d` 或升級時它會再啟動。公開面與授權方式見 [Runtime 邊界與安全模型](runtime-boundary-and-security.md#模型面板與-quick-tunnelissue-0030)。

### mcp-memory-libsql 與記憶回填退役（issue 0022）

升級不需要手動步驟：

- `workspace/.opencode/opencode.json` 裡舊的 `mcp-memory-libsql` 條目會被 TeleNexus 停用，不必修改；
- `data/memory.db` 與回填的 checkpoint／報告檔原地保留，不再讀寫；
- `.env` 裡的 `MEMORY_BACKFILL_*` 可以順手刪掉，`MEMORY_BACKFILL_ENABLED` 留著開啟時，啟動 log 會提醒一行；
- `ai-config.yaml` 是升級不會覆蓋的使用者檔案。它的 `chat_prompt.memory_policy_lines` 如果還是舊範例那三行（點名 `create_entities` 等工具），TeleNexus 會改用預設條列，啟動 log 提醒一行；刪掉這段就不再提醒。

升級前怎麼確認這個 MCP 有沒有在用，以及想繼續用時怎麼設定，見 `docs/configuration-reference.md` 的「已退役：mcp-memory-libsql 與記憶回填」。

### 舊版記憶遷移（2026-08-14 以前的部署）

2026-08-14 以前同步到 Memoria 的對話都在 `project:TeleNexus` 分區，summary 也只是 `user=… platform=…` 這類 metadata。現在的聊天只查 `user:<id>`，所以這些舊記憶找不到。遷移工具依每筆對話事件記錄的 `platform` 與 `user_id`，把舊資料分到 `user:<id>`（Telegram、Web 對話與 passthrough 指令）或 `scheduler:<id>`（排程產出），並從事件重建 summary。歸屬不明的會留在原處，列在人工審閱清單。

以下命令都在部署目錄執行。`<專案>` 是 Compose 專案名稱，預設是部署目錄的名稱，可以用 `docker volume ls | grep memoria_data` 確認。

```bash
# 1. 預覽：只讀，不改任何東西，Memoria 不用停
docker compose run --rm --no-deps --user 1000:1000 -v <專案>_memoria_data:/memoria \
  telenexus node dist/tools/memoria-legacy-scope-cli.js --db /memoria/.memory/sessions.db

# 2. 停止整組服務；遷移期間的對話不會同步進 Memoria
docker compose stop

# 3. 寫入：先在 volume 內備份整個資料庫，再改寫並留下遷移紀錄
docker compose run --rm --no-deps --user 1000:1000 -v <專案>_memoria_data:/memoria \
  telenexus node dist/tools/memoria-legacy-scope-cli.js --db /memoria/.memory/sessions.db --write

# 4. 重建索引，再啟動
docker compose run --rm --no-deps memoria memoria index build
docker compose start
```

- **volume 一定要寫完整名稱**：寫成 `memoria_data:/memoria` 時，Compose 會另外建一個空的 volume，工具會因為找不到資料庫而結束。
- **`--user 1000:1000`**：Memoria 映像的檔案屬於 UID 1000；`.env` 的 `PUID` 不是 1000 時，沒加這個參數會寫不進去。
- **用 `docker compose run`**：工具寫入前會連 `MEMORIA_ENDPOINT` 確認 Memoria 已停止，連得上就拒絕寫入。單純 `docker run` 不在 Compose 的網路裡，做不了這個檢查。輸出「無法確認 Memoria 已停止」時，先用 `docker compose ps` 確認 memoria 不在執行，再重跑；工具不提供略過檢查的選項。
- **重跑安全**：已遷移的不會再處理；沒有可遷移的資料時不會產生新的備份。
- **輸出位置**：備份與遷移紀錄在 volume 的 `.memory/legacy-scope-migration/<時間戳>/`，檔名分別是 `sessions.backup.db` 與 `record.json`。工具輸出的路徑以 `/memoria/` 開頭（遷移時的掛載點）；在 Memoria 容器裡同一個位置是 `/data/`。遷移紀錄含 session ID，請留在部署機器上。
- **先重建索引再做其他維護**：寫入後到第 4 步 `memoria index build` 之前，遷移過的 session 暫時沒有索引來源，這段期間不要執行任何 `memoria prune`：`--stale-days` 與 `--all`（預設 180 天）都會把它們當成可刪除的對象。

要回復到遷移前，停止服務後把備份覆蓋回去。備份是寫入前那一刻的整個資料庫，遷移之後新增的記憶會一併消失：

```bash
docker compose stop
docker compose run --rm --no-deps memoria sh -c \
  'cp /data/.memory/legacy-scope-migration/<時間戳>/sessions.backup.db /data/.memory/sessions.db && rm -f /data/.memory/sessions.db-wal /data/.memory/sessions.db-shm /data/.memory/sessions.db-journal'
docker compose start
```

遷移後，無關問句的召回 confidence 會跟著語料變多而上升，可能讓不相關的舊對話被注入；門檻的重新校準另行處理（見 GitHub [#19](https://github.com/raybird/telenexus/issues/19)）。

## 指定版本與回滾

### 語意記憶

Compose 預設啟用語意搜尋。第一次啟用時 Memoria 會在背景為歷史聊天記憶建立索引，0.5 CPU 下每千筆約 11 分鐘，排程報告不建索引；這段期間聊天先用字面搜尋，回覆不會變慢，索引完成後自動切換。從 2.37.0 之前的版本升級時，第一輪背景工作會移除舊的排程向量與索引，2026-11-03 實測正式資料副本約 1 秒，向量庫由 375 MB 降到 0.2 MB。升級前先備份實際 Memoria 掛載（named volume 或 override 指定的 bind mount），並保存 Compose／override。

`.env` 明確寫了 `MEMORIA_RECALL_MODE=hybrid` 或 `MEMORIA_VECTOR_ENABLED=0` 的部署會維持原設定，要啟用就移除這兩行。要完全關閉語意搜尋，在 `.env` 同時設 `MEMORIA_VECTOR_ENABLED=0` 與 `MEMORIA_RECALL_MODE=hybrid`。HTTP 健康正常不代表向量已齊備，參數與驗證命令見[設定參考](configuration-reference.md#memoria-召回)。

以未發版的本機映像驗證時，使用明確的本機 tag 放在 `docker-compose.override.yml`，不要覆蓋 GHCR 正式版 tag。回復時還原先前 override 並重建服務即可回到原映像；新增的向量庫不影響原 SQLite 記憶。之後安裝正式 release bundle 前，須移除 override 的本機 `image:` 欄位，否則仍會使用本機映像。`.env`、認證及記憶資料保留。

### 網頁工具切換邊界（2026-10-04）

新映像使用固定 Chrome DevTools MCP／Chrome，公開文件先走 HTTP，JS 正文才按需渲染。agent-browser 套件、下載步驟、`AGENT_BROWSER_ARGS` 及全域 close 已退役；不承諾沿用登入、自動點擊、完整表單或跨回合 browser profile。聊天文字 session、認證與 memory／自訂 MCP 仍保留。

部署切換需維護者另行核准，本次開發不自動操作正式環境：

技能同步對舊內建 `agent-browser` 的退役與保留規則，自 issue 0032 起併入一般的內建技能退役，見「[內建技能與 bot 指引檔](#內建技能與-bot-指引檔issue-0032)」；它的備份仍是 `retired-skills/agent-browser-04f5f2d`。客製舊技能仍可能被載入，維護者應自行評估改寫，不把保留等同新後端可執行。

1. 排空聊天與排程工作，記錄原映像／Compose 配置及程序基線。
2. 備份部署設定、workspace 技能與 OpenCode volumes；保留認證、文字 session、排程及 Memoria 資料。
3. 套用新映像與兩份一致的 Compose 配置，**重建** `telenexus`／`agent-runner` 才能套用 `init: true`；一般 restart 不會新增 init。Memoria 不需因瀏覽器替換而重建。
4. 確認兩服務 inspect Init=true，普通 HTTP／JS 閱讀可用，工作結束後 15 秒 live／Z／臨時 profile=0；healthy 不能替代這些判準。

2026-10-05：若維護者另行核准容器終止驗證，須在 runner 正持有真 MCP／Chrome 時查核 SIGTERM 與 deadline 強制終止，從宿主確認原 PID/starttime 消失且容器 cgroup 無殘留；不要以容器 stopped 當作應用程式完成收尾。強制終止可能留下停止容器可寫層的 `/tmp/tnb-*`，重啟原容器不保證刪除它；現有 runner `/tmp` 不在持久化掛載內，但自訂掛載者須另行評估。這不是清空 data／workspace／OpenCode volumes 的授權。

回退時復原舊映像與所需工具設定，但保留兩執行服務的 init；需要還原技能時先比對備份與目標，避免覆寫客製內容。一般指定舊 bundle 的操作可能帶回沒有 init 的 Compose，應由維護者查核後再套用。不要刪除使用者資料以「清乾淨」。

```bash
# 安裝/升級到指定版本
bash scripts/install.sh --upgrade --version v2.21.0

# 回滾:指回舊版本即可(部署檔與映像一起退回;data/ 內的資料不會自動降級)
bash scripts/install.sh --upgrade --version v2.20.0
```

`--dry-run` 可先預覽動作：

```bash
bash scripts/install.sh --upgrade --version v2.21.0 --dry-run
```

## UID/GID 對齊（runtime）

預建映像在容器啟動時由 entrypoint 讀取 `.env` 的 `PUID`/`PGID`（`install.sh` 首次安裝自動寫入 `id -u`/`id -g`），remap 容器內的 `node` 使用者後以 `gosu` 降權執行。bind mount（`data/`、`workspace/`）寫出的檔案在 host 上即為你的帳號所有，任何 host 帳號都不需要手動 `chown`。

## 疑難排解

- **桌面控制程式顯示沒有 Docker 權限**：執行 `sudo usermod -aG docker $USER`，登出後再登入
- **其他裝置連不到 Web Console**：預設只開放本機，見[升級一節](#web-console-預設只開放本機issue-0034)
- **`docker compose pull` 出現 denied**：GHCR package 需為 public；或 `docker login ghcr.io` 後再試
- **容器啟動即退出，log 出現權限錯誤**：確認 `.env` 的 `PUID`/`PGID` 與部署目錄擁有者一致；歷史部署若曾以 root 寫入 `data/`、`workspace/`，entrypoint 會自動修正頂層目錄，深層殘留可 `sudo chown -R $(id -u):$(id -g) data workspace`
- **升級後想確認版本**：Web Console `#/status` 的 `APP_GIT_SHA` / `APP_BUILD_TIME`，或 `docker compose images`
