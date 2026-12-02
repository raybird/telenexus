# Issue 0032 Technical Analysis

範圍與驗收見 [README](./README.md)；任務見 [implementation-plan.md](./implementation-plan.md)。本檔記錄兩個做過取捨的決定，以及支撐它們的實測。

## 實測：opencode 1.18.34 怎麼找技能

2026-12-02 以 `ghcr.io/raybird/telenexus:v2.41.0` 測試（`--network none`、UID 1000、暫存 HOME 與 workspace，不碰正式部署）：

| 放置位置 | `opencode debug skill` 的結果 |
|---|---|
| `skills.paths: ["/ext"]`（寫在 workspace 的 `opencode.json`） | `/ext` 底下的技能被載入 |
| 同名技能同時在 `.opencode/skills` 與 `skills.paths` | 生效的是 `.opencode/skills` |
| 同名技能同時在 `skills.paths` 與 `~/.config/opencode/skills` | 生效的是 `skills.paths` |

結論：優先順序是 **workspace（專案層） > `skills.paths` > 全域**。

同日追加：專案層的技能目錄是 symlink、指向唯讀掛載的目錄時照常載入（`location` 顯示 link 的路徑）；link 指向不存在的位置時被略過，`opencode debug skill` 仍 exit 0、沒有警告。正式部署的 `memoria-memory-sync` 本來就是以 symlink 接進專案層。

同日在正式部署的 agent-runner（cwd `/app/workspace`）執行 `opencode debug skill`，共載入 21 個技能：

- `tao-of-opencode/references/superpowers/` 底下 10 份 SKILL.md 都被當成獨立技能（掃描是遞迴的）。（2026-12-02 Task 5.1 更正：原寫 11 份，多算的是 opencode 內建的 `customize-opencode`。）
- 內建技能在 workspace 與全域各有一份，生效的是 workspace 那份；workspace 的 `rag-skill` 目錄是名稱為 `kb-retriever` 的舊版（與 `7e60af6` 相同），全域的 `rag-skill` 因此也一起載入。
- 部署目錄的 `skills/`（掛成 `/app/skills`）還留著 v2.31 前就退役的 `agent-browser`：`install.sh --upgrade` 用 `tar -x` 覆蓋，不會刪除 bundle 裡已經沒有的目錄。現在 `sync-skills.mjs` 特別跳過它，所以沒有被載入。

## 決定 1：內建技能的位置

| 方案 | 做法 | 取捨 |
|---|---|---|
| A. 維持兩處複製（原核准） | 複製到專案層與全域層，靠 manifest 判斷舊版再換新 | 每次出新版都要登記 manifest；workspace 副本永遠蓋過新版，升級機制是唯一的更新途徑；全域那份實際上沒有作用 |
| B. 只複製到全域 | 複製到 `~/.config/opencode/skills` | 全域優先順序最低，workspace 留著的舊副本照樣蓋過它，仍要退役 workspace 副本、仍要升級機制；named volume 從主機看不到 |
| C. `skills.paths` 直接讀 `/app/skills` | 每次呼叫 opencode 時在 `OPENCODE_CONFIG_CONTENT` 加上 `skills.paths` | 不需要升級；但只有 TeleNexus 發起的呼叫看得到內建技能，`opencode.ts` 與技能索引都要改 |
| **D. 專案層建 symlink 指向 `/app/skills`（採用）** | 同步時在第一個目標（專案層）為每個內建技能建立 `{name} -> {BUILTIN_SKILLS_DIR}/{name}` | 不需要升級；所有 opencode 呼叫都看得到；`opencode.ts` 不用動、索引仍只掃專案層；從主機看 workspace 會有指向容器路徑的 link（主機上是斷的），內建技能移除後留下斷 link 要清 |

2026-12-02 使用者先選 C，同日改選 D。

D 的規則（只對第一個目標建 link；其他目標只做舊副本退役）：

| 專案層 `{name}` 的現況 | 處理 |
|---|---|
| 不存在 | 建 link |
| 已是指向 `{BUILTIN_SKILLS_DIR}/{name}` 的 link | 不動 |
| 實體目錄，與該技能任一已出貨版本完全相同 | 移到 `retired-skills/{name}-{id}`，再建 link |
| 實體目錄，與每個已出貨版本都不同（客製） | 保留，警告它取代了內建版本 |
| 指向別處的 link | 保留（使用者自己接的），警告 |

