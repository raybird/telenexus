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

依 README 的風險策略（Medium，首要驗證為 opencode 行為守門與移轉紅燈），Phase 1 先於所有實作。新內容的 manifest（Task 3.4）要等內容定案後才產生，所以排在 Phase 3 末尾。

| Scenario／交付 | 責任 Task | 支援 |
|---|---|---|
| SCN-001 | 2.2 | 1.1、1.3、5.1 |
| SCN-002 | 2.1 | 1.2、1.3、5.1 |
| SCN-003 | 2.2 | 1.3、2.1、5.1 |
| SCN-004 | 2.3 | 1.3 |
| SCN-005 | 3.3 | 3.2、4.1、5.1 |
| SCN-006 | 3.1 | 5.1 |
| SCN-007 | 4.1 | — |
| SCN-008 | 4.2 | 4.1 |
| SCN-009 | 4.3 | 5.1 |
| SCN-010 | 3.1 | 5.1 |
| 風險證據（opencode 行為、部署複本實地驗證） | 1.1、5.1 | — |
| 常青文件與交付檢查 | 5.2 | — |

### Phase 1 — 守門與紅燈

#### Task 1.1 — opencode 技能載入行為的守門
- 產出與範圍：一個可重跑的檢查（腳本或測試，放 `scripts/` 或 `tests/docker/`，由實作決定），在指定映像上以暫存目錄驗證：專案層的 symlink 指向唯讀目錄會被 `opencode debug skill` 載入、指向不存在位置的 link 被略過且 exit 0、同名時專案層優先於全域層。不改產品程式。
- 相依：無
- 驗收編號：SCN-001（支援）、風險證據
- 完成判準：以 v2.41.0 映像執行通過（opencode 版本與分支映像相同）；把 link 改成指向不存在的位置時，檢查失敗並指出缺少的技能。命令與輸出記入證據。
- 驗證：本 Task 本身是對外部行為的觀測式守門。反向自檢：opencode 不再跟隨 symlink 時，被 link 的技能不會出現在清單，檢查會紅。
- 狀態：✅ 已完成（2026-12-02）
- 證據：
  - 產出：`scripts/check-opencode-skill-loading.sh <映像>`。暫存目錄造出三種情況，`--network none`、以目前 UID 執行，容器內只輸出「名稱、描述、位置」三欄（不經 pipe 傳整份 JSON，L-11）。不改產品程式。
  - 綠燈：`bash scripts/check-opencode-skill-loading.sh ghcr.io/raybird/telenexus:v2.41.0` exit 0，三項都是 ✓（symlink 指向唯讀目錄時載入、斷 link 被略過且 opencode exit 0、同名時專案層優先於全域層）。v2.41.0 與本分支的 Dockerfile 都釘 `opencode-ai@1.18.34`。
  - 反向自檢 1（判準確實分得出失敗）：暫時把 `linked-skill` 的 link 改成指向 `/builtin/not-there`，exit 1，`✗ 專案層 symlink 指向唯讀目錄時載入（linked-skill）`，並列出實際載入的技能（沒有 linked-skill）。
  - 反向自檢 2：暫時拿掉專案層的 `shadowed-skill`，exit 1，`✗ 同名時專案層優先於全域層`，清單顯示它改由 `/h/.config/opencode/skills/` 載入。兩次修改都已還原（`cmp` 與原檔相同）。
  - 單迴圈理由：本 Task 只觀測外部工具的行為，沒有本 repo 的程式邏輯可另做單元層。
  - 重構：腳本只有一個檢查流程，code-simplify 檢查後沒有實質改善（no-op）。`bash -n` 通過；本機沒有 shellcheck。
  - 不在 `npm run test` 內：需要 Docker 與映像，Task 5.1 會在分支映像再跑一次；Task 5.2 在 CLAUDE.md 的 Common Commands 登記。

#### Task 1.2 — 歷來版本的 manifest
- 產出與範圍：從 git 為 technical-analysis 決定 1 列出的每個技能、每個歷史版本產生 manifest（同 `retired-*.json` 的形狀），放 `scripts/` 底下的同一個目錄；既有的兩個 JSON 不動。產生方式可重跑（腳本或記入證據的命令）。
- 相依：無
- 驗收編號：SCN-002（支援）
- 完成判準：每份 manifest 的檔案雜湊與 `git show {commit}:{path} | sha256sum` 一致（抽查方式記入證據）；內容相同的版本只留一份；`agent-browser` 的 `718cc8b` 與既有 `04f5f2d` manifest 比對後決定是否另登記，結果記入證據。
- 驗證：資料產出，無可執行行為；以抽查比對作為等價證據。
- 狀態：✅ 已完成（2026-12-02）
- 證據：
  - 產出：`scripts/build-skill-manifests.mjs`（`--check` 只比對不寫檔）與 `scripts/builtin-skill-manifests/{name}.json`（8 個技能，共 44 KB）。技能清單取自 git 歷史裡出現過的 `skills/*/`；每個版本以 `git ls-tree -r -t` 列檔、`git cat-file blob` 算 SHA-256；同內容只留最早的版本；遇到 symlink 或子模組拋錯。既有的兩個 `retired-*.json` 不動。
  - 產生結果：`agent-browser` 04f5f2d；`bmad-astrology-expert` a0e3bd3；`memory` f07deef；`rag-skill` 7e60af6、b953477；`scheduler` f07deef、0cb3ffe、b556791；`skill-creator` aac9704；`tao-of-opencode` 4da6406；`web-reading` 718cc8b、f26c5a2、859331a。`node scripts/build-skill-manifests.mjs --check` exit 0。
  - 獨立抽查（`git show {commit}:{path} | sha256sum`，不走腳本的取檔路徑）：`b556791` scheduler/SKILL.md、`a0e3bd3` bmad/scripts/cubshuang-engine.js、`4da6406` tao/references/superpowers/brainstorming/scripts/server.cjs、`7e60af6` rag-skill/SKILL.md，四項都相同。
  - 與既有 manifest 比對：`agent-browser` 04f5f2d 的檔案集合、雜湊、目錄與 `retired-agent-browser.json` 相同（只有鍵的順序不同）；`718cc8b` 是刪除它的提交，沒有內容，不另登記。`web-reading` 718cc8b 與 `retired-web-reading.json` 相同。
  - 以正式部署唯讀比對（預覽 Task 5.1）：workspace 的 bmad、memory、scheduler、skill-creator、tao、web-reading 各自相同於某個版本；`rag-skill` 相同於 `7e60af6`（技能名稱是當時的 `kb-retriever`，不是部署端客製，已更正 README）；部署 `skills/` 的 8 個目錄（含殘留的 agent-browser、tao）也都相同於某個版本；`skill-linker`、`stock-analysis` 不是內建技能。
  - 重構：code-simplify 檢查後沒有實質改善（no-op）。

