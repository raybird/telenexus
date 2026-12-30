# 審查報告

- 範圍：局部 diff，issue 0034 合併後的單一修正提交（處理 N6／TBD-4）。另外核對未提交的 `CHANGELOG.md` 2.45.0 段落
- Reviewed BASE SHA：5d0d3a5ff4093e3ec61136b63e7be96ad58b3a56
- Reviewed HEAD SHA：397c516a94e6bf9f11c833aab6083bfbedfef54c
- Reviewed patch-id：c8102c529636d8884fe0b5c1a597d70616ac58a9
- 獨立 reviewer：宿主隔離 subagent（general-purpose）
- 增量覆審：不採用。本次依指定範圍做局部審查，完整範圍的結論仍以 `review-e4576f3.md`（PASS）為準。`e4576f3..5d0d3a5` 只有 README 與報告，沒有程式變動

**結論：提交 397c516 判 PASS。發版前請先改 `CHANGELOG.md` 的一行，照現在的寫法做會讓 Web Console 在沒有 token 的情況下對外開放。**

## 問題與風險

### 提交 397c516

- MUST FIX：無
- SHOULD FIX：無
- NICE TO HAVE：新測試只驗證 `runnerSuccessRate()`，沒有涵蓋 `main.js` 與 `status.js` 有沒有用它。這次已另外執行兩處確認，不影響放行。

### `CHANGELOG.md`（未提交，不在上面的 PASS 範圍）

**C1. 反向代理的升級說明不安全，發版前必須修正**
- 位置：`CHANGELOG.md`「升級注意」第 2 點：「以網域名稱或反向代理連入時，把主機名稱加進 `WEB_ALLOWED_HOSTS`」
- 觸發條件：使用者在同一台電腦架反向代理，照這行登記主機名稱，但沒有設 token。
- 實測：
  - 登記主機、沒有 token、帶轉送標頭的請求回 **200**。
  - 只設 token、沒有登記主機時，帶 token 的請求也回 200。所以走代理時需要的是 token，不是登記主機。
- 後果：連得到代理的人都能操作聊天、排程與模型。連接埠仍綁在 `127.0.0.1`，所以啟動 log 與頁面都不會顯示「對外開放卻沒有 token」的警告。
- 也和 `docs/installation.md`「經反向代理使用時必須設 token」矛盾。
- 建議改成：
  > - 經反向代理使用時必須設 `WEB_AUTH_TOKEN`；`WEB_TRUST_PRIVATE_NETWORK=true` 不再讓代理轉送的請求免 token。
  > - 在內網以自訂主機名稱直接開啟、而且不帶 token 時，把主機名稱加進 `WEB_ALLOWED_HOSTS`。

**C2. 建議補充（SHOULD FIX）**
- 「存取範圍改變」沒有提到內網免 token 的規則變了：現在只看實際連線來源，經代理轉送的一律要 token。舊的 `.env.example` 預設 `WEB_TRUST_PRIVATE_NETWORK=true`，這類使用者升級後會突然收到 401。上面的建議文字已涵蓋。
- 「從手機開啟」那一點可以加上：在那台裝置的「設定」填入 token。

## 已查核維度

### N6 是否解決

以真正的 `toStructuredStatus()`、`main.js` 的 `describeProblem()` 與 `status.js`（最小 DOM 替身）執行：

| runner 紀錄 | 頂端警示 | 狀態頁 |
|---|---|---|
| 0 次請求，0.0% | 不顯示 | 還沒有紀錄 |
| 2 次全部失敗，0.0% | 成功率只有 0% | 0.0% |
| 3 次，66.7% | 成功率只有 66.7% | 66.7% |
| 10 次，100.0% | 不顯示 | 100.0% |

- 全部失敗時仍會警示，兩處共用同一個判斷，結果一致。
- 沒有狀態檔、或 runner 只有被使用者停止的請求（總數仍是 0）時，也顯示「還沒有紀錄」，合理。

### 測試真偽

- `frontend-utils` 與 `page-shell` 共 13 項全過；`src/web` 的 lint 通過。
- 把判斷改回只看百分比後，新測試失敗，其他 8 項維持通過。期望值是字面值，沒有同義反覆。

### `CHANGELOG.md` 三段核對

- **存取範圍**：預設只開放本機、以前綁所有網路介面、檢查來源網址與主機名稱、健康檢查誤判，都屬實。缺漏見 C2。
- **升級注意**：`WEB_PUBLISH_ADDR` 與 `WEB_AUTH_TOKEN` 的做法正確，不需要轉換資料也屬實。反向代理那一點見 C1。
- **runner 成功率**：「還沒有紀錄」、停止不計入、`caller-disconnected` 與呼叫端逾時不計入都屬實。通知主要指排程逾時；聊天呼叫 runner 逾時只留錯誤紀錄。

### 文件與限制

- README 的 TBD-4 與 Timeline 和實際修改相符，都在記帳區段內。
- 本次沒有重跑完整測試，1068 項全過是協調者提供的結果；也沒有使用瀏覽器。

## 流程判定

**PASS**（只適用於提交 397c516，以協調者保存本報告為前提）

PASS 只適用於上列 Reviewed HEAD SHA；之後提交 README 記帳區段與本報告以外的檔案會讓它失效，提交前先告知使用者（review-evidence.md「審查之後的提交」）。提交 `CHANGELOG.md` 與發版提交也屬於這一類。

`CHANGELOG.md` 請修正 C1 後再提交與發版。只改文字的話，不需要重跑程式測試。
