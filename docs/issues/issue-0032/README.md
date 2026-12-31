# Issue 0032 - 內建技能更新：改以 symlink 接上 /app/skills、bmad-astrology-expert v4.1.0、退役 tao-of-opencode、新增 create-ts-cli、memory／scheduler 包裝命令、bot 指引檔獨立

GitHub：[#32](https://github.com/raybird/telenexus/issues/32)

## 概述

`skills/` 的內建技能多半停在 2026-02～05 的版本，而 `scripts/sync-skills.mjs` 只補缺少的目錄：已上線部署的 workspace（專案層 `/app/workspace/.opencode/skills` 與全域層 `/home/node/.config/opencode/skills`）不會換新版，也不會移除已淘汰的技能。2026-12-02 盤點與實測（細節見 [technical-analysis.md](./technical-analysis.md)）：

| 項目 | 現況 | 本次處理 |
|---|---|---|
| 內建技能的位置 | 複製到專案層與全域層，生效的是專案層那份，舊副本永遠蓋過新版 | 專案層改放指向 `/app/skills/{name}` 的 symlink，不再複製；既有部署裡沒改過的副本退役 |
| `bmad-astrology-expert` | 2026-02-14（`a0e3bd3`）的舊版；上游 `~/Documents/RCodes/Crape-Myrtle` 已發 v4.1.0。舊版另含不屬於技能內容的個人測試腳本 `scripts/_wife_chart.js` | 換成 v4.1.0，不含 `tests/` |
| `tao-of-opencode` | 開發用的編排協議，對 bot 沒有用途；它底下 11 份 superpowers 的 SKILL.md 也被 opencode 當成獨立技能載入 | 退役；`CLAUDE.md` 與 `AGENTS.md` 的 Orchestrator 協議區塊一併移除 |
| `create-ts-cli` | 沒有 | 收錄 [raybird/ts-cli-skill](https://github.com/raybird/ts-cli-skill) `52d1886` 的 `skills/create-ts-cli/`，照原樣，讓 bot 有建立 CLI 型技能的範本 |
| `memory` | 寫 `node dist/tools/memory-cli.js`，但 opencode 的 cwd 是 `/app/workspace`，`/app/workspace/dist` 不存在，照字面執行會失敗；漏寫 `summaries`、`tag` | 改用包裝命令 `telenexus-memory`，補上子命令 |
| `scheduler` | 寫死 `/app/dist/tools/scheduler-cli.js`，只在正式映像有效；漏寫 `reload`、`health`，描述還是「Moltbot」 | 改用包裝命令 `telenexus-scheduler`，補上子命令 |
| bot 的指引檔 | 根目錄 `AGENTS.md` 掛進 bot 的 workspace，裡面有給開發 agent 的 GitNexus 與 tao 區塊；`gitnexus analyze` 每次都會寫回 GitNexus 區塊；第 36–37 行也寫著錯誤的 memory 命令 | bot 的指引移到獨立檔案，根目錄 `AGENTS.md` 只給開發 agent |
| 部署的 `skills/` | `install.sh --upgrade` 用 `tar -x` 覆蓋，bundle 已移除的技能（例如 `agent-browser`）留在原處 | 升級時整個換掉 |

包裝命令照 `telenexus-moli-fetch` 的做法：Dockerfile 複製到 `/usr/local/bin`，內容先 `cd "${APP_PROJECT_DIR:-/app}"` 再 `exec node dist/tools/{memory,scheduler}-cli.js "$@"`。兩個 CLI 靠 `DB_PATH`／`DB_DIR` 找資料庫，沒設定時退回 cwd 下的 `moltbot.db`（`src/utils/paths.ts`），所以先 `cd`。

**不在範圍內**：
- `rag-skill`、`skill-creator`、`web-reading` 的內容。（正式部署 workspace 的 `rag-skill` 名稱是 `kb-retriever`：2026-12-02 比對確認它與 repo 早期出貨的 `7e60af6` 完全相同，是當時內建技能的舊名，不是部署端客製，依 SCN-002 會被退役並換成 link。）
- 部署端的其他現象：`skill-linker` 的 SKILL.md 沒有 frontmatter、全域層 `fiscal5eye` 的 symlink 指向未持久化的路徑。
- 改寫 git 歷史來移除 `_wife_chart.js`（repo 是公開的，舊提交裡仍查得到）。
- 改寫 `create-ts-cli` 的上游內容。
- 升級正式部署與發版，時機由使用者決定。

## 現況

**現行 review**: review-4e2cc5a.md

| 外部狀態 | 查證命令 | 上次結果 | 查證日期 |
|---|---|---|---|
| GitHub issue #32 | `gh issue view 32 --repo raybird/telenexus --json state -q .state` | CLOSED | 2026-12-31 |
| Crape-Myrtle 上游版本 | `git -C ~/Documents/RCodes/Crape-Myrtle describe --tags` | v4.1.0，工作目錄乾淨 | 2026-12-02 |
| ts-cli-skill 上游版本 | `git ls-remote https://github.com/raybird/ts-cli-skill HEAD` | 52d1886 | 2026-12-02 |

## 快速導覽

### 當前流程

啟動時 `sync-skills.mjs` 先退役 `agent-browser`、升級 `web-reading`，再把 `/app/skills` 裡目標還沒有的技能複製到專案層與全域層。opencode 從專案層與全域層載入技能，同名時專案層生效。

### 調整後流程

```diff
 啟動：sync-skills.mjs
-  退役 agent-browser、升級 web-reading（各一份 manifest）
-  把 /app/skills 缺少的技能複製到專案層與全域層
+  兩個目標裡，與某個內建技能任一已出貨版本完全相同的實體副本 → 移到 retired-skills/
+  專案層為 /app/skills 的每個內建技能建 {name} -> /app/skills/{name}
+    已有客製的實體目錄或指向別處的 link → 保留，警告它取代了內建版本
+  清掉指向 /app/skills 內、目標已不存在的 link
+  產生技能索引（跟著 link 讀）
```

## 關鍵差異

| 項目 | 變更前 | 變更後 |
|---|---|---|
| 內建技能的來源 | 專案層與全域層的副本 | 專案層的 symlink，指向 `/app/skills`（唯讀，隨 bundle） |
| 出新版時部署端 | 只有登記過的技能會換（目前只有 web-reading） | 不必處理，直接生效 |
| 移除內建技能時部署端 | 只有 agent-browser 會退役；部署的 `skills/` 也留著舊目錄 | 副本退役，部署的 `skills/` 隨升級整個換掉 |
| 使用者客製內建技能 | 改專案層的副本 | 把專案層的 link 換成實體目錄再改；同步保留它並印警告 |
| bot 呼叫 memory／scheduler CLI | 相對路徑（錯）／寫死 `/app` | `telenexus-memory`、`telenexus-scheduler` |
| bot 讀到的 `AGENTS.md` | 根目錄 `AGENTS.md`，含開發用區塊 | 獨立的 bot 指引檔 |

## 涉及檔案

```text
src/core/opencode.ts                 # 不可觸及：不注入技能設定
scripts/
├── sync-skills.mjs                  # 可改：退役舊副本、建 link、清斷 link、索引跟著 link 讀
├── retired-agent-browser.json       # 刪除：內容已併入 builtin-skill-manifests/agent-browser.json（審查 N1）
├── retired-web-reading.json         # 保留：同步不再讀取；tests/web-reading-skill.test.ts 仍讀它
├── builtin-skill-manifests/         # 新增：每個內建技能歷來版本的 manifest（build-skill-manifests.mjs 從 git 歷史產生）
├── build-skill-manifests.mjs        # 新增
├── check-opencode-skill-loading.sh  # 新增：opencode 技能載入行為的守門
├── telenexus-memory.sh              # 新增
├── telenexus-scheduler.sh           # 新增
├── test-installer-upgrade.sh        # 可改：實際跑一次本機 bundle 的 --upgrade
└── install.sh                       # 可改：升級時整個換掉 skills/；衝突清單換成 bot 指引檔的新路徑
skills/
├── package.json                     # 新增：skills/ 底下的 .js 以 CommonJS 執行（見技術分析「實作發現」）
├── bmad-astrology-expert/           # 可改：Crape-Myrtle v4.1.0（不含 tests/）
├── create-ts-cli/                   # 新增：ts-cli-skill 52d1886 原樣
├── tao-of-opencode/                 # 刪除
├── memory/SKILL.md                  # 可改
├── scheduler/SKILL.md               # 可改
└── rag-skill/ skill-creator/ web-reading/   # 不可觸及
src/tools/                           # 不可觸及：CLI 行為不變
Dockerfile                           # 可改：base stage 複製兩個包裝命令（production 是 FROM base）
.gitignore                           # 可改：放行 skills/**/data/
docker-compose.yml、docker-compose.release.yml   # 可改：bot 指引檔的掛載來源，兩份同步
.github/workflows/release.yml        # 可改：bundle 帶新的 bot 指引檔
AGENTS.md                            # 可改：只給開發 agent，移除 tao 區塊
bot/AGENTS.md                        # 新增：由根目錄 AGENTS.md 的產品內容移來，不含 GitNexus、tao 區塊，memory 命令改用包裝命令
CLAUDE.md                            # 可改：移除 tao 區塊；技能同步、產品內容分界的說明
docs/agents/project.md               # 可改：「產品內容與開發工具的分界」改成新路徑
tests/                               # 新增與修改：退役、建 link、索引、包裝命令、安裝器
docs/installation.md、docs/runtime-boundary-and-security.md   # 可改：技能位置與升級說明
```

## Gherkin 驗收劇本

以下的「已出貨版本」指該技能在本 repo git 歷史中出現過的任一版本內容（檔案集合、每個檔案的 SHA-256、目錄集合完全相同），含本次的新內容；「同步」指 telenexus 與 agent-runner 啟動時執行的 `scripts/sync-skills.mjs`，對每個 `OPENCODE_SKILLS_DIRS` 目標各做一次；「分支映像」指從本分支以 Dockerfile 預設 target 建出的映像。

```gherkin
Feature: 內建技能以 symlink 接上 /app/skills，部署端不留過期副本

  @SCN-001
  Scenario: 專案層以 symlink 接上內建技能
    Given 分支映像，/app/skills 是 repo 的 skills/，專案層沒有任何內建技能的同名項目
    When 同步執行
    Then 專案層對 /app/skills 的每個內建技能各有一個指向 /app/skills/{name} 的 symlink，全域層不新增任何內建技能
    And 在 /app/workspace 執行 opencode debug skill，列出的 bmad-astrology-expert、create-ts-cli、memory、rag-skill、scheduler、skill-creator、web-reading 都經由這些 link 載入
    And 再次同步時不再變動；telenexus 與 agent-runner 同時同步時不印警告
    And 專案層指向 /app/skills 內、目標已不存在的 link 被刪除，指向其他位置的 link 不動

  @SCN-002
  Scenario: 沒改過的內建技能副本退役
    Given 某個同步目標裡有一個目錄與某個內建技能（含已退役的 agent-browser、tao-of-opencode）的已出貨版本完全相同
    When 同步執行
    Then 該目錄完整移到同層 retired-skills/ 底下、以技能名稱加版本 id 命名的目錄
    And 記錄一行退役訊息；再次同步時不再變動、不再印訊息
    And telenexus 與 agent-runner 同時同步時，只有一個服務搬移，另一個不印警告

  @SCN-003
  Scenario: 客製過的同名技能原地保留
    Given 某個同步目標裡有與內建技能同名、但與它每個已出貨版本都不同的實體目錄，或指向 /app/skills 以外的 symlink，或目錄內含 symlink，或 retired-skills 裡已有同名備份
    When 同步執行
    Then 該項目原封不動，專案層不為它建 link，記錄一行警告，寫明技能名稱、它取代了內建版本，以及要人工比對的內建路徑
    And 其他技能照常處理；與內建技能不同名的技能（例如部署端自行安裝的 stock-analysis、bot 自建的技能）不受影響、不印訊息

  @SCN-004
  Scenario: 技能索引與退役技能
    Given 同步完成
    When 讀取 workspace 的 .opencode/AGENTS.md 與 workspace/context/skills-summary.md
    Then 列出專案層的每個技能，包括經由 symlink 接上的內建技能與其他 symlink 技能（例如 memoria-memory-sync）
    And 即使部署的 skills/ 還留著 tao-of-opencode 或 agent-browser，也不為它們建 link，索引不出現它們與 tao-of-opencode 底下的 superpowers 技能

  @SCN-005
  Scenario: bot 在 workspace 底下呼叫記憶與排程 CLI
    Given 分支映像，cwd 為 /app/workspace，環境變數與 compose 相同
    When 執行 telenexus-memory stats 與 telenexus-scheduler list
    Then 兩者 exit 0，讀的是 DB_PATH 指向的資料庫
    And skills/memory、skills/scheduler 的 SKILL.md 與 bot 指引檔只用包裝命令呼叫 CLI，不再出現 dist/tools 路徑
    And memory 技能列出 search、stats、summaries、tag、forget、clear，scheduler 技能列出 add、list、remove、update、reload、health，兩份都不再出現 Moltbot

  @SCN-006
  Scenario: 新版占星技能在正式映像能排盤
    Given 分支映像的 /app/skills/bmad-astrology-expert（唯讀）
    When 在該目錄執行 node scripts/generate_chart.js 加一組出生參數，並把輸出接給 node scripts/render_chart_grid.js
    Then 兩者 exit 0，輸出方盤
    And 技能目錄沒有 tests/ 與 scripts/_wife_chart.js，其餘檔案與 Crape-Myrtle v4.1.0 的 bmad-astrology-expert 完全相同

  @SCN-007
  Scenario: 指引檔不再指向 tao-of-opencode
    Given 本分支的根目錄 AGENTS.md、CLAUDE.md 與 bot 指引檔
    When 搜尋 tao:start、Orchestrator 協議與 tao-of-opencode
    Then 都沒有結果

  @SCN-008
  Scenario: bot 讀到的指引檔與開發用的 AGENTS.md 分開
    Given 本分支的兩份 compose 與 release bundle
    When 啟動服務，或以 install.sh 全新安裝，或以 install.sh --upgrade 從舊版升級
    Then bot workspace 的 AGENTS.md 來自 bot 指引檔，內容沒有 gitnexus:start 區塊
    And 在 repo 執行 gitnexus analyze 只會改動根目錄 AGENTS.md 與 CLAUDE.md，不會改動 bot 指引檔
    And 升級後的部署目錄有 bot 指引檔，compose 掛載的來源存在；舊的根目錄 AGENTS.md 留在原處但不再被掛載

  @SCN-009
  Scenario: 升級時部署的 skills/ 整個換成新版
    Given 部署目錄的 skills/ 含 bundle 已經沒有的目錄（例如 agent-browser、tao-of-opencode）
    When 執行 install.sh --upgrade
    Then skills/ 的內容與新 bundle 的 skills/ 完全相同
    And .env、ai-config.yaml、data/、workspace/ 不受影響

  @SCN-010
  Scenario: 內建技能多了建立 CLI 的範本
    Given 本分支的 skills/create-ts-cli
    When 與 raybird/ts-cli-skill 提交 52d1886 的 skills/create-ts-cli 比對
    Then 內容完全相同
    And 同步後分支映像的 opencode debug skill 列出 create-ts-cli
```

## Gherkin 核准紀錄
- **核准 commit**: 6e44acf
- **核准來源**: 2026-12-02 使用者對當時的 SCN-001～SCN-007 草案回答「1. 核准」。同日因 TBD-1、TBD-3、TBD-4、TBD-6 修訂規格後，使用者對 SCN-001～SCN-010 回答「核准」。

全部 Scenario 於 2026-12-02 核准

## 文件清單
- [technical-analysis.md](./technical-analysis.md)
- [implementation-plan.md](./implementation-plan.md)

未建立 `requirement-analysis.md`：需求範圍已由使用者逐題定案，現況是以實測取得的事實，記在本檔概述與 technical-analysis 的實測一節，沒有需要另外調查的需求。

## 風險與首要驗證

- **最大風險**：既有部署升級後，opencode 實際載入的技能與預期不同：專案層留著舊副本擋住 link、客製的技能被當成舊版搬走、bundle 已移除的技能又被建 link 載入，或 bot 指引檔的掛載來源不存在（compose 會在原處建出空目錄，bot 讀不到指引）。這些都發生在使用者的部署目錄，只有在升級後才看得到。
- **風險等級與理由**：Medium。symlink 載入、斷 link 被略過與優先順序已實測確認；剩下的未知是移轉與安裝器在真實部署資料上的結果。出錯會影響使用者部署，但退役有備份、`skills/` 屬於 release 擁有，可以重跑升級回復，不到 High。
- **首要驗證**：主要實作前，先把 technical-analysis 的實測（symlink 載入、斷 link 略過、專案層優先）寫成可重跑的測試（分支映像上執行），並照正式部署 workspace 技能目錄與 `skills/` 的樣態合成移轉用的 fixture（不提交部署的實際內容），為 SCN-002～SCN-004 取得紅燈。
- **選擇理由**：最大風險在既有資料的樣態，照正式部署的樣態合成的 fixture 能在測試裡重現，真實複本留到最後的實地驗證；opencode 行為測試則守住整個方案依賴的外部行為，opencode 釘版升級時會先壞在這裡。
- **完成證據**：opencode 行為測試在分支映像通過，把 link 改成指向不存在的位置時該技能從清單消失、測試失敗；移轉 fixture 在現行程式上紅、改完後綠；最後以複本實地跑一次升級加同步，`opencode debug skill` 的清單與預期完全相同（內建經由 link 載入，`stock-analysis`、`memoria-memory-sync` 等保留，沒有 tao、superpowers、agent-browser）。

## 待確認事項

| 編號 | 事項 | 狀態 | 影響 |
|------|------|------|------|
| TBD-1 | 根目錄 `AGENTS.md` 的 GitNexus 區塊會被 bot 讀到 | 已解決：2026-12-02 使用者選「產品指引移到獨立檔案」，代價是動到 bundle 結構與安裝器，見 SCN-008 與 technical-analysis 決定 2 | SCN-005、SCN-007、SCN-008 |
| TBD-2 | 原 SCN-001～SCN-007 的核准 | 已解決：2026-12-02 使用者回答「1. 核准」；之後因 TBD-1、TBD-3、TBD-4 修訂，改由 TBD-5 追蹤 | 全部 |
| TBD-3 | 內建技能放在哪裡 | 已解決：2026-12-02 使用者選「直接讀 /app/skills」，不選「只複製到全域」「維持兩處複製」；代價是 SCN-001～SCN-004 改寫、web-reading 舊版改成退役。實作方式由 TBD-6 改定 | SCN-001～SCN-004、SCN-009 |
| TBD-4 | ts-cli-skill 怎麼收錄 | 已解決：2026-12-02 使用者選「照原樣收進」 | SCN-010 |
| TBD-5 | 修訂後的 SCN-001～SCN-010 等待使用者核准 | 已解決：2026-12-02 使用者回答「核准」 | 全部 |
| TBD-6 | 內建技能用 skills.paths 還是 symlink 接上 | 已解決：2026-12-02 使用者回答「改用 symlink」；代價是從主機看 workspace 會有指向容器路徑的 link、內建技能移除後要清斷 link，見 technical-analysis 決定 1 方案 D | SCN-001、SCN-003、SCN-004 |
| TBD-7 | 分支以什麼方式併入 main | 已解決：2026-12-02 使用者選 fast-forward（「使用 ff 併入」），提交 SHA 不變，manifest 不用重產；合併後 `build-skill-manifests.mjs --check` 一致 | SCN-002 |
| TBD-8 | review-03f3a72 S1：兩個服務同時同步時，改名到既有備份得到 EISDIR 而誤報「未處理」 | 已解決：2026-12-02 使用者選修正；改名失敗時改以原處現況判斷，補一支掛勾測試 | SCN-001、SCN-002 |
| TBD-9 | review-03f3a72 S2：升級刪掉整個 `skills/` 會讓執行中容器看到空的 `/app/skills`；刪除前沒確認是部署目錄 | 已解決：2026-12-02 使用者選「只清空內容＋檢查部署目錄」；保留目錄、清空內容再解壓，`docker-compose.yml` 不含 TeleNexus 映像時中止 | SCN-009 |
| TBD-10 | review-03f3a72 S3：來源路徑經過 symlink 或內建技能含 symlink 時不建 link、沒有訊息 | 已解決：2026-12-02 使用者選修正；建 link 只看來源有沒有該技能，目前版本以真實路徑掃描 | SCN-001 |
| TBD-11 | review-03f3a72 S4：正式部署的 `kb-retriever`（rag-skill 的 `7e60af6` 舊版）升級後退役，bot 看到的名稱改成 `rag-skill` | 已解決：2026-12-02 使用者確認退役；唯讀查核正式部署的 5 個排程、`ai-config.yaml`、`AGENTS.md` 都沒有提到 `kb-retriever`，備份留在 `retired-skills/rag-skill-7e60af6` | SCN-002 |
| TBD-12 | review-03f3a72 N1、N2、N4、N6：死檔、重複分支、CLAUDE.md 措辭、全新安裝只有靜態證據 | 已解決：2026-12-02 使用者選修正；刪除 `scripts/retired-agent-browser.json`、備份已存在併入 `keep()`、CLAUDE.md 改寫、安裝器測試補全新安裝實跑 | SCN-008 |
| TBD-13 | review-03f3a72 N3：`npm run skills:harvest` 把內建 link 列成「略過：symlink」 | 不影響本次交付：2026-12-02 使用者未選修正。追蹤：無，只是輸出多幾行，判定正確（技術分析決定 1 已記此現象） | 無 |
| TBD-14 | review-03f3a72 N5：`!skills/**/data/` 會讓日後收進的技能的 `data/` 被追蹤 | 不影響本次交付：2026-12-02 使用者未選修正。追蹤：無，收進技能時本來就要逐檔檢查公開 repo 的內容（本次 Task 3.1 即如此），`git status` 會列出新檔 | 無 |
| TBD-15 | review-dac5f64 N-a：web-reading 升級測試的誤報樣式比對不到改寫後的「備份 {路徑} 已存在」 | 已解決：2026-12-02 使用者選修正；樣式改為比對「已存在」並加上「無法自動遷移」 | SCN-001、SCN-002 |
| TBD-16 | review-dac5f64 N-b：`install.sh` 只認 `ghcr.io/raybird/telenexus`，改用其他映像來源的部署升級會中止 | 已解決：2026-12-02 使用者選「補充中止訊息」；檢查不放寬，訊息寫明部署檔沒有更動，以及可先把 `skills/` 移走再升級 | SCN-009 |

## Gate 豁免紀錄

| 日期 | 豁免項目 | 使用者原話 | 殘餘風險 |
|---|---|---|---|
| 2026-12-02 | 不開 PR，改在 feat/issue-0032-builtin-skills 分支由獨立 subagent 本機審查 | 「2. 好」（回答交付方式：分支加本機獨立審查、不開 PR） | 審查與合併只在本機，GitHub 上沒有 PR 紀錄；repo 沒有 CI，本機實跑輸出是唯一測試證據 |

## Timeline

| 日期 | 異動 |
|------|------|
| 2026-12-02 | 建立 GitHub #32 與本 issue 文件；使用者核准 SCN-001～SCN-007 |
| 2026-12-02 | 規格修訂：內建技能改以 symlink 接上 /app/skills（TBD-3、TBD-6）、bot 指引檔獨立（TBD-1）、新增 create-ts-cli（TBD-4），規模由 Medium 改為 Large |
| 2026-12-02 | 使用者核准修訂後的 SCN-001～SCN-010 |
| 2026-12-02 | 規格措辭修訂：SCN-003 的例子由 kb-retriever 改為 stock-analysis。Task 1.2 比對確認 kb-retriever 是內建 rag-skill 在 7e60af6 的舊版，規則與結果判定不變 |
| 2026-12-02 | Task 3.1 實作發現兩個會讓 SCN-006 在部署失敗的問題：`.gitignore` 的 `data/` 擋掉 bmad 的 `assets/data/`；link 接上 `/app/skills` 後 bmad 的 CommonJS 腳本落在 `/app/package.json` 的 `type: module` 底下。以放行規則與 `skills/package.json` 修正，驗收不變 |
| 2026-12-02 | 獨立審查 review-03f3a72 判 PASS；使用者對 S1～S4 與 NICE TO HAVE 的結論記於 TBD-8～TBD-14，選了修正的項目修完後送增量覆審 |
| 2026-12-02 | 增量覆審 review-dac5f64 判 PASS |
| 2026-12-02 | 使用者對 review-dac5f64 的 N-a、N-b 選修正（TBD-15、TBD-16），第二次增量覆審 review-4e2cc5a 判 PASS |
| 2026-12-02 | 以 fast-forward 併入 main（8e4659d），尚未推送；發版與升級正式部署另行決定 |
| 2026-12-02 | 推送並發布 v2.42.0，升級正式部署 |
| 2026-12-31 | 對照七項範圍查證 main 與正式部署都已完成，使用者決定關閉 GitHub #32 |

---
**建立日期**: 2026-12-02  
**分級**: Large  
**風險**: Medium\
**狀態**: 已完成