#### Task 1.3 — 移轉 fixture 與紅燈
- 產出與範圍：`tests/` 下新的同步測試（標 SCN-001～SCN-004），以暫存目錄合成部署樣態：未改過的舊副本（取自 repo 歷史版本）、改過的同名目錄、指向別處的 link、目錄內含 symlink、bot 自建技能、部署 `skills/` 殘留的 `tao-of-opencode`／`agent-browser`、指向內建目錄但目標已不存在的 link、retired-skills 已有同名備份。子程序執行 `scripts/sync-skills.mjs`。不提交正式部署的實際內容。
- 相依：Task 1.2
- 驗收編號：SCN-001～SCN-004（支援）
- 完成判準：在現行 `sync-skills.mjs` 上執行，退役、建 link、清斷 link、索引列出 link 技能的案例失敗，失敗原因是目標行為缺失（不是語法或缺檔）；本來就成立的案例（例如客製目錄不被覆蓋）記下為何已綠。
- 驗證：外迴圈與內迴圈同層，單迴圈合併（理由見測試策略）。期望的 link 目標與備份目錄名寫字面值，不在測試裡用同一段程式重算。
- 狀態：✅ 已完成（2026-12-02）
- 證據：
  - 產出：`tests/skill-builtin-links.test.ts`（12 支，標 SCN-001～SCN-004）。以 `BUILTIN_SKILL_MANIFESTS_DIR` 提供測試自己的 manifest（技能 alpha 一個舊版、已退役的 ghost），檔案雜湊是 `sha256sum` 另外算出的字面值；期望的 link 目標與備份目錄名（`alpha-a1a1a1a`、`ghost-g1g1g1g`）都寫字面值。不含正式部署的內容。
  - 為支援退役名稱，`scripts/build-skill-manifests.mjs` 多輸出 `retired`（HEAD 的 `skills/` 已沒有該技能），重新產生後只有 `agent-browser` 是 `true`。
  - 紅燈：`npx tsx --test tests/skill-builtin-links.test.ts` exit 1，`# tests 12`、`# pass 1`、`# fail 11`。失敗原因都是目標行為缺失：專案層沒有 link（現行程式複製實體目錄）、斷 link 沒刪、舊副本沒退役、退役名稱照樣被複製、客製項目沒有「取代了內建版本」的警告、索引漏了 symlink 接上的 `memoria-memory-sync`。
  - 本來就綠的 1 支：「與內建技能不同名的技能不受影響」，現行程式只補缺少的目錄、不碰其他項目，所以已成立；保留作為改寫後的回歸網。

### Phase 2 — 載入與移轉

