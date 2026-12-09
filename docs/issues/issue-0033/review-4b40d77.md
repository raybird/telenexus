# 審查報告
- 範圍：完整交付範圍
- Reviewed BASE SHA：119e34b435a267699571b28a9e8b1ecd5cba820b
- Reviewed HEAD SHA：4b40d77ae430601fe17bb798080e68204c220858
- Reviewed patch-id：5ca17908e213597a03e98eb1aac009e96d3275a0
- 獨立 reviewer：Claude subagent（general-purpose），非實作者

審查日期：2026-12-09。TARGET 為 `main`（119e34b），BASE 為 merge-base。`git diff 119e34b 4b40d77` 共 8 個檔案，`git patch-id --stable` 與上列相同。第一次審查，不採增量。

## 問題與風險

- MUST FIX：無。
- SHOULD FIX：無。
- NICE TO HAVE：
  1. `src/core/memoria-recall.ts:109-114`、`src/core/memoria-recall.ts:442`：`getMemoriaRecallClient()` 建 singleton 時，constructor 與 `initialized` 那行 log 各呼叫一次 `getRecallTopK()`，所以設定超過 100 時，啟動會印兩行一樣的 `recall_top_k_clamped`（reviewer 以 `MEMORIA_RECALL_TOP_K=200` 實跑確認）。AC-2 寫的是「記一行警告」，這只是 log 雜訊，行為正確。建議 `initialized` 改記 client 已算好的 topK，或把結果存起來重用。
  2. `tests/docker/memoria-vector-ingest.test.ts:200`：沒有測試能抓到 busy timeout 被拿掉。reviewer 拿掉 `timeout: SESSIONS_DB_TIMEOUT_MS` 後，8 支測試仍全過。AC-3 的失敗路徑列了「沒設 timeout」，目前只能靠讀程式確認。reviewer 另外手動驗過：另一條連線持有 `BEGIN EXCLUSIVE` 1.5 秒，HEAD 版等了約 1230 ms 後讀取成功；沒有 timeout 的版本 0 ms 就丟出 `database is locked`。可以補一支持鎖的子程序測試，防止日後回歸。
  3. `docker/memoria-vector-ingest.mjs:44-57`：`loadSqlite()` 每呼叫一次就再包一層 `process.emitWarning`，濾網會一層層疊上去。目前每個程序只呼叫一次（ingest 的 `main()`），濾網本身也是冪等的，所以不影響行為。可以加一個「已安裝」旗標，只裝一次。
  4. `docs/configuration-reference.md:232`、`.env.example:137`：「不是正整數時用預設值 5」和 `parsePositiveInt()`（`Number.parseInt`）的實際行為不完全一樣：`"1.5"` 會送 1，`"12abc"` 會送 12。這些結果都落在 1～100 的整數內，不會造成 400，行為也和改版前相同。建議改寫成「解析不出正整數時用 5」。
  5. `Dockerfile:35`（不在本次 diff 內，改版前就存在）：主映像的註解寫「make/g++ 供 better-sqlite3 等原生 addon 編譯 (Memoria 需要)」。Memoria 早就移到獨立映像，2.0.0 起也不再有原生模組；README 已說明 make/g++ 保留是給 TeleNexus 自己的 better-sqlite3 用。建議之後順手把括號改掉，不必在這次處理。

## 已查核維度

