# 審查報告
- 範圍：完整交付範圍（`git diff cb163e1 03f3a72`，9 個提交 c67121e～03f3a72）
- Reviewed BASE SHA：cb163e1e317f9ef135a5e3515c994150615d5b29
- Reviewed HEAD SHA：03f3a7279443aea0bdff9dd495cc3a8fb280edc5
- Reviewed patch-id：1d0622f555d98554c2c7bc5f8fcada01eddeada7（本輪重算相符；BASE 等於 `git merge-base main HEAD`）
- 核准基線：README `**核准 commit**` 為 `6e44acf`，是 BASE 的祖先；`git diff 6e44acf 03f3a72 -- README.md` 的 Gherkin 差異只有 SCN-003 的例子（kb-retriever → stock-analysis），條件、動作、結果不變，屬措辭修訂，已記 Timeline
- 獨立 reviewer：Claude Code general-purpose subagent（2026-12-02），未參與實作

## 問題與風險

### MUST FIX

無。

### SHOULD FIX

**S1. 並行同步在「檢查備份之後、改名之前」的交錯會誤報警告（issue 0026 AC-1 的保障在新程式出現缺口）**
- 位置：`scripts/sync-skills.mjs:197-212`
- 重現：用 `--import` 掛勾包住 B 的 `fs.renameSync`，B 呼叫 `rename(candidate, retired-skills/web-reading-718cc8b)` 前先同步跑完整個 A。A 印 `Retired builtin web-reading copy`、`Linked builtin web-reading`；B 接著印 `[SkillSync] web-reading 未處理，保留原本的版本（…）：EISDIR: illegal operation on a directory, rename …`。最後的狀態是對的：一份備份，專案層是 link。
- 原因：A 改名完並建好 link 後，原處成了 symlink。B 把 symlink 改名到已存在的備份目錄，Linux 回 `EISDIR`，但 catch 只處理 `ENOENT`、`ENOTEMPTY`、`EEXIST`，於是外層把它印成「未處理」。舊程式在同一個交錯下，原處是 A 換上的實體目錄，改名得到 `ENOTEMPTY`，會安靜結束；新程式改成建 link 後才出現這個缺口。
- 影響：只在第一次升級（部署裡還有舊副本）時會碰到。window 只有 `existsSync`、`mkdirSync`、`renameSync` 這幾個 syscall，機率低。發生時違反 SCN-001／SCN-002「同時同步時另一個不印警告」，而且訊息寫「保留原本的版本」，其實已經換成 link，會誤導維護者。
- 建議：改名失敗時先跑 `settledElsewhere()`，成立就 `return null`，不成立才拋出，比逐一列舉錯誤碼穩。再照現有 `raceHook` 的寫法補一支掛 `renameSync` 的確定性測試。

**S2. `install.sh` 刪掉整個 `skills/` 目錄，執行中的容器會看到空的 `/app/skills`，所有內建技能的 link 都斷掉（`需決策`）**
- 位置：`scripts/install.sh:145-149`
- 重現（本機 alpine 拋棄式容器，`--network none`）：把暫存目錄 `skills/` 以 `:ro` bind mount 掛進容器，在主機上 `rm -rf skills` 後重建同名目錄並寫入新檔，容器內 `ls -la /app/skills` 是空的，讀新檔得到 `No such file or directory`。bind mount 綁的是舊目錄，新建的目錄要等容器重建才看得到。
- 影響：本版起內建技能是執行期即時經由 link 讀 `/app/skills`，以前則是讀 workspace 的副本。所以從本版再往後升級時，從解壓到 `docker compose up --force-recreate` 之間（`docker compose pull` 拉映像的時間），執行中的 bot 一個內建技能都載入不到。使用者在升級問句回答 `n`，或用 `--force` 而不啟動時，這個狀態會一直持續到重建，安裝器的提示只說「容器仍是舊版」。從 v2.41.0 這類複製時代的版本升上來的第一次不受影響，因為舊容器讀的是副本。
- 待決問題：升級途中的 `/app/skills` 要呈現哪一種狀態？
  - (a) 保留目錄本身、只清空內容再解壓，例如 `find skills -mindepth 1 -delete`；`skills` 是 symlink 時照舊 `rm`。執行中的舊映像會立刻讀到新版技能內容：這段期間新技能文件可能用到舊映像沒有的命令（例如本版的 `telenexus-memory`）。
  - (b) 維持現狀，但在 `n`／略過啟動的提示補一句「重建前內建技能無法載入」。
  - reviewer 建議 (a)。新內容配舊映像的時間只有拉映像那段，而且與複製時代 tar 覆寫時，執行中容器看到的情況相同。
