# 審查報告

- 範圍：issue 0037 第二階段的完整交付範圍（SCN-007、SCN-008、TBD-3）
- Reviewed BASE SHA：870332d24366ab394d37df89b1d11b81097f3a76
- Reviewed HEAD SHA：5f5f1edd2fa7ab195b5a0bea4d9b642c9f03b05a
- Reviewed patch-id：e1883dda0b82f17ec9f7352c4eb69842fb5d136d
- 獨立 reviewer：Claude subagent（claude-opus-5-6），沒有參與實作
- 增量覆審：上一份報告是 `review-d8e8b57.md`，增量範圍是 `d8e8b5752534aee71c0456eadee833edc62a401e..5f5f1edd2fa7ab195b5a0bea4d9b642c9f03b05a`。三項條件都成立：上一份報告綁定完整範圍，而且是新 HEAD 的祖先；merge-base 沒有變；報告與新範圍一起交付

## 問題與風險

### MUST FIX

**M1 紀錄裡有歸位字元（`\r`）時，後面的第一段文字完全沒有遮蔽**（`logs.py:59-63`、`shell.py:60`）

- **這是本輪 S1 的修正帶來的退步**，上一個 HEAD 會遮蔽。
- **原因**：`run()` 用 `text=True` 讀取，Python 會把單獨的 `\r` 換成換行。`\r` 之後的內容因此變成沒有時間的一行，而 `partition(" ")` 把它的第一段當成時間。新的寫法只遮蔽 `text`，不處理 `stamp`，畫面又會原樣顯示認不出來的時間（`logs.py:28`）。
- **觸發條件**：任何一行紀錄含 `\r`，常見於下載進度或重寫同一行的狀態文字，而且後面第一段是密碼。
- **重現**：用假的 `docker` 輸出下列三行，再呼叫 `read_logs()`：

| 紀錄內容 | 上一個 HEAD | 這個 HEAD |
|---|---|---|
| `進度 10%\r{目前的 Telegram token} 結尾` | `***  結尾` | token 完整顯示 |
| `下載中\rapiKey=…` | `apiKey=***` | 金鑰完整顯示 |
| `連線\ronly-in-compose ok` | `***  ok` | 密碼完整顯示 |

- **後果**：連 `.env` 裡目前使用中的 token 都會顯示，也會被「複製」帶走，違反 SCN-007「密碼與 token 會被遮蔽」。這些行還會排到全部紀錄的最後面；排序的問題上一個 HEAD 就有。
- **建議**：先確認第一段符合 Docker 的時間格式；不符合時，把整行當成內容遮蔽，沿用前一行的時間。我在複本裡這樣改，token 會遮蔽，順序也正確。請補一項含 `\r` 的測試。

**M2 README 的「現行 review」仍指向第一階段的 PASS**（`README.md:15`）

- 目前指向 `review-14284fc.md`，但第二階段最近一份報告是 `review-d8e8b57.md`（RETURN）。`review-evidence.md` 要求保存報告的同一個提交一併更新這個欄位，並把寫錯列為 MUST FIX，因為流程工具會把還沒通過的範圍當成已通過。
- 建議：保存本報告時，在同一個提交改指向 `review-5f5f1ed.md`。

### SHOULD FIX

**S1 文件說會遮蔽的範圍，比實際的大**（`docs/runtime-boundary-and-security.md:276`、`shell.py:79`）

- 文件寫「名稱含 token、secret、password、key 等字的寫法」會遮蔽，但下列都原樣顯示，也不在列出的限制裡：
  - `secretKey=…`、`"encryptionKey":"…"`、`TELEGRAM_TOKEN_OLD=…`
  - `--token …`、`--api-key …`、`'token' => '…'`
  - 沒有引號、少於 6 個字的值，例如 `password=ab12c`
  - 沒有引號、但中間含引號的值，例如 `password=abc'defghij`，引號之後的部分會留下
- 不含數字的 `Bearer correct-horse-battery` 在這個 HEAD 也不再遮蔽，包含寫成 `authorization: [ 'Bearer …' ]` 的形式。上一個 HEAD 會遮蔽，這是為了避免誤遮 `basic authentication` 的代價。
- 已經寫在 `.env` 或 Compose 設定裡、名稱像密碼的值不受影響，會逐字比對。
- 建議：把文件改成列出實際認得的寫法；`…Key` 與命令列參數可以順便加進樣式。`authorization` 後面的 `Bearer` 不必要求數字。