#### Task 2.1 — 通用的舊副本退役
- 產出與範圍：`scripts/sync-skills.mjs` 的登記表與退役流程，取代 `retireBuiltinBrowser()`；刪掉複製迴圈與 `upgradeBuiltinWebReading()`；`.web-reading-new-*` 過期暫存清理保留。改寫 `tests/skill-web-reading-upgrade.test.ts`、`tests/skill-browser-migration.test.ts` 中因 TBD-3／TBD-6 而改變的斷言，競態、symlink、備份碰撞的語意保留。
- 相依：Task 1.2、Task 1.3
- 驗收編號：SCN-002（責任）、SCN-003（支援）
- 完成判準：Task 1.3 的退役案例轉綠；兩個既有測試檔的每處改寫在證據列出原斷言、新斷言與理由，未受影響的案例原樣通過；變異檢查至少包括「拿掉 symlink 檢查」「備份已存在仍搬移」「不認第二個歷史版本」，各有測試失敗。
- 驗證：沿用 Task 1.3 的紅燈；既有測試作回歸網。
- 狀態：✅ 已完成（2026-12-02）
- 證據：
  - 產出：`scripts/sync-skills.mjs` 改寫。刪掉複製迴圈、`retireBuiltinBrowser()`、`upgradeBuiltinWebReading()`；新增 `loadRegistry()`（讀 `scripts/builtin-skill-manifests/`，測試可用 `BUILTIN_SKILL_MANIFESTS_DIR` 覆寫）、`classify()`、`handleSkill()`。退役只做一次改名；與目前版本相同但未登記的實體副本以 `{name}-current` 備份。`.web-reading-new-*` 過期暫存清理保留。GitNexus impact：`syncBuiltinSkills` 上游只有檔案本身（LOW），`git grep` 確認沒有其他模組 import。
  - 與計畫的差異：既有 `retired-agent-browser.json`、`retired-web-reading.json` 保留但不再由同步讀取，產生的 manifest 已涵蓋相同內容（Task 1.2 比對）；`tests/web-reading-skill.test.ts` 仍讀 `retired-web-reading.json`。
  - 紅轉綠：Task 1.3 的退役案例轉綠，`npx tsx --test tests/skill-builtin-links.test.ts` 最終 `# tests 13`、`# pass 13`。
  - 既有測試的改寫（TBD-3／TBD-6 改變了核准行為；未列出的案例原樣通過：agent-browser 的完全相符、7 種客製、2 種祖先 symlink、並行；web-reading 的 3 種客製、指向舊版的 symlink、備份已存在、來源目錄不存在、2 支暫存清理）：
    - `skill-browser-migration`「新安裝」：原斷言兩個目標都有 `web-reading/SKILL.md`；新斷言專案層是指向來源的 link、全域層沒有。理由：不再複製。
    - `skill-web-reading-upgrade`「沒有 web-reading」：原為兩個目標都複製新版；新為專案層建 link、全域層不放。理由同上。
    - 「與已出貨舊版相同」：原為兩個目標換成新版、舊版備份；新為兩個目標的舊版都備份、專案層換成 link、全域層不放。
    - 「已經是新版」：原為不變、不建備份；新為不警告、備份成 `web-reading-current`、專案層換成 link。理由：實體副本會擋住 link，與目前版本相同代表沒有客製內容。
    - 「同時同步」：原斷言兩個目標都是新版；新斷言專案層是 link、全域層沒有，備份照舊各一份。
    - 「S1 來源沒有 web-reading」：原斷言兩個目標都複製了 scheduler；新斷言專案層的 scheduler 是 link；`未升級` 字樣的檢查改成輸出不提 web-reading。
    - 「S1 備份失敗」：訊息由 `web-reading 未升級，保留原本的版本` 改為 `web-reading 未處理，保留原本的版本`；scheduler 改成檢查 link。
    - 兩支 S-C（新版寫到一半失敗、換上新版時失敗）：驗的是複製新版的回滾，這段行為已不存在，刪除；改成一支「改名到備份時失敗（EIO）：舊版留在原處、不建 link，下次啟動照常退役」，保留失敗隔離的語意。
    - 三支 AC-1 競態：另一個服務的訊息由 `Upgraded builtin web-reading` 改為 `Retired builtin web-reading`，結果改成檢查 link 與備份；誤報樣式多加 `取代`、`未處理`。「檢查備份之前」那支的掛勾點由 `lstatSync` 改為 `existsSync`（實作改用 existsSync 檢查備份），交錯時機不變。
  - 變異檢查（各自還原，`cmp` 確認）：拿掉目錄內 symlink 檢查 → 2 支失敗；備份已存在仍搬移 → 5 支失敗；只認第一個歷史版本 → 2 支失敗（為此在 fixture 補了更早的版本 `a0a0a0a`，原本只有一個版本抓不到）。
  - 重構：退役判斷原有 `!retired` 與「退役技能沒有目前版本」兩道重複的防線，單獨拿掉任一道都測不出來；拿掉前者後，變異「退役名稱也算目前版本」讓 5 支失敗。`backup` 改名 `backupPrefix`。

#### Task 2.2 — 專案層建 link 與清斷 link
- 產出與範圍：依 technical-analysis 決定 1 方案 D 的規則表，在第一個目標建 link、保留客製項目並警告、清掉指向內建目錄的斷 link；退役名稱不建 link；`EEXIST` 的並行處理。
- 相依：Task 2.1
- 驗收編號：SCN-001（責任）、SCN-003（責任）
- 完成判準：Task 1.3 的建 link、客製保留、斷 link、退役名稱案例轉綠；兩個子程序同時執行同步時沒有警告、結果一致；變異檢查至少包括「覆蓋客製目錄」「刪掉指向別處的斷 link」「為退役名稱建 link」，各有測試失敗。
- 驗證：沿用 Task 1.3 的紅燈。
- 狀態：✅ 已完成（2026-12-02）
- 證據：
  - 產出：`handleSkill()` 的建 link 與保留警告、`createBuiltinLink()`（`EEXIST` 時安靜結束）、`removeDanglingBuiltinLinks()`。警告文字：專案層寫「它取代了內建版本；請人工比對 {內建路徑}」；全域層的客製副本被專案層的 link 蓋過，寫「專案層的內建版本優先」，不寫「取代」（SCN-003 的「取代了內建版本」只對專案層成立）；已退役技能沿用 issue 0010 的「無法自動遷移」與「舊瀏覽器後端不可用」。
  - 紅轉綠：Task 1.3 的建 link、斷 link、5 種客製保留、退役名稱案例轉綠。
  - 並行缺陷：改寫後的並行測試 15 次有 3 次失敗：A 搬走副本時，B 掃描到一半遇到 ENOENT，被當成錯誤印出「alpha 未處理」。舊程式有處理，改寫時漏掉；`classify()` 補上掃描途中 ENOENT 視為不存在。補一支確定性的測試「掃描途中另一個服務已把副本搬到備份、還沒建 link」（以 `--import` 掛勾在 B 列完目錄後搬走副本）：拿掉修正時失敗（輸出 `alpha 未處理…ENOENT`），加回後通過；三個測試檔的並行案例連跑 40 次全部通過。
  - 變異檢查：覆蓋客製目錄 → 多支失敗（agent-browser 5 種客製與 alpha 的客製案例）；刪掉指向別處的斷 link → 1 支失敗。