- 附帶（NICE TO HAVE 層級）：`rm -rf skills` 沒檢查目前目錄是不是 TeleNexus 部署。在錯的目錄（例如任何有 `skills/` 的專案）執行 `--upgrade`，以前是覆寫檔案，現在會整個刪掉那個 `skills/`。可以加一道守門，例如要求 `docker-compose.yml` 含 `ghcr.io/raybird/telenexus`。

**S3. 內建技能來源掃描失敗時不建 link，也沒有任何訊息**
- 位置：`scripts/sync-skills.mjs:161`（`linkable = isPrimary && current !== null`）與 `:283`（`current = scanDirectory(...) || null`）
- 重現：(1) `BUILTIN_SKILLS_DIR` 經過一個 symlink 祖先（例如 `linked -> real`，指定 `linked/skills`）：輸出 `linked=0, retired=0, kept=0`，專案層空的，沒有警告。(2) 來源裡某個技能目錄內含 symlink：該技能不建 link，其他技能照常，沒有警告。
- 影響：正式容器的 `/app/skills` 是 bind mount，不是 symlink；出貨技能裡的 symlink 也會讓 `build-skill-manifests.mjs` 拋錯，manifest 一致性測試會攔下。所以正式部署目前碰不到。但開發機若從經過 symlink 的路徑跑同步或測試（例如 `tests/skill-builtin-links.test.ts` 的 `resolve('skills')`），會變成靜默失敗，與專案「失敗要可見」的原則相反。
- 建議：建 link 不依賴來源能否雜湊，`current` 只拿來判定 `shipped`。或者在 `current` 為 null 而技能沒有退役時印一行警告。

**S4. 正式部署的 `kb-retriever` 會被退役，與核准當時的理解不同（`需決策`）**
- 位置：`docs/issues/issue-0032/README.md:23`、`:230`
- 說明：核准時，「不在範圍內」寫的是「正式部署把 workspace 的 `rag-skill` 改名成 `kb-retriever`，屬於部署端客製，必須保留」，SCN-003 的例子也是「部署端改名的 kb-retriever 不受影響」。實作時比對出它其實是 `rag-skill` 目錄、內容與 `7e60af6` 完全相同（當時的技能名就是 `kb-retriever`），依 SCN-002 會退役，換成名為 `rag-skill` 的 link（實地驗證第 1 項也是這個結果）。規則本身沒變，備份留在 `retired-skills/rag-skill-7e60af6`，可以復原。不過 bot 看到的技能名稱會從 `kb-retriever` 變成 `rag-skill`，與使用者核准時以為的「保留」不同。Timeline 記成措辭修訂，沒有使用者確認的紀錄。
- 待決問題：使用者是否接受升級後正式部署的 `kb-retriever` 退役、改由 `rag-skill` 提供？
  - (a) 接受，記入待確認事項。
  - (b) 不接受，需要另訂保留規則：這會改變 SCN-002，要重新核准。
  - reviewer 建議 (a)，另請使用者確認排程提示詞裡有沒有用名稱指定 `kb-retriever`。

### NICE TO HAVE

