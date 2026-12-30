# 審查報告

- 範圍：完整交付範圍（增量覆審）
- Reviewed BASE SHA：a8e597da728dc30c705a01a7fb9a983f1a9e9e7d
- Reviewed HEAD SHA：e4576f3519a34109e9fddfb3f62ceeee5ff8a982
- Reviewed patch-id：07fa73c1e6a77cf761b11899fff9878f9063d0c4（已重算，相符）
- 獨立 reviewer：宿主隔離 subagent（general-purpose）
- 增量覆審：上一份報告是 `review-a2f2ff7.md`（完整範圍，RETURN），增量範圍 `a2f2ff7f14a605900c7e27a17e33df5a05f2594d..e4576f3519a34109e9fddfb3f62ceeee5ff8a982`。條件都成立：H1 是新 HEAD 的祖先，沒有改寫歷史，與 `origin/main` 的 merge-base 仍是原 BASE。
- 核准：Gherkin 自核准 commit `a8e597d` 起沒有變動。增量只改了「涉及檔案」、`## 現況` 與 Timeline。

**結論：PASS。M1～M3 都已修好，沒有新的 MUST FIX。** 另有 3 項 NICE TO HAVE，不影響放行。

## 問題與風險

### MUST FIX

無。

### SHOULD FIX

無。

### NICE TO HAVE

- **N5（增量引入）排程全部逾時時，「AI 執行成功率」不會下降**
  - 位置：`src/runner.ts:546`、`:719`
  - 排程層與 opencode 的逾時預設都是 30 分鐘，排程的計時從排隊前就開始，所以通常先到。它會中斷連線，runner 因此不再把這一次計為失敗。
  - 不列更高等級，因為其他觀測面都還在：排程逾時會記 `scheduler:task-timeout`、發 `schedule_fail` 事件並通知 Telegram；呼叫 runner 逾時會記 `runner:request`。頁面上方的錯誤警示也會出現。計畫文件已揭露這個取捨。
  - 這和地雷 L-02（觀測面看起來都正常）的方向相近。之後可以讓呼叫端傳入中止原因，只排除使用者停止。
- **N6（BASE 就存在，上次漏列）runner 剛重啟時會誤報成功率 0%**
  - 位置：`src/web/public/app/main.js` 的 `describeProblem()`、`src/web/public/app/views/status.js`
  - runner 啟動就寫出狀態檔，還沒有任何請求時內容是 `Success Rate: 0.0%`。頁面會顯示「AI 執行成功率只有 0%」，直到第一次成功；狀態頁準備好的「還沒有紀錄」也用不到。以讀程式確認，未實際啟動畫面。
  - 建議：`total_requests` 是 0 時視為沒有紀錄。
- **N2（沿用）** 舊版英文備用頁 `getWebAppHtml()` 沒有處理。計畫已寫明理由：正常安裝不會用到，移除要連同既有測試一起改。可以接受。

## 已查核維度

### 上一份報告的發現逐項確認

| 項目 | 結果 | 重新驗證 |
|---|---|---|
| M1 摘要排隊時停止無效 | 已修好 | 同一支重現腳本：201 字訊息由 3001 ms 降為 86 ms，短訊息 83 ms |
| M2 跳到日期卡死 | 已修好 | 載入真正的 `chat.js`：初次載入中跳轉、5 ms 內連續跳轉都正常結束，之前是 exit 124。年份輸入到 `0002` 時不再載入歷史 |
| M3 健康檢查失敗 | 已修好 | 執行 release compose 的指令，三種 token 設定都是 exit 0。服務停止時 exit 1，由新測試對三份檔案涵蓋。`/api/health` 沒有放寬，仍回 401 |
| S1 停止計入失敗 | 已修好 | 停止不再計入，audit 仍有紀錄並標示 `caller-disconnected`。副作用見 N5 |
| S2 主機執行時漏警告 | 已修好 | 沒有 `WEB_HOST_PUBLISH_ADDR` 時看 `WEB_BIND` |
| N1 主機名稱帶連接埠 | 已修好 | `Nexus.lan:3030` 解析為 `nexus.lan` |
| N3 `stopped` 的文件說法 | 已修好 | 文字與 runner 的 lane 排隊行為一致 |
| N4 升級提示 | 已修好 | 見下方「增量內其他檔案」 |

### 受影響程式與失敗面