#### Task 2.3 — 技能索引跟著 link 讀
- 產出與範圍：`generateOpencodeAgentsMd()`、`generateSkillsSummaryMd()` 跟著 symlink 判斷、略過斷 link。
- 相依：Task 2.2
- 驗收編號：SCN-004（責任）
- 完成判準：Task 1.3 的索引案例轉綠（link 技能與 `memoria-memory-sync` 這類外部 link 都列出，tao、agent-browser、superpowers 不出現）。
- 驗證：沿用 Task 1.3 的紅燈。
- 狀態：✅ 已完成（2026-12-02）
- 證據：
  - 產出：`listPrimarySkills()` 接受目錄與 symlink（以 `SKILL.md` 是否讀得到判斷，斷 link 略過），`generateOpencodeAgentsMd()`、`generateSkillsSummaryMd()` 共用。
  - 紅轉綠：Task 1.3 的索引案例（原本漏了 symlink 接上的 `memoria-memory-sync`）轉綠；已退役的 ghost 與斷 link 不出現。
  - 交付前檢查：`npm run test` exit 0，`# tests 997`、`# pass 997`、`# fail 0`，測試檔 108 個（`find tests -name '*.test.ts'`），新增 1 個檔。

### Phase 3 — 技能內容與包裝命令

#### Task 3.1 — 技能內容：bmad v4.1.0、create-ts-cli、刪除 tao
- 產出與範圍：`skills/bmad-astrology-expert/` 換成 Crape-Myrtle v4.1.0（排除 `tests/`）；新增 `skills/create-ts-cli/`（ts-cli-skill `52d1886` 原樣）；刪除 `skills/tao-of-opencode/`。
- 相依：Task 1.2（舊版 manifest 須以改動前的內容產生）
- 驗收編號：SCN-006（責任）、SCN-010（責任）
- 完成判準：`diff -r --exclude=tests {Crape-Myrtle}/bmad-astrology-expert skills/bmad-astrology-expert` 與 `diff -r {ts-cli-skill 52d1886}/skills/create-ts-cli skills/create-ts-cli` 沒有輸出；`skills/` 底下沒有 `_wife_chart.js`、`tao-of-opencode`。映像內實跑屬 Task 5.1。
- 驗證：內容搬移，無程式行為；以上述靜態比對作為等價證據。
- 狀態：✅ 已完成（2026-12-02）
- 證據：
  - 來源：Crape-Myrtle 在 tag `v4.1.0`（`098fb96`，工作樹乾淨，磁碟檔案與 `git ls-files` 相同），ts-cli-skill `52d1886`；兩者都以 `git ls-files` 複製，不帶未追蹤檔。
  - 靜態比對：`diff -r --exclude=tests {Crape-Myrtle}/bmad-astrology-expert skills/bmad-astrology-expert`、`diff -r {ts-cli-skill}/skills/create-ts-cli skills/create-ts-cli` 都沒有輸出；`find skills -name _wife_chart.js -o -name tao-of-opencode` 0 筆。檔案權限與上游相同（`generate_chart.js` 100644、`resources/cli` 100755）。
  - 公開 repo 檢查：Crape-Myrtle 是私有 repo，bmad 舊版已在本 repo 公開，使用者要求更新到最新版。掃描新內容（排除 `tests/`、`vendor/`）沒有人名、帳號、路徑、憑證；日期只有範本建立日與範例出生日 `1990年5月15日`；`_wife_chart.js` 的年份、日期在新內容裡 0 筆。
  - 實作發現（詳見技術分析「實作發現」）：`.gitignore` 擋掉 bmad 的 `assets/data/`（暫存區只有 35/44 個檔）；link 接上 `/app/skills` 後 bmad 的 CommonJS 腳本會落在 `/app/package.json` 的 `type: module` 底下。新增 `tests/builtin-skills-content.test.ts` 先紅（`data/` 被擋、檔案未追蹤 2 支失敗；經由 symlink 執行 `generate_chart | render_chart_grid` 失敗於 `require is not defined in ES module scope`），加上 `!skills/**/data/` 與 `skills/package.json` 後 5 支全過，暫存區 44/44。
  - `npm run test`：`# tests 1002`、`# pass 1002`、`# fail 0`。

#### Task 3.2 — memory、scheduler 技能文件
- 產出與範圍：`skills/memory/SKILL.md`、`skills/scheduler/SKILL.md` 改用包裝命令、補齊子命令、Moltbot 改成 TeleNexus。
- 相依：無（包裝命令名稱已在設計方案定案）
- 驗收編號：SCN-005（支援）
- 完成判準：`grep -rn "dist/tools\|Moltbot" skills/memory skills/scheduler` 沒有結果；兩份列出的子命令與 `src/tools/memory-cli.ts`、`src/tools/scheduler-cli.ts` 的 `.command(` 定義逐一相符（比對清單記入證據）。
- 驗證：純文件；以靜態檢查作為等價證據。
- 狀態：✅ 已完成（2026-12-02）
- 證據：
  - 產出：`skills/memory/SKILL.md` 改用 `telenexus-memory`，補上 `summaries`、`tag`（`--impact` 必填，取自 `requiredOption`）；`skills/scheduler/SKILL.md` 改用 `telenexus-scheduler`，補上 `reload`、`health`；兩份的 description 改成中文、拿掉 Moltbot。`src/tools/memory-cli.ts` 的 program description 仍寫 Moltbot，`src/tools/` 不在可改範圍，留著。
  - 靜態檢查：`grep -rn "dist/tools\|Moltbot" skills/memory skills/scheduler` 沒有結果。子命令比對：memory 文件 `clear forget search stats summaries tag` ＝ `memory-cli.ts` 的 `.command(` 定義；scheduler 文件 `add health list reload remove update` ＝ `scheduler-cli.ts`。
  - 守門：`tests/builtin-skills-content.test.ts` 新增兩支，比對文件裡 `telenexus-{skill} <子命令>` 與 CLI 的 `.command(` 定義，並禁止 `dist/tools`、`Moltbot`；換回舊版 memory 文件時失敗，新版通過。