- N1：`scripts/retired-agent-browser.json` 已經沒有任何程式或測試讀取（`git grep` 只剩文件提到它），內容也已併入 `scripts/builtin-skill-manifests/agent-browser.json`，是死檔。README 寫明「保留」，屬作者的選擇；可以刪除，或在檔頭註明只是歷史紀錄。
- N2：`scripts/sync-skills.mjs:197-203`：退役技能「備份已存在」另寫了一份 `settledElsewhere()`＋`console.warn`，與 `keep()` 重複。把訊息併進 `keepMessage()` 就能統一走 `keep()`。
- N3：`scripts/harvest-skills.mjs:108-111` 會把 7 個內建 link 都列成「skipped: symlink」。每次 `npm run skills:harvest` 都多 7 行雜訊，可以認出指向 `BUILTIN_SKILLS_DIR` 的 link，另列或略過。
- N4：`CLAUDE.md:61` 仍寫 dev 容器裡的記憶與排程技能「call `dist/tools/*.js`」。現在是經由 `telenexus-memory`／`telenexus-scheduler` 呼叫，在 dev 容器同樣會失敗，結論不變，措辭可以跟著更新。
- N5：`.gitignore:52` 的 `!skills/**/data/` 也會讓日後用 `skills:harvest --promote` 收進來的技能裡的 `data/` 被追蹤。公開 repo 要注意，`promote` 目前只提醒疑似 token。
- N6：SCN-008「以 install.sh 全新安裝」只有靜態證據（`release.yml` 打包、`bot-guide.test.ts`、衝突清單）。沙盒只實跑了 `--upgrade`。全新安裝走同一段 `tar -x`，風險低；要補的話，可以在 `test-installer-upgrade.sh` 加一個空目錄、不帶 `--force` 的案例。

## 已查核維度

### 驗收與證據

| SCN | 證據位置 | 本輪查核 | 結論 |
|---|---|---|---|
| SCN-001 | `tests/skill-builtin-links.test.ts`（新部署建 link、冪等、斷 link 清理）、`tests/skill-web-reading-upgrade.test.ts`、`evidence/step5-1-field-verification.md` 第 1、4 項 | 自跑 `check-opencode-skill-loading.sh telenexus:issue-0032-test` 三項 ✓。分支映像（`--network none`，repo `skills/` 唯讀掛載、暫存 workspace）同步兩次：`linked=7` → `linked=0`，全域層 0 個；`opencode debug skill` 列出 7 個內建技能，都經由 `/app/workspace/.opencode/skills/*` 載入 | 通過；並行誤報的缺口見 S1 |
| SCN-002 | `skill-builtin-links` 退役、已退役 ghost、並行、掃描途中被搬走、與目前版本相同；實地驗證 `retired=14` | 讀程式與測試；以掛勾重現 EISDIR 交錯 | 通過；S1 |
| SCN-003 | `skill-builtin-links` 5 種保留案例與不同名技能案例 | 讀程式：custom、other-link、目錄內 symlink、備份已存在都走 `keep()`，訊息含技能名稱、「取代」與內建路徑 | 通過 |
| SCN-004 | `skill-builtin-links` 索引案例（symlink 技能列出，ghost 與斷 link 不列） | 讀 `listPrimarySkills()` | 通過 |
| SCN-005 | `tests/docker/telenexus-cli-wrappers.test.ts`、`tests/builtin-skills-content.test.ts`（子命令與 `src/tools/*-cli.ts` 逐一相符）、實地驗證第 2 項 | 分支映像內，cwd 為 `/app/workspace` 跑 `telenexus-scheduler list` exit 0；`telenexus-memory stats` 帶 `ALLOWED_USER_ID` exit 0；資料庫建在 `DB_PATH`，workspace 底下沒有 `.db` | 通過 |
| SCN-006 | `builtin-skills-content.test.ts`（經由 symlink 跑排盤管線、`data/` 放行、無 tests 與 `_wife_chart.js`）、實地驗證第 3 項 | 自跑 `diff -r --exclude=tests ~/Documents/RCodes/Crape-Myrtle/bmad-astrology-expert skills/bmad-astrology-expert` 完全相同（上游 `describe` 為 v4.1.0、工作目錄乾淨；追蹤檔扣掉 tests/ 是 44 個，與本 repo 的 44 個相同） | 通過 |
| SCN-007 | `tests/docker/bot-guide.test.ts` | 讀 diff：三份檔案都沒有 tao 區塊 | 通過 |
| SCN-008 | `bot-guide.test.ts`（兩份 compose 各兩處掛載、release.yml 打包）、`test-installer-upgrade.sh`（升級後有 `bot/AGENTS.md`、舊 `AGENTS.md` 不變）、Task 4.2 的 gitnexus 觀測 | 自跑 `npm run test:installer` 通過；compose 兩份去掉 build/image 後只差註解 | 通過；N6 |
| SCN-009 | `test-installer-upgrade.sh` 實跑 `--upgrade` 與「bundle 缺 skills/ 時中止」 | 讀沙盒：假 `curl` 只複製 bundle、其他請求一律失敗；假 `docker` 只記錄呼叫；`setsid -w`＋`< /dev/null` 沒有 tty；`--version v9.9.9` 不查 API；部署在 `mktemp -d`，`trap` 清理。不碰網路、docker、tty | 通過；執行中容器的副作用見 S2 |
| SCN-010 | 實地驗證第 1 項 | 自行 clone `raybird/ts-cli-skill`，checkout `52d1886` 後 `diff -r skills/create-ts-cli` 完全相同 | 通過 |

