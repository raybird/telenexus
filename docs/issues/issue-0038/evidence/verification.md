# 驗證紀錄 - Issue 0038

2026-12-31，Ubuntu 26.04、系統的 Python 與 GTK 4。測試使用假的 `docker` 與暫時的目錄，資料與金鑰都是合成的，沒有連到正式部署。

| 範圍 | 被測的提交 |
|---|---|
| AC-1～AC-4 | 在提交前的工作區執行，程式與測試的內容和 `96c5f28` 相同。獨立審查另外在 `786479c` 重跑，結果相同 |
| AC-5 與審查建議的修正 | `b92a144` |

下面到「很長的行」為止是 AC-1～AC-4 的紀錄，AC-5 在最後一節。

## 紅燈與綠燈

外層與底層是同一個可觀察層級（遮蔽後的文字、顯示的說明、`provider-status.md` 的內容），所以合併成一次紅燈。沒有另外的重構；把清除控制字元的程式從 `logs.py` 移到 `shell.py` 之後，全部測試再跑過一次。

| 驗收 | 命令 | 修改前 | 修改後 |
|---|---|---|---|
| AC-3 | 在 `tests/desktop` 執行 `/usr/bin/python3 -B -W ignore -m unittest test_control.RedactorTest` | `test_escaped_line_breaks_before_a_key` 失敗：`\nsk-…` 原樣留下 | 通過 |
| AC-4 | 同上，`test_control.LogsTest` | `test_line_separators_do_not_split_secrets`、`test_line_separators_and_carriage_returns_together` 失敗：密碼拆成兩行顯示 | 通過 |
| AC-1 | 同上，`test_control.OverviewDataTest` | `test_model_problem` 失敗：得到「沒有回應」，應為「服務需要更新」 | 通過 |
| AC-2 | `npx tsx --test tests/context-snapshots.test.ts tests/web/frontend-utils.test.ts` | 快照測試失敗：得到 `🚨 failing`，應為「尚未檢查這個模型」。狀態頁測試失敗：`bad` 是 true | 18 項全過 |

AC-1 另外在 `test_window.LookTest.test_model_that_does_not_respond` 檢查畫面上的文字是「服務需要更新，今天 00:05 起」。

## 完整檢查

| 檢查 | 結果 |
|---|---|
| `npm test`（單獨執行） | 1094 項全過，0 失敗，0 略過（123 個測試檔） |
| `npm run build`、`npx tsc --noEmit`、`npm run lint`、`npm run test:installer` | 結束碼都是 0 |
| `test_window.py` | 71 項全過：`LookTest` 45 項分三組、`WindowTest` 與 `SelfUpdateTest` 24 項一組、`RestartTest` 2 項單獨執行。`RestartTest` 第一次和 `WindowTest` 放在同一個程序時失敗（程序已結束），單獨執行就通過 |

## 改壞測試

在複本上逐一改壞，執行對應的測試。對照組（不改）通過，下列 18 項都讓測試失敗：

- AC-3：不認跳脫字元；只認 `\n`；JWT、`Bearer`、`Basic`、`pass` 各自不認；拿掉開頭的限制（普通文字被遮蔽）
- AC-4：改回 `splitlines()`；只看接起來的；只看分開的；不認密碼本身的控制字元；歸位字元後面不遮蔽；沒有時間的不沿用前面的時間
- AC-1：沒有 `client-outdated`；其他失敗種類的說明也改掉
- AC-2：不比對模型；舊版沒有記模型的狀態也當成沒檢查；狀態頁標成有問題

## 新舊版比較

把金鑰、控制字元、顏色碼、跳脫字元與一般文字隨機組合，比較修改前（`a9d6944`）與修改後，共 729,342 回合（四組亂數種子）：

- 修改前沒有露出的金鑰，修改後也沒有露出：0 個例外。
- 設定裡的密碼夾著任意控制字元時，整段都換成 `***`：0 個例外。
- 沒有控制字元、也沒有跳脫字元的內容，結果和修改前完全相同：0 個例外。

比較時，兩個金鑰之間一定有空白、引號或控制字元。完全沒有分隔時（例如 `\nsk-…password=…`），前一個金鑰會連同後面的 `password` 一起遮掉，而留下後面的值。修改前只要前面沒有跳脫字元也是這樣，不是這次才有的，實際的紀錄也不會這樣寫，所以沒有處理。

## 很長的行

約 8 萬字的一行，三次取最快（毫秒）：

| 內容 | 修改前 | 修改後 | 每次重複之間都有換頁字元 |
|---|---|---|---|
| `a.` | 27.9 | 33.7 | 58.2 |
| `eyJa-` | 45.6 | 50.9 | 75.2 |
| `--key` | 52.9 | 59.3 | 90.2 |
| `sk-` | 1.7 | 1.7 | 88.7 |
| `x` | 24.9 | 42.9 | 89.0 |
| `\nsk-` | 34.5 | 43.0 | 87.5 |
| `\npass` | 34.6 | 44.3 | 70.9 |
| 一般紀錄 | 27.9 | 32.8 | 71.4 |

其餘九種重複內容也都在 100 毫秒以內。自動測試的上限是 0.5 秒（`test_long_lines_do_not_stall`）與 1.5 秒（`test_lines_full_of_separators_do_not_stall`，含執行假的 `docker`）。

## AC-5 與審查建議的修正

| 檢查 | 結果 |
|---|---|
| 修改前：`npx tsx --test tests/web/frontend-utils.test.ts` | 10 項中 1 項失敗：「(尚未檢查)」的 `bad` 是 true，應為 false |
| 修改後：同上，加上 `tests/context-snapshots.test.ts` | 18 項全過。快照測試確認沒有狀態檔時寫的就是「(尚未檢查)」 |
| 改壞：一律不標紅；改回只看開頭 | 兩種都讓測試失敗 |
| `npm test`（單獨執行） | 1094 項全過，0 失敗，0 略過。AC-5 加在既有的測試裡，所以項數不變 |
| `npm run build`、`npx tsc --noEmit`、`npm run lint`、`npm run test:installer` | 結束碼都是 0 |

視窗測試沒有重跑：`786479c` 之後沒有修改 `desktop/` 與 `tests/desktop/`，這次改的狀態頁也不在桌面程式裡，所以審查在 `786479c` 重跑的 71 項結果仍然適用。

安全說明新增的「認不出來」情況，每一種都用合成的金鑰實際執行 `Redactor.line()` 確認過；對照的 `金鑰sk-…` 與 `\n` 後面的 `sk-…` 則有遮蔽。