#### Task 3.3 — 包裝命令與 Dockerfile
- 產出與範圍：`scripts/telenexus-memory.sh`、`scripts/telenexus-scheduler.sh`；Dockerfile production stage 複製到 `/usr/local/bin/`；`tests/docker/` 的靜態守門（兩個包裝命令都被複製、內容先 `cd` 到 `${APP_PROJECT_DIR:-/app}` 再 `exec node dist/tools/…`）。
- 相依：無
- 驗收編號：SCN-005（責任）
- 完成判準：靜態守門先紅後綠；主機上 `npm run build` 後，以 `APP_PROJECT_DIR` 指到 repo、cwd 在暫存目錄執行兩個包裝命令的 `--help`，exit 0。映像內實跑屬 Task 5.1。
- 驗證：靜態守門是外迴圈的替代（映像實跑在 Task 5.1），主機實跑是底層行為。
- 狀態：✅ 已完成（2026-12-02）
- 證據：
  - 產出：`scripts/telenexus-memory.sh`、`scripts/telenexus-scheduler.sh`（`/bin/sh`，`cd "${APP_PROJECT_DIR:-/app}"` 後 `exec node dist/tools/{name}-cli.js "$@"`，git mode 100755）；Dockerfile 在 base stage 緊接 `telenexus-moli-fetch` 之後複製到 `/usr/local/bin/`。放 base stage 而非計畫寫的 production stage：production 是 `FROM base`，與 `telenexus-moli-fetch` 同處；dev stage 沒有 `dist/`，本來就無法執行這兩個 CLI（CLAUDE.md 已載明）。
  - 紅轉綠：`tests/docker/telenexus-cli-wrappers.test.ts` 4 支（每個包裝命令：Dockerfile 複製與 git mode；以假的 `dist/tools/*.js` 驗 cwd 切到 `APP_PROJECT_DIR`、含空白／引號／`$HOME` 的參數原樣傳遞、結束碼傳回），先 4 支失敗，實作後全過。
  - 變異檢查：拿掉 `cd` → 失敗；`"$@"` 改成 `$*` → 失敗；拿掉 `exec` 仍通過（結束碼照樣傳回，`exec` 只省一個 shell 行程，不另設測試）。
  - 主機實跑：`npm run build` 後，cwd 在暫存目錄、`APP_PROJECT_DIR` 指向 repo，`telenexus-memory --help`、`telenexus-scheduler --help` 都 exit 0。
  - `npm run test`：`# tests 1008`、`# pass 1008`、`# fail 0`，測試檔 110 個；`npm run lint` 通過。

#### Task 3.4 — 新內容的 manifest
- 產出與範圍：以 Task 1.2 的方式為本次定案的 `bmad-astrology-expert`、`memory`、`scheduler`、`create-ts-cli` 產生 manifest 並登記。
- 相依：Task 2.1、Task 3.1、Task 3.2
- 驗收編號：SCN-002（支援）
- 完成判準：Task 1.3 補一個案例：專案層有與新版完全相同的實體副本時被退役並換成 link，先紅後綠。
- 驗證：沿用同步測試。
- 狀態：✅ 已完成（2026-12-02）
- 證據：
  - 產出：重跑 `node scripts/build-skill-manifests.mjs`。新增版本：`bmad-astrology-expert` `ae7ad8c`、`memory` `d5b5169`、`scheduler` `d5b5169`；新增 `create-ts-cli.json`（`ae7ad8c`）；`tao-of-opencode.json` 改為 `retired: true`。
  - 紅轉綠：`tests/skill-builtin-links.test.ts` 新增兩支，重跑前都失敗：`build-skill-manifests.mjs --check` 一致性（列出 5 個要更新的檔，淺複製時略過）；以 repo 實際的 `skills/` 與 manifest，把每個技能複製成專案層的實體目錄，預期以 manifest 最新版本的 id 退役（不是 `{name}-current`）並換成 link、沒有保留警告（重跑前 `create-ts-cli.json` 不存在而失敗）。重跑後 `# tests 15`、`# pass 15`。
  - 合併限制：manifest 的版本 id 是本分支的提交（`ae7ad8c`、`d5b5169`）。以 squash 或 rebase 合併時這些提交不在主線歷史裡，合併後要重跑 `build-skill-manifests.mjs` 並提交；保留提交的合併方式（fast-forward 或 merge commit）不受影響。一致性測試會在合併後抓到不符。

### Phase 4 — bot 指引檔與安裝器