- 驗收與證據：
  - 規格凍結：`git diff 119e34b 4b40d77 -- docs/issues/issue-0033/README.md` 只動了 `**核准 commit**`（`待提交` 改成 `119e34b`）、步驟清單的狀態與完成證據、`**狀態**`（改成 `待審查`）。AC-1～AC-4 與核准來源的文字沒有變動。119e34b 就是含已核准驗收條件的提交。
  - AC-1（實機）：README 步驟 1 記錄了修好組與對照組的方法與結果。對照組分得出修好與沒修好：依 `docker/memoria-entrypoint.mjs` 的 `tick()`，啟動後第一輪不論有沒有新記憶都會執行 ingest（`!maintained`），而 ingest 的 `main()` 先呼叫 `loadExcludedNames()` 才做其他事。因此沒修好的版本第一輪必定 `MODULE_NOT_FOUND`，`lastError` 非 `null`；修好組第一輪與寫入合成記憶後的一輪都是 `lastError: null`。「向量庫沒有排程列」這一項本來就成立（2.37.0 起已清掉），單看它分不出修好與沒修好；判別力來自 `lastError`，這點 AC 本身已經說明。被測版本：reviewer 以 `docker image save` 唯讀取出仍留在本機的 `telenexus-memoria:issue33`（沒有啟動任何容器）比對。`memoria-entrypoint.mjs`、`memoria-vector-recall.mjs` 與 HEAD 逐位元組相同；`memoria-vector-ingest.mjs` 只差 HEAD 第 49～51 行 prettier 的換行，語意相同。映像 history 顯示 `npm install -g @raybird.chen/memoria@2.0.0`、`NODE_VERSION=22.23.5`。README 記的是結果摘要，沒有逐字貼出命令輸出，但足以判定。
  - AC-2：reviewer 把 HEAD 的 `tests/memoria-recall-top-k.test.ts` 放到 119e34b 的副本上跑，得到 `expected: 100`、`actual: 200`、3 支中 1 支失敗，與 README 記錄的紅燈一致。HEAD 上 3 支全過。邊界 100、101、200、1、0、-3、`abc`、未設都有測試。
  - AC-3：reviewer 在 119e34b 副本上跑 HEAD 的 ingest 測試，新測試因 `loadExcludedNames is not a function` 失敗；只拿掉濾網那一行時，新測試因 stderr 出現 `ExperimentalWarning: SQLite` 失敗。兩個紅燈都可信。`excludedVectorNames()` 的測試改用 `node:sqlite` 的 `:memory:` 庫（這支在舊程式上也會過，因為函式本身與驅動無關，符合預期）。映像內 stderr 為 0 位元組的證據記在 README。
  - AC-4：reviewer 在 HEAD 重跑。`npm run build` exit 0；`npm run lint` exit 0；`npm run test` exit 0，輸出 `# tests 1021`、`# pass 1021`、`# fail 0`；`find tests -name '*.test.ts' | wc -l` 是 112。兩者相稱，L-01 不成立。文件已寫明範圍 1～100 與夾值，也沒有宣稱正式部署已升級。
