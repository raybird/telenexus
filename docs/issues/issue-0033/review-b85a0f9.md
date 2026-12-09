# 審查報告
- 範圍：完整交付範圍
- Reviewed BASE SHA：119e34b435a267699571b28a9e8b1ecd5cba820b
- Reviewed HEAD SHA：b85a0f9623407b899bf32dc0862b81834a613c6c
- Reviewed patch-id：dc7e73c6bb97b411bd55338125c19f3efc9916c1
- 獨立 reviewer：Claude subagent（general-purpose），非實作者
- 增量覆審：上一份 review-4b40d77.md，增量範圍 4b40d77..b85a0f9

審查日期：2026-12-09。採用增量覆審，三項條件都成立：

- 上一份報告綁定 4b40d77，記完整交付範圍，判定 PASS。4b40d77 是新 HEAD 的祖先，中間沒有 merge，也沒有改寫歷史。
- `git merge-base main b85a0f9` 仍是 119e34b。
- `git diff 119e34b b85a0f9 | git patch-id --stable` 與上列 patch-id 相同。

增量裡有兩個提交：

- 39576c5：記帳提交，加入上一份報告（與 reviewer 交出的版本逐字相同），README 只改了 `## 現況`、`**狀態**` 與 Timeline。`## 現況` 位在 `## 概述` 之後、`## 涉及檔案` 之前。
- b85a0f9：修正提交，處理使用者選定的 N1、N2、N4。

依流程契約 2.8，本輪只逐項確認這三項、查核受影響之處，並只就增量引入的問題提建議。

## 問題與風險

- MUST FIX：無。
- SHOULD FIX：無。
- NICE TO HAVE：無。

## 已查核維度

其餘沿用 review-4b40d77.md。

- 驗收與證據（上一份的建議逐項確認）：
  - N1 已修好。`src/core/memoria-recall.ts:442` 的 `initialized` log 改記 `_singleton.topK`，不再呼叫第二次 `getRecallTopK()`。`tests/memoria-recall-top-k.test.ts` 新增子程序測試，斷言 stderr 的 `recall_top_k_clamped` 恰好 1 行、stdout 的 `initialized` 是 `topK=100`。reviewer 在 b85a0f9 的副本上把那行改回 `getRecallTopK()`，測試失敗（`expected: 1`、`actual: 2`），與 README 記錄的紅燈一致。
  - N2 已修好。`tests/docker/memoria-vector-ingest.test.ts` 新增等鎖測試：另一個程序以 `BEGIN EXCLUSIVE` 持鎖約 1 秒，`loadExcludedNames()` 要在鎖放開後讀取成功。reviewer 在副本上把 `timeout` 改成 0，這支測試失敗（`database is locked`），還原後通過。
  - N4 已修好。`docs/configuration-reference.md:232` 與 `.env.example:137` 改成「解析不出正整數時用 5」，設定參考另外註明 `1.5` 會送 1，與 `parsePositiveInt()` 的實際行為相符。
  - README 步驟 4 新增的「審查建議修正」與 reviewer 重現的結果相符。
  - reviewer 在 b85a0f9 重跑三項命令：`npm run build`、`npm run lint` exit 0；`npm run test` exit 0，`# tests 1023`、`# pass 1023`、`# fail 0`；`find tests -name '*.test.ts' | wc -l` 是 112。測試數多 2 支、測試檔數不變，與新增兩支測試相稱。
- 相關失敗面（本輪）：
  - `topK` 從 `private readonly` 改成公開的 `readonly`：只開放讀取，外部不能改值。grep 整個 `src` 與 `tests`，除了 class 內部，只有 `getMemoriaRecallClient()` 一處讀它。送出的 `top_k` 仍取自同一個欄位，原有 3 支 top_k 測試照常通過。判定沒有其他影響。
  - 等鎖測試會不會 flaky：持鎖程序先執行 `BEGIN EXCLUSIVE` 才印出 `locked`，測試等到這個訊號才啟動讀取程序，所以讀取時鎖一定還在；持鎖約 1 秒，遠低於 5 秒的 timeout。結束前先 `await exited`，暫存目錄在持鎖程序結束後才刪。持鎖程序在印出 `locked` 前就結束時，測試以明確的錯誤失敗，不會卡住。
    - reviewer 以 4 個平行執行各跑一次，再在 12 核全部跑滿（12 個忙迴圈）時連跑 3 次，兩支新測試都通過。
    - 已知限制：機器極慢、讀取程序啟動超過 1 秒時，這支測試會在沒等到鎖的情況下通過。這會降低偵測力，但不會誤判失敗，不列為問題。
  - 子程序測試會不會 flaky：top_k 子程序測試只建 client、不發任何請求（端點 `127.0.0.1:9` 不會被連線），stdout 與 stderr 的內容固定，沒有時序依賴。它用 `--import tsx` 依目前工作目錄解析 tsx，與 repo 裡 `tests/memoria-legacy-scope.test.ts` 等 5 個既有測試相同，`npm run test` 從 repo 根目錄執行時成立。判定穩定。
- 需求、架構、安全、品質（本輪）：
  - 修正只動到 N1、N2、N4 指定的位置，沒有夾帶其他修改。
  - N1 的修法是最小改動。
  - 新增的等鎖測試沿用同一檔既有測試的 fixture 與建庫方式，沒有過度設計。
  - L-10：增量中搜尋不到本機路徑或使用者 ID。
- 豁免、待確認與限制（本輪新增）：
  - 協調者說記帳提交是 `bfa…`，實際是 `39576c5`。範圍以 `git log 4b40d77..b85a0f9` 為準，不影響結論。
  - README `## 現況` 的 `**現行 review**` 目前仍指向 review-4b40d77.md。保存本報告的提交要把它改成 review-b85a0f9.md。

## 流程判定
PASS

PASS 只適用於上列 Reviewed HEAD SHA；之後提交 README 記帳區段與本報告以外的檔案會讓它失效，提交前先告知使用者（review-evidence.md「審查之後的提交」）。