#### Task 4.1 — bot 指引檔獨立與 tao 區塊移除
- 產出與範圍：新的 bot 指引檔（路徑實作時定，候選 `bot/AGENTS.md`），內容取自根目錄 `AGENTS.md` 的產品部分，memory 命令改用 `telenexus-memory`；根目錄 `AGENTS.md` 改成給開發 agent（保留 GitNexus 區塊、移除 tao 區塊）；`CLAUDE.md` 移除 tao 區塊。
- 相依：Task 3.3
- 驗收編號：SCN-007（責任）、SCN-005（支援）、SCN-008（支援）
- 完成判準：`grep -n "tao:start\|Orchestrator 協議\|tao-of-opencode" AGENTS.md CLAUDE.md {bot 指引檔}` 沒有結果；bot 指引檔沒有 `gitnexus:start`、沒有 `dist/tools`。
- 驗證：純文件；以靜態檢查作為等價證據。
- 狀態：✅ 已完成（2026-12-02）
- 證據：
  - 產出：`bot/AGENTS.md`（根目錄 `AGENTS.md` 在 GitNexus 區塊之前的產品內容，兩行記憶命令改成 `telenexus-memory search "關鍵字"`、`telenexus-memory forget <數量>`，其餘原樣）；根目錄 `AGENTS.md` 改成給開發 agent 的短說明（指向 `CLAUDE.md`、`docs/AGENTS.md`、`bot/AGENTS.md`）加原本的 GitNexus 區塊；`CLAUDE.md` 刪除 `<!-- tao:start -->`～`<!-- tao:end -->`，Further Reading 的 `AGENTS.md` 一行改指 `bot/AGENTS.md`。
  - 靜態檢查：`tests/docker/bot-guide.test.ts`「SCN-007」「SCN-008 bot 指引檔存在」兩支先紅後綠（`tao:start|tao:end|tao-of-opencode|Orchestrator 協議` 在三份檔案 0 筆；bot 指引檔沒有 `gitnexus`、`dist/tools`，有兩個包裝命令）。

#### Task 4.2 — compose、release.yml 改掛 bot 指引檔
- 產出與範圍：兩份 compose 的掛載來源改成 bot 指引檔；`release.yml` 打包相同相對路徑；`tests/docker/` 守門：兩份 compose 的掛載來源一致且檔案存在於 repo，`release.yml` 複製了該檔。
- 相依：Task 4.1
- 驗收編號：SCN-008（責任）
- 完成判準：守門先紅後綠；`compose-parity` 通過；在 repo 執行 `gitnexus analyze` 後 `git status` 只列根目錄 `AGENTS.md`、`CLAUDE.md`（執行後還原），bot 指引檔不變。
- 驗證：靜態守門；gitnexus 一項是觀測，反向自檢：若 bot 指引檔仍是根目錄 `AGENTS.md`，analyze 會改到它。
- 狀態：✅ 已完成（2026-12-02）
- 證據：
  - 產出：`docker-compose.yml`、`docker-compose.release.yml` 兩個服務的掛載改為 `./bot/AGENTS.md:/app/workspace/AGENTS.md:ro`；`release.yml` 建 `dist/telenexus-docker/bot` 並複製 `bot/AGENTS.md`。
  - 紅轉綠：`tests/docker/bot-guide.test.ts` 的兩份 compose 掛載與 release bundle 共 3 支先紅後綠；`compose-parity` 通過。
  - gitnexus 觀測：提交後執行 `npx gitnexus analyze`（exit 0），`git status` 只列 ` M AGENTS.md`、` M CLAUDE.md`（GitNexus 區塊的統計與表格排版），`bot/AGENTS.md` 沒有差異；以 `git checkout -- AGENTS.md CLAUDE.md` 還原。反向自檢：改動前 bot 讀的就是根目錄 `AGENTS.md`，同一次 analyze 會改到它。

#### Task 4.3 — install.sh：衝突清單與 skills/ 整個換掉
- 產出與範圍：`scripts/install.sh` 衝突清單改成 bot 指引檔、`--upgrade` 解壓前移除舊的 `skills/`；`scripts/test-installer-upgrade.sh` 補上：舊部署的 `skills/` 含 bundle 沒有的目錄、升級後 `skills/` 與 bundle 相同、bot 指引檔存在、`.env`／`ai-config.yaml`／`data/`／`workspace/` 不變、舊的根目錄 `AGENTS.md` 留在原處。
- 相依：Task 4.2
- 驗收編號：SCN-009（責任）、SCN-008（支援）
- 完成判準：`npm run test:installer` 先以新案例取得紅燈（殘留目錄還在），改完後 exit 0。
- 驗證：安裝器測試是外迴圈，單迴圈合併：安裝器沒有另外的單元層。
- 狀態：✅ 已完成（2026-12-02）
- 證據：
  - 產出：`scripts/install.sh` 衝突清單的 `AGENTS.md` 改為 `bot/AGENTS.md`；`--force`（`--upgrade` 隱含）且已有 `skills/` 時，先以 `tar -tzf` 確認 bundle 含 `skills/`，再 `rm -rf skills`、解壓。條件用 `$FORCE` 而不只 `--upgrade`：`--force` 的說明本來就是覆蓋部署檔（含 `skills/`），兩者行為一致。
  - 測試：`scripts/test-installer-upgrade.sh` 新增實際升級：依 `release.yml` 的打包步驟組本機 bundle，PATH 前面放假的 `curl`（只會複製 bundle）與 `docker`（只記錄呼叫），以 `setsid -w` 執行、沒有 tty。舊部署的 `skills/` 含 `agent-browser`、`tao-of-opencode`，根目錄有舊 `AGENTS.md`。檢查升級後 `diff -r` bundle 的 `skills/` 與部署的 `skills/` 相同、`bot/AGENTS.md` 存在、`.env`／`ai-config.yaml`／`data/`／`workspace/`／舊 `AGENTS.md` 的 sha256 不變、沒有 tty 時照預設呼叫 `docker compose up -d --force-recreate`；另一個案例是 bundle 沒有 `skills/` 時中止且部署的 `skills/` 不變。
  - 紅燈：改 `install.sh` 前，衝突清單檢查失敗；略過該檢查時，升級案例失敗於 `Only in …/deploy/skills: agent-browser`、`tao-of-opencode`。
  - 實作中的缺陷：第一版以 `tar -tzf … | grep -q` 檢查，在 `set -o pipefail` 下 `grep -q` 提早結束讓 `tar` 收到 SIGPIPE，正常的 bundle 也被判定沒有 `skills/`；改成 `grep … > /dev/null`。
  - 綠燈：`npm run test:installer` 輸出 `installer upgrade checks passed`。變異檢查：拿掉 bundle 內容檢查 → `bundle 沒有 skills/ 時 --upgrade 應中止` 失敗。
  - `npm run test`：`# tests 1015`、`# pass 1015`、`# fail 0`，測試檔 111 個。

