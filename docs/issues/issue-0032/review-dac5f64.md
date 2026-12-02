# 審查報告
- 範圍：完整交付範圍（`git diff cb163e1 dac5f64`）
- 增量覆審：上一份 review-03f3a72.md，增量範圍 03f3a72..dac5f64
- Reviewed BASE SHA：cb163e1e317f9ef135a5e3515c994150615d5b29（與 `git merge-base main dac5f64` 相同，未變）
- Reviewed HEAD SHA：dac5f64bfbd6944b859b11fd65135d7d019b414f
- Reviewed patch-id：469ee7bf104632ab5b44f8d2380e3ea226cc19ee（本輪重算相符）
- 獨立 reviewer：Claude Code general-purpose subagent（2026-12-02），未參與實作；上一份報告也是我寫的
- 增量覆審的前提：上一份報告綁 03f3a72、記完整範圍，在 e9d6f9f 保存；03f3a72 是 dac5f64 的祖先，中間沒有改寫歷史；BASE 不變。`git diff e9d6f9f dac5f64 -- review-03f3a72.md` 沒有差異，保存後沒被改過。增量只處理上一份 PASS 的建議：e9d6f9f 是報告與 README 記帳，dac5f64 是修正。

## 問題與風險

### MUST FIX

無。

### SHOULD FIX

無。

### NICE TO HAVE（只限增量引入）

- N-a：`tests/skill-web-reading-upgrade.test.ts:294` 的 `FALSE_ALARM` 裡有 `備份已存在` 這個分支。N2 修正後，訊息改成「備份 {路徑} 已存在」（`scripts/sync-skills.mjs:198`），這個分支再也比對不到。AC-1 系列只用專案層，誤報訊息都含「取代」，目前的判定不受影響。這是證據持久力的問題，可以把分支改成 `備份 .* 已存在`。
- N-b：`scripts/install.sh:148-149` 的部署目錄檢查只認 `ghcr.io/raybird/telenexus`。把 compose 改用鏡像 registry 或自建映像的部署，`--upgrade` 會以「不是 TeleNexus 部署」中止。中止發生在解壓之前，部署檔都沒動，使用者可以手動改回。中止訊息可以多一句可能的原因。
- N-c：`docs/issues/issue-0032/README.md` Timeline 新增的「獨立審查 review-03f3a72 判 PASS…」一列，插在較早發生的「Task 3.1 實作發現」一列前面，順序不是時間順序。屬記帳區段，之後的記帳提交可以順手調整。

## 已查核維度

其餘沿用 review-03f3a72.md。

### 上一份報告建議的處理