自跑命令（被審查提交，2026-12-02）：
- `npm run test`：exit 0，`# tests 1015`、`# pass 1015`、`# fail 0`；測試檔 111 個（`find tests -name '*.test.ts'`）
- `npm run test:installer`：`installer upgrade checks passed`
- `node scripts/build-skill-manifests.mjs --check`：`內建技能 manifest 與 git 歷史一致（9 個技能）`，exit 0
- `npm run lint`：exit 0

### 相關失敗面

| 輸入／狀態 | 預期 | 覆蓋 | 判定 |
|---|---|---|---|
| 兩個服務同時同步，A 在 B 掃描途中搬走副本 | B 不警告，補上 link | 確定性掛勾測試（readdirSync） | 通過 |
| A 在 B「檢查備份前」完成 | B 不警告 | 掛勾測試（existsSync） | 通過 |
| A 在 B「檢查備份後、改名前」完成 | B 不警告 | 無；本輪重現出誤報 | S1 |
| 兩個服務同時建同一個 link | 一方 EEXIST 後安靜結束 | 並行測試（beta） | 通過 |
| 副本客製、多了檔案、目錄內 symlink、指向別處的 link、備份已存在 | 原地保留並警告 | 5 種參數化案例＋agent-browser 7 種、web-reading 3 種舊案例 | 通過 |
| 退役位置或祖先含 symlink | 不搬，警告 | agent-browser 2 種祖先 symlink（原樣通過）、`pathHasSymlink(retiredSkillsDir)` | 通過 |
| 退役改名失敗（EIO） | 舊版留在原處、不建 link，下次照常退役 | S-C 改寫案例 | 通過 |
| 來源目錄不存在 | 不退役、不清 link | 「來源目錄不存在」案例；程式 `:271` 提前返回 | 通過 |
| 來源路徑含 symlink，或內建技能含 symlink | 建 link，或可見的警告 | 無；本輪重現是靜默不建 | S3 |
| 斷 link 指向 `BUILTIN_SKILLS_DIR` 內／外 | 內：刪；外：不動 | SCN-001 斷 link 案例 | 通過 |
| 已退役名稱殘留在部署 `skills/` | 不建 link，索引不列 | ghost 案例；實地驗證另加殘留目錄 | 通過 |
| web-reading 舊版 718cc8b（issue 0024） | 退役並換成 link | 改寫後的 SCN-008 案例 | 通過；語意由「換新」改成「退役＋link」，依 TBD-3／TBD-6 核准 |
| `.web-reading-new-*` 過期暫存（issue 0026 AC-3） | 照舊清理 | 2 支暫存清理案例原樣通過 | 通過 |
| bundle 缺 `skills/`、pipefail 下的 SIGPIPE | 中止，不刪舊 `skills/` | 安裝器沙盒第二個案例；`grep > /dev/null` 取代 `grep -q` | 通過 |
| 部署 `skills` 是 symlink | `rm -rf` 只刪 link，解壓成實體目錄 | 讀程式（`-e || -L`） | 可接受 |
| `--force` 首次安裝且沒有 `skills/` | 不進入刪除分支 | 讀程式 | 通過 |
| 升級途中執行中的容器 | 內建技能持續可用 | 無；本輪實測 bind mount 變空 | S2 |
| squash／rebase 合併 | manifest 重產 | `--check` 測試會失敗（淺複製時略過） | 已揭露為 TBD-7 |