### Phase 5 — 實地驗證、常青文件與交付檢查

#### Task 5.1 — 分支映像與部署複本的實地驗證
- 產出與範圍：完成證據（去敏）。分支映像，`--network none`、假的 `TELEGRAM_TOKEN`、資料與 workspace 在暫存目錄，不碰正式部署。
  1. 以正式部署的 `skills/`、`workspace/.opencode/skills` 複本（不含 `.env`、`data/`）模擬升級後的部署目錄，在容器內執行同步，cwd 為 `/app/workspace` 跑 `opencode debug skill`：內建經由 link 載入（`rag-skill` 的舊版 `kb-retriever` 退役後改由 link 載入 `rag-skill`），`stock-analysis`、`memoria-memory-sync`、`skill-linker` 保留，沒有 tao、superpowers、agent-browser。再同步一次沒有變動。對照組：同一份複本在 v2.41.0 映像上的清單（21 個）。
  2. cwd 為 `/app/workspace` 執行 `telenexus-memory stats`、`telenexus-scheduler list`，exit 0，讀暫存 `DB_PATH` 的資料庫。
  3. 在 `/app/skills/bmad-astrology-expert` 執行 `node scripts/generate_chart.js --year 1980 --month 12 --day 28 --hour 午 --gender male | node scripts/render_chart_grid.js`，exit 0、輸出方盤；`create-ts-cli` 出現在第 1 項的清單。
  4. 以 Task 1.1 的守門在分支映像再跑一次。
- 相依：Phase 2～4 全部
- 驗收編號：SCN-001、SCN-002、SCN-003、SCN-005、SCN-006、SCN-009、SCN-010（支援）；風險證據（責任）
- 完成判準：四項都符合預期，對照組與分支映像的差異如預期。
- 驗證：觀測式驗收；反向自檢見測試策略。
- 狀態：✅ 已完成（2026-12-02）
- 證據：[evidence/step5-1-field-verification.md](./evidence/step5-1-field-verification.md)
  - 1：對照組 v2.41.0 載入 21 個；分支映像 10 個，沒有 tao、superpowers、agent-browser、`kb-retriever`，`create-ts-cli` 經由 link 載入；部署自建的技能原地不動。第 1 次同步 `linked=1, retired=14, kept=0`、沒有警告，第 2 次全為 0。另加部署殘留的 `agent-browser`、`tao-of-opencode` 到 `/app/skills` 時結果相同。
  - 2：cwd `/app/workspace` 下兩個包裝命令 exit 0，資料庫在暫存 `DB_PATH`。
  - 3：唯讀 `/app/skills/bmad-astrology-expert` 的排盤管線 exit 0、輸出方盤。
  - 4：`check-opencode-skill-loading.sh` 在分支映像三項 ✓。
  - 順帶更正：技術分析把 superpowers 寫成 11 份 SKILL.md，實際 10 份，多算的是 opencode 內建的 `customize-opencode`。

#### Task 5.2 — 常青文件與交付檢查
- 產出與範圍：`docs/installation.md`、`docs/runtime-boundary-and-security.md`、`CLAUDE.md`（Configuration、Key Modules、Common Commands 若新增腳本）、`docs/agents/project.md`（產品內容分界的新路徑）。
- 相依：Task 5.1
- 驗收編號：交付
- 完成判準：文件描述 symlink 方式、退役與客製警告、`skills/` 整個換掉、bot 指引檔路徑，不宣稱正式部署已套用；`npm run build`、`npm run test`（核對 `# tests` 與測試檔數，L-01）、`npm run lint`、`npm run test:installer` 都 exit 0。
- 驗證：文件為等價證據；四個命令的輸出摘要記入證據。
- 狀態：✅ 已完成（2026-12-02）
- 證據：
  - `docs/installation.md`：bundle 內容與檔案所有權改成 `bot/AGENTS.md`、`skills/` 整個換掉；新增「內建技能與 bot 指引檔（issue 0032）」一節（symlink、主機上看是斷 link、退役、客製保留與警告文字、改用內建版本的方法、舊根目錄 `AGENTS.md` 留在原處、包裝命令）；「網頁工具切換邊界」裡 agent-browser／web-reading 的專用升級段落改為指向新節。開頭寫「適用含 issue 0032 的版本」，沒有宣稱正式部署已套用。
  - `docs/runtime-boundary-and-security.md`：builtin skills 一行改寫為只在專案層建 link、指向唯讀 `/app/skills`、兩個目標都退役舊副本。
  - `CLAUDE.md`：Configuration 的 `skills/` 改寫（link、退役、客製保留、manifest 重產與 squash／rebase 的限制、`skills/package.json`、包裝命令），新增 `bot/AGENTS.md` 一行；`npm run dev` 註解改為建 link；opencode pin 一段加上升版前跑 `check-opencode-skill-loading.sh`；拿掉 web-reading 專用升級的描述。Common Commands 沒加新命令：`build-skill-manifests.mjs` 與檢查腳本只在上述兩處情境用到，寫在情境旁。
  - `docs/agents/project.md`：產品內容改成 `bot/AGENTS.md` 與 `skills/`，開發 agent 的規則加上根目錄 `AGENTS.md`。
  - 交付檢查（2026-12-02，`43e667f` 加上本次文件修改）：`npm run build` exit 0；`npm run test` `# tests 1015`、`# pass 1015`、`# fail 0`，測試檔 111 個（`find tests -name '*.test.ts'`）；`npm run lint` exit 0；`npm run test:installer` `installer upgrade checks passed`；`build-skill-manifests.mjs --check` 一致（9 個技能）。