另外：指向 `BUILTIN_SKILLS_DIR` 內、但目標已不存在的 link（內建技能被移除後留下的）刪除；指向其他位置的斷 link 不動。已退役的技能名稱（`agent-browser`、`tao-of-opencode`）一律不建 link，即使部署的 `skills/` 還留著它們。兩個服務同時建 link 時，`EEXIST` 且 link 指向正確就安靜結束。

舊副本退役用的已出貨版本取自 git 歷史：

| 技能 | 版本 |
|---|---|
| `agent-browser` | `04f5f2d`（既有 manifest）、`718cc8b` 刪除前的內容若不同也登記 |
| `bmad-astrology-expert` | `a0e3bd3` |
| `memory` | `f07deef` |
| `rag-skill` | `7e60af6`、`b953477` |
| `scheduler` | `f07deef`、`0cb3ffe`、`b556791` |
| `skill-creator` | `aac9704` |
| `tao-of-opencode` | `4da6406` |
| `web-reading` | `718cc8b`（既有 manifest）、`f26c5a2`、`859331a` |

本次改版後的新內容（bmad v4.1.0、新的 memory／scheduler、create-ts-cli）也登記：之後有人把內建技能複製成實體目錄、沒改內容時，同樣認得出來。

D 的連帶修改：

- **部署的 `skills/` 要整個換掉**：bundle 移除的技能留在 `/app/skills` 會被建 link。`skills/` 在 `docs/installation.md` 裡屬於 release 擁有、隨 bundle 覆蓋，`install.sh --upgrade` 改成先移除舊的 `skills/` 再解壓。退役名稱不建 link 是第二道防線。
- **技能索引**：`generateOpencodeAgentsMd()`、`generateSkillsSummaryMd()` 用 `entry.isDirectory()` 篩選，symlink 會被略過（今天的 `memoria-memory-sync` 就沒進索引），要改成跟著 link 判斷。
- **`npm run skills:harvest`**：會把這些 link 列為「略過：symlink」，只是輸出多幾行，不影響判定。

## 決定 2：bot 的指引檔與開發 agent 的指引檔分開

根目錄 `AGENTS.md` 由 compose 掛成 bot workspace 的 `AGENTS.md`，但 `gitnexus analyze` 預設會改寫 `AGENTS.md` 與 `CLAUDE.md` 的 GitNexus 區塊。

| 方案 | 取捨 |
|---|---|
| **獨立檔案（採用）** | bot 的指引移到另一個路徑，兩份 compose 的掛載來源、`release.yml` 的打包、`install.sh` 的衝突清單一起改；根目錄 `AGENTS.md` 只給開發 agent。gitnexus 怎麼寫都不影響 bot。要動 bundle 結構，加跑 `npm run test:installer` |
| 刪區塊並加 `--skip-agents-md` | 改動小；但照 `CLAUDE.md` 的提示跑一次沒帶旗標的 analyze 就會寫回去，`CLAUDE.md` 的統計也不再更新 |

2026-12-02 使用者選獨立檔案。路徑在實作時定（候選 `bot/AGENTS.md`）；兩份 compose 一起改，`compose-parity` 照樣成立。舊部署根目錄的 `AGENTS.md` 升級後不再被掛載，留在原處不刪。

## 實作發現（2026-12-02，Task 3.1）

兩個問題都只在部署出現，開發機上看不到：部署的 `/app/skills` 只來自 release bundle（`release.yml` 的 `cp -R skills` 取 git checkout），映像本身不含 `skills/`。

- **`.gitignore` 的 `data/` 擋掉技能自帶的資料**：bmad v4.1.0 新增 `assets/data/`（9 個檔），`bazi-weight-data.js` 直接 `require` 其中的 JSON。沒追蹤就不會進 bundle。加上 `!skills/**/data/`，根目錄的執行期 `data/` 照舊忽略。
- **link 改變了 node 判斷模組格式的依據**：node 依腳本的真實路徑往上找最近的 `package.json`。以前內建技能複製在 `/app/workspace/.opencode/skills`，上層是 opencode 建的 `.opencode/package.json`（沒有 `type`，即 CommonJS；正式部署唯讀確認）；改成 link 後真實路徑在 `/app/skills`，往上找到的是 `/app/package.json`（`"type": "module"`），bmad 的腳本全用 `require`，會以 `require is not defined` 失敗。新增 `skills/package.json`（`"type": "commonjs"`），位置在所有技能目錄之外，bmad 的內容仍與上游完全相同，`.js` 的語意也與複製時代一致。之後新增的內建技能若用 ESM，要用 `.mjs` 或自帶 `package.json`。