- **Telegram 行為不變**：以相同輸入比對新舊兩版 `persistUserMessage()`，沒有 `stopSignal` 時輸出完全相同。比對了三種情況：
  - 摘要成功時的呼叫參數與存入內容。
  - 摘要丟出例外時照樣往外傳。
  - 摘要中 `/abort` 的錯誤訊息，以及沒有存入訊息。
- **停止與摘要**：
  - 還在排隊就立刻離開，輪到時不執行。
  - 已開始則送出中止並等它收尾。
  - 兩種情況使用者訊息都照常存入，而且不記為系統錯誤。
- **歷史載入的交錯**：對真正的 `chat.js` 隨機混合重新載入、捲動、跳轉、送出與切換頁面，共 1500 次操作。正常 API 與約 15% 隨機失敗的 API 各跑一輪，都沒有卡死，也沒有重複、缺漏或亂序的訊息與日期分隔。
- **runner 斷線**：
  - 已經算完但呼叫端先斷線時，成功與失敗都不計，合理。
  - 沒有斷線的真實失敗仍計入，因為判斷條件只看中止訊號。
  - `/run` 與 `/run/stream` 兩條路徑改法一致。

### 增量內其他檔案

- **變數改名**：
  - 兩份 compose 都以 `WEB_PUBLISH_ADDR` 的值傳入 `WEB_HOST_PUBLISH_ADDR`；`docker-compose.dev.yml` 是疊加檔，會繼承，不必另列。
  - `docker compose config` 實測，預設與 `0.0.0.0` 兩種情況下，傳入值都和 `host_ip` 相同。
  - `main.ts`、設定參考文件與測試一致。使用者要設的仍是 `WEB_PUBLISH_ADDR`，說明文字正確。
- **`scripts/install.sh`**：
  - 實際執行新增的片段：沒設定或只有註解時顯示提示，已設定時不顯示。
  - 結尾的健康檢查改為檢查首頁，設了 token 也能用；`docs/installation.md` 同步。
- **README 現況**：`**現行 review**` 的位置與連結正確。

### 測試與證據真偽

在新 HEAD 執行：

- `npm test` 1067 項全過，與文件相符。
- lint、`tsc --noEmit`、`npm run test:installer` 與變更檔案的 prettier 檢查都通過。

把新測試放到沒修好的程式上，確認會失敗：

| 對照 | 結果 |
|---|---|
| 修正前的 pipeline | 「摘要還在排隊」失敗。「摘要進行中」原本就會通過，屬於對照 |
| 修正前的三份 compose | 健康檢查 3 項全部失敗 |
| 修正前的 runner | 2 項失敗 |
| 只把「斷線也計入失敗」改回去，保留 `reason` | 2 項仍失敗，代表成功率的斷言確實有效 |
| 分頁工具改回「載入中立刻返回」並拿掉「沒有進展就結束」 | 測試卡死，被 `timeout` 強制結束（exit 124） |

卡死型的回歸會占住 event loop，測試內設的 3 秒逾時不會觸發，表現為整個測試檔卡住，而不是乾淨的失敗。這是證據持久力的小限制，不影響本次驗收。

### 需求、架構、安全與品質

- `history-pager.js` 把分頁狀態從畫面抽出，責任單一而且可以單獨測試，沒有過度設計。
- 健康檢查接受 401 只影響存活判斷，沒有放寬存取範圍。
- 增量的內容沒有發現本機家目錄路徑或 token。

其餘沿用 `review-a2f2ff7.md`：SCN-001～004 的存取檢查、SCN-006～009、XSS、模型 API 與 `/panel` 的邊界、截圖結論。增量沒有改動這些判斷所依據的程式；`request-guard.ts` 只改了主機名稱解析與警告用的位址，放行邏輯沒有變。SCN-005 與 SCN-010 上次因 M1、M2 不通過，本次改判通過。

### 豁免、待確認與限制

- 沒有 Gate 豁免，沒有未解決的待確認事項。
- 本輪沒有執行 `npm run build`，因為會寫入 worktree；以 `tsc --noEmit` 確認型別。
- 同樣沒有使用瀏覽器，前端以真正的模組加 DOM 替身執行。

## 流程判定

**PASS**（以協調者將本報告持久化為前提）

PASS 只適用於上列 Reviewed HEAD SHA；之後提交 README 記帳區段與本報告以外的檔案會讓它失效，提交前先告知使用者（review-evidence.md「審查之後的提交」）。
