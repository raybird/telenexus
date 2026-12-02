# Task 5.1 分支映像實地驗證（2026-12-02）

- 分支映像：`telenexus:issue-0032-test`，由 `43e667f` 以 `docker build .` 建置（只在本機，未推送）。
- 對照組：`ghcr.io/raybird/telenexus:v2.41.0`。
- 隔離：`docker run --rm --network none`，以主機帳號的 UID/GID 執行，`--entrypoint sh`（不經 entrypoint、不啟動服務），環境變數與 compose 相同（`APP_PROJECT_DIR=/app`、`DB_PATH=/app/data/moltbot.db`、`OPENCODE_SKILLS_DIRS` 兩個目標）；`/app/skills` 唯讀掛載，workspace、全域層、`data/` 都是暫存目錄。
- 部署複本：從正式部署唯讀複製 `skills/`、`workspace/.opencode/skills/`（保留 symlink）、`memoria-memory-sync` 的 link 目標，以及 `opencode_config` volume 的 `skills/`（以唯讀掛載複製）。不含 `.env`、`data/`、認證。複本只在暫存目錄，驗證後刪除；本檔不含技能內容。

## 1. 同步與 opencode 技能清單

cwd 為 `/app/workspace`，同步兩次後執行 `opencode debug skill`。

| | 對照組（v2.41.0，部署原本的 `skills/`） | 分支（`/app/skills` = repo `skills/`） | 分支（另加部署殘留的 `agent-browser`、`tao-of-opencode`） |
|---|---|---|---|
| 載入的技能數 | 21 | 10 | 10 |
| tao-of-opencode 與底下 10 個 superpowers 技能 | 載入 | 無 | 無 |
| `kb-retriever`（rag-skill 的 `7e60af6` 舊版） | 載入（專案層），全域層的 `rag-skill` 也載入 | 無；`rag-skill` 經由 link 載入 | 同左 |
| `create-ts-cli` | 無 | 經由 link 載入 | 同左 |
| `agent-browser` | 無 | 無 | 無（退役名稱不建 link） |

分支映像載入的 10 個：`bmad-astrology-expert`、`create-ts-cli`、`memory`、`rag-skill`、`scheduler`、`skill-creator`、`web-reading`（都是指向 `/app/skills/{name}` 的 link）、`memoria-memory-sync`（部署原有的 link，未動）、`stock-analysis`（部署自建的實體目錄，未動）、`customize-opencode`（opencode 內建，對照組也有）。部署自建的 `skill-linker` 沒有 frontmatter，兩邊都不載入，目錄原地保留。

- 第 1 次同步：`linked=1, retired=14, kept=0`，沒有警告。專案層 7 個舊副本與全域層 7 個舊副本各自退役到 `retired-skills/`，版本與 manifest 對上：專案層 `bmad-astrology-expert-a0e3bd3`、`memory-f07deef`、`rag-skill-7e60af6`、`scheduler-b556791`、`skill-creator-aac9704`、`tao-of-opencode-4da6406`、`web-reading-859331a`；全域層相同，只有 `rag-skill-b953477`。新增的 `create-ts-cli` 直接建 link（`linked=1`）。
- 第 2 次同步：`linked=0, retired=0, kept=0`，沒有任何變動。
- 全域層的非內建技能（2 個，其中 1 個本來就是斷 link）原地不動。
- 舊版 bmad 的 `_wife_chart.js` 只留在 `retired-skills/bmad-astrology-expert-a0e3bd3` 備份裡，不在任何會被載入的位置。

## 2. 包裝命令

cwd 為 `/app/workspace`：`command -v` 得到 `/usr/local/bin/telenexus-memory`、`/usr/local/bin/telenexus-scheduler`；`telenexus-memory stats` exit 0（`Total Messages: 0`），`telenexus-scheduler list` exit 0（`No schedules found.`）。資料庫建在暫存的 `DB_PATH`（`/app/data/moltbot.db`），workspace 底下沒有產生 `.db`。

## 3. bmad-astrology-expert

在唯讀的 `/app/skills/bmad-astrology-expert` 執行 `node scripts/generate_chart.js --year 1980 --month 12 --day 28 --hour 午 --gender male | node scripts/render_chart_grid.js`，exit 0，輸出方盤（含「命宮〔身〕」）。目錄只有 `README.md SKILL.md assets references scripts`，沒有 `tests/`；`touch /app/skills/x` 失敗於 `Read-only file system`。

## 4. opencode 技能載入守門

`bash scripts/check-opencode-skill-loading.sh telenexus:issue-0032-test`：三項 ✓。

## 判讀

反向自檢成立：移轉沒生效時，對照組的清單有 tao、10 個 superpowers 技能與 `kb-retriever`；分支映像的清單沒有它們，且多了只能經由 link 取得的 `create-ts-cli`。
