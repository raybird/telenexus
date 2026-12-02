# 審查報告
- 範圍：完整交付範圍（`git diff cb163e1 4e2cc5a`）
- 增量覆審：上一份 review-dac5f64.md，增量範圍 dac5f64..4e2cc5a
- Reviewed BASE SHA：cb163e1e317f9ef135a5e3515c994150615d5b29（與 `git merge-base main 4e2cc5a` 相同，未變）
- Reviewed HEAD SHA：4e2cc5afe9f53ed13700125f0216f8ef1149a0e5
- Reviewed patch-id：ccb86501248e71bfd9e3aa3e9e3ff6bedbc9c0b8（本輪重算相符）
- 獨立 reviewer：Claude Code general-purpose subagent（2026-12-02），未參與實作；前兩份報告也是我寫的
- 增量覆審的前提：
  - 上一份報告綁 dac5f64、記完整範圍，在 851d733 保存，之後沒被改過（`git diff 851d733 4e2cc5a -- review-dac5f64.md` 沒有差異）。
  - dac5f64 是 4e2cc5a 的祖先，中間沒有改寫歷史；BASE 不變。
  - 增量有三個提交：851d733 保存報告並把 `**現行 review**` 改成 review-dac5f64.md，1607e3a 只移動 README Timeline 的列（N-c），4e2cc5a 修正 N-a、N-b，另在 README 記 TBD-15、TBD-16，並在 TBD-7 加上「先不合併」。

## 問題與風險

### MUST FIX

無。

### SHOULD FIX

無。

### NICE TO HAVE（只限增量引入）

無。

## 已查核維度

其餘沿用 review-dac5f64.md。

### 上一份報告建議的處理

| 建議 | 使用者結論 | 本輪查核 | 結論 |
|---|---|---|---|
| N-a：`FALSE_ALARM` 比對不到改寫後的訊息 | TBD-15 修正 | `tests/skill-web-reading-upgrade.test.ts:294` 改為 `/有自訂內容\|已存在\|未套用\|取代\|未處理\|無法自動遷移/`。我把兩種樣式套在實際的訊息上：全域層「備份 {路徑} 已存在…（專案層的內建版本優先）」這種新寫法，新樣式比對得到，舊樣式比對不到；正常輸出（`Retired builtin`、`Linked builtin`、`Builtin skills: …`、`Generated …`）兩種樣式都不會誤中，所以不會讓 AC-1 的測試誤判失敗。多加「無法自動遷移」後，已退役技能的保留訊息也算在誤報裡 | 已修好 |
| N-b：部署目錄檢查只認 ghcr 映像 | TBD-16「補充中止訊息」 | `scripts/install.sh:149`：檢查條件不變，只改中止訊息，寫明缺 `ghcr.io/raybird/telenexus` 映像、部署檔都沒有更動（中止在解壓之前，與程式順序相符），也寫了改用其他映像來源時的處理（先把 `skills/` 移走再升級；`skills/` 不存在時不會進入這段檢查，bundle 會重新放上）。`test-installer-upgrade.sh` 的「不是 TeleNexus 部署時中止、不動別人的 `skills/`」照舊通過，也就實際跑到了這行訊息 | 已修好 |
| N-c：Timeline 順序 | 記帳修正 | 1607e3a 只把那一列移到「Task 3.1 實作發現」之後，屬記帳區段 | 已修好 |

### 受影響之處

- `FALSE_ALARM` 只在本測試檔的 AC-1 系列中搭配 `doesNotMatch` 使用（`git grep FALSE_ALARM` 確認），放寬的樣式只會讓誤報更容易被抓到，不會削弱其他斷言。
- `install.sh` 只改了字串，控制流程沒變。

### 本輪自跑命令（4e2cc5a，2026-12-02）

- `npm run test`：exit 0，`# tests 1017`、`# pass 1017`、`# fail 0`
- `npm run test:installer`：`installer upgrade checks passed`
- `npm run lint`：exit 0
- `node scripts/build-skill-manifests.mjs --check`：`內建技能 manifest 與 git 歷史一致（9 個技能）`

### 豁免、待確認與限制

- TBD-7（合併方式）仍待確認，使用者回答「先不合併」。之後若以 squash 或 rebase 合併，要在 main 重跑 manifest 產生並提交。
- 本輪沒有碰正式部署，也沒有重建映像；增量沒有動到同步腳本、Dockerfile 與包裝命令。
- README 的 `**現行 review**` 仍指向 review-dac5f64.md，要由保存本報告的提交更新。

## 流程判定
PASS

PASS 只適用於上列 Reviewed HEAD SHA；之後提交 README 記帳區段與本報告以外的檔案會讓它失效，提交前先告知使用者（review-evidence.md「審查之後的提交」）。
