# Changelog

> 更早的版本歷史見 [GitHub Releases](https://github.com/raybird/telenexus/releases) 與 git log。

## 2.50.2 — 2026-12-31

### 桌面控制程式：補上金鑰遮蔽的缺口（#39）

- **執行紀錄多認得幾種金鑰的寫法**：金鑰前面緊接中文字、只隔著顏色碼這類看不見的字元，或緊接 `\f`、`\u0007`、`\u001b[32m`、`\e[32m` 這類寫成文字的控制字元時，現在也會遮蔽。中文後面的 `https://帳號:密碼@…` 也是。
- **操作失敗的內容使用相同的遮蔽**：啟動、停止或升級失敗時的「詳細輸出」與備份資料夾的 `upgrade.log`，原本遇到夾著顏色碼的密碼會原樣留下。詳細輸出不再保留顏色碼。
- 少數普通文字會被多遮，例如很長的資料夾名稱 `C:\bsk-…`、`使用Bearer authentication`，以及有顏色的 `token: 128000`。

### 升級注意

- 只有桌面程式的功能有變更，在視窗按「更新」就能換成新版，服務不會中斷。
- 仍有少數寫法認不出來，清單在 `docs/runtime-boundary-and-security.md`。分享執行紀錄、詳細輸出或 `upgrade.log` 前請先看過。
- 舊的 `upgrade.log` 不會重新遮蔽。
- 不需要調整設定或轉換資料。

## 2.50.1 — 2026-12-31

### 模型狀態說明與執行紀錄遮蔽（#38）

- **服務版本太舊時說明清楚**：模型因為服務需要更新而無法使用時，桌面程式的總覽顯示「服務需要更新」，不再顯示「沒有回應」。
- **換模型後不再顯示前一個模型的結果**：主控台狀態頁在下一次健康檢查前顯示「尚未檢查這個模型」。
- **尚未檢查不再標成紅色**：剛安裝或停用健康檢查時，狀態頁不會看起來像有問題。
- **執行紀錄多遮蔽兩種情況**：前面緊接 `\n`、`\r`、`\t` 的金鑰，以及中間夾著換頁等控制字元的密碼。仍有少數寫法認不出來（#39），分享前請先看過。

### 升級注意

- 桌面程式和服務都要更新到這一版，上面的修正才會完整。
- 不需要調整設定或轉換資料。

## 2.50.0 — 2026-12-31

### 桌面控制程式：主控台的外觀與沒有回應的模型（#37）

- **主控台使用相同的外觀**：在桌面程式選淺色或深色時，從它開啟的主控台也會使用。主控台自己存的設定不會改變；桌面程式選「跟隨系統」時，由主控台自己的設定決定。
- **模型沒有回應時會提示**：總覽的「目前模型」會標示「沒有回應」與開始的時間；額度用完或使用量受限時顯示對應的說明。
- **更換模型**：按「更換」會直接開到主控台的模型頁。換好之後，前一個模型的提示會馬上消失。
- 換成的模型也失敗時，Telegram 會再通知一次。以前兩個模型都逾時會被當成同一個故障，不會通知。
- 停用模型健康檢查時，會清掉先前的結果，不再一直顯示舊的失敗。
- 同時開著兩個主控台分頁時，在其中一個改了外觀，另一個按「儲存」也會套用。

### 升級注意

- 桌面程式和服務都要更新到這一版，上面的功能才會完整。
- 模型自己恢復後，提示最多要等到下一次健康檢查（預設一小時）才會消失。
- 不需要調整設定或轉換資料。

## 2.49.0 — 2026-12-31

### 桌面控制程式：執行紀錄與設定（#37 第二階段）

- **執行紀錄**：查看一個或全部服務最近的紀錄，可以重新讀取與複製，服務停止後仍看得到。密碼與 token 會先遮蔽；聊天編號與訊息片段不會，也有少數密碼認不出來，分享前請先看過。
- **設定**：外觀選擇跟隨系統、淺色或深色；改成管理另一個部署資料夾；查看桌面程式版本與專案網址。
- 修正文字改變時留下殘影，以及部分中文字的上緣被切掉。
- 升級換到下一步時，總覽會立刻更新服務狀態。
- 備份的清單沒有讀取權限時顯示「讀不到內容」，不再誤標為「不完整」。

### 升級注意

- 已安裝 v2.47.0 以上的桌面程式時，在視窗按「更新」就能換成新版，服務不會中斷。
- 服務端沒有功能變更，不需要調整設定或轉換資料。

## 2.48.0 — 2026-12-31

### 桌面控制程式：新的外觀與總覽（#37 第一階段）

- 改成側欄版面，顏色和 Web Console 相同，跟著系統的淺色或深色模式。視窗縮到很窄或把文字放大時也能使用。
- **總覽**：除了整體狀態與啟停，還能看到執行中與排隊中的工作數、目前模型、最近的備份，以及每個服務的用途與執行多久。讀不到的項目會顯示「無法取得」。
- **更新與備份**：列出服務與桌面程式的版本，以及升級時建立的每一份備份，可以開啟資料夾或複製退回命令。不完整的備份會標示，不提供退回命令。
- 升級時看得到第幾步、每一步花的時間，以及服務是否暫停中。期間可以切換到總覽，但不能開始另一個操作。
- 升級中斷時，會標示停在哪一步。

### 升級注意

- 已安裝 v2.47.0 的桌面程式時，在視窗按「更新」就能換成新版，服務不會中斷。
- 服務端沒有功能變更，不需要調整設定或轉換資料。

## 2.47.0 — 2026-12-31

### 桌面控制程式：一行指令安裝與自我更新（#36）

- 在任何目錄執行一行指令就能安裝，會自動找到這台電腦上的部署，不需要 sudo，也不會更動服務：

  ```bash
  curl -fsSL https://github.com/raybird/telenexus/releases/latest/download/install-desktop.sh | bash
  ```

- 桌面程式可以自己更新，不必等服務升級。開啟視窗時會查一次最新正式版，有新版就顯示橫幅，按下後更新並自動重新開啟，服務不會中斷。
- 升級服務前會先更新桌面程式，再請你確認升級。桌面程式更新失敗時可以選擇用現在的版本繼續。
- 下載的桌面程式會和 GitHub 提供的 SHA-256 核對，不符就不使用。更新失敗或中途中斷時，原本的版本仍可使用。

### 升級注意

- v2.46.0 的桌面程式沒有自我更新，要先執行一次上面的一行指令；從 v2.46.0 的桌面程式升級服務也可以，完成後重新開啟視窗。
- 不要在 v2.46.0 的部署目錄執行 `bash desktop/install.sh`：那一版的腳本會換回沒有自我更新的舊版。
- 不需要調整設定或轉換資料。

## 2.46.0 — 2026-12-31

### Linux 桌面控制程式（#35）

- 新增桌面程式，不開終端機就能查看服務狀態、啟動、停止、重新啟動、升級，以及開啟 Web Console。在部署目錄執行 `bash desktop/install.sh` 安裝圖示，不需要 sudo。
- 需要 GTK 4 與 libadwaita 1.6 以上（Ubuntu 24.10、Debian 13 或更新的版本）。
- 停止、重新啟動或升級前會先查有沒有聊天或排程正在執行，有的話先提醒，預設是取消。
- 升級會先下載，再停止服務、備份設定與資料並確認備份可以讀取，才套用新版本。套用前失敗會恢復原本的服務；套用後失敗不會自動退回，畫面會顯示退回的命令。
- 使用方式與限制見 `docs/installation.md`。

### 健康檢查

- 更改 `WEB_PORT` 後，主服務的健康檢查會跟著使用新的連接埠。
- 關閉 Web Console（`WEB_ENABLED=false`）時，主服務不再被誤判為不健康。

### 升級注意

- 這一版仍要用原本的安裝命令升級，之後的版本才能從桌面程式升級。
- 不需要調整設定或轉換資料。沒有安裝桌面程式的部署，使用方式不變。

## 2.45.1 — 2026-12-30

### 狀態顯示修正

- 狀態頁與 Telegram 釘選訊息的目前模型改為顯示實際使用的模型。以前只看 `ai-config.yaml`，用 `/set_model`、模型面板或模型頁套用別的模型後會顯示錯的名稱。實際執行使用的模型一直是對的。
- 長期記憶服務的連線狀態改成每 30 秒確認一次。以前只在啟動時確認一次，剛重啟常顯示連不到，要等下一次同步成功才更正；記憶服務中途停止也不會立刻反映。

升級不需要調整設定或轉換資料。

## 2.45.0 — 2026-12-30

### Web Console 改版（#34）

- 分成聊天、排程、模型、記憶、狀態五頁，支援深色與淺色，視窗縮小時也能使用。
- 聊天可以停止正在產生的回覆，只停那一則，不影響排隊中的排程。側欄的「最近對話」改成「跳到日期」。
- 排程可以在網頁新增、修改、刪除，儲存前會顯示接下來的執行時間。
- 新增模型頁：查看目前模型與來源、搜尋可用模型、套用、改回預設。
- runner 還沒有執行紀錄時顯示「還沒有紀錄」，不再誤報成功率 0%。
- 使用者停止的回覆不再算成 AI 執行失敗；audit 以 `reason: caller-disconnected` 標示。呼叫端逾時同樣不計入，仍有錯誤紀錄與通知。

### 存取範圍改變

- Web Console 預設只有執行 TeleNexus 的那台電腦連得到。以前預設綁所有網路介面。
- API 會檢查請求來自哪個網址與主機名稱，擋下其他網站對 Web Console 的請求。
- 設了 `WEB_AUTH_TOKEN` 時，Docker 健康檢查不再誤判為不健康。

### 升級注意

- 要從手機或其他電腦開啟 Web Console：在 `.env` 設定 `WEB_PUBLISH_ADDR=0.0.0.0` 與 `WEB_AUTH_TOKEN`，再執行 `docker compose up -d`，並在那台裝置的「設定」填入 token。
- 經反向代理使用時必須設 `WEB_AUTH_TOKEN`。`WEB_TRUST_PRIVATE_NETWORK=true` 不再讓代理轉送的請求免 token，只有從內網直接連入的才可以。
- 在內網以自訂主機名稱（例如 `nexus.lan`）直接開啟而且不帶 token 時，把主機名稱加進 `WEB_ALLOWED_HOSTS`。設定說明見 `docs/configuration-reference.md`。
- Telegram Bot、排程與記憶資料不受影響，不需要轉換資料。

## 2.44.0 — 2026-12-30

### memoria 映像升級到 Memoria 3.2.0

- telenexus-memoria 映像內的 Memoria 從 2.0.0 升到 3.2.0。
- 映像設定 `MEMORIA_HOST=0.0.0.0`。Memoria 3.0.0 起 `serve` 預設只聽 `127.0.0.1`，沒設的話 telenexus 會從另一個容器連不上，而容器內的健康檢查仍是 healthy。設在映像裡，沿用舊 compose 檔的部署也有效。
- 已被取代的記憶不再占用召回名額（Memoria 3.1.1）。
- 語意索引的 `@huggingface/transformers` 從 4.2.0 升到 4.3.2，並帶入上游的相依套件安全修正。同一段文字的向量略有不同，距離上限維持 0.145，少數剛好在門檻邊緣的召回結果可能和以前不同。量測見 `docs/memoria-semantic-rollout.md`。

### 升級注意

- 升級前先備份 volume `<專案名>_memoria_data`。第一次啟動會自動替 `recall_telemetry` 加兩個欄位；升級後的資料實測可以退回 v2.43.0 的 memoria 映像繼續讀寫。
- 既有的向量庫 `vectors.db` 不必重建。
- 自己寫程式直接呼叫 Memoria HTTP API 的話，POST 要帶 `Content-Type: application/json`，而且不能帶 `Origin` 標頭，否則會被拒絕。
- memoria 映像約大 0.1 GB（1.27 GB 變 1.37 GB）。主映像的功能沒有變動。
- 驗證：
  - build、1025 項測試與 lint 通過。
  - 新映像接上正式資料的副本，由 telenexus 的 client 跨容器寫入、索引、召回與回報效用都正常。只改版本、沒設 `MEMORIA_HOST` 的對照組映像，跨容器連線確實失敗。

## 2.43.0 — 2026-12-09

### memoria 映像升級到 Memoria 2.0.0（#33）

- telenexus-memoria 映像內的 Memoria 從 1.36.1 升到 2.0.0。2.0.0 改用 Node 內建的 `node:sqlite`，不再有 better-sqlite3 原生模組。
- 本機語意索引的背景工作改用 `node:sqlite` 讀 `sessions.db`。沒改的話，升級後每一輪索引都會失敗（`MODULE_NOT_FOUND`），新的聊天記憶不再進語意索引，聊天仍照常回覆，不容易發現。
- `MEMORIA_RECALL_TOP_K` 超過 100 時改送 100，並記一行 `recall_top_k_clamped` 警告。Memoria 1.41.1 起會以 400 拒絕超過 100 的 `top_k`，每次召回都會失敗。
- 同一個查詢的召回結果，組成可能和以前不同：Memoria 1.37 起會把成對的 `note-`／`noteev-` 筆記合成一筆，再補滿 `top_k`。

### 升級注意

- 升級前先備份 volume `<專案名>_memoria_data`。資料相容，不需要 migration，`sessions.db` 照原樣讀寫。
- 向量庫 `vectors.db` 維持原本的模式，不會切換成 WAL。
- 主映像沒有變動。
- 驗證：
  - build、1023 項測試與 lint 通過。
  - 新的 memoria 映像接上正式資料的副本實跑：服務、召回與語意索引都正常，向量庫沒有排程記憶。只改版本、沒修索引程式的對照組映像，索引確實失敗。
  - 本機獨立審查兩輪，皆 PASS。

## 2.42.0 — 2026-12-02

### 內建技能跟著映像更新（#32）

- 內建技能不再複製進 workspace，改成每次啟動在 `workspace/.opencode/skills/{名稱}` 建 symlink，指向映像內唯讀的 `/app/skills/{名稱}`。升級後 bot 用到的就是新版的技能。
- 部署裡的舊副本：
  - 與某個已出貨版本完全相同的，移到 `retired-skills/{名稱}-{版本}`。
  - 改過的保留原地，並在啟動訊息提醒人工比對。
  - 判斷依據是 `scripts/builtin-skill-manifests/` 裡從 git 歷史產生的已出貨版本清單。
- 技能內容：
  - `bmad-astrology-expert` 更新到 Crape-Myrtle v4.1.0。
  - 移除 `tao-of-opencode`。
  - 新增 `create-ts-cli`。
- 新增 `telenexus-memory`、`telenexus-scheduler` 兩個命令，在容器內任何目錄都能執行。`memory`、`scheduler` 技能改用它們，並補上 `summaries`、`tag`、`reload`、`health` 子命令。原本寫的 `node dist/tools/...` 在 bot 的工作目錄下找不到檔案。
- bot 的指引檔改為 `bot/AGENTS.md`，掛成 `/app/workspace/AGENTS.md`。根目錄 `AGENTS.md` 只給開發用的 coding agent，不再進到 bot。

### 升級注意

- `install.sh --upgrade` 會清空部署的 `skills/` 再放上新版，bundle 已移除的技能不會留下。目錄本身保留。執行前會確認目前目錄的 `docker-compose.yml` 是 TeleNexus 部署。
- 第一次啟動時，舊副本會依上面的規則退役，或保留並提醒。
- 部署根目錄的 `AGENTS.md` 不再被掛載，留在原處不受影響。改過它的部署，要把改動搬到 `bot/AGENTS.md`。
- 早期出貨的 `rag-skill` 曾以 `kb-retriever` 的名稱出現，升級後會退役，bot 改以 `rag-skill` 看到它。
- memoria 映像沒有變動。
- 驗證：
  - build、1017 項測試、lint 與安裝器沙盒測試通過。
  - 用正式部署的技能複本在新映像上實跑同步與 opencode 技能清單，第二次同步沒有任何變動。
  - 本機獨立審查三輪，皆 PASS。

## 2.41.0 — 2026-11-30

### Telegram 私聊指令選單與說明

- Bot 啟動時同步 Telegram 原生指令選單。點選需要參數的指令會收到用法提示。
- `/start` 顯示版本，補上中止任務、手動分析、CLI 直通指令及模型設定面板的操作說明。
- 選單只刊出 Telegram 與路由都接受的直通指令名稱，自訂指令會取得有效的文字描述。

## 2.40.1 — 2026-11-17

### 停止與升級時，telenexus、agent-runner 會正常收尾（#31）

- 以前 `docker stop`、`docker compose down` 與升級時的重建，兩個服務的主程序都收不到 SIGTERM，容器直接被殺掉，關閉流程從來沒有執行。
- 現在停止時：
  - telenexus 會停止排程、收掉 opencode／Chrome 子程序，並關閉 Web Console 與面板伺服器。
  - agent-runner 會收掉子程序並關閉 HTTP server。
- 原因有兩層：
  - compose 少了 `KILL` capability，以 root 執行的 init 轉不出訊號給降權後的主程序。
  - telenexus 以 `npm start` 啟動，訊號停在中間的 shell。
- 修法：
  - 兩份 compose 的共用設定加上 `KILL`。
  - `start`、`start:runner` 腳本最後一段改用 `exec`。
- 關閉 Web Console 與面板伺服器最多等 3 秒，有連線卡住時不會等滿 Docker 的 10 秒寬限再被強制終止。

### 升級注意

- 升級時會重建容器，新設定才會生效。升級當下停掉的是舊容器，那一次仍然是舊行為。
- `KILL` 只作用在容器自己的 PID namespace 內，降權後的程序（含 opencode）沒有任何 capability。
- 不需要其他設定變動；memoria 映像沒有變動。
- build、969 項測試與 lint 通過；本機獨立審查兩輪，第二輪 PASS。

## 2.40.0 — 2026-11-17

### 在 Telegram 用手機面板切換模型（#30）

- 新增 `/panel`：管理員在與 Bot 的私聊輸入後，系統按需開一個 Cloudflare Quick Tunnel，輸入框旁出現「模型設定」選單按鈕，點開就是手機版面板。
  - 可以依 provider 篩選、搜尋模型，套用選定的模型或恢復預設。
  - 清單取自 `opencode models`，列出不代表一定能呼叫。
  - 套用是全域設定，之後的聊天與排程都用新模型。
- 安全邊界：
  - 面板登入以 Telegram Mini App 的 initData 驗證，只接受 `ALLOWED_USER_ID`。
  - Tunnel 只接面板專用的連接埠，Web Console 的頁面與 API 都不在公開網址上。
  - 群組、非管理員與 Web Console 送出的 `/panel` 都不會開 Tunnel。
- 自動關閉：
  - 連續 30 分鐘沒有操作、輸入 `/panel_close`，或 Tunnel 中斷時，入口會關閉，選單按鈕還原成一般選單。
  - 每次重新開啟都是新網址，舊網址登入的面板會失效。
- `/model`、`/models` 顯示的模型改用與實際呼叫相同的合併規則（`data/ai-config.override.yaml` 優先），不會再顯示一顆、實際用另一顆。

### 回覆的結論在前、過程摺疊（#28）

- 模型在工具呼叫之間講的過程，收進 Telegram 的可展開引言（預設摺疊），結論放在最前面，長回覆不必先捲過一大段過程。
- 聊天回覆與排程結果都套用；排程結果改走與聊天相同的 MarkdownV2 路徑。
- 存進記憶、Memoria 與排程重試判斷的文字維持全文，只改 Telegram 上的呈現。

### `models:probe` 測實際生效的模型（#29）

- `npm run models:probe` 不帶參數時，改測合併 `data/ai-config.override.yaml`（`/set_model` 寫入的檔案）之後實際生效的模型，並標明模型來自哪個檔。以前只讀 `ai-config.yaml`，override 的模型失效時會誤報可用。

### 升級注意

- 新增 `tunnel-manager` 服務，與 telenexus 同一個映像，負責啟停 cloudflared。
  - 不讀 `.env`，也不開放主機連接埠。
  - 只掛新的 `tunnel_key` volume。
- 映像內建 cloudflared 2026.11.0，下載時驗證 sha256。
- 主機要能連到 Cloudflare，`/panel` 才開得起來。
- `PANEL_ENABLED` 預設 `true`；不想用面板可在 `.env` 設成 `false`。
- 每次 telenexus 啟動，都會停掉殘留的 Tunnel，並把管理員私聊的選單按鈕還原成預設。
- memoria 映像沒有變動。
- build、961 項測試與 lint 通過。#30 本機獨立審查三輪，第三輪 PASS。

## 2.39.1 — 2026-11-13

### Telegram 回覆不再丟掉子清單（#27）

- 回覆裡清單項目底下的子清單，以前在 Telegram 上整段消失；現在依層級縮排顯示，每多一層縮 2 個空白，符號依序是 `•`、`◦`、`▪`。近 60 天的 881 則回覆中有 115 則受影響，例如市場報告每一點底下的價位。
- 有編號的清單保留原本的號碼（例如從 3 開始），不再全部變成 `•`。
- `#`、`##` 標題顯示為粗體加底線，`###` 以下只有粗體，看得出層級。
- 清單項目或引言裡的程式碼、引言、標題照常顯示；轉換器不認得的內容（HTML、圖片語法）照原文顯示，不再變成空白。`<think>`、`</think>` 標籤照舊不顯示。
- 沒有子清單、編號與標題的回覆，顯示和以前完全相同。

### 升級注意

- 不需要任何設定變動；memoria 映像沒有變動。
- build、781 項測試與 lint 通過；本機獨立審查兩輪，第二輪 PASS。

## 2.39.0 — 2026-11-13

### 技能收成命令（#25）

- 新增 `npm run skills:harvest`，在主機上的 TeleNexus git checkout 裡執行，列出 agent 在 `workspace/.opencode/skills` 做出或改過的技能，分成三類：
  - 新技能；
  - 被改過的內建技能（附 diff）；
  - 略過：symlink、與內建相同、沒被改過的舊版內建（附相符的提交）、已退役的內建。
  
  內建版本的判斷會比對 `skills/` 在 git 歷史裡的每個版本，所以啟動同步留下的舊版不會被當成改過。
- `--from <workspace>` 可以掃其他部署的 workspace。
- `--promote <名稱>` 把技能複製進 `skills/`：
  - 同名技能要加 `--force` 才覆寫；
  - 沒有 `SKILL.md`、含 symlink、名稱含路徑或 `..` 時拒絕；
  - 疑似 token（只印檔案與行號）、本機絕對路徑、`name` 與目錄名不同時警告；
  - 不會自動 commit。
- 本機 `docker build` 不再把工作中的 `workspace/` 打包進映像，只帶 git 追蹤的 4 個骨架檔。預建的 GHCR 映像本來就是乾淨 checkout 建的，不受影響。

### web-reading 並行升級不再誤報（#26）

- telenexus 與 agent-runner 同時第一次把舊版 `web-reading` 換成新版時，不再誤報「新版網頁閱讀指引未套用」。先換上新版的服務印 `Upgraded builtin web-reading`，另一個安靜結束。
- 換新途中行程被殺時，`retired-skills/` 底下會留下 `.web-reading-new-` 開頭的暫存目錄。現在啟動時會刪掉超過 1 小時的這類目錄，其他東西都不動。

### 升級注意

- 已經升級到 2.38.0 的部署不需要任何動作。
- memoria 映像沒有變動。
- build、764 項測試與 lint 通過；#25 本機獨立審查兩輪、#26 一輪，都是 PASS。

## 2.38.0 — 2026-11-12

### 網頁閱讀多一層 Moli（#24）

- 正文要跑 JavaScript 才出現的頁面，先用映像內建的 [Moli](https://github.com/lexmount/moli) 讀取，讀不到才開 Chrome。順序變成 webfetch → `telenexus-moli-fetch` → `telenexus_browser`，哪一層讀到所需正文就停。Moli 抓完程序就結束，不必為了讀一段正文開整個 Chrome。
- 模型只能呼叫固定參數的 `telenexus-moli-fetch`：輸出 Markdown、10 秒等待上限、30 秒硬逾時、不保留 profile、擋直接指向內網的網址。被擋的網址照常可以由 Chrome 讀取；這層封鎖不是內網安全邊界。
- 聊天提示詞（full、compact、minimal）每回合都附上讀取順序。真模型實測中，有將近一半的回合沒有載入 `web-reading` 技能，沒載入的回合從未用到 Moli。排程任務的提示詞不帶這一段。
- Moli 以 v1.1.23 的 release tarball 加 sha256 釘版安裝，映像約大 107 MB。

### 升級注意

- 啟動時，workspace 裡沒被改過的舊版 `web-reading` 會自動換成新版，舊版備份到 `retired-skills/web-reading-718cc8b`。有自訂內容時原地保留並警告「新版網頁閱讀指引未套用」，需要自行比對 `/app/skills/web-reading/SKILL.md`。
- telenexus 與 agent-runner 第一次同時升級時，可能誤報新版未套用，實際已換上新版（#26 追蹤）。
- memoria 映像沒有變動。
- build、727 項測試與 lint 通過；本機獨立審查四輪 PASS。

## 2.37.0 — 2026-11-03

### 語意記憶瘦身

- 只為聊天記憶建向量。排程報告（`scheduler:` 的 session、記憶節點與決策）不再建向量，已建的會移除。聊天召回本來就只查 `user:<id>`，排程記憶從不會被召回，卻佔了 98% 的向量。內容仍完整保存在 Memoria 與 `moltbot.db`。
- 不再建 libSQL 的 DiskANN 索引，查詢改用精確掃描。索引平均每筆約 82 KB，而且前 15 名只有 88% 與精確掃描相同。
- 以正式資料副本實測：`vectors.db` 由 375 MB 降到 0.2 MB；8 題聊天問句中，原本只有字面結果的 4 題有 3 題拿到語意結果；10 題無關問句的結果完全相同；召回延遲不變（約 2.7 秒）。
- 之後每月幾乎不再成長，原本約增加 74 MB。

### 升級注意

- 升級後第一輪背景工作會移除舊索引與排程向量並重寫檔案，實測約 1 秒；這段期間剛好進來的一次語意查詢可能退回字面結果。
- 退回 2.36.0 可正常使用；舊版會在下一筆新記憶時替剩下的聊天向量重建索引。
- telenexus 與 memoria 兩個映像請一起升級；升級前照例備份 Memoria 資料 volume。
- build、689 項測試與 lint 通過。

## 2.36.0 — 2026-11-03

### 本機記憶 UI（選用）

- 新增 `memoria-ui` 服務：在 Linux 主機以瀏覽器唯讀查看 Memoria 的決策、技能、Session 與記憶摘要，網址 `http://127.0.0.1:3918/ui/`，埠號可用 `MEMORIA_UI_PORT` 調整。
- 預設不啟動，要加 `--profile memory-ui` 才會跑；升級不會自動啟動它，三個核心服務不受影響。
- 只監聽 `127.0.0.1` 並檢查 Host／Origin，用 `localhost`、區網位址或反向代理都連不到；UI 不接受寫入，也不啟動另一份語意索引。上限 0.25 CPU、512 MB。

### 啟用注意

- UI 與主 `memoria` 共用同一份記憶資料卷，該資料卷可寫。第一次啟用前先備份，再執行 `docker compose exec -T memoria memoria init --json`，步驟見安裝指南。
- 在 v2.35.1 映像的隔離專案驗證：初始化後兩個容器 healthy，`127.0.0.1` 回 200，`localhost` Host 回 403，區網位址連不上，寫入回 405。尚未在瀏覽器做畫面驗收。
- build、685 項測試與 lint 通過。

## 2.35.1 — 2026-11-02

### Memoria 升級至 1.36.1

- 記憶服務映像的 Memoria 固定版本由 1.35.1 升至 1.36.1。韓文與片假名的自然語句問句現在找得到記憶，中文召回的切法不變。
- TeleNexus 注入判準的斷詞同步改為 1.36.1 的切法。沒同步時，Memoria 查到的韓文結果會因為算不到內容 token 而不會注入對話。
- 1.36.1 的向量庫等鎖修正位於官方腳本，TeleNexus 容器使用自己的索引與查詢腳本，2.35.0 已經涵蓋這個問題，行為不變。

### 升級注意

- 舊資料會在啟動時自動加上一個空欄位，不需要重建索引。退回 2.35.0 仍可正常讀寫。
- telenexus 與 memoria 兩個映像請一起升級；升級前照例備份 Memoria 資料 volume。
- 已在 0.5 CPU 的隔離容器驗證升級、召回、寫入後語意查詢與退版。build、684 項測試與 lint 通過。

## 2.35.0 — 2026-11-02

### 語意召回預設啟用

- Compose 與 `.env.example` 預設 `MEMORIA_RECALL_MODE=vector`、`MEMORIA_VECTOR_ENABLED=1`，Memoria 容器配額由 0.25 調高為 0.5 CPU。
- 首次全量索引完成前，聊天走字面搜尋，不載入模型、不加延遲，完成後自動切換，不必重啟。索引失敗時會記成降級並進告警。
- 語意結果超過距離上限（`MEMORIA_VECTOR_MAX_DISTANCE`，預設 0.145）就不採用，無關問句不會因為字面沒有命中而被注入記憶。
- 語意查詢改用單執行緒並擴大候選，0.5 CPU 下每次約 3 秒。
- 向量庫讀寫改為等鎖，查詢撞上索引寫入時不再失敗。
- vector 模式的召回逾時下限為 20 秒：比語意查詢短的值會連字面結果都丟掉。

### 升級注意

- 升級後 Memoria 會在背景建立歷史索引，每千筆約 11 分鐘，期間容器最多使用半個核心。
- 索引完成後，需要記憶的回合約多等 3 秒。不想要這段延遲，請設 `MEMORIA_RECALL_MODE=hybrid`。要完全關閉語意搜尋，再加上 `MEMORIA_VECTOR_ENABLED=0`。
- `.env` 明確寫了 `MEMORIA_RECALL_MODE=hybrid` 或 `MEMORIA_VECTOR_ENABLED=0` 的部署會維持原設定；要啟用請移除這兩行。
- 語意查詢需要新版 Memoria 映像內的守門腳本，telenexus 與 memoria 兩個映像要一起升級。
- build、682 項測試與 lint 通過。

## 2.34.1 — 2026-11-02

### 修正

- 記憶標記不再露給使用者，也不再寫進記憶：回覆結尾、文字中段與工具回合的 `[[MEMORY_INTENT:{…}]]` 都會移除，同一行內的殘缺標記與回覆最後一行未收尾的標記也會移除；Web Console 串流、Telegram 串流預覽與思考內容一併過濾。跨行且不是有效 JSON 的內容視為正文保留。
- 記憶意圖只採用回覆結尾的標記，回覆中段引用的範例不會寫成長期記憶。
- 回覆只有記憶標記、沒有正文也沒有檔案指令時，顯示明確提示並記錄 `opencode:empty-output:marker_only`；記憶意圖與 session 綁定保留。
- 召回逾時改由模式決定：Compose 不再替 hybrid 固定 20 秒，未設定時 hybrid 1.5 秒、vector 20 秒。Memoria 卡住時，回覆不會多等 20 秒。

### 升級注意

- `.env` 有設 `MEMORIA_RECALL_TIMEOUT_MS` 的部署會沿用原值；照 v2.34.0 的 `.env.example` 寫了 20000 的部署，請移除這行。
- 語意召回建議先維持 hybrid：25% CPU 配額下每次向量查詢約 6 秒，索引進行中約 10–11 秒，實測見 `docs/memoria-semantic-rollout.md`。
- build、671 項測試與 lint 通過。

## 2.34.0 — 2026-11-01

### 低負載語意記憶與可靠提煉

- 新增可選的多語語意召回（`MEMORIA_RECALL_MODE=vector`）；Memoria 映像預載本地模型與依賴，執行時不需下載模型或將記憶送往雲端 embedding 服務。
- 啟用 `MEMORIA_VECTOR_ENABLED=1` 後，背景建立歷史向量並定期增量更新。容器限制為 **0.25 CPU／4 GiB**；單執行緒推論、每批 2 筆寫入後休息 1 秒，避免持續佔滿核心。
- 每批即時保存向量及無正文的進度；中斷後跳過已保存且內容相同的資料，整輪成功才提交獨立游標。向量庫遺失時自動要求完整重建。
- full／compact／minimal 聊天模式都會判斷記憶意圖，只提煉明確偏好、已採納決策與經驗證技巧，沒有新記憶時回報 none。保留既有品質閘門，不猜測歷史決策。

### 升級注意與驗證

- 語意功能預設關閉，原有 hybrid 召回保留。先啟用背景索引並確認覆蓋率，再切換聊天為 vector；低負載首次建置可能需要數小時。
- 曾套用本機改善映像的部署，需移除 override 的本機 `image:` 欄位才會使用正式版映像；設定、認證與原始記憶保留。
- build、635 項測試與 lint 通過。獨立隔離測試確認跨語言召回、scope 隔離、批次保存與中斷續跑；正式低負載觀測 20 秒平均使用單核心 16.7%。

## 2.33.2 — 2026-11-01

### Memoria 升級至 1.35.1

- 記憶服務映像的 Memoria 固定版本由 1.28.1 升至 1.35.1，包含召回路由標記修正、記憶摘要品質與診斷工具改善。
- 維持現有 HTTP 同步與召回整合；本次不會自動啟用向量搜尋或記憶瀏覽工作台。

### 升級注意

- 已在隔離容器驗證新版健康檢查、記憶寫入與召回；build、618 項測試與 lint 通過。
- 正式部署需更新 Memoria 映像並重建容器才會套用；升級前請備份 Memoria 資料 volume。

## 2.33.1 — 2026-10-28

### 釘選訊息的 `Recent errors (24h)` 改成真正的 24 小時計數（#21）

以前這個數字是記憶體緩衝的條目數：最多 20、不會過期、重啟就歸零，所以可能高估也可能低估。

- **數字來源改成 SQLite `runtime_issues` 最近 24 小時的列數**，和 `error-summary.md` 的「Past 24h by Scope (persisted)」是同一個查詢。超過 20 照實顯示，重啟前 24 小時內的錯誤也照算。
- **新的錯誤觸發的那次更新就包含這一筆**。以前錯誤事件比寫入資料庫早，直接查會少算剛發生的這一筆。
- **閒置時也會更新**：跟著 context 快照的計時器（`CONTEXT_REFRESH_MS`，預設 60 秒）重算，錯誤超過 24 小時就從計數消失。只在數字改變時編輯訊息，閒置時不會多送 Telegram 請求。
- **讀不到資料庫時顯示 `unknown`**，其他欄位照常顯示與更新。

### opencode 免費額度用完時快速失敗（#23）

免費層額度用完（`Free usage limit reached`）時，opencode 不會輸出任何事件，只會在背景一直重試。以前每次聊天、排程都要等到逾時才結束，健康檢查只能報成 `unknown`，排程則記成 `task-timeout`，看不出真正的原因。

- **聊天與排程約 1 秒就中止**。回覆會說明：免費額度已經用完，同一個帳號的其他免費模型也會被擋，可以等額度恢復、訂閱 OpenCode Go，或在 `ai-config.yaml` 換成其他 provider 的模型。回覆和錯誤紀錄都不會寫成 HTTP 429。
- **runtime issue 的 scope 是 `opencode:quota-exhausted`**，和一般限流的 `opencode:rate-limit` 分開。`runner-audit.log` 照樣記成 `ok:false`。
- **健康檢查一看到就中止探測並告警「opencode 免費額度已用完」**，不用等到逾時。之後的探測只依原本的提醒間隔再提醒。
- **`npm run models:probe` 直接顯示 `⛔ 額度用完`**，該輪立刻結束，不再等 `--timeout`。
- 判定只看主代理那一行 `error.error` 欄位裡的 `usage limit reached`（不分大小寫），所以回覆內容提到這幾個字不會誤判。一般 429 的行為不變。

### 升級注意

- 不需要手動步驟。#21：升級後釘選訊息第一次顯示的數字可能比以前大：它現在算的是 24 小時內每一次發生的列數，不再是緩衝裡最多 20 個條目。
- #23：升級 TeleNexus 不會讓額度恢復，只會讓失敗快一點出現、原因講清楚。已知限制：額度用完時，健康檢查建立的 opencode session 刪不掉，會留到保留期（預設 30 天）清掉。

## 2.33.0 — 2026-10-27

### 退役 `data/memory.db` 這條路（#22）

`mcp-memory-libsql` 與記憶回填都退役了，長期記憶由 Memoria 負責。退役的根據：

- 正式部署保留期內的 opencode session 裡，agent 沒有任何一次 `mcp-memory-libsql` 工具呼叫；
- 回填從未寫入正式部署。

- **舊部署留下的 MCP 不再啟動**：
  - TeleNexus 交給 opencode 的 `OPENCODE_CONFIG_CONTENT` 一律帶上 `mcp-memory-libsql` 的完整停用條目，所以 `workspace/.opencode/opencode.json` 裡的舊設定會被停用，也不會每輪經過 `npx` 去 npm 下載。
  - 沒有這份設定的新部署帶著停用條目也不會出錯，不會留下 ERROR log。
  - inline 設定自己定義了這個 MCP 時，原樣保留。
- **映像不再安裝 `mcp-memory-libsql`**，repo 的 `workspace/.opencode/opencode.json` 也拿掉了 `mcp` 區塊。
- **記憶回填移除**：
  - worker、`npm run memory:backfill:dry-run`／`memory:backfill:write` 與 `GET /api/memory-backfill/report` 都已移除，API 改回 404。
  - `MEMORY_BACKFILL_*` 不再有作用。`MEMORY_BACKFILL_ENABLED` 還開著時，啟動 log 會提醒一行。
- **健康報告只剩兩個區塊**：`memory-status.md` 與 `/api/memory-health` 只剩運作資料庫（`moltbot.db`）與封存，不再讀 `memory.db`。Web Console 拿掉了回填的欄位、Recent Backfill Runs 與 backfill 警告。
- **prompt 不再指示 MCP Memory 工具**：
  - 知識管理段落拿掉「你有 MCP Memory 工具」，`ai-config.example.yaml` 改用和程式預設相同的條列。
  - `ai-config.yaml` 的 `memory_policy_lines` 和 2.32.0 以前範例的三行（點名 `create_entities`、`create_relations`、`search_entities`）一字不差時，改用預設條列，啟動時提醒一行。改過任何一個字，就照原樣使用。

### 升級注意

- **不需要手動步驟**：
  - `data/memory.db` 與回填的 checkpoint／報告檔原地保留，TeleNexus 不再讀寫；
  - `workspace/.opencode/opencode.json` 的舊 `mcp` 區塊留著也沒關係。
- **想讓啟動的提醒消失**：
  - 從 `.env` 刪掉 `MEMORY_BACKFILL_*`；
  - 從 `ai-config.yaml` 刪掉舊範例的 `memory_policy_lines`。
- **有在用 `mcp-memory-libsql` 的部署**：升級前先跑設定參考裡的唯讀檢查命令，算出它的呼叫次數；想繼續用的話，在 `.env` 的 `OPENCODE_CONFIG_CONTENT` 寫完整條目。兩者都見 [設定參考](docs/configuration-reference.md) 的「已退役：mcp-memory-libsql 與記憶回填」。
- **`GET /api/memory-health` 的 JSON 少了 `retrieval`、`backfill`、`consistency`**，`paths` 只剩 `operationalDb` 與 `archiveDb`。有自己的腳本在解析這份 JSON 的話，請一併調整。

## 2.32.0 — 2026-10-21

### 召回注入判準重新校準（#19）

2.31.0 的遷移工具把舊記憶分到 `user:` 分區之後，語料變多，短的無關問句容易碰巧命中「什麼」「怎麼」「多少」這類疑問詞與數字，讓 Memoria 的 `confidence`（問句 token 出現在第一筆結果裡的比例）超過門檻。

- 送出召回前，先把中文的疑問詞與虛詞換成空白；全部被拿掉時送原句。
- 注入另需第一筆結果至少含 2 個不是純數字的問句 token；`confidence` 仍需 ≥ `MEMORIA_RECALL_MIN_CONFIDENCE`。
- 在另一台部署的資料副本上，以事先凍結、只跑一次的驗收集量測：
  - 無關問句被注入的比例從 8/17 降到 1/17；
  - 相關問句命中仍是 17/17。

  樣本小，證據與限制見 [issue 0019](docs/issues/issue-0019/README.md)。

- 被這個條件擋下時，`memoria_recall` 事件多帶 `matched_tokens` 與 `min_matched_tokens`。

### 聊天召回指標依版本保存（#20）

每次聊天召回的結果（成功或失敗、有沒有結果、有沒有注入、是否退回字面召回）逐筆存進 `moltbot.db` 的 `memoria_recall_events`。

- 保留 30 天，不存問句、snippet 與使用者 ID。
- `memoria-status.md` 新增「Recall Metrics by Version」，列出目前版本與前一個版本的召回次數、命中率、注入率與退回率，用來比較升級前後。
- 成功少於 20 次時比例顯示 `unknown` 並附 n。

### 本機資料庫讀不了時，健康報告與 context snapshot 照常更新（#18）

- 運作資料庫（`moltbot.db`）或檢索資料庫（`memory.db`）讀不了時，健康報告不再 throw：
  - 該區塊標 `status=unavailable`（檔案不存在）或 `error`（讀不了），原因寫在 `detail`；
  - 數字以 `null` 呈現；
  - 不記 runtime issue。
- `workspace/context/` 的 10 個 snapshot 改成各自產生、各自寫入，一個失敗不再讓整輪都停在舊內容。由成功轉為失敗時記一次 `context-snapshot:<檔名>` runtime issue。

### 遠端 Memoria 模式正式不支援記憶回填（#16）

#16 要求在「支援遠端回填」和「正式標成不支援」之間做選擇。這一版選了正式標成不支援，原因有兩個：

- Memoria 的 HTTP API 沒有可分頁、可 checkpoint 的 session 列出 API；
- 遠端模式下回填本來就讀不到封存。（更正，2026-10-21：發版時這裡寫「`memory.db` 沒有聊天路徑會讀」，這句不對。TeleNexus 的 prompt 組裝確實不讀 `memory.db`，但 opencode 的 `mcp-memory-libsql` MCP 工具會讀寫它，見 `workspace/.opencode/opencode.json`。）

具體改變：

- 遠端模式的原因說明改成正式不支援，並寫出處理方式：把 `MEMORY_BACKFILL_ENABLED` 設為 `false`。worker 每輪的訊息、健康報告與 `memory:backfill` 的錯誤訊息都是這一句。
- 遠端模式又開了回填時，worker 啟動會 warn 一次；排程照常，每輪仍印 skipped。

### 升級注意

- **聊天召回會注入得比較少**（#19）：短問句或只剩一個關鍵詞的問句，在字面路由上不再注入舊對話。
  - `MEMORIA_RECALL_MIN_CONFIDENCE=0` 會停用整個注入判準，但問句仍會先拿掉疑問詞與虛詞再送出，所以回不到 2.31.0 的行為。
  - 已知限制見 [設定參考](docs/configuration-reference.md)。
- **`GET /api/memory-health` 的 JSON 又有變**（#18）：`operational` 與 `retrieval` 多了 `status`／`detail`，讀不了時數字是 `null`。有自己的腳本在解析這份 JSON 的話，請一併調整。
- `memoria_recall_events` 表會在啟動時自動建立，不需要手動遷移（#20）。
- 用官方 Compose 部署、開過 `MEMORY_BACKFILL_ENABLED=true` 的話，請改回 `false`（#16）。

## 2.31.0 — 2026-10-21

### 舊版 Memoria 記憶遷移工具（#15）

2026-08-14 以前同步到 Memoria 的對話都放在 `project:TeleNexus` 分區，summary 也只是 `user=… platform=…` 這類 metadata。現在聊天只查 `user:<id>`，所以這些舊記憶召回不到。新工具 `dist/tools/memoria-legacy-scope-cli.js`（`npm run memoria:migrate-legacy-scope`）把它們分到正確的分區。

- 依每筆對話事件記錄的 `platform` 與 `user_id` 分類：Telegram、Web 對話與 passthrough 指令分到 `user:<id>`，排程產出分到 `scheduler:<id>`，並從事件重建 summary。歸屬不明的留在原處，列進人工審閱清單。
- 預設只預覽，完全唯讀。加 `--write` 才會寫入：先在 volume 內備份整個資料庫，再用單一 transaction 改寫，commit 前自我檢查 `events` 沒有被動到，失敗就整批回滾；完成後留下逐筆的遷移紀錄。重跑時不會重複處理，也不會產生新的備份。
- 寫入前確認 Memoria 已停止：只有連線被拒或解析不到主機才算已停止；任何 HTTP 回應（包括 503 與轉址）、逾時或其他錯誤都拒絕寫入。
- `--db` 必填。

2026-10-21 在另一台部署的資料副本上照操作文件跑完整流程：可遷移 2,300 筆、人工審閱 1 筆；遷移後聊天召回到的舊決策從 0/10 變成 7/10，沒有注入排程產出或其他使用者的資料；用備份覆蓋回去後各資料表與遷移前相同。證據見 [issue 0015](docs/issues/issue-0015/README.md)。

### summary 截斷不再寫出不合法的 UTF-8（#15）

同步到 Memoria 的 summary 每邊截到 240 個 UTF-16 單位。截斷點剛好落在 emoji 中間時，會留下半個 surrogate pair，寫進資料庫就是不合法的 UTF-8。現在遇到這種情況少取一個字元；其他情況的結果不變。

### 遠端模式的健康報告與回填狀態誠實化（#17、#16 第一部分）

官方 Compose 把 Memoria 拆成獨立的 HTTP 服務後，telenexus 讀不到它的 `sessions.db`，但健康報告與回填 worker 都把「沒讀到」當成「沒有資料」。

- 健康報告（`npm run memory:health`、`GET /api/memory-health`、`memory-status.md`）的封存區塊新增 `source`、`status`、`detail`；讀不到的統計以 `null` 呈現，不再是 0。一致性改成逐項列出已檢查、未檢查或不可判定，不再在沒檢查時回報 `ok: true`；空的本機封存也會檢查。
- 回填 worker 依封存來源判定狀態，log 印出實際原因（遠端模式不支援、找不到檔案、讀取失敗、沒有新資料……），不再一律印成 `no new archive sessions`；健康報告的 backfill 區塊也顯示同一個判定。
- `memory:backfill` 在遠端模式的錯誤訊息改成說明是遠端模式，仍然失敗退出。

遠端模式要不要支援回填，仍在 GitHub [#16](https://github.com/raybird/telenexus/issues/16) 討論。

### 升級注意

- **`GET /api/memory-health` 的 JSON 形狀有變**：封存統計讀不到時是 `null`，並多了 `archive.source`／`status`／`detail` 與 backfill 的 `sourceState`／`sourceDetail`。有自己的腳本在解析這份 JSON 的話，請一併調整。判讀方式見 [Web Console 參考](docs/web-console-reference.md)。
- **遷移不會自動執行**。2026-08-14 以前就在使用的部署，照 [安裝與升級指南](docs/installation.md) 的「舊版記憶遷移」手動執行：需要停止整組服務，遷移後要重建 Memoria 索引，重建前不要執行任何 `memoria prune`。
- 遷移後語料變多，無關問句的召回 confidence 也跟著上升：在資料副本上，無關問句被注入舊對話的比例從 1/4 升到 2/4。門檻的重新校準在 GitHub [#19](https://github.com/raybird/telenexus/issues/19) 處理，要不要現在遷移可以參考這個數字。

## 2.30.1 — 2026-10-18

### 回收空間後截斷 WAL（#14）

2.30.0 的 session 清理用 `VACUUM` 回收空間，但 `opencode.db` 是 WAL 模式，`VACUUM` 會先把整個新資料庫寫進 WAL 檔。checkpoint 不會縮小這個檔案，opencode 結束時也不會刪掉它。正式環境在 2026-10-18 第一次回收後，主檔從 229 MB 降到 173 MB，WAL 卻從 5 MB 長到 173 MB，合計反而多了約 110 MB。

- 回收成功後，同一輪接著以 `opencode db` 執行 `PRAGMA wal_checkpoint(TRUNCATE)`，把 WAL 截斷為 0。
- 有其他連線正在讀取時截斷不會成功，而 `opencode db` 仍然 exit 0，所以改以輸出的 `busy` 判斷。沒成功時記錄 `opencode-retention:wal-truncate` runtime issue，之後每一輪在沒有任務執行時重試，直到成功為止，重試期間不再 `VACUUM`。

2026-10-18 在正式資料庫的複本上，跑一輪「刪除 + 回收」：修正前，主檔加 WAL 合計 335 MB，比回收前的 229 MB 還多；修正後是 167 MB。證據見 [issue 0014](docs/issues/issue-0014/README.md)。

### 升級注意

- 已經跑過 2.30.0 回收的部署，現有的大 WAL 不會自動縮小：新版只在下一次回收後才截斷，而積壓清完之後，可回收空間不一定會再到兩成。要縮回去，升級後在沒有任務執行時手動執行一次：`docker compose exec agent-runner opencode db --format json "PRAGMA wal_checkpoint(TRUNCATE)"`。輸出的 `busy` 是 0 就是成功；是 1 代表當時有其他連線在讀，稍後再試。
- 截斷遇到讀取者時最多等 5 秒，這段期間新的寫入也要等。

## 2.30.0 — 2026-10-16

### opencode session 保留期清理（#9）

opencode 把每次執行的對話與工具輸出存進 `opencode.db`，自己從不清理。正式資料庫在 2026-10-01 是 123 MB，到 2026-10-16 已成長到約 221 MB。TeleNexus 另外保存對話紀錄，不會回頭讀舊的 opencode session。

- 每小時刪除最後更新早於保留期（`OPENCODE_SESSION_RETENTION_DAYS`，預設 30 天）的 session，每次最多 100 個、最舊的優先；子 session 隨父 session 一起刪除。
- 只清理 TeleNexus 執行 opencode 的目錄（`APP_PROJECT_DIR` 與其下的 `workspace`）。在主機上執行時，`opencode.db` 是使用者全域的，其他目錄的 session 不會被碰到。
- 綁定中的聊天 session（`data/chat-session-state.json`）不論多舊都保留；綁定檔毀損或讀不到時跳過該次清理。
- 可回收空間達兩成、而且兩個服務都沒有任務在執行時，以 `VACUUM` 回收，一天最多一次。
- 模型健康檢查的探針結束後，刪除自己建立的 session。
- 一律經 opencode 的 CLI 操作，不直接寫 opencode 的資料表。失敗記為 `opencode-retention:*` 與 `model-health:probe-session-delete` runtime issue，下一輪再試。

2026-10-16 以本版程式對正式資料庫的複本跑完整清理：25 輪刪除 2,327 個 session、0 失敗，綁定的 session 保留且能以 `-s` 接續，檔案從 221.1 MB 降到 164.4 MB。證據見 [issue 0009](docs/issues/issue-0009/README.md)。

### 升級注意

- **預設啟用**。升級後一小時開始第一輪，之後每小時刪除 30 天以前的舊 session，直到積壓清完；依實測，約 2,300 個大約一天清完。被刪的 session 無法復原。
- 要保留舊 session，升級前在 `.env` 設 `OPENCODE_SESSION_RETENTION_ENABLED=false`；要改保留天數，設 `OPENCODE_SESSION_RETENTION_DAYS`。說明見 [設定參考](docs/configuration-reference.md) 的「opencode session 保留期清理」。
- `VACUUM` 期間會暫時多佔約一份資料庫大小的磁碟空間。

## 2.29.0 — 2026-10-07

### 聊天接續自己的 session（#12）

聊天原本以 `opencode run -c` 接續「最後被更新的 session」。排程、摘要呼叫與追蹤提醒都會建立或更新 session，所以下一則聊天常接進排程或摘要的 session，前文也跟著錯置。

- TeleNexus 為每位使用者記住聊天 session（`data/chat-session-state.json`），聊天與 passthrough 指令以 `-s <id>` 接續；首次對話與 `/new` 開新 session 後改綁。
- 綁定的 session 不存在時，回合改開新 session 重跑一次並照常回覆，記一筆 `chat-session:missing` runtime issue。
- `tool_only` 追問送進該回合自己的 session；追蹤提醒改開新 session。

### 記憶注入只放相關內容

- 接續自己的 session 時不再注入「近期對話」（session 已有前文）；開新 session 的回合一律以 full 組裝並注入。
- 「近期對話」只取聊天訊息，不再列出排程輸出。舊規則下正式資料的近期對話 10 則全是排程輸出。
- Memoria 召回的 confidence 低於 `MEMORIA_RECALL_MIN_CONFIDENCE`（預設 `0.2`）時不注入；confidence 為 null 照常注入。

### 升級注意

- 升級後每位使用者的第一則聊天沒有綁定，會開一個新 session（注入近期對話），之後才開始接續。
- `MEMORIA_RECALL_MIN_CONFIDENCE` 為選填，不設定即使用預設值；說明見 [設定參考](docs/configuration-reference.md)。

## 2.28.0 — 2026-10-05

### 網頁閱讀後端替換與工作專屬回收（#10）

- 一般公開文件優先使用 HTTP／webfetch，需要 JavaScript 渲染才啟動固定版本 Chrome DevTools MCP／Chrome。
- 每個工作獨立 MCP、Chrome 與臨時 profile；正常、失敗、取消及逾時均由程式收尾，不使用全域 close。runner 取消沿 HTTP 傳遞，不轉回 local fallback。
- 兩個執行服務啟用 Compose init，回收退出的孤兒程序；工作清理失敗保留 audit。
- 退役 agent-browser 套件與專用環境變數；完整指紋符合的舊內建技能移至可復原備份，客製內容、認證、文字 session 與自訂 MCP 保留。
- 新後端限定公開網頁閱讀，不承諾舊版登入、完整表單自動化、自動點擊或跨回合 browser profile。

2026-10-05 驗證涵蓋 SCN-001～008、45 輪生命週期與四組併發取消。真 runner 持有 Chrome 時，正常 Docker stop／SIGTERM 及 deadline 強制終止的宿主程序查核均無殘留；強制終止仍可能留下停止容器可寫層的 `/tmp/tnb-*`，不代表 application cleanup／unlink 成功。

升級需先排空工作、備份使用者設定，再**重建** `telenexus`／`agent-runner` 才能套用 init；一般 restart 不會新增 init。不得以清空 data、workspace 或 OpenCode volumes 作為遷移方式。操作與限制見 [安裝指南](docs/installation.md)、[SCN-008 證據](docs/issues/issue-0010/evidence/scn008-report.md)。

### 發版流程

- Release workflow 更新至 `actions/checkout@v7`。既有 GitHub Actions 僅在版本 tag 時建映像與 bundle，沒有 PR／push 測試 checks；本機測試證據不能描述為 branch checks 通過。

## 2.27.4 — 2026-10-01

### opencode 被免費層以 426 拒絕，兩週沒有任何告警

映像釘的 `opencode-ai@1.15.10` 自 2026-09-17 起被上游免費層以 HTTP 426 拒絕
（`OpenCode 1.18.0 or newer is required to use the free tier`）。所有聊天與排程都沒有產出，
而每一個觀測面都顯示正常：容器 healthy、`Model Health: ✅ healthy`、runner 成功率 100%、
`error-summary.md` 沒有相關項目。`events.jsonl` 的 `opencode_done` 每一筆都是
`outputLen: 736` —— 與 v2.27.2 記錄過的固定指紋是同一種。

釘版升到 `opencode-ai@1.18.34`。釘版讓映像可重現，但上游會自行抬高最低版本，
升釘版是例行維護，不是事故處置；做法記在 `CLAUDE.md` 的 opencode pin 一段。

### 有 `error` 事件就是失敗，不再逐一列舉狀態碼

v2.27.3 記錄了這個缺口並決定暫不處理：`interpretEvent()` 不認 `error` 事件，
判定靠 stderr 樣式列舉 429 與 410。這次是同一個缺口換了狀態碼。

現在 `error` 事件直接代表「這個回合失敗了」，不看狀態碼是哪一個：

- 使用者收到含狀態碼與上游原文的說明，不再是「沒有任何輸出」。
- runner audit 記 `ok: false`、`failureKind: "upstream-error"`，成功率如實下降。
- 寫入 `opencode:upstream-error:<狀態碼>` 的 runtime issue。
- `opencode_done` 帶 `upstreamError: true`，這種回合不再讓健康檢查跳過探測。

健康檢查的探針改用 `--format json`，上游回任何錯誤都判為不健康並推播。426 的告警會說
「opencode 版本過舊，請升級」，而不是暗示模型下架。`npm run models:probe` 同步，
426 不再被歸成「空輸出」。

以同一份程式搭配舊版 opencode 重現事故的結果：

| 項目             | v2.27.3      | v2.27.4                                 |
| ---------------- | ------------ | --------------------------------------- |
| runner audit     | `ok: true`   | `ok: false`、`upstream-error`           |
| runner 成功率    | 100%         | 0.0%                                    |
| 模型健康檢查     | `healthy`    | `failing`（`client-outdated:426`）      |
| 使用者看到的訊息 | 沒有任何輸出 | 上游拒絕了這次請求 (HTTP 426)，需要升級 |

### 只升釘版會讓 429 快速中止悄悄失靈

opencode 1.18 把 `--print-logs` 改成 logfmt，stderr 裡**不再有狀態碼**，也不再回吐
request body。原本的限流樣式在 1.18 的 stderr 上命中 0 次：只升釘版不改程式的話，
429 會一路退避到 `OPENCODE_TASK_TIMEOUT_MS`，重演 2026-08-25 的情況。

重試期間 stdout 是空的，唯一即時可見的訊號是 stderr 的 `stream error` 那一行。
限流樣式新增一個分支，認主代理那一行裡的上游訊息文字（`Too Many Requests`、
`Rate limit exceeded` 等）。串流路徑原本自帶一份較寬鬆的樣式，改成與非串流共用。

這個分支比對的是文字。上游換成清單以外的措辭時不會命中，回合會退避到逾時後記為
逾時失敗 —— 不是靜默，但慢。升級後第一次遇到真實 429 時，值得核對一次 stderr 的實際內容。

另一項 1.18 的變化：上游錯誤時改以 exit 1 結束（1.15 是 exit 0），事件本身沒變。
判定不看 exit code，兩種都涵蓋。

### 串流回合的 stdout 改成依序處理

獨立審查找到的問題：串流對每一批 stdout 各開一個非同步迴圈，結束判定不等它們。
回呼一有延遲（Telegram 編輯訊息是網路 I/O），同一批裡排在後面的行在判定當下還沒被處理。
後果有兩種，後者在這一版之前就存在：

- 與 `text` 或 `tool_use` 同批到達的 `error` 事件被漏掉，回合記為成功。
- 正常回合的文字遺失，被當成空輸出而多追問一次。

現在各批依到達順序在同一條鏈上處理，結束判定等它跑完。這個等待不會成為回合結束不了的
原因：逾時與使用者中止都會放行它，回呼丟例外時回合失敗。

### 健康檢查不再把同一個故障當成新的故障

失敗簽章取訊息前段的雜湊，而沒有狀態碼的失敗（例如模型不存在）訊息取自 stderr，
每一行都以時間戳開頭。同一個故障每小時算出不同的簽章，於是每小時推播一次，
而不是 6 小時提醒一次。簽章現在會先去掉每次執行都不同的欄位；持續被限流時也不再因為
命中次數不同而重複推播。

### 升級須知

- 更新映像即可，沒有新的設定。opencode 1.18.34 會接手 1.15.10 的資料目錄，
  `-c` 能接回原本的 session（已實測）。
- 升級當下若健康檢查正處於故障狀態，簽章格式改變會多推播一次。

### 已知但這一版沒有處理

- 健康探針與聊天共用 opencode session：探針實際執行之後，下一則聊天會接在探針的
  session 上；兩者同時進行時會互相干擾。新舊版 opencode 行為相同，成因尚未查明。
- 讀取工作目錄外的檔案，在 opencode 1.15.10 與 1.18.34 上不論有沒有設 `OPENCODE_YOLO=1`
  都被自動拒絕。這個變數在實測的情境沒有效果。

細節與證據見 `docs/issues/issue-0008/`。

## 2.27.3 — 2026-09-08

### 修 429 誤判的那份樣式，自己帶了一個更寬的 `Gone`

v2.27.2 的 CHANGELOG 花了一整段說明「不要用寬鬆的 `\b429\b`」,因為 `--print-logs`
會回吐整包 request body,市場數據裡的「成交量 429 億美元」會誤觸。同一份樣式表裡
卻放了 `\bGone\b`。

`gone` 是英文常用字,誤觸機率比 429 更高。實測 v2.27.2 的樣式:

| 句子                               | v2.27.2 | 修正後 |
| ---------------------------------- | ------- | ------ |
| the opportunity is gone            | ⛔ 誤觸 | ✓ 安全 |
| Gone are the days of cheap compute | ⛔ 誤觸 | ✓ 安全 |
| BTC 的漲勢 gone，但 ETH 還在       | ⛔ 誤觸 | ✓ 安全 |

移除裸 `Gone` 後,真實下架 stderr 仍然判得出來 —— `"statusCode":410` 命中 3 次、
`end of life` 3 次,兩者都不依賴 `Gone`。純改善,沒有損失偵測能力。

判 410 就去比對結構化的 `statusCode`,不要認散文裡的字。

### `outputLen=815` 的真身

v2.27.2 把那個固定指紋描述成「降級文字」,不精確。實際對已下架模型跑
`--format json`:

```
EXIT=0   stdout=815 bytes   事件 type 分布: {"error":1}
```

那 815 bytes **就是 error 事件本身**,stdout 裡只有它、沒有任何 text 事件:

```json
{
  "type": "error",
  "sessionID": "...",
  "error": {
    "name": "APIError",
    "data": {
      "message": "Gone: {\"title\":\"Gone\",\"status\":410,\"detail\":\"...has reached its end of life...\"}",
      "statusCode": 410,
      "isRetryable": false
    }
  }
}
```

於是缺口的描述變得更精確:`interpretEvent()`（`opencode-event-parser.ts`,stream 與
non-stream 兩條路徑共用）處理 `step_start` / `tool_use` / `text` / `reasoning` /
`step_finish` —— **就是沒有 `error`**。error 事件被忽略 → 沒有 text → 走 `no_output`
→ 產生那 37 字元訊息 → 正常 resolve。

真實 payload 的 message 裡同時有 `"title":"Gone"` 與 `"status":410`：**裸 `Gone` 誤觸的
那一刻,正確的結構化欄位就躺在旁邊。** 這組並排對照已寫成測試。

### 刻意暫不做結構化 error 解析

`error.data.statusCode` 是 integer 欄位,比對它是型別安全的整數比較,結構上不可能被
市場數據誤觸 —— 這比 regex 更根本。但它要動 `interpretEvent()`,而那是 stream 與
non-stream 兩條主要執行路徑共用的解析器,屬於另一個完整的修改週期。

樣式收緊後已無已知誤觸案例,風險降到可接受,因此這次只收樣式。留作後續:讓
`interpretEvent()` 認得 error 事件並回報「這回合失敗了」（而不是新增一種可渲染的
事件型別 —— 上游錯誤是回合的控制流結果,不是可渲染的內容）,regex 降級為純文字探針
路徑的第二道。

### 來源

這兩個發現來自把 v2.27.2 的事故經驗交接給 Wukong 專案（Rust,同樣呼叫 opencode）時
的雙向驗證。對方讀完交接文件後指出裸 `Gone` 的問題,並校正了一項事實:
`ProviderModelNotFoundError` / `Model not found` 在目前的 opencode 版本是 **exit=1**,
本來就攔得住,真正靜默的只有「模型仍在目錄裡、呼叫時上游回 410」那一種。已在
TeleNexus 環境獨立複驗（EXIT=1,含 `Model not found`,不含 410）。

這條界線對測試設計有意義:拿 `Model not found` 當下架的代表 fixture,會測到一條
本來就會紅的路,然後誤以為覆蓋到了靜默路徑。

## 2.27.2 — 2026-09-08

### 模型下架九天，儀表板全綠

2026-09-08 例行檢查正式環境，容器三個全 `healthy`、`error-summary.md` 的 runtime issues 是 0、`runner-status.md` 寫 **Success Rate 100.0%**、`runner-audit.log` 每一筆 `ok:true`、`provider-status.md` 寫 **Model Health: ✅ healthy**。

實際上 `nvidia/openai/gpt-oss-120b` 已經被上游下架，五個排程數小時來持續推送同一段 37 字元的空殼回覆。`data/model-health-state.json` 的 `since` 停在 2026-08-30 07:01（容器建立那刻）、`lastAlertAt` 是 **0** —— 九天，零告警。

拆穿它的不是任何一層告警，是 `events.jsonl` 的固定指紋：

```
durationMs≈1300  outputLen=815  responseLength=37   ← 每一發排程都完全相同
```

「早安市場分析」不可能 1.3 秒跑完，而三個數字跨多次執行一模一樣，只可能是同一段降級文字。

### 為什麼三層防護一起漏

根因是 opencode 的行為：模型下架後它**吞掉 `AI_APICallError`、吐出降級文字，然後以 `exit 0` 收場**。實測真實下架執行：`exit=0`，stderr 45,692 bytes，內含 `"statusCode":410` ×2、`end of life` ×3。訊號一直都在，只是每一層都在看別的東西。

**第一層，流量豁免讓探針根本沒跑。** 健康檢查有個省配額的設計：週期內若有真實成功流量就跳過 ping。而 `lastOpencodeSuccessAt` 的來源 `opencode_done` 只在進程 `exit 0` 時 emit —— 於是假成功持續填滿豁免視窗，每小時的探針九天一次都沒執行。這是根因，其餘兩層是它的備援，而備援也壞了。

**第二層，探針先看 exit code。** 即使跑了，`defaultProbe` 的判定順序是 `if (code === 0) return { ok: true }`，只在非 0 時才去分類錯誤。

**第三層，樣式表比對不到。** `MODEL_INVALID_PATTERNS` 只有 `Model not found` / `Gone:` / `end of life`，缺結構化的 `"statusCode":410`；而且這行只在第二層放行後才有機會執行。

v2.27.1 才修過健康檢查的 exit code 盲點，但那次只補了 429 那一面：`exit 0` 時去數限流次數。下架走的是同一個盲點的另一面 —— `exit 0` 且完全沒有 429。

諷刺的是 `scripts/probe-models.mjs` 三個問題都沒有，同一天用它一次就抓到 `⛔ 已下架`。它的 `classify()` 一開頭就寫著「先看結構化的 HTTP 訊號 —— 它比 exit code 精確」。正確的判定一直存在，只是沒接上自動機制；接上自動機制的那份是錯的。

### 修法：一層一處

- **流量豁免**：`opencode_done` 帶 `upstreamInvalid`，假成功不再更新 `lastOpencodeSuccessAt`。`main.ts` 與 `runner.ts` 兩處 hook 共用 `isRealSuccessEvent()`，避免判斷再次分岔。
- **探針判定**：抽出純函式 `interpretProbeOutput(code, output)`（與 spawn 解耦才測得到），順序改為限流 → 模型失效 → exit code，與 `probe-models.mjs` 的 `classify()` 對齊。
- **樣式來源**：`MODEL_INVALID_PATTERNS` 併入 `src/core/rate-limit.ts` 統一提供，補上 `"statusCode":410`。

以該次事故真實的 stderr 驗證：修復前判 `ok=true`，修復後判 `model-invalid`。

**刻意不認 404。** 非對話類模型（embedding、圖像、語音）打 chat/completions 也回 404，那是「用錯端點」不是「模型失效」，混進來會讓告警說錯原因。

**刻意不做自動切換。** 建立在壞訊號上的自動切換，只會在錯的時機切到錯的模型。偵測可信之後才輪得到它。

### 迴歸測試

新增 8 個測試，三層各一，其餘是迴歸 —— 其中一個是「比特幣 24 小時成交量 410 億美元」不得被判成模型下架。理由同 v2.27.1 的 429 誤觸：`--print-logs` 會回吐整包 request body，而本專案的排程任務正在跑市場分析。

## 2.27.1 — 2026-08-29

### 上游 429 會讓每一發排程燒滿 30 分鐘才失敗，連燒四天沒人發現

2026-08-25 08:00 起，正式環境所有排程任務開始逐一逾時。前一發（06:00）還是 `durationMs=81877` 正常完成，中間沒有任何部署或設定改動。往後四天逐日逾時率：12/15、13/16、14/16、13/16。

根因是上游 NVIDIA 對 `minimaxai/minimax-m3` 回 HTTP 429。真正的問題不是 429 本身，而是**沒有任何一層察覺得到它**：

opencode 收到 429 後自己做指數退避重試（8s → 16s → 32s → … → 512s），約 11 次剛好把 `OPENCODE_TASK_TIMEOUT_MS`（30 分鐘）用完。而 v2.12.0 就存在的 429 fail-fast 機制全程沒有作用——它監聽子行程 stderr，但 **opencode 預設只把上游錯誤寫進 `~/.local/share/opencode/log/*.log`**，stderr 一個字都沒有；`--format json` 又是跑完才吐 stdout，所以卡住時 stdout 也是 0 bytes。兩條路都攔不到。

### 修法：讓 opencode 把錯誤講出來

所有 opencode 呼叫加上 `--print-logs --log-level ERROR`。實測 **1.1 秒**就能攔下 429，而不是燒滿 30 分鐘。`--log-level ERROR` 不可省——預設 INFO 會把每次 bus publish 都灌進 stderr。

**但直接加旗標會引進一個新 bug。** `--print-logs` 的 ERROR 行會把整包 request body（含 prompt、工具定義與先前的工具輸出）原樣印出來，而原本的比對式是寬鬆的 `\b429\b`。本專案的排程任務在跑加密貨幣與股市分析，內容出現「成交量 429 億美元」完全正常——那會砍掉一個本來會成功的任務。

因此 429 判定抽到 `src/core/rate-limit.ts`，只認結構化的 HTTP 欄位（`"statusCode":429` 等）。用該次事故真實的 410KB stderr 驗證：命中 12 次，且對三組市場數據字串零誤觸。

### 順帶抓到一條更糟的路徑

`summarize()` 先前自己組 args、自己呼叫 `runProcess`，**既沒有 fail-fast 也沒有傳 `timeoutMs`**。而 `runProcess` 的 `timeoutMs` 是 optional，不給就真的不設計時器——摘要子行程遇到 429 會**無限期**掛著，連 chat 路徑那 30 分鐘的保險絲都沒有。已補上，並把中止設定抽成共用常數避免再度漂移。

### 逾時被記成成功，所以監控全綠

逾時與限流會被 agent 轉成給使用者看的友善句子後**正常 resolve**，對呼叫端來說跟成功長得一模一樣。於是 `runner-audit.log` 四天來全部記 `ok:true`，`runner-status.md` 顯示 **Success Rate 100.0%**，`WEB_ALERT_RUNNER_SUCCESS_WARN_THRESHOLD`（80%）永遠不觸發。唯一露出來的只有 `scheduler:task-timeout`。

新增 `AgentStructuredResult.failure`（`timeout` / `rate-limit`），由 `deriveRunOutcome()` 轉成 runner 寫入 audit 與統計的 `ok`。

**刻意不接斷路器。** `DynamicAIAgent` 的斷路器語意是「runner 壞了就改跑本地」，但上游 429 對本地執行一樣會發生，切過去只是原地再撞一次牆還多耗一份資源。HTTP 回應的 `ok` 也維持 `true`——傳輸層確實成功了。

### 健康檢查的 exit code 盲點

v2.27.0 的模型健康檢查探針同樣沒帶 `--print-logs`，而且**只看 exit code**。實測 `moonshotai/kimi-k3` 回答「1+1」時重試了 5 次 429 仍 `exit 0`，舊探針會判它健康；同一顆模型跑真實排程任務時直接 429 到逾時。

修法不是把每小時的檢查換成昂貴的真實任務（那會自己燒配額），而是**把重試次數本身當訊號**：健康的模型答一句話只需要一次 model call。新增 `rate-limited` 類別，`exit 0` 但限流達 `RATE_LIMIT_DEGRADED_THRESHOLD`（2）次即判定降級。門檻取 2 是容忍單次瞬斷、抓得到持續節流。告警文案也分開——「配額限流」與「模型下架」的處置完全不同。

### 新增 `npm run models:probe`

換模型前的實測工具。**用 `ping` 探測會漏判**：429 按 token 流量計費而非請求數，`kimi-k3` 對一句 `hi` 回 200 且工具呼叫正常，但放進 opencode 的完整 system prompt 與全套工具定義就 429 到逾時。這正是 2026-08-25 沒被及早發現的原因之一。

```bash
npm run models:probe                              # 測 ai-config.yaml 目前那顆
npm run models:probe:all                          # 全清單，每顆 2 輪
npm run models:probe -- --models a,b --rounds 3
docker compose exec agent-runner node scripts/probe-models.mjs --all   # 正式環境
```

設計要點：預設用會動用網路工具的真實任務 prompt；帶 `--print-logs` 才分得出 429、EOL、模型不存在與空輸出；**逐一執行不並行**（並行會自己製造 429，把健康模型冤枉成限流）；多輪取最差結果。寫成 `scripts/*.mjs` 而非 `dist/tools/*`，因為 `scripts/` 有進 GHCR 映像，正式部署無原始碼、無建置也能直接跑。

以 108 個模型實測（2026-08-29），可用的只有 8 顆：

| 模型                                                   | 延遲   | context | 備註               |
| ------------------------------------------------------ | ------ | ------- | ------------------ |
| `nvidia/openai/gpt-oss-120b`                           | 5–7s   | 128K    | 最快、輸出最完整   |
| `nvidia/nvidia/nemotron-3-super-120b-a12b`             | 11–20s | 262K    | 長報告用這顆       |
| `nvidia/nvidia/nemotron-3.5-lightning-30b-a3b`         | 5–7s   | 262K    | 輸出偏簡略         |
| `nvidia/nvidia/nemotron-3-nano-omni-30b-a3b-reasoning` | 9–19s  | 256K    | 輸出偏簡略         |
| `opencode/big-pickle`                                  | 7s     | —       | 跨 provider 備援   |
| `opencode/hy3-free`                                    | 12s    | —       |                    |
| `opencode/nemotron-3.5-lightning-free`                 | 14s    | —       |                    |
| `opencode/mimo-v2.5-free`                              | 13s    | —       | 引用舊資料，斟酌用 |

其餘：38 顆 HTTP 410 已 EOL、9 顆 404 非 chat 端點、`minimax-m3` 與 `kimi-k3` 429、`laguna-xs-2.1` 503 容量耗盡、數顆空輸出或吐出殘破 tool call 語法。

注意 NVIDIA 自家模型的 opencode ID 是**雙層前綴** `nvidia/nvidia/...`，少一層會 `ProviderModelNotFoundError`。

⚠️ 本版只讓故障**立刻可見**，不會自動換模型。上游限流時仍需自己改 `ai-config.yaml`。

## 2.27.0 — 2026-08-24

### 模型健康檢查：不再需要等排程一輪輪失敗才發現模型死了

v2.26.2 記錄的 47 小時靜默故障，缺的不是錯誤記錄（四個可觀測面都如實記下了），而是**推播**——沒有任何機制在故障發生的當下說「你設定的模型不存在」。本版補上這個缺口。

週期性（預設 1 小時）對當下生效的模型發出一次最小請求。生效模型走 `loadAiConfig()` 解析，因此 `data/ai-config.override.yaml` 的覆蓋也算數。

**告警採狀態轉換，不是每次失敗都推**：

| 轉換                        | 行為                            |
| --------------------------- | ------------------------------- |
| 健康 → 失敗                 | 立刻推播                        |
| 失敗 → 失敗（相同簽章）     | 不推，每 6 小時一則「仍未恢復」 |
| 失敗 → 失敗（**不同**簽章） | 立刻推——錯誤性質變了就是新資訊  |
| 失敗 → 健康                 | 推恢復通知，含故障持續時間      |

被壓抑的只有「同一故障的第 2..N 次重複偵測」。任何失敗都會告警，包含無法歸因的網路與認證錯誤——那些同樣會讓 Bot 全滅，只是訊息措辭改為「無法確認模型可用性」，不猜成模型下架。

**流量豁免**：週期內若已有真實請求成功（`opencode_done` 事件），跳過這次 ping。真實流量已經證明模型可用，高流量時幾乎零額外配額消耗；低流量時——正是最容易長期沒發現故障的情境——才真的去打。

### 刻意不接 ErrorAlerter

最初的構想是複用既有的 `error-alerter`。**那樣做永遠不會告警**：它的門檻是「同 scope 在 `ERROR_ALERT_WINDOW_MS`（預設 10 分鐘）內累積 `ERROR_ALERT_THRESHOLD`（預設 3）次」，而本檢查週期以小時計，同一 scope 不可能在 10 分鐘內湊滿 3 次。

若照原構想實作，結果是「看起來有守護、實際永遠不告警」——比沒有更危險，因為它會製造安全感。因此本檢查走獨立推播路徑，同時仍照常 `recordRuntimeIssue('model-health:*', ...)` 讓四個可觀測面都留紀錄。

### 實測修正了兩處會讓功能一上線就出錯的設計

單元測試全部注入假 probe，真正打 opencode 的那段只能靠實測驗證。實測抓到：

**探針 prompt 的選擇決定成敗。** 同一個健康模型（`nvidia/minimaxai/minimax-m3`），只換 prompt：

| prompt                   | 耗時                  |
| ------------------------ | --------------------- |
| `ping`（規劃初稿）       | **超過 180 秒未結束** |
| `回覆 OK 兩個字即可`     | 70 秒                 |
| `Reply with exactly: OK` | **10.9 秒**           |

`ping` 最慢是因為 agent 會把它當成待執行的任務去跑，而不是當成要回覆的訊息。規劃初稿寫的正是 `ping` 加 30 秒逾時——照著實作的話，每次檢查都會把健康的模型誤報成故障。現行值為明確指令加 120 秒逾時（約 11 倍餘裕）。

**失效分類是 best-effort，不保證歸因。** 以事故當事的 `opencode/deepseek-v4-flash-free` 實測，本機 opencode 輸出完全不含 `Model not found`，只有泛用的 `UnknownError`；同一模型在正式環境容器內卻會吐出 `Model not found: … Did you mean: …`。推測與 opencode 模型清單的快取狀態有關。這不影響是否告警（`unknown` 一樣推播），只影響訊息能否指出原因。

三個模型的實測判定：`deepseek-v4-flash-free`（已下架）→ `unknown` 1.3s、`minimax-m2.7`（EOL 410）→ `model-invalid` 4.7s、`minimax-m3`（可用）→ `ok` 7.1s。

### 新增設定

```bash
MODEL_HEALTH_CHECK_ENABLED=true
MODEL_HEALTH_CHECK_INTERVAL_MS=3600000    # 1 小時
MODEL_HEALTH_CHECK_TIMEOUT_MS=120000      # 2 分鐘
MODEL_HEALTH_REMIND_MS=21600000           # 6 小時
```

`provider-status.md` 增加 `Model Health` 欄位；狀態機持久化於 `data/model-health-state.json`（runner 端為 `.runner.json`——兩個服務共用同一個 `data/` volume，共用檔案會互相覆寫）。runner 端只記錄不推播，推播統一由 telenexus 負責。

設計依據與完整實測紀錄見 `docs/model-health-check-plan.md`。

⚠️ **這不會自動修好已經壞掉的模型設定**，它只負責告訴你。切換模型仍需自己改 `ai-config.yaml` 或用 `/set_model`，且**換之前務必實測**——`opencode models` 清單會列出已 EOL 的模型。

## 2.26.2 — 2026-08-23

### 上游下架模型會讓整台 Bot 靜默全滅

正式環境 2026-08-21 09:00 起完全不能回話約 47 小時，根因是 `opencode/deepseek-v4-flash-free` 被上游下架。前一分鐘的排程還 `run_done durationMs=59905` 正常，下一輪就開始 `Process exited with code 1` —— 中間沒有任何部署或設定改動。

排查時發現兩個不直觀的地方，值得記在這裡：

**1. `opencode models` 會列出已 EOL 的模型名稱。** 清單裡看得到，實際呼叫才回 `HTTP 410 Gone … has reached its end of life`。只看清單會誤判為可用。唯一可靠的檢查是實際打一次：

```bash
opencode run --model <名稱> "ping"
```

排查當下 `ai-config.yaml` 裡列的 NVIDIA 候選幾乎全滅 —— `minimax-m2.7`（EOL 2026-07-27）、`deepseek-v4-flash` 與 `deepseek-v4-pro`（皆 EOL 2026-08-07）、`mistral-large-3-675b`（EOL 2026-07-23）。

**2. runner 與 local fallback 共用同一個 model 設定。** circuit breaker 開啟後 fallback 到本地執行，用的還是同一個死模型，三層防護一起失效。日誌形狀是 `circuit_open → fallback → 同樣 exit 1` 不斷重複，`durationMs≈1000` 的 fail-fast。這代表 fallback 機制對「模型失效」這一類故障完全沒有救援能力 —— 它擋的是 runner 進程掛掉，不是模型消失。本版未改動此行為，僅先記錄。

判斷指令：

```bash
docker logs <runner 容器> --since 24h 2>&1 | grep -m1 "Model not found\|Gone:"
```

### 本版實際改了什麼

- `ai-config.example.yaml` 的範例模型改為實測可用的 `nvidia/minimaxai/minimax-m3`，並註明「上游會下架模型、`opencode models` 仍會列出已 EOL 名稱、套用前先實測」。
- `ai-config.yaml` 取消版控追蹤。該檔早已列在 `.gitignore`，但因先被 commit 而仍受追蹤，會把本機模型偏好帶進版控。範本以 `ai-config.example.yaml` 為準，`install.sh` 本來就是從範本複製產生此檔。

⚠️ **升級不會修好已經壞掉的部署。** `install.sh` 永不覆蓋使用者的 `.env`、`ai-config.yaml`、`data/`、`workspace/`，所以 bundle 只會帶去更新後的 `ai-config.example.yaml`。若你的 `ai-config.yaml`（或 `/set_model` 寫出的 `data/ai-config.override.yaml`）指向已下架的模型，**必須自己改**：

```bash
# 先確認目前生效值：override 存在時會蓋掉 ai-config.yaml
grep '^model:' ai-config.yaml
cat data/ai-config.override.yaml 2>/dev/null

# 實測候選可用後再套用
docker compose exec agent-runner opencode run --model <名稱> "ping"
```

`config-loader` 每次呼叫都重讀設定，**改完不必重啟容器**。

## 2.26.1 — 2026-08-17

### Memoria 釘選升到 1.28.1（對我們實測零影響）

1.28.1 修的是 issue-16：1.28.0 之後**中文單詞找得到、中文片語找不到**（`記憶` 5 筆、`召回` 3 筆，但 `記憶召回` **0 筆**，而英文同構的 `memory recall` 3 筆）。修法是 `LIKE` fallback 改對 token 做 OR 並 4× over-fetch。上游明載精確度代價：總回傳 11 → 38。

**我們實測是完全的 no-op**（同一份正式環境快照，1.28.0 與 1.28.1 各自獨立資料副本，參數與生產路徑逐項一致）：

|                            | 1.28.0                                    | 1.28.1               |
| -------------------------- | ----------------------------------------- | -------------------- |
| 凍結 8 題（整句問句）      | 8/8 命中、32 筆、精確度 0.313、conf 0.262 | 完全相同             |
| 短片語 6 題（探測）        | 27 筆                                     | 27 筆                |
| **回傳 id 集合（含排序）** | —                                         | **14/14 題逐筆相同** |

短片語那 6 題是看過上游 changelog 後才加的，因此標示為探測性質、不併入凍結集。

**為什麼上游的精確度代價沒有落到我們身上**：我們的 tree route 幾乎每題都已填滿 `top_k=5`，keyword route 擴大匹配後沒有空位可擠進來。上游語料看到 11→38，是因為其 tree route 回傳較少。⚠ 反過來說，**我們這組 n 不能用來否證上游的代價** —— 那是不同的語料形狀。

升版的理由不是眼前的效益，而是：目前真實聊天量為零（最後一次 2026-07-17），若聊天量長回來、語料變大，tree route 就不會再填滿 top-5，keyword route 那條路徑才開始有作用 —— 屆時希望修正已經在位上。

### 觀測：`route_mode` 會在結果不變時換組

`排程設定` 這題在 1.28.1 的 `route_mode` 從 `hybrid_tree` 變成 `hybrid_fallback`，但**回傳的 5 筆 id 完全相同**。成因是 `fallbackUsed = treeRaw.length === 0 || usedKeyword`，而 OR 化之後 keyword route 開始也找到 tree 已找到的那幾筆，翻動 `usedKeyword` 而 dedupe 吃掉重複。

對我們無影響（我們不消費 `route_mode` 做任何判斷，只寫進遙測面板），但已回報上游 —— 那會污染它們依 `route_mode` 分組的 `routeUtility` 指標。

### 順帶收錄

本版同時帶上 v2.26.0 之後補的一個測試：釘住「pipeline 解析出的 memory intent 要真的交給 Memoria 同步」這個接縫。查「正式環境 `DecisionMade` / `SkillLearned` 為 0 筆」時發現那條路徑的兩端各有測試、中間沒有，而它從未在真實環境跑過（零流量），只能靠測試釘住。同時釘住送出的 `modelMessage` 是清理過的內容 —— 若送原始回覆，`[[MEMORY_INTENT:…]]` 會被寫進長期記憶的可搜尋文字。

## 2.26.0 — 2026-08-17

### Memoria 升到 1.28.0，呼叫端的中文切詞層移除

v2.23.0 起我們在呼叫端把中文查詢切成重疊 2-gram，因為當時的 Memoria 把一整句 CJK 當單一 token、要求逐字命中。Memoria v1.28.0 把 CJK 切詞做進去了，而且 **n 由呼叫端的 `minLength` 決定**（FTS 用 3 對上 trigram 索引、`tokenCoverage` 與 tree 用 2）—— 它能各給各半邊正確的窗格，我們在外面切做不到那件事。

**A/B 實測**（正式環境 `VACUUM INTO` 快照 957 筆、`scope=user:` 的 15 筆、8 題措辭與語料刻意不同的中文問句。查詢集在跑任何一組**之前就凍結**，看到結果後未再調整；參數與生產路徑逐項一致：`project=TeleNexus` / `top_k=5` / `mode=hybrid`；切詞字串用真實程式碼路徑取出而非照規格重寫）：

| 版本   | 呼叫端切詞 | 命中    | 回傳 | 精確度 | 平均 conf          | route             |
| ------ | ---------- | ------- | ---- | ------ | ------------------ | ----------------- |
| 1.27.1 | 關         | **0/8** | 0    | —      | 0.000（`no_hits`） | `hybrid_fallback` |
| 1.27.1 | 開         | **8/8** | 31   | 0.323  | 0.266              | `hybrid_tree`     |
| 1.28.0 | 關         | **8/8** | 32   | 0.313  | 0.262              | `hybrid_tree`     |
| 1.28.0 | 開         | **8/8** | 31   | 0.323  | 0.266              | `hybrid_tree`     |

1.28.0 上「原句」與「我們切詞」**逐題命中的 session 完全相同**，一題不差 —— 所以那層在 1.28.0 是 no-op，移除不損失召回。第一列同時是「我們當初為什麼要做那層」的全量確認：八題全滅、回傳零筆。

⚠️ **這兩個改動綁在一起**：降版回 1.27.x 而不還原切詞層，中文召回會直接回到 0/8。程式註解與測試都寫明了這個耦合。

CJK 測試的斷言語意因此反轉（從「必須切成 2-gram」變成「原句原樣送出」），並已對還原切詞層的舊版驗證兩個實質測試會紅。`QUERY_STOPWORDS` 保留 —— `extractQueryKeywords` 仍在用。

### 觀測到但尚未處理

實驗過程順帶量到兩件事，記錄備查：

- **可召回語料的 scope 分布**：`scheduler:915354960` 942 筆、`user:915354960` **15 筆**。聊天召回只查後者，所以實際搜索空間是 15 筆（v2.24.0 的 scope 分區刻意如此，避免 60% 都是 Crypto Monitor 的排程摘要淹掉真實對話）。
- **`DecisionMade` / `SkillLearned` 事件：0 筆。** v2.24.0 接上了 `[[MEMORY_INTENT]]` → 萃取型事件的產生路徑，但部署至今一筆都沒產生。目前召回語料 100% 來自 session summary。門檻太嚴、模型很少附 intent、或產生路徑有 bug —— 尚未查明。

## 2.25.2 — 2026-08-17

### 排程輪次結束後關掉 agent-browser 的常駐 session

**這一版才真正修掉「Active Lanes=0 但 Chrome 存活 2 小時」的頭號症狀。** v2.25.0 的 process group 終止修好的是別的東西（見下方更正）。

`agent-browser` 是 **daemon，不是普通子程序**。它的每個指令（`open` / `snapshot` / `click`）都是獨立 invocation，卻操作同一個跨 invocation 存活的瀏覽器 —— 要做到這件事，它必須自己 `setsid` 出去。用同一個映像的拋棄式容器實測：

```
呼叫方（模擬 opencode）  PGID 289
agent-browser-l   PID 28 | PPID 1  | PGID 28
chrome            PID 42 | PPID 28 | PGID 42
chrome_crashpad   PID 44 | PPID 1  | PGID 43
```

⚠️ **更正 v2.25.0 的說法**：該版說 process group 終止覆蓋了 browser cleanup，因此不需要明確呼叫 `agent-browser close`。**那是錯的。** browser tree 的 PGID 與呼叫方不同，`process.kill(-pid)` 打不到它 —— 而那是 agent-browser 的設計，不是它的 bug。v2.25.0 確實修好的是另外三件真實問題（SIGTERM 後不等待也不升級 SIGKILL、排程逾時不取消底層工作、逾時訊息的分鐘數），但頭號症狀當時仍在。

實測 `agent-browser close` 能完整收掉整棵樹（剩下的全是等待 reap 的 zombie，`session list` 回報 `No active sessions`）。

新增 `CliAgentBase.onRunFinished()` 收尾鉤子，成功／失敗／逾時／中止四條路徑都會走到；`OpencodeAgent` 覆寫它，在排程輪次結束時執行 `agent-browser close --all`。**放在 agent 層而非 scheduler 層是刻意的** —— 清理必須發生在瀏覽器所在的容器，而排程可能被路由到 runner 執行。

**只在排程路徑收**：互動聊天可能跨輪操作同一個瀏覽器（第一則開網頁、第二則接著點），每輪都 close 會弄壞那個工作流；排程是一次性的，沒有這個顧慮。用 `--all` 是因為排程可能開過具名 session，逐一列舉會漏。實測無 session 時 exit code 為 0，不會每輪製造噪音。收尾失敗記 `recordRuntimeIssue` 而非只在 console 留痕。

### runner 的 lane 從未傳給 agent

runner 一直收得到 `lane: 'scheduled'`，卻**從來沒有把它轉成 `fromScheduler`** —— CLI 端因此無從得知這輪是不是排程。少了這條，走 runner 的排程（`CHAT_USE_RUNNER_PERCENT > 0`）拿不到旗標、永遠不會被清理，而且完全沒有錯誤訊息：與原本的洩漏是同一種病。

映射邏輯抽到 `src/core/runner-agent-options.ts`（原本是兩處完全相同的巢狀三元式），順便讓它可被測試 —— `runner.ts` 有 top-level `server.listen()`，測試不能 import 它。

## 2.25.1 — 2026-08-17

### release bundle 的 compose 補上 agent-runner 資源上限

v2.25.0 加資源上限時只改了開發版 `docker-compose.yml`，而 release bundle 用的是 `docker-compose.release.yml` —— 兩份獨立維護的檔案。結果是發版流程全綠、映像正確，但 **bundle 交付了一份沒有 `mem_limit` / `pids_limit` 的 compose**。用 `install.sh --upgrade` 升級的部署因此拿不到那層安全網。

release 檔開頭本來就寫著「與開發版的唯一差異是 `build:` → `image:`」，只是沒有任何東西在守這句話。新增 `tests/docker/compose-parity.test.ts`：把兩邊的 `build:` 區塊與 `image:` 行正規化成同一個標記後逐行比對，任何其他差異都會讓 CI 紅燈，不需要有人記得同步。已對缺資源上限的狀態驗證會紅，訊息直接指出缺的是哪一行。

## 2.25.0 — 2026-08-17

### 子程序改以 process group 終止，排程逾時真的會取消底層工作

排程結束後 `agent-browser` 與整棵 Chrome（12 個 chrome + 2 個 crashpad）在 `Active Lanes=0` 的狀態下存活 2 小時以上，runner 的 cgroup task 數停在 221。重啟容器後復發，所以不是一次性事故，是每次工作結束的固定行為。

成因是兩個，不是一個：

1. **kill 只送給直接 child。** CLI 會再長出 `agent-browser` 與 Chrome，孫程序不在收訊範圍內。改為 `detached` spawn 讓 child 自成 process group leader，再以負數 PID 終止整群。
2. **送出 SIGTERM 後從不等待、也從不升級。** `process-runner.ts` 三個 kill 點都在 SIGTERM 之後立刻 `settle()` reject，`close` handler 因 `settled=true` 空轉 —— 所以連直接 child 只要不理 SIGTERM 就永遠活著。補上 5 秒後整群 SIGKILL。

`cli-agent-base.ts` 的串流路徑（互動聊天走這條）有一模一樣的缺陷，共用同一個 `terminateProcessTree`，不另寫一份。新增的 4 個測試已對修正前的程式碼驗證會紅。

**排程取消鏈**：`withScheduleTimeout` 原本只 reject 上層 Promise，queue task 沒被通知、Opencode 繼續跑到自然結束、序列 queue 被佔住 —— 逾時的工作與它的重試同時吃 provider 配額。現在逾時會 abort 一路傳到 `runProcess`。刻意**不用** `executionQueue.cancel(userId)`：那會連同該使用者排隊中的互動訊息一起清掉，排程逾時不該波及當下的對話。另補上「排隊期間就逾時」的檢查，避免輪到它時再送一次進 Opencode。

**逾時訊息的分鐘數**改為從 `OPENCODE_TASK_TIMEOUT_MS` 計算。原本寫死「10分鐘」，實際預設是 30 分鐘 —— 使用者等滿 30 分鐘卻被告知 10 分鐘。`scheduler-helpers` 的重試比對用的是 `\d+`，不受影響。

### ⚠ detached 的副作用與補償

`detached` 讓子程序脫離父行程的 process group，**終端機的 Ctrl-C 不再傳得到它**（SIGINT 是送給整個前景 group）。實測對照確認：不清理時孫程序在 group SIGINT 之後仍然存活。Docker 不受影響（`docker stop` 只送 SIGTERM 給 PID 1，本來就不靠 group），會踩到的是本機 `npm run dev` / `dev:runner`。

補償分兩層：登記表 + `terminateAllChildren()` 由各服務**既有的**關閉流程呼叫，加上 `process.on('exit')` 的 SIGKILL 兜底。刻意不在 `process-runner` 自己註冊 signal listener —— `main.ts` 已經有一組會 `process.exit(0)` 的 handler，再加一個會依註冊順序搶在優雅關閉之前退出，而該模組被 import 得更早。

`runner.ts` 先前**完全沒有** signal handler，靠 Node 預設行為終止，而預設終止不會觸發 `exit` handler。本版補上 SIGINT/SIGTERM 並自行退出（註冊 listener 會關掉預設終止）。

### agent-runner 資源上限

`docker-compose.yml` 為 agent-runner 加上 `mem_limit: 2g` / `mem_reservation: 512m` / `pids_limit: 1024`。這是失控時的安全邊界，**不是 browser cleanup 的替代品**。

上限抓在實測 peak（1.48GB）之上而非貼齊，貼近 peak 會把正常的 Chrome 尖峰變成 OOMKilled。`pids_limit` 給 1024 而非慣例的 384/512：cgroup 的 pids 是 task 數（含 threads），一棵 Chrome tree 約 180+ threads，實測 idle 就已經 221。**CPU limit 不設** —— 沒有一個完整互動與排程週期的 latency 實測基準，硬設等於瞎猜。

### Memoria 釘選升到 1.27.1

修掉先前回報的 `/v1/health` 誤報：完整性檢查改用每次重開的專屬連線，不再因為外部行程寫過 DB 就永久謊報 FTS5 索引損壞。以在 1.25.0 / 1.27.0 上必然觸發誤報的重現腳本獨立驗證，三次連打都是 `db_integrity pass`。

順帶一提，1.27.1 之前 `health` 的 `db` 欄位不可信（連線失敗時會先記 pass 再補 fail，而 `health()` 取第一筆）。TeleNexus 的 `pingMemoriaEndpoint` 與 compose healthcheck 都只看 HTTP status，未受影響。

## 2.24.0 — 2026-08-14

### 記憶意圖寫成 DecisionMade / SkillLearned 事件

Memoria 的關鍵字召回語料只有 `sessions.summary` 與 `event_type` 為 `DecisionMade` / `SkillLearned` 的事件（FTS trigger 的 DDL 寫死 `WHEN new.event_type IN (...)`），逐輪對話事件永遠不進索引 —— 那是刻意的設計：它索引的是蒸餾過的記憶，不是 transcript。v2.23.0 修好了 `summary` 這一半，但我們一種萃取型事件都不產。

模型本來就會在回覆末尾附上 `[[MEMORY_INTENT:…]]`，只是那個回報以前只進了記憶體內的遙測、沒有接到同步端。現在接上，並新增 `skill` 層級對應 `SkillLearned`。

三道閘門，寧可不寫也不要污染語料：

- `level` 限 `rule` / `decision` / `skill`（`long-term-candidate` 這種「可能有用」不算）
- `confidence` 不可為 `low`（模型自己都不確定的事不值得長期保留）
- `summary` 必須非空 —— 那是唯一會被搜尋到的文字，沒有它寫進去也召不回

`content` 送物件而非字串：Memoria 用 `parseDecisionEvent(...).decision` 與 `parseSkillEvent(...).skill_name` 取標題，送純字串會變成 `Untitled Decision`。

**夠格的意圖同時接在 `summary` 後面**，因為 `recallTree` 的 snippet 固定取 `session.summary`，萃取型事件的文字只參與比對、不會被顯示。不接的話會出現「配到了但看不到」：模型因為某句規則召回了這筆記憶，收到的卻是「這樣處理可以嗎 → 可以，我照你說的辦」，而真正有價值的那句規則不在裡面。

端對端實測（拋棄式 Memoria 1.27.0）：查「稽核 軌跡」—— 這四個字只存在於決策 summary、對話本文完全沒有 —— 命中 1 筆，且 snippet 含該規則全文。

### 記憶意圖的採用率變成可量測

這個功能完全依賴模型主動回報，而那件事**從來沒有被測量過**：既有的意圖遙測是記憶體內的 50 筆滾動，重啟即歸零，而意圖區塊在存入前就被 `parseMemoryIntent` 剝掉，所以 Memoria 與本地記憶庫都沒留下痕跡。

新增 `memory_intent` 事件寫入 `events.jsonl`（保留 7 天），欄位為三個決定閘門（`level` / `confidence` / `has_summary`）。「模型到底會不會回報」與「報了但被哪一道閘門擋掉」因此可查，而不是又一個做了卻不知道有沒有作用的東西。

## 2.23.0 — 2026-08-14

### Memoria 長期記憶一直召不回任何東西

正式環境從 2026-06-01 起同步了 905 個 session、1810 筆對話事件，每次 `remember` 都回 `ok:true`，而**任何查詢的召回結果都是 0 筆**。三個各自獨立、都足以致命的原因疊在一起：

- **`summary` 送的是 metadata**。Memoria 的關鍵字召回語料只有 `sessions.summary` 加上 `DecisionMade` / `SkillLearned` 事件（FTS trigger 的 DDL 寫死 `WHEN new.event_type IN (...)`），而我們只產 `UserMessage` / `ModelMessage` —— 所以 `summary` 是唯一搜得到的欄位，裡面卻裝著 `user=… platform=… source=…`。`recall_fts` 的 905 列 body 全是這串字。改放使用者訊息與回覆（各截 240 字），診斷欄位移到事件的 `metadata`。
- **payload 沒帶 `scope`**，被預設成 `project:TeleNexus`，但召回端傳的是 `user:<id>`，而 Memoria 的 scope 是**等值比對** —— 就算語料正常也必定 0 筆。
- **整句中文送去查詢**。Memoria 的查詢 tokenizer 把 CJK 連續字串視為單一 token，`recall_fts` 雖然是 trigram 索引、有能力配連續中文子字串，但整句餵進去會讓匹配退化成「整串必須連續出現」。同一份語料實測：「幫我看一下排程設定」0 筆、「排程 設定」2 筆。查詢送出前改切成重疊 2-gram（先用停用詞斷句，避免「一下」+「排程」黏成「下排」這種跨語意的假相鄰）。

| 情境                              | 修復前                        | 修復後                             |
| --------------------------------- | ----------------------------- | ---------------------------------- |
| 對照查詢（拋棄式 Memoria 1.27.0） | 0/7 命中                      | 4/7                                |
| 完整鏈路（真實中文訊息 → 注入）   | 1/3                           | 3/3                                |
| route / basis                     | `hybrid_fallback` / `no_hits` | `hybrid_tree` / `lexical_coverage` |

三個都是 fail-open 的靜默失效：寫入回 `ok:true`、召回回 `ok:true` 加空陣列，沒有任何一層會出聲。已寫入的舊記憶原始對話完整保留在 `events` 裡，可另行回填。

已知取捨：2-gram 必然帶噪音（「排程設定」會產生「程設」），而 Memoria 的 `relevance` 是「命中 token 數 / 查詢 token 數」。分母對同一次查詢的所有候選是常數，**排序不受影響**，但回報的 `confidence` 會系統性偏低 —— 遙測與 UFL 校準的數字都要照這個折扣讀。另外 2 字詞低於 `FTS_MIN_TERM_LEN=3`，實際走的是 tree route 而非 bm25。

### 排程產出寫進獨立的 `scheduler` 分區

修好 `summary` 之後浮現的第二個問題：正式資料 905 筆記憶裡 **752 筆是排程任務，且只有 5 種**，光 Crypto Monitor 就 548 筆（六成）。讓這些近乎逐字重複的自動報告進入聊天召回語料，任何與市場或技術相關的查詢都會被它們塞滿，真人對話（15 次）被 5:1 稀釋 —— 而且每天新增約 7 筆，會持續惡化。

利用 scope 是等值比對這點，排程輪次改寫入 `scheduler:<id>`，聊天召回只查 `user:<id>`。**內容完整保留、換個 scope 就查得到**，但不佔用真人對話的召回名額。端對端實測（8 份排程報告 + 2 次真人對話）：「市場 行情 分析」在聊天分區回的是「市場回覆要附資料來源」那條規則、排程外洩 0 筆，同一查詢在排程分區回 3 筆報告。

`console` 與 `telegram` 都算真人對話，一律走 `user:<id>`。

### Memoria 召回遙測

`/v1/recall` 回應 `meta` 的 `route_mode` / `fallback_used` / `confidence` / `confidence_basis` 原本整包丟棄，對召回品質形同全盲 —— 上面那個 0 筆問題正是加了這個之後才浮出來的。

- `memoria-status.md` 新增 `## Recall Telemetry` 區塊（原內容收進 `## Sync Bridge`），滾動 50 筆：路由分布、信心基準分布、平均延遲與命中數
- 每次召回 emit `memoria_recall` 事件到 `events.jsonl`
- `route_mode` 為 `vector_unavailable` / `vector_timeout` 時（語意索引服務不了、實際端出字面結果）發 `recordRuntimeIssue`，不讓它靜默降級
- 平均 confidence 只採計 `lexical_coverage` 樣本並印出 `n`：`confidence` 為 `null` 代表該路由無法判斷，當成 0 計算會製造假數字

Memoria 釘選同時升到 1.27.0（已實際建映像驗證 `memoria --version`）。

## 2.22.3 — 2026-08-13

### SAR summary 查詢改用部分索引

SAR 每輪對話都會呼叫 `getRecentSummaries`，但生產資料裡只有 2.3% 的訊息帶 summary。既有的 `(user_id, impact_level, timestamp)` 索引無法表達「有 summary」這個條件，SQLite 得把該使用者所有訊息取回逐列判斷 `TRIM(summary) != ''`，再做 TEMP B-TREE 排序。

新增 `idx_messages_summary_lookup`（部分索引，`WHERE summary IS NOT NULL AND TRIM(summary) != ''`）後，以 115K 訊息實測：

| 路徑                             | 修復前  | 修復後 |
| -------------------------------- | ------- | ------ |
| `getRecentSummaries`             | 74.05ms | 6.93ms |
| `searchSummaries` 的 LIKE 後備   | 74.31ms | 5.23ms |
| `buildMemoryContext`（每輪對話） | 46.63ms | 6.99ms |

索引建置一次 41ms，DB 大小不變。附斷言 query plan 的迴歸測試 — 部分索引的 `WHERE` 必須與查詢完全一致才會被採用，查詢條件一改就會靜默退回整表候選。

### runner-audit.log 補上輪替與保留期

先前是 append-only 且沒有任何清理機制，正式環境實測 6 個月累積 2,096 行 / 424KB 且只會單調成長。它位在 `workspace/context/` 底下 — 也就是 agent 會讀的目錄 — 無上限成長不只是磁碟問題。

- 改為日輪替（`runner-audit-YYYY-MM-DD.log`）+ 7 天保留，與 event-bus 的 `events.jsonl` 同策略
- 輪替邏輯抽成 `src/services/audit-log.ts`；`runner.ts` 在 module top-level 就 `server.listen()`，邏輯留在裡面就無法在不啟動 HTTP 服務的情況下測試
- 目錄只在路徑變動時 `mkdir`，不再每寫一行就發一次 syscall

> 這兩項都是成長曲線問題，不是當下的瓶頸：以目前 12.6 則/天的速度，資料量要 2 年才會到 5×。

## 2.22.2 — 2026-08-13

### Context snapshot 的整表掃描與事件放大

`writeContextSnapshots` 是同步的，成本隨資料量線性成長，而八種生命週期事件每一個都各觸發一次完整快照。以生產資料副本放大實測，單次成本 4.4ms → 12.7ms → 28.6ms → **61.5ms**（2.3K / 11.5K / 46K / 115K 則訊息）。

- **`messages` 補上 `(role, timestamp)` 索引**：memory-health 的 24h 統計以 `role` 過濾但不帶 `user_id`，既有兩個索引都是 `user_id` 開頭而幫不上忙，query plan 退化成 `SCAN messages` — 115K 列時單次 40.21ms，佔整份快照成本三分之二。補索引後同一句降到 2.18ms，DB 大小不變；升級後首次啟動會自動建索引（115K 列約 252ms）
- **一致性稽核不再搬運整張表的內容**：改先用 `LIKE` 篩掉不可能命中的列（`LIKE` 對 ASCII 不分大小寫，是 regex `/i` 命中的超集），命中的才跑原本的 regex。生產資料實測 100% 的列屬於前者。已用邊界內容（大小寫、空標記、未閉合、含空白、NULL、多重標記）× 三種 archive 情境驗證新舊結果完全等價
- **事件觸發的快照改為合併寫出**：leading edge + trailing，預設最小間隔 1s，可用 `CONTEXT_EVENT_MIN_INTERVAL_MS` 調整。一次排程任務會連續送出 `schedule_fire` → `runner_request_done` → `schedule_done`，先前各寫一輪快照。合併後不會少寫，最後一個事件永遠會被寫出
- **修正 `recordRuntimeIssue` 的 dedupe 失效**：命中時就地改寫 `timestamp` 卻讓該筆留在原位，破壞了「陣列依 timestamp 遞增」這個反向掃描提前 `break` 的前提；後方若有更舊的項目，下一次掃描會在那裡誤判超出視窗而 break，掃不到仍在視窗內的同類項，於是重複發出 `runtime_issue` — 而每個這種事件又再觸發一輪快照，形成「錯誤 → 阻塞 → 更多錯誤」的迴圈

整體：115K 訊息下單次快照 **61.5ms → 8.9ms**，成長曲線由 14× 壓到 4×。

### 驗證缺口

- **`npm test` 只跑到 38 個測試檔中的 4 個**：glob 未加引號，而 bash 預設 `globstar` 是關的，`tests/**/*.test.ts` 退化成只匹配一層子目錄 — 所有頂層測試檔從未被 `npm test` 執行。加引號後 194 個測試全數執行
- `memory.ts` 的 fingerprint 分隔符直接嵌入 NUL 位元組，使 git 將整個檔案判為二進位而顯示不出 diff；改為跳脫序列，已驗證寫入 DB 的值逐位元組相同

## 2.22.1 — 2026-08-13

### Memoria 記憶服務升級至 v1.25.0

- `docker/memoria.Dockerfile` 的 `@raybird.chen/memoria` 由浮動 range `^1.11` 改為釘死 `1.25.0`；浮動 range 會讓同一個 TeleNexus tag 在不同時間建出不同的 Memoria（v2.22.0 映像實測帶的是 1.20.0），映像不再可重現
- 1.20.0 → 1.25.0 對 TeleNexus client 無破壞性影響：`memoria-recall.ts` 只讀 `data[].id` / `data[].snippet` / `meta.recall_id`，未使用 1.25.0 改為可 `null` 的 `meta.confidence`；`mode:'hybrid'` 與 `/v1/recall`、`/v1/remember`、`/v1/recall/:id/outcome`、`/v1/health` 四條路由維持不變
- 升級後既有 `memoria_data` volume 會自動跑 migration 14/15（長期記憶標記表、重建 `recall_fts` 清除 re-sync 造成的重複索引列）
- 需一次性維運動作：Memoria 1.24.0 修好「git 促升記憶未進 tree index」，既有 DB 的缺口要在容器內跑一次 `memoria index build` 才會補上

## 2.22.0 — 2026-07-17

### Telegram 原生草稿串流

- Telegram 私聊改用 Bot API `sendMessageDraft`，同一輪 reasoning、工具狀態與 liveness 共用固定 draft ID，完成或失敗時再送出正式訊息
- 群組、頻道、缺少 Telegram metadata 或 draft API 失敗時，自動退回單一可編輯 placeholder；中途失敗只切換一次，不產生重複狀態訊息
- 支援 `message_thread_id` 傳遞、20 秒 draft 保活、4 秒 typing 更新，以及 3900 UTF-16 code units 的安全進度上限
- 最終訊息確認送達後才清除 fallback；若 final 傳送失敗，保留進度訊息供錯誤復原
- 補齊 private draft、supergroup fallback、長 reasoning、錯誤終止與 final delivery failure 的測試

## 2.21.1 — 2026-07-08

### Docker image 瘦身

- Runtime image 改用 `npm ci --omit=dev` 安裝 production dependencies，不再複製 builder 的 dev `node_modules`
- 移除 Debian `chromium`，改由 `agent-browser install` 提供 Chrome，並補齊必要 shared libraries
- 新增 Dockerfile hygiene test，防止 dev dependencies 或雙瀏覽器重新進入 runtime image

## 2.21.0 — 2026-07-08

### 一鍵安裝與 GHCR 發佈機制

- **一鍵安裝/升級**：新增 `scripts/install.sh`，支援 `--version` / `--force` / `--upgrade` / `--dry-run`；使用者狀態（`.env`、`ai-config.yaml`、`data/`、`workspace/`）只在缺少時初始化，升級永不覆蓋
  ```bash
  curl -fsSL https://raw.githubusercontent.com/raybird/telenexus/main/scripts/install.sh | bash
  ```
- **GHCR 預建映像**：新增 `.github/workflows/release.yml`，tag push 時自動建置並推送 `ghcr.io/raybird/telenexus` 與 `ghcr.io/raybird/telenexus-memoria`，同時打包 `telenexus-docker-<版本>.tar.gz` 部署 bundle 上傳 Release；安裝端只需 `docker compose pull`，本機零建置
- **Runtime UID 對齊**：`PUID`/`PGID` 從 build args 改為 runtime 環境變數，由新的 `scripts/docker-entrypoint.sh` 在啟動時 remap `node` 使用者並以 `gosu` 降權，任意 host 帳號免手動 chown；compose 於 `cap_drop: ALL` 上補回最小 `cap_add` 集合
- 新增 `docker-compose.release.yml`（release 部署範本）、`docs/installation.md`（安裝/升級/回滾指南）、`LICENSE`（ISC）與 `scripts/test-installer-upgrade.sh` 靜態測試（`npm run test:installer`）