- 相關失敗面：
  - 唯讀開啟不存在的 `sessions.db`：預期失敗、不建出空庫。`readOnly: true` 以 SQLITE_OPEN_READONLY 開檔，新測試的 `missing` 子程序斷言非 0 結束。判定已覆蓋。行為與舊版 better-sqlite3 的 `fileMustExist: true` 相同。
  - `memoria serve` 寫入中被鎖：預期等待最多 5 秒。`timeout: 5000` 與 Memoria 2.0.0 `skills/memoria-memory-sync/scripts/sqlite.mjs` 的 `BUSY_TIMEOUT_MS`、以及舊版 better-sqlite3 的預設值相同。測試沒有覆蓋，reviewer 手動驗證過（見 NICE TO HAVE 2）。判定行為正確。
  - 命名參數 `@scope` 與 `.all()` 回傳列：node:sqlite 預設允許 bare named parameter，`.all({ scope })` 回傳以欄名為鍵的物件。測試用真實 fixture 驗證，得到 `decision:e1`、`mem_node:n1`、`session:s1`。判定已覆蓋。
  - 警告濾網誤吞：只在 type 是 `ExperimentalWarning` 且訊息含 `SQLite` 時丟棄。測試確認其他 ExperimentalWarning 照常輸出。reviewer 另外確認 `DeprecationWarning: SQLite thing` 也照常輸出，連續呼叫 3 次後其他警告仍正常。判定沒有誤吞。
  - `memoria-vector-recall.mjs` import 本模組：它只 import `BUSY_TIMEOUT_SQL`、`createEmbedder`。濾網與 `node:sqlite` 只在呼叫 `loadExcludedNames()` 時才裝、才載入；reviewer 實測單純 import 時 stderr 是空的。判定不受影響。
  - top_k 邊界：100 照送、101 送 100、`"1.5"` 送 1、`""` 送 5、`"abc"` 送 5，都是 1～100 的整數，不會觸發 Memoria 2.0.0 的 `isValidTopK`（`TOP_K_MAX = 100`）而回 400。`options.topK` 只有測試會明確傳入，正式路徑一律經過 `getRecallTopK()`。判定已覆蓋。
  - Node 版本：`docker/memoria.Dockerfile` 的 base 是 `node:22-slim`，目前是 22.23.5，高於 Memoria 的 engines `>=22.16`；`process.getBuiltinModule` 需要 22.3 以上。註解已提醒換 base tag 時要維持 22.16 以上。判定可接受。
  - 其他還依賴 Memoria 套件內 better-sqlite3 或 1.36.1 才有東西的地方：`docker/` 下三支腳本只用 `skills/memoria-vector/{deps,embed}.mjs`（兩版相同）與 `skills/memoria-memory-sync/scripts/build-mcp-bridge-payload.mjs`（CLI 參數不變，改用同目錄的 `sqlite.mjs`）。repo 裡其餘的 better-sqlite3（`package.json`、`scripts/backfill-summary-metadata.ts`、`scripts/seed-sar-anchors.mjs`、`docs/configuration-reference.md:286`）都是 TeleNexus 自己的 `/app/node_modules`，與 Memoria 映像無關。`src/core/memoria-recall-query.ts` 從 1.36.1 複製來的 `tokenizeQuery`：reviewer 比對兩版 dist，函式本體、`expandCjkRuns` 與 `TOKEN_SPLIT_PATTERN` 等常數都相同，不需要同步。TeleNexus 呼叫的 `/v1/health`、`/v1/remember`、`/v1/recall`、`/v1/recall/:id/outcome` 在 2.0.0 都還在；1.37～2.0.0 的 CHANGELOG 對這些端點只有 top_k 上限這一項破壞性變更。memoria-ui 用同一個映像（`memoria serve --ui`），不受影響。
- 需求、架構、安全、品質（含跨 Task 重複與過度設計）：
  - 修改範圍與 README「涉及檔案」一致，沒有超出範圍的變更。
  - 夾值用 `logger.warn` 而不是 `recordRuntimeIssue`：這是設定修正，不是錯誤，也符合 AC-2 核准的「警告」。
  - 常青文件：環境變數的行為改變了，依 project.md 的常青文件表已更新 `docs/configuration-reference.md`（含檔首最後驗證日期）與 `.env.example`，`ai-config.example.yaml` 與此無關。映像版本升級屬於發版內容，`CHANGELOG.md` 由發版流程補上；`docs/installation.md` 在正式部署升級時才需要（不在本次範圍）。沒有缺漏。
  - 重複：`loadSqlite()` 約 12 行，複製自 Memoria 2.0.0 的 `sqlite.mjs`，而不是從套件路徑 import。改用 import 可以少一份複本，但要改成 async 動態載入，還會依賴套件內部腳本的匯出介面；測試環境也沒有安裝這個套件，要另外注入。註解已標明來源，兩者取捨相當，不列為問題。
  - 沒有過度設計。
  - L-10：diff 與 README 搜尋不到家目錄路徑、使用者 ID、token 或完整容器 ID。README 只出現 volume 名稱 `runtelenexus_memoria_data` 與合成 scope `user:issue33test`，沒有記憶內文。
- 豁免、待確認與限制：
  - Gate 豁免：不開 PR，改由分支加本機獨立審查（使用者 2026-12-09 選定），已記在 README。
  - 限制：AC-1 的實機結果沿用實作者的紀錄。依指示，reviewer 沒有重跑容器，也沒有碰正式部署（`runtelenexus-*` 容器與 volume）；只以唯讀方式匯出分支映像比對檔案內容。
  - 協調者在保存本報告的提交，依 review-evidence.md 在 README `## 概述` 之後新增 `## 現況`，並寫入 `**現行 review**`。

## 流程判定
PASS

PASS 只適用於上列 Reviewed HEAD SHA；之後提交 README 記帳區段與本報告以外的檔案會讓它失效，提交前先告知使用者（review-evidence.md「審查之後的提交」）。
