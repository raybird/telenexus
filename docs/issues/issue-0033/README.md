# Issue 0033 - memoria 映像升級到 Memoria 2.0.0：向量 ingest 改用 node:sqlite、MEMORIA_RECALL_TOP_K 夾到 100 (Small)

GitHub：[#33](https://github.com/raybird/telenexus/issues/33)

## 概述

Memoria 2.0.0（engines `node >=22.16`）拿掉了 better-sqlite3 原生模組，改用 Node 內建的 `node:sqlite`。telenexus-memoria 映像（`docker/memoria.Dockerfile`）目前釘在 1.36.1。2026-12-09 Memoria session 通知可以升級，同日比對 1.36.1 與 2.0.0 的 npm 套件，結果如下。

直接改版本會壞的地方：`docker/memoria-vector-ingest.mjs` 的 `loadExcludedNames()` 從 Memoria 套件目錄 `require('better-sqlite3')` 讀 `sessions.db`，用來把排程 session 排除在向量庫之外。2.0.0 的 dependencies 只剩 `commander`、`zod`，這一步會丟出 `Cannot find module`，entrypoint 只記 `[memoria-vector] indexing failed; cursor retained`（不轉送子程序的 stderr），新的聊天記憶從此不進語意索引，聊天仍會回覆，不容易發現。

另一處：Memoria 1.41.1 起 `/v1/recall` 的 `top_k` 必須是 1～100 的整數，否則回 400。`MEMORIA_RECALL_TOP_K` 只檢查是正整數，設成超過 100 時每次召回都會失敗。

已確認不受影響（2026-12-09 比對兩版套件，並經 Memoria session 查證原始碼）：

- Memoria 執行 `MEMORIA_VECTOR_RECALL_CMD` 的方式兩版相同（`spawnSync(process.execPath, [script])`）。
- `skills/memoria-vector` 的 `deps.mjs`、`embed.mjs`、`package-lock.json` 兩版相同，建置時預熱的 embedding 模型不變。
- entrypoint 呼叫的 `build-mcp-bridge-payload.mjs` 只把 better-sqlite3 換成同目錄的 `sqlite.mjs`，CLI 參數不變。
- 2.0.0 只在 Memoria 自己的 `vector-ingest.mjs` 把向量庫切成 WAL。TeleNexus 用自己的 ingest／recall 腳本，`vectors.db` 維持 rollback journal，行為與 1.36.1 相同。
- `docker/memoria.Dockerfile` 的 base 是 `node:22-slim`，正式部署的容器實測 Node 22.23.5，在容器內以 `node:sqlite` 建 FTS5 虛擬表成功。
- 主映像的 `make`、`g++` 保留：TeleNexus 自己的 `moltbot.db` 仍用 better-sqlite3。

**不在範圍內**：

- 向量庫切 WAL。要做時另開 issue，先看是否真的有 `SQLITE_BUSY`。
- 升級正式部署：時機由使用者決定，升級前備份 volume `runtelenexus_memoria_data`，避開每小時寫 session 的時間點。

## 現況

**現行 review**: review-b85a0f9.md

## 涉及檔案

- `docker/memoria.Dockerfile` - `@raybird.chen/memoria@1.36.1` 改 `2.0.0`，更新 better-sqlite3 的註解
- `docker/memoria-vector-ingest.mjs` - `loadExcludedNames()` 改用 `node:sqlite`
- `tests/docker/memoria-vector-ingest.test.ts` - `excludedVectorNames()` 的測試改用 `node:sqlite` 的連線
- `src/core/memoria-recall.ts` - `MEMORIA_RECALL_TOP_K` 超過 100 時夾到 100
- `tests/` - 召回 top_k 上限的測試
- `docs/configuration-reference.md`、`.env.example` - `MEMORIA_RECALL_TOP_K` 的範圍

## 驗收條件

「分支映像」指從本 issue 分支以 `docker/memoria.Dockerfile` 建出的映像。「正式資料副本」指把 volume `runtelenexus_memoria_data` 以唯讀掛載複製到一個暫存 volume；容器一律 `--network none` 或只在暫存網路內、不發佈 port，套用 compose 的 `read_only`、`tmpfs: /tmp`、`cap_drop: ALL`，不碰正式部署。

1. **AC-1（最大風險）**：分支映像接上正式資料副本啟動後，`memoria --version` 是 2.0.0；`/v1/health` 回 ok；`POST /v1/recall` 以一個會命中的查詢回傳非空結果；向量工作跑完一輪，`vector-worker-status.json` 的 `lastError` 是 `null`、`lastSuccessAt` 晚於啟動時間；`vectors.db` 裡沒有排程 session 的列。— 檢查方式：`docker run`／`docker exec` 的命令與輸出記入完成證據（依地雷 L-10 去敏，不貼記憶內文）。
   - 失敗路徑：serve 起不來、recall 回錯誤或空、`lastError` 不是 `null`，或向量庫出現排程 session 的列，都判定失敗。對照組：只把版本改成 2.0.0、不改 `loadExcludedNames()` 建出的映像，同樣步驟必須得到 `lastError` 非 `null`，證明這個檢查分得出修好與沒修好。
2. **AC-2**：`MEMORIA_RECALL_TOP_K` 設成超過 100（例如 200）時，送給 `/v1/recall` 的 `top_k` 是 100，並記一行警告；1～100 照原值送出；非正整數照舊用預設值 5。— 檢查方式：單元測試攔截送出的請求 body。
   - 失敗路徑：送出大於 100 的值、或 1～100 的值被改掉，測試失敗。實作前先以現行程式取得「送出 200」的紅燈。
3. **AC-3**：`excludedVectorNames()` 的單元測試改用 `node:sqlite` 的連線後通過；`loadExcludedNames()` 以 `node:sqlite` 唯讀開庫、設 busy timeout，執行時 stderr 沒有 SQLite 的 ExperimentalWarning。— 檢查方式：`npx tsx --test tests/docker/memoria-vector-ingest.test.ts`，以及在分支映像內直接執行 ingest 腳本時的 stderr。
   - 失敗路徑：仍引用 better-sqlite3、沒設 timeout，或 stderr 印出 ExperimentalWarning，判定失敗。
4. **AC-4**：`docs/configuration-reference.md` 與 `.env.example` 寫明 `MEMORIA_RECALL_TOP_K` 的範圍是 1～100、超過時夾到 100；`npm run build`、`npm run test`（核對 `# tests`，地雷 L-01）、`npm run lint` 都 exit 0。不宣稱正式部署已升級。— 檢查方式：grep 與三項命令的輸出。
   - 失敗路徑：任一命令非 0，或文件宣稱正式部署已是 2.0.0。

- **核准日期**: 2026-12-09
- **核准來源**: 規劃依據：使用者 2026-12-09 同意開 issue（「好可以」），並以 AskUserQuestion 回答 top_k「夾到 100」、交付「分支＋本機獨立審查」、實機驗證「隔離容器＋正式資料副本」（都是建議答案）。使用者同日對 AC-1～AC-4 草案（含 AC-2 的警告、AC-3 不印 ExperimentalWarning）回答「核准」。
- **核准 commit**: 119e34b

## 風險與首要驗證

- **最大風險**：2.0.0 映像接上正式資料後有地方壞掉，但只有在升級正式部署後才看得到：serve 用既有的 `sessions.db` 起不來、recall 結果異常，或向量 ingest 在唯讀 rootfs、非 root、0.5 CPU 的容器裡失敗。向量 ingest 失敗時聊天照常回覆，只有 status 檔看得出來。
- **風險等級與理由**：Medium。有一項重要未知（2.0.0 與我們的 entrypoint、向量腳本、正式資料的實際組合），失敗會讓語意召回停擺；但正式部署不在本次範圍，備份可還原，影響有限。
- **首要驗證**：先改 Dockerfile 版本與 `loadExcludedNames()`，建分支映像，以正式資料副本跑 AC-1 與對照組，之後才做 top_k 與文件。
- **選擇理由**：問題出在套件依賴、容器限制與既有資料的組合，單元測試只能證明函式本身；比對套件已排除介面變動，剩下的只能靠真實映像跑真實資料確認。
- **完成證據**：AC-1 修好組全部通過、對照組 `lastError` 非 `null` 的兩組輸出。

## 實作與驗證步驟

1. ✅ **AC-1：分支映像接正式資料副本（首要驗證）** — 產出：Dockerfile 改 2.0.0、`loadExcludedNames()` 改用 `node:sqlite`，建分支映像與對照組映像，跑 AC-1。相依：無。完成判準：修好組全部通過、對照組 `lastError` 非 `null`。
   - 方法（2026-12-09）：分支映像 `telenexus-memoria:issue33`；對照組映像用 main 版的 `memoria-vector-ingest.mjs`、同一份 2.0.0 Dockerfile 建出。以 `node:22-slim` 把 `runtelenexus_memoria_data` 唯讀掛載、`cp -a` 到兩個暫存 volume，`PRAGMA quick_check` 兩個庫都是 ok。容器套用 compose 的 memoria 設定：`--network none`、`--init`、`--read-only`、`--tmpfs /tmp`、`no-new-privileges`、`--cap-drop ALL`、`--cpus 0.5`、`--memory 4g`，向量相關 env 與 compose 預設相同，不發佈 port。查詢都在容器內以 `docker exec` 打 `127.0.0.1:3917`。驗完刪除容器、暫存 volume 與對照組映像，正式部署的 memoria 容器全程 healthy。
   - 修好組：`memoria --version` 是 `2.0.0`（Node v22.23.5），`/v1/health` 回 `ok: true`。啟動後第一輪向量工作（沒有新記憶，只跑清理）`lastError: null`。經 `/v1/remember` 寫入一筆合成記憶（scope `user:issue33test`）後，下一輪 `entities: 4`、`lastError: null`、`lastSuccessAt` 晚於寫入時間。向量庫 105 列，其中排程 session、記憶節點與決策 0 列（`sessions.db` 有 2,571 個排程 session、5,366 個排除名稱），合成記憶 2 列。`/v1/recall` 以 `mode: vector`、該 scope 查「藍鯨燈塔 維修」回 200、1 筆、`route_mode: hybrid_vector`，第一筆含查詢詞。
   - 對照組：第一輪 `phase: error`、`lastError: "embedding failed; cursor retained"`；在容器內直接執行 ingest 腳本，輸出 `[memoria-vector] ingest failed (MODULE_NOT_FOUND)`。
   - 附帶確認：同一個修好組對 `/v1/recall` 送 `top_k: 200` 回 400，AC-2 的上限確實需要。
2. ✅ **AC-3：ingest 單元測試改用 node:sqlite** — 產出：`tests/docker/memoria-vector-ingest.test.ts` 改用 `node:sqlite`；確認 stderr 沒有 ExperimentalWarning。相依：步驟 1。完成判準：測試通過，映像內執行 stderr 乾淨。
   - `excludedVectorNames()` 的測試改用 `node:sqlite` 的 `:memory:` 庫。新增 `loadExcludedNames` 測試：在子程序裡讀暫存的 `sessions.db`，結果正確、stderr 不含 `SQLite`、其他 ExperimentalWarning 照常輸出，`sessions.db` 不存在時失敗而不是建出空庫。`npx tsx --test tests/docker/memoria-vector-ingest.test.ts`：8 支全過。
   - 紅燈：換回 main 版的 ingest 腳本，新測試失敗（沒有匯出 `loadExcludedNames`）；把濾網那行拿掉，新測試也失敗（stderr 出現 SQLite 的警告）。兩次都已還原。
   - 映像內：修好組直接執行 ingest 腳本，stdout 是 `{"ok":true,...}`，stderr 0 位元組。
   - `loadSqlite()` 在函式裡才裝濾網、以 `process.getBuiltinModule` 載入，因為 `memoria-vector-recall.mjs` 也會 import 這個模組，不讓它多載入 `node:sqlite`。
3. ✅ **AC-2：top_k 夾到 100** — 產出：`src/core/memoria-recall.ts` 與 `tests/memoria-recall-top-k.test.ts`。相依：無。完成判準：先紅後綠。
   - 測試以本機 HTTP 伺服器攔截 `/v1/recall` 的 body：200、101 送出 100；1、37、100 照原值；未設、0、-3、abc 送 5。
   - 紅燈（修改前）：`expected: 100`、`actual: 200`，3 支中 1 支失敗。綠燈：3 支全過，log 有 `[MemoriaRecall] WARN recall_top_k_clamped configured=200 used=100`。
4. ✅ **AC-4 與交付檢查** — 產出：文件更新；`npm run build`、`npm run test`、`npm run lint`。相依：步驟 1～3。完成判準：三項命令 exit 0、`# tests` 與測試檔數相稱。
   - 文件：`docs/configuration-reference.md` 的 Memoria 召回一節新增 `MEMORIA_RECALL_TOP_K` 的範圍與夾值說明，檔首最後驗證日期加上本節；`.env.example` 加一行註解。沒有宣稱正式部署已升級。
   - 交付檢查：`npm run build` exit 0；`npm run lint` exit 0；`npm run test` exit 0，`# tests 1021`、`# pass 1021`，`tests/` 下 112 個測試檔（多 1 個）。改過的 `.mjs` 與測試檔以 prettier 格式化。
   - 影響分析：`gitnexus_impact` 對 `loadExcludedNames`、`getRecallTopK` 都是 LOW，呼叫者與 grep 一致（`main`；client constructor 與 `getMemoriaRecallClient`）。`detect_changes` 另外標了 `ingestEntities`、`integerOption`，只是行號位移，`git diff` 確認內容沒動。
   - 精煉：no-op。
   - 審查建議修正（review-4b40d77，2026-12-09，使用者選 N1、N2、N4）：
     - N1：`getMemoriaRecallClient()` 的 `initialized` log 改用 client 已算好的 `topK`，不再呼叫第二次 `getRecallTopK()`。新增子程序測試，在 `MEMORIA_RECALL_TOP_K=200` 時數 stderr 的 `recall_top_k_clamped`：修改前 `expected: 1`、`actual: 2`，修改後 1 行，`initialized` 的 log 是 `topK=100`。
     - N2：新增 `loadExcludedNames` 等鎖測試，另一個程序以 `BEGIN EXCLUSIVE` 持鎖約 1 秒，讀取要在放開後成功。把 `timeout` 改成 0 時這支失敗（`database is locked`），還原後通過。
     - N4：`docs/configuration-reference.md` 與 `.env.example` 的「不是正整數時用 5」改成「解析不出正整數時用 5」，並註明 `1.5` 會送 1。
     - 交付檢查重跑：`npm run build`、`npm run lint` exit 0；`npm run test` exit 0，`# tests 1023`、`# pass 1023`（多 2 支），`tests/` 下 112 個測試檔。

## Gate 豁免紀錄

- 不開 PR（2026-12-09，使用者選「分支＋本機獨立審查」）：在 `feat/issue-0033-memoria-2.0.0` 分支實作，由獨立 subagent 在本機審查 `main..HEAD`，PASS 後由使用者決定合併、發版與升級正式部署。

## Timeline

| 日期 | 異動 |
|------|------|
| 2026-12-09 | Memoria session 通知 2.0.0 已發布；比對兩版套件發現 `loadExcludedNames()` 會壞，回報 Memoria session 並更正它對 `LIBSQL_URL` 的前提 |
| 2026-12-09 | 建立 GitHub issue #33 與 issue 文件；top_k、交付方式、實機驗證照建議答案決定；AC-1～AC-4 核准 |
| 2026-12-09 | 本機獨立審查 review-4b40d77 判定 PASS（無 MUST FIX、無 SHOULD FIX，NICE TO HAVE 5 項待使用者決定） |
| 2026-12-09 | 使用者選修 N1（警告印兩次）、N2（busy timeout 測試）、N4（文件措辭），N3、N5 不處理；PASS 隨之失效，送增量覆審 |
| 2026-12-09 | 增量覆審 review-b85a0f9 判定 PASS（無 MUST FIX、SHOULD FIX、NICE TO HAVE），N1、N2、N4 確認修好 |

---
**建立日期**: 2026-12-09  
**分級**: Small — 一行版本、一個函式改連線方式、一處參數上限，其餘是測試與文件  
**風險**: Medium — 2.0.0 與 entrypoint、向量腳本、正式資料的組合未實測；正式部署不在範圍內，備份可還原\
**狀態**: 已完成