既有測試改寫的真偽：逐一對照 implementation-plan Task 2.1 列出的改寫，和 `git diff` 看到的一致。被刪的兩支 S-C 驗的是「複製新版的回滾」，這段行為已不存在，改成「退役改名失敗」的隔離案例，語意對應合理。AC-1 的掛勾點從 `lstatSync` 換成 `existsSync`，交錯時機不變。`FALSE_ALARM` 多加了 `取代`、`未處理`，比原本嚴格。沒有看到假綠燈。`skill-builtin-links` 的 manifest 雜湊與期望值都是字面值，與實作不同源。S1 是改寫時漏掉的新交錯，不是既有斷言被削弱。

### 需求、架構、安全、品質

- 需求：10 個 SCN 都有責任 Task 與證據。範圍外的 `src/core/opencode.ts`、`src/tools/`、`rag-skill`、`skill-creator`、`web-reading` 內容都沒有改動（diff 確認）。
- 架構：同步改成 manifest 登記表加單一 `handleSkill()`，取代原本 agent-browser 與 web-reading 兩套專用流程，範圍收斂。manifest 由 git 歷史產生，`--check` 守住一致性；`retired` 旗標以 HEAD 的 `skills/` 有沒有該目錄決定，與「已退役名稱不建 link」對得上。`skills/package.json` 不會被當成技能：`sourceSkillNames()` 只取目錄，`build-skill-manifests` 的正則需要 `skills/<名稱>/`。`skills/` 底下沒有 ESM 的 `.js`，`create-ts-cli/resources` 自帶 `type: module` 的 package.json，不受影響。`.dockerignore` 的 `data/`、`*.md` 只比對根目錄，而且映像本來就不含 `skills/`。manifest 經 `COPY --from=builder /app/scripts` 進映像。
- compose 與打包：兩份 compose 去掉 build/image 後只差註解，`compose-parity` 通過；`release.yml` 建 `bot/` 並複製檔案，與掛載來源一致。
- 安全與公開 repo 去敏：`_wife_chart.js` 已從 `skills/` 移除，舊提交裡仍查得到，README 已列為不在範圍內。bmad 文件裡的範例出生資料（1980-12-28 11:45 台南）在 BASE 的 `references/chart-calculator.md:890` 與 `generate_chart.js:4` 就已公開，不是本次新增。`bot/AGENTS.md` 的使用者稱呼原本就在根目錄 `AGENTS.md`。issue 文件與證據沒有本機絕對路徑、Telegram ID、token。link 指向唯讀掛載，bot 改不到內建技能本身。
- 文件：`docs/installation.md` 寫的是「適用含 issue 0032 的版本」，沒有宣稱正式部署已套用；CLAUDE.md、runtime-boundary、project.md 都跟著更新。小處見 N4。
- 跨 Task 重複與過度設計：`harvest-skills.mjs` 與 `build-skill-manifests.mjs` 各自從 git 歷史比對版本。前者在主機上有 git，後者為沒有 git 的容器產生資料，分開有理由，不列問題。重複的退役保留分支見 N2，死檔見 N1。整體沒有明顯的過度設計。

### 豁免、待確認與限制

- Gate 豁免：不開 PR，改由本機獨立審查（README Gate 豁免紀錄，2026-12-02）。本報告就是那份本機審查。
- 待確認：TBD-7（合併方式）仍為待確認。squash 或 rebase 合併後要在 main 重跑 `build-skill-manifests.mjs` 並提交，否則 manifest 一致性測試會失敗。失敗會被看見，不影響執行期判斷，因為版本 id 只用來命名備份，比對靠內容雜湊。合併前必須由使用者決定。S2、S4 另需使用者決定。
- 限制：
  - 沒有碰 `~/Documents/RunTelenexus`，正式部署的實地驗證只引用作者的 `step5-1-field-verification.md`。
  - 分支映像 `telenexus:issue-0032-test` 是作者由 `43e667f` 建的。`43e667f..03f3a72` 只改文件，同步腳本與 Dockerfile 都相同，所以映像內的查核適用被審查 HEAD。我沒有自己重建映像，也沒跑 `npm run build`。
  - 沒有重跑 `gitnexus analyze` 的觀測（SCN-008 第 2 句），沿用 Task 4.2 的證據。
  - S1 的機率只做了定性估計，沒做統計。

## 流程判定
PASS

PASS 只適用於上列 Reviewed HEAD SHA；之後提交 README 記帳區段與本報告以外的檔案會讓它失效，提交前先告知使用者（review-evidence.md「審查之後的提交」）。