### NICE TO HAVE

- **N1 仍有少數一般文字會被遮蔽**（`shell.py:79-90`）：`cache_key: chat-summary`、`Unexpected token: identifier`、`max_token: 128000`、`Basic 2026-12-31`，以及 `xai-grok-4-fast-reasoning-latest` 這類模型名稱。寧可多遮是合理的選擇，不一定要改。
- **N2 重複按「重新讀取」會同時開始多次讀取**（`log_view.py:70`）：按鈕不再停用後，連按 20 次就有 20 個讀取同時執行，每個都會執行好幾個 `docker` 命令。只採用最後一次的結果，所以畫面正確；Docker 沒有回應時才會堆積。同一個服務還在讀取時，可以略過重複的要求。
- **N3 JWT 樣式的時間仍隨長度平方增加**（`shell.py:85`）：重複的 `eyJa-` 在 16 KB 時約 0.05 秒，64 KB 時約 0.85 秒。一般紀錄不會出現，也不影響這次的結論。

## 已查核維度

### 上一份報告的發現

| 項目 | 結論 |
|---|---|
| M1 三種漏網的密碼 | 三種都已修好：`$$` 會還原、網址裡的 token 認得出來、中途失敗的內容也遮蔽。但修正過程帶來本輪的 M1 |
| M2 停在最舊的紀錄 | 已解決。詳見下方的捲動檢查 |
| S1 失去時間、排到最前面 | 原本的情況已解決；`\r` 的情況見本輪 M1 |
| S2 鍵盤焦點消失 | 已解決 |
| S3 測試改到執行者的設定 | 已解決。設定 `XDG_CONFIG_HOME` 後執行整份 `test_control.py`，原本的設定檔不變 |
| S4 認不出來的寫法 | 上次列出的例子大多已遮蔽；剩下的見本輪 S1 |
| N1～N5 | 都已處理。N1 的原例由約 0.6 秒降到 0.01 秒以下 |

### 本輪重新查核的重點

- **遮蔽的速度**：一般內容 2000 行、每行 200 字約 0.16 秒。每行 16 KB 時合計約 11 秒，比上一版慢，但逐行處理讓單次最多只占 8 毫秒，畫面不會停住。另以 4000 組隨機片段各重複到 8 KB，最慢約 0.02 秒。
- **關閉視窗**：和上一個 HEAD 逐項比對，結果完全相同。

| 情況 | 結果 |
|---|---|
| 一般關閉、停止服務期間關閉 | 直接關閉 |
| 開著其他對話框時關閉 | 先關掉對話框，視窗留著 |
| 升級中關閉 | 出現「升級還在進行」，預設是留下；選「關閉視窗」才關閉 |

- **捲動**：三種長度的 500 行紀錄，各開啟 10 次，30 次最後都停在最下面。內容很長或電腦忙碌時，GTK 會分段排版，要一到幾秒才會到底。
- **設定檔**：讀不到時不會寫入外觀，更改部署仍可完成。
- **計畫與驗收劇本**：沒有變動；`evidence/verification-phase-2.md` 的項數與實際相符。

### 實際執行的檢查

| 檢查 | 結果 |
|---|---|
| `npm test` | 單獨執行 1084 項全過 |
| `npx tsc --noEmit`、`npm run lint`、`npm run test:installer` | 通過 |
| `test_window.py`（67 項） | 分組執行，全過 |
| 變異抽查 13 處，另有兩組沒改壞的對照 | 13 處全部被抓到，對照組通過 |

- 和多組視窗測試同時執行時，`npm test` 有 1 項失敗：`memory-intent.test.ts` 的計時測試超過 1 秒。它與這次的變更無關，單獨重跑通過。
- 沒有發現假綠燈。新的遮蔽測試沒有包含 `\r`，所以沒抓到本輪 M1。

其餘沿用 `review-d8e8b57.md`。

### 本輪新增的限制

- 沒有確認正式服務的紀錄裡實際有沒有 `\r`；M1 的觸發頻率不明，但重現的內容與讀取路徑都是真實的程式。

## 流程判定

RETURN TO execute-task

M1 與 M2 處理後可以再做增量覆審，範圍只需要這次的修正。
