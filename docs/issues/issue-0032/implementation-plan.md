# Issue 0032 Implementation Plan

## 設計方案

方案選型與實測見 [technical-analysis.md](./technical-analysis.md)；風險與首要驗證的唯一來源見 [README](./README.md#風險與首要驗證)。

### 內建技能改以 symlink 接上 `/app/skills`

規則表見 technical-analysis 決定 1 方案 D；本節只寫落點。

- **`scripts/sync-skills.mjs`**：
  - 刪掉複製新技能的迴圈與 web-reading 的換新流程；`agent-browser` 的專用退役併入通用退役。
  - 登記表：每個內建技能（含已退役的 `agent-browser`、`tao-of-opencode`）列出已出貨版本的 manifest，版本清單見 technical-analysis。既有的 `retired-agent-browser.json`、`retired-web-reading.json` 原樣保留並登記；新 manifest 放在 `scripts/` 底下的同一個目錄。另列退役名稱清單（`agent-browser`、`tao-of-opencode`），這些名稱不建 link。
  - 退役（每個目標、每個登記的技能各一次）：原處是實體目錄、與任一已出貨版本相同、沒有 symlink、備份不存在 → 改名到 `retired-skills/{name}-{id}`；警告前重看一次原處，另一個服務已搬走時安靜結束（沿用 issue 0026 的判斷）。
  - 建 link（只對第一個目標）：`/app/skills` 底下每個含 SKILL.md、不在退役名稱清單的目錄，依規則表建 `fs.symlinkSync(絕對路徑, 目標)`；`EEXIST` 時重新檢查，link 正確就安靜結束。
  - 清斷 link（只對第一個目標）：`readlink` 落在 `BUILTIN_SKILLS_DIR` 內、目標不存在的 link 刪除。
  - 單一技能拋錯只警告那個技能，其他照常。
  - `.web-reading-new-*` 過期暫存的清理保留。
  - 索引：`generateOpencodeAgentsMd()`、`generateSkillsSummaryMd()` 不再用 `entry.isDirectory()` 篩，改成跟著 link 判斷（斷 link 略過）。說明文件路徑維持 `.opencode/skills/{name}/SKILL.md`。
- **`OPENCODE_SKILLS_DIRS`** 不改：第一個目標建 link，其餘目標只做退役。全域層的舊副本優先順序最低、不影響載入，退役只是清理。
- **manifest 產生**：用可重跑的方式從 git 產生（`git ls-tree -r` 加 `git show {commit}:{path} | sha256sum`）。寫成腳本時放 `scripts/` 並登記在 CLAUDE.md 的 Common Commands。

### bot 指引檔獨立

- 根目錄 `AGENTS.md` 裡給 bot 的內容（gitnexus 區塊與 tao 區塊以外的部分）移到新路徑（候選 `bot/AGENTS.md`），memory 命令改用 `telenexus-memory`。
- 根目錄 `AGENTS.md` 改成給開發 agent：保留 GitNexus 區塊，移除 tao 區塊，其餘內容由實作時依 `CLAUDE.md` 決定（不重複 CLAUDE.md 的內容）。
- 兩份 compose 的 `./AGENTS.md:/app/workspace/AGENTS.md:ro` 改成新路徑；`release.yml` 的 `cp AGENTS.md` 改成複製新路徑（保持相同相對路徑）；`install.sh` 的衝突清單與提示文字改成新路徑。
- `docs/agents/project.md`「產品內容與開發工具的分界」與 `CLAUDE.md` 的對應說明改成新路徑。

### 安裝器：`skills/` 整個換掉

`install.sh` 解壓前，若是 `--upgrade` 且 `skills/` 存在，先移除舊的 `skills/`；解壓失敗時已經沒有舊目錄，但 `skills/` 屬於 release 擁有，重跑升級即可回復，這點寫進 `docs/installation.md`。

### 技能內容與包裝命令

- `bmad-astrology-expert`：清空後複製 Crape-Myrtle v4.1.0 的 `bmad-astrology-expert`，排除 `tests/`；上游 README 的目錄樹列了 `tests/`，保持上游原樣。
- `create-ts-cli`：複製 ts-cli-skill `52d1886` 的 `skills/create-ts-cli/`，原樣。
- `tao-of-opencode`：刪除整個目錄。
- `memory/SKILL.md`、`scheduler/SKILL.md`：所有命令改成包裝命令；子命令以 `src/tools/*-cli.ts` 的 commander 定義為準；Moltbot 改成 TeleNexus。
- 包裝命令：

  ```sh
  #!/bin/sh
  # telenexus-memory：bot 在任何 cwd 都能呼叫記憶 CLI（issue 0032）
  cd "${APP_PROJECT_DIR:-/app}" || exit 1
  exec node dist/tools/memory-cli.js "$@"
  ```

  `telenexus-scheduler` 同形。Dockerfile 的 production stage 在 `telenexus-moli-fetch` 旁邊 `COPY` 到 `/usr/local/bin/`。

### 使用方式對照

| 情境 | 變更前 | 變更後 |
|---|---|---|
| 維護者改內建技能 | 改 `skills/` 後還得登記 manifest 才會進到既有部署 | 改 `skills/`，發版後隨 bundle 經由 link 生效；改版時把新內容登記成已出貨版本 |
| 使用者客製內建技能 | 改專案層的副本 | 把專案層的 link 換成實體目錄再改；同步保留它並印「取代了內建版本」的警告 |
| bot 查記憶 | `node dist/tools/memory-cli.js search "…"`（失敗） | `telenexus-memory search "…"` |
| 維護者在主機上 `docker compose exec` | 不變 | 不變 |

## Phase 與 Task（唯一任務來源）

Phase 內的 Task 由 decompose 細化。依 README 的風險策略，Phase 1 的外部行為守門與移轉紅燈先於所有實作。

### Phase 1 — 守門與紅燈
- opencode 行為測試：分支映像上以暫存目錄重現 technical-analysis 的實測（專案層的 symlink 指向唯讀目錄會載入、斷 link 被略過、專案層優先於全域），寫成可重跑的測試或腳本；把 link 改成指向不存在的位置時失敗。
- 移轉 fixture：照正式部署 workspace 技能目錄與部署 `skills/` 的樣態合成（未改過的舊副本、改名的客製技能、symlink、自建技能、bundle 已移除的目錄），內容取自本 repo 的歷史版本或測試自造，不提交部署的實際內容。為 SCN-002、SCN-003、SCN-004 寫好測試並在現行程式上取得紅燈。部署的真實複本只在 Phase 5 的本機驗證使用。
- 驗收編號：SCN-001（支援）、SCN-002、SCN-003、SCN-004
- 狀態：📝 待實作

### Phase 2 — 載入與移轉
- `sync-skills.mjs` 改成退役舊副本、建 link、清斷 link、索引跟著 link 讀；manifest 產生（SCN-001～SCN-004）。
- 既有的 `tests/skill-web-reading-upgrade.test.ts`、`tests/skill-browser-migration.test.ts` 依新行為改寫：web-reading 的升級案例改成「退役後建 link」，競態、symlink、備份碰撞的案例保留語意。改寫理由是核准行為已變更（TBD-3），每支被改的測試在 Task 證據裡列出原斷言與新斷言。
- 驗收編號：SCN-001～SCN-004
- 狀態：📝 待實作

### Phase 3 — 技能內容與包裝命令
- bmad v4.1.0、create-ts-cli、刪除 tao、memory／scheduler 文件（SCN-005 文件部分、SCN-006 內容、SCN-010 內容）。
- 包裝命令、Dockerfile、`tests/docker/` 靜態守門（SCN-005）。
- 驗收編號：SCN-005、SCN-006、SCN-010
- 狀態：📝 待實作

### Phase 4 — bot 指引檔與安裝器
- bot 指引檔獨立、compose 兩份、`release.yml`、`install.sh`（SCN-007、SCN-008）；升級時換掉 `skills/`（SCN-009）。
- `scripts/test-installer-upgrade.sh` 補上：從舊版 bundle 升級後有 bot 指引檔、掛載來源存在、`skills/` 與新 bundle 相同、使用者狀態不變。
- 驗收編號：SCN-007、SCN-008、SCN-009
- 狀態：📝 待實作

### Phase 5 — 實地驗證、常青文件與交付檢查
- 分支映像，`--network none`、假的 `TELEGRAM_TOKEN`、資料與 workspace 指到暫存目錄，不碰正式部署：
  1. 以正式部署目錄的複本（只取 `skills/`、`workspace/.opencode/skills`、compose 與 bundle 檔，不含 `.env`、`data/`）模擬 `install.sh --upgrade` 後啟動同步，`opencode debug skill`（cwd 為 `/app/workspace`）的清單與預期完全相同。對照組：同一份複本在 v2.41.0 映像上的清單（21 個，含 tao 與 superpowers），證明判準分得出差異。
  2. cwd 為 `/app/workspace`，執行 `telenexus-memory stats`、`telenexus-scheduler list`，exit 0。
  3. 在 `/app/skills/bmad-astrology-expert` 執行 `node scripts/generate_chart.js --year 1980 --month 12 --day 28 --hour 午 --gender male | node scripts/render_chart_grid.js`，exit 0、輸出方盤。
- 常青文件：`docs/installation.md`（技能位置、退役與客製警告、`skills/` 整個換掉）、`docs/runtime-boundary-and-security.md`（builtin skills 段落）、`CLAUDE.md`（Configuration、Key Modules、產品內容分界）、`docs/agents/project.md`。
- 交付檢查：`npm run build`、`npm run test`（核對 `# tests` 與測試檔數，L-01）、`npm run lint`、`npm run test:installer` 都 exit 0。
- 驗收編號：全部
- 狀態：📝 待實作

## 測試策略

| 驗收 | 層級 | 方式 |
|---|---|---|
| SCN-001 | 整合 + 映像實跑 | fixture 測試檢查 link 的建立、冪等、並行與斷 link 清理（期望的 link 目標寫字面值）；Phase 1 的 opencode 行為測試；Phase 5 第 1 項 |
| SCN-002～SCN-004 | 整合（真實檔案系統、子程序執行 `sync-skills.mjs`） | fixture 測試；外迴圈與內迴圈同層，單迴圈合併：退役與建 link 沒有獨立於檔案系統的邏輯層。Phase 5 第 1 項以部署複本補一次觀測 |
| SCN-005 | 靜態守門 + 映像實跑 | `tests/docker/`；Phase 5 第 2 項 |
| SCN-006、SCN-010 | 靜態比對 + 映像實跑 | `diff -r`；Phase 5 第 1、3 項 |
| SCN-007 | 靜態 | `grep` |
| SCN-008、SCN-009 | 安裝器測試 + compose 靜態測試 | `npm run test:installer`；`compose-parity` 與掛載來源存在的檢查；`gitnexus analyze` 後 `git status` 只列根目錄兩檔 |

Phase 5 第 1 項是觀測式驗收。反向自檢：移轉沒生效時，專案層的舊副本仍在、清單會列出 tao 與 superpowers；link 沒建起來時，新加的 `create-ts-cli` 不會出現。對照組確認判準分得出差異。

## 檢查清單

- [ ] opencode 行為測試在分支映像通過
- [ ] 既有兩個測試檔的每處改寫都有原斷言、新斷言與理由
- [ ] 部署端客製技能（`kb-retriever` 等）在實地驗證中原封不動
- [ ] `_wife_chart.js` 不在 `skills/`，也不在任何會被載入的位置（退到 `retired-skills/` 備份裡是預期結果）
- [ ] 證據檔已去敏（本機絕對路徑、Telegram ID、token、完整容器 ID），fixture 不含部署的私人內容
- [ ] 常青文件已更新，不宣稱正式部署已套用