| 建議 | 使用者結論 | 本輪查核 | 結論 |
|---|---|---|---|
| S1 並行誤報 EISDIR | TBD-8 修正 | `scripts/sync-skills.mjs:202-207`：改名失敗時以 `settledElsewhere()` 判斷，不再列舉錯誤碼。我用上一份報告的掛勾重新驗證：在 B 的 `renameSync` 前先跑完整個 A。dac5f64 的腳本沒有任何警告，結果是 link 加一份備份；把 catch 換回舊寫法（只放過 `ENOENT`／`ENOTEMPTY`／`EEXIST`）的變異副本照舊印 `web-reading 未處理…EISDIR`。新增的 `AC-1 B 改名到備份之前…` 測試（`raceHook(..., 'renameSync', ..., false)`）掛在同一個交錯點。EIO 注入的 S-C 測試仍然會拋出並印「未處理」：原處還是實體目錄時 `settledElsewhere()` 為否，沒有把真正的失敗吞掉 | 已修好 |
| S2 刪除整個 `skills/` | TBD-9「只清空內容＋檢查部署目錄」 | `scripts/install.sh:144-157`：`docker-compose.yml` 含 `ghcr.io/raybird/telenexus` 才動手；`skills` 是 symlink 時只 `rm -f`，否則 `find skills -mindepth 1 -delete`。我用 alpine 拋棄式容器（`--network none`）實測：`:ro` bind mount 掛著的目錄改成清空內容再寫入新檔，容器內讀得到新內容。上一輪 `rm -rf` 加重建時，容器內是空的。安裝器測試新增三項：inode 不變、不是 TeleNexus 部署時中止且不動別人的 `skills/`、全新安裝。repo 自己的開發用 `docker-compose.yml` 沒有 ghcr 映像，在 repo 裡誤跑 `--upgrade` 也會中止 | 已修好 |
| S3 來源掃描失敗時靜默不建 link | TBD-10 修正 | `handleSkill()` 改成 `linkable = isPrimary && inSource && !retired`，`current` 以 `fs.realpathSync` 後的路徑掃描，失敗只略過「與目前版本相同」的判斷。我重跑上一輪的兩種重現：來源經過 symlink 祖先、技能裡含 symlink，兩者都是 `linked=2`，沒有警告。link 目標、`classify` 的 builtin-link 比對、斷 link 清理都用同一個 `sourceDir`，三者一致。已退役名稱仍不建 link（`!retired`，ghost 案例照舊通過） | 已修好 |
| S4 `kb-retriever` 退役 | TBD-11 使用者確認退役 | README 記帳已記，沒有程式變更 | 已結案 |
| N1 死檔 | TBD-12 修正 | `scripts/retired-agent-browser.json` 已刪。`git grep` 只剩 issue 0010／0024 的歷史證據和本 issue 文件提到它，沒有程式或測試讀它 | 已修好 |
| N2 重複分支 | TBD-12 修正 | 退役技能「備份已存在」併入 `keep(keepMessage(...))`；agent-browser 的訊息仍含「無法自動遷移…舊瀏覽器後端不可用」，`skill-browser-migration` 的斷言照舊通過 | 已修好；N-a |
| N4 CLAUDE.md 措辭 | TBD-12 修正 | `CLAUDE.md:61` 改成包裝命令執行 `dist/tools/*.js` | 已修好 |
| N6 全新安裝只有靜態證據 | TBD-12 修正 | `scripts/test-installer-upgrade.sh` 新增空目錄、沒有 tty 的全新安裝：有 compose、`bot/AGENTS.md`、`.env`、`ai-config.yaml`，`skills/` 與 bundle 相同，沒有呼叫 `compose up`。沙盒照舊用假的 curl 與 docker 加 `setsid` | 已修好 |
| N3、N5 | TBD-13、TBD-14 不修 | 已記待確認事項 | 不追 |

### 受影響之處

- `handleSkill()` 多了一個參數 `inSource`，唯一的呼叫點 `syncBuiltinSkills()` 已同步修改（`git grep handleSkill` 只有這兩處）。
- `settledElsewhere()` 現在也會在改名失敗後被呼叫。它會重新 `classify`，對非專案層的目標只看原處是否已不存在，對已退役的技能也一樣，與 S1 的語意一致。
- 安裝器的部署目錄檢查只在 `$FORCE` 而且已有 `skills/` 時才跑。全新安裝不經過這段，新增的全新安裝測試已覆蓋。

### 本輪自跑命令（dac5f64，2026-12-02）

- `npm run test`：exit 0，`# tests 1017`、`# pass 1017`、`# fail 0`
- `npm run test:installer`：`installer upgrade checks passed`
- `npm run lint`：exit 0
- `node scripts/build-skill-manifests.mjs --check`：`內建技能 manifest 與 git 歷史一致（9 個技能）`，exit 0

### 豁免、待確認與限制

- TBD-7（合併方式）仍待確認，與上一份報告相同。
- 本輪沒有重建分支映像，也沒有碰正式部署。增量只動到同步腳本、安裝器、測試與文件，映像內的部分（包裝命令、Dockerfile）沒有變更。
- README 的 `**現行 review**` 仍指向 review-03f3a72.md，要由保存本報告的提交更新。

## 流程判定
PASS

PASS 只適用於上列 Reviewed HEAD SHA；之後提交 README 記帳區段與本報告以外的檔案會讓它失效，提交前先告知使用者（review-evidence.md「審查之後的提交」）。