### 審查後修正（review-03f3a72，2026-12-02）

使用者對建議的結論見 README 待確認事項 TBD-8～TBD-14。修正與證據：

- S1（TBD-8）：`scripts/sync-skills.mjs` 改名到備份失敗時不再列舉錯誤碼，改以 `settledElsewhere()` 判斷原處是否已由另一個服務處理（搬走或換成 link）。新增 `tests/skill-web-reading-upgrade.test.ts`「AC-1 B 改名到備份之前，A 已退役並換成 link」：以 `--import` 掛勾在 B 的 `renameSync` 之前跑完整個 A，舊程式失敗於 `web-reading 未處理…EISDIR`，修正後通過。三個測試檔的並行案例連跑 10 次全過。
- S3（TBD-10）：`handleSkill()` 建 link 只看來源有沒有該技能（`inSource`），目前版本以 `fs.realpathSync` 後的路徑掃描、讀不到時只略過「與目前版本相同」的判斷。新增 `tests/skill-builtin-links.test.ts`「BUILTIN_SKILLS_DIR 經過 symlink、內建技能裡含 symlink」：舊程式不建 link 而失敗，修正後通過。
- S2（TBD-9）：`scripts/install.sh` 改成 `docker-compose.yml` 含 `ghcr.io/raybird/telenexus` 才動 `skills/`，以 `find skills -mindepth 1 -delete` 清空內容（`skills` 是 symlink 時只刪 link），目錄本身保留。`scripts/test-installer-upgrade.sh` 新增：升級前後 `skills/` 的 inode 相同；目前目錄的 compose 不是 TeleNexus 部署時中止、不動它的 `skills/`。舊 `install.sh` 失敗於 inode 檢查；變異檢查：改回 `rm -rf skills` → inode 檢查失敗，拿掉部署目錄檢查 → 「不是 TeleNexus 部署時 --upgrade 應中止」失敗。
- N1、N2、N4、N6（TBD-12）：刪除 `scripts/retired-agent-browser.json`；已退役技能「備份已存在」併入 `keep()`，訊息改為「備份 {路徑} 已存在」（agent-browser 仍是「無法自動遷移…舊瀏覽器後端不可用」）；`CLAUDE.md` dev 容器一句改寫為包裝命令；安裝器測試補一次全新安裝實跑（空目錄、沒有 tty：有 `docker-compose.yml`、`bot/AGENTS.md`、`.env`、`ai-config.yaml`，`skills/` 與 bundle 相同，沒有呼叫 `docker compose up`）。
- 文件：`docs/installation.md` 的升級一項改寫為清空內容、目錄保留、部署目錄檢查。
- 交付檢查：`npm run test` `# tests 1017`、`# pass 1017`、`# fail 0`，測試檔 111 個；`npm run lint` exit 0；`npm run test:installer` 通過；`build-skill-manifests.mjs --check` 一致。

### 審查後修正（review-dac5f64，2026-12-02）

- N-a（TBD-15）：`tests/skill-web-reading-upgrade.test.ts` 的 `FALSE_ALARM` 改為 `/有自訂內容|已存在|未套用|取代|未處理|無法自動遷移/`。變異檢查：把「備份已存在」改成不看另一個服務、訊息只寫「備份 {路徑} 已存在」，「檢查備份之前」那支失敗；舊樣式比對「備份已存在」，對不上這句。
- N-b（TBD-16）：`scripts/install.sh` 部署目錄檢查的中止訊息寫明部署檔沒有更動，以及改用其他映像來源時可先把 `skills/` 移走再升級；檢查條件不變。
- 交付檢查：`npm run test` `# tests 1017`、`# pass 1017`、`# fail 0`；`npm run lint` exit 0；`npm run test:installer` 通過。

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

- [x] opencode 行為測試在分支映像通過
- [x] 既有兩個測試檔的每處改寫都有原斷言、新斷言與理由
- [x] 部署端自行安裝的技能（`stock-analysis`、`skill-linker`、`memoria-memory-sync`）在實地驗證中原封不動
- [x] `_wife_chart.js` 不在 `skills/`，也不在任何會被載入的位置（退到 `retired-skills/` 備份裡是預期結果）
- [x] 證據檔已去敏（本機絕對路徑、Telegram ID、token、完整容器 ID），fixture 不含部署的私人內容
- [x] 常青文件已更新，不宣稱正式部署已套用
