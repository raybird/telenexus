# 驗證紀錄 - Issue 0039

2026-12-31，Ubuntu 26.04、系統的 Python 3.14.4 與 GTK 4。測試使用假的 `docker` 與暫時的目錄，資料與金鑰都是合成的，沒有連到正式部署，也沒有讀取真實的執行紀錄。

被測的提交是 `1f84c00`（程式、測試與兩份常青文件）。之後的提交只改 issue 文件，以及 `docs/runtime-boundary-and-security.md` 補上一種認不出來的寫法。紅燈是把新測試放在修改前的程式（`cc1557e`）上執行；新舊版比較的「舊版」也是它。

## 紅燈與綠燈

外層與底層是同一個可觀察層級（遮蔽後的文字），所以合併成一次紅燈。綠燈後的整理只有合併重複的看法與縮短一段程式，整理後重新執行全部檢查。

在 `tests/desktop` 執行 `/usr/bin/python3 -B -W ignore -m unittest 測試名稱`；視窗測試前面加上 `xvfb-run -a dbus-run-session --`。

| 驗收 | 測試 | 修改前 | 修改後 |
|---|---|---|---|
| AC-1、AC-7 的網址 | `test_control.RedactorTest.test_keys_right_after_text_in_other_languages` | 失敗：`金鑰eyJ…` 原樣留下 | 通過 |
| AC-2 | `test_control.LogsTest.test_control_characters_before_a_key` | 失敗：`abcsk-…` 原樣留下 | 通過 |
| AC-3、AC-7 | `test_control.RedactorTest.test_written_control_characters_before_a_key` | 失敗：`\fsk-…` 原樣留下 | 通過 |
| AC-7 | `test_control.RedactorTest.test_written_colors_between_a_name_and_its_value` | 失敗：`token=\u001b[32m…` 原樣留下 | 通過 |
| AC-8 | `test_control.OperationTest` 的 `test_colored_output_of_a_failure_is_redacted`、`test_colored_logs_of_an_unhealthy_service_are_redacted` | 兩項失敗：夾著顏色碼的設定密碼原樣留下 | 通過 |
| AC-8 | `test_upgrade.FailureAfterInstallTest.test_colored_output_is_redacted_on_screen_and_in_the_log` | 失敗：`detail` 留著密碼 | 通過，`upgrade.log` 也沒有 |
| AC-8 | `test_window.WindowTest` 的 `test_failed_start_stays_until_acknowledged`、`test_errors_shown_by_the_window_are_redacted` | 兩項失敗：畫面上看得到密碼 | 通過 |

AC-4 是防止改過頭：`test_ordinary_text_around_gaps_stays` 在修改前後都要通過，用下面的改壞測試確認它抓得到問題。AC-5 的既有測試、AC-6 的長行測試也是修改前後都要通過。`test_masking_one_key_does_not_uncover_another` 固定住隨機比較找到的例子。

## 完整檢查

| 檢查 | 結果 |
|---|---|
| `npm test`（單獨執行） | 結束碼 0：1094 項全過，0 失敗，0 略過。桌面程式的 Python 測試在裡面算一項 |
| `npx tsc --noEmit`、`npm run lint`、`npm run test:installer`、`npm run build` | 結束碼都是 0 |
| 視窗測試 | 72 項全過：`LookTest` 45 項分三組、`WindowTest` 與 `SelfUpdateTest` 25 項一組、`RestartTest` 2 項單獨執行。執行時把 `launch.open_console` 與 `launch.check_console` 換成一呼叫就失敗的版本，沒有真的開啟主控台 |

整理之前的提交跑過兩次 `npm test`，各有 2 項失敗，都和機器當時很忙有關（系統負載 20～36，其他專案的工作在執行）：

- `tests/web-streaming.test.ts` 使用固定的連接埠 39232 與 39234，剛好被其他程式的對外連線占用（`EADDRINUSE`）。這個測試與它檢查的程式這次都沒有修改；連接埠空出來之後就通過。
- `test_lines_full_of_separators_do_not_stall` 花了 1.69 秒，上限是 1.5 秒（包含執行假的 `docker`）。之後讓相同的看法只看一次，這種內容的處理時間接近修改前，沒有再失敗。

## 新舊版比較（AC-5）

把金鑰、設定裡的密碼、真正的與寫成文字的控制字元、中文與一般文字隨機組合，在 `1f84c00` 執行八組亂數種子，共 500,232 回合，每回合檢查下列每一項，都是 0 個例外：

- 舊版沒有露出的片段（任意連續 4 個字），新版也沒有露出。執行紀錄與操作輸出兩個入口都比，操作輸出另外包含多行與歸位字元，並檢查行數相同。
- 沒有控制字元、跳脫寫法與非英文文字的內容，兩個入口的結果都和舊版完全相同。
- 縫隙後面緊接的金鑰一定有遮蔽（AC-1～AC-3、AC-7 的寫法隨機搭配）。
- 設定裡的密碼夾著控制字元時，整段都遮蔽。

比較操作輸出時，先拿掉舊版結果裡的顏色碼再比，否則舊版已經露出、只是中間夾著顏色碼的金鑰會被當成新露出的。

故意改壞的三個版本都被抓到：

| 改壞 | 回合 | 舊版有遮、新版露出 |
|---|---|---|
| 只看分開的結果 | 21,029 | 16,497 |
| 操作輸出不看原文 | 17,830 | 21 |
| 把 `Basic` 的規則改成放寬 | 16,350 | 3 |

實作途中這個比較找到兩個問題，修正後才有上面的結果：操作輸出少看原文會漏掉原本有遮的內容；顏色碼只出現在最前面時沒有看原文（約 30 萬回合才出現 1 次）。兩個例子都寫成固定的測試。

另外把 repo 裡 1,169 個文字檔（171,554 行）逐行比較，新舊版沒有任何一行不同。

## 改壞測試

在複本上逐一改壞，執行對應的測試。對照組通過，下列 40 項都讓測試失敗。判斷時不計算和時間有關的測試，只有「比對很久」那一項例外：

- **AC-1、AC-2**：不分開非英文文字；不分開看不見的字元；只分開顏色碼；只分開控制字元
- **AC-3、AC-7**：不認寫成文字的顏色碼；不認寫成文字的控制字元；`\f`、`\b`、`\v`、`\x07`、`\u0007`、`\0`、`\e[`、`\033[`、`\u{1b}[`、`\x1b[`、`\u001b[` 各自不認；編號只認小寫；顏色碼只認小寫；顏色碼不當成空白
- **AC-4**：把 `\a` 當成分隔；其他跳脫寫法當成空白；執行紀錄也看原文
- **AC-5**：只看分開的；不看換頁分開的；把 `Basic` 的規則改成放寬；操作輸出不看原文；只有最前面有顏色碼時不看原文；不拿掉程式內部使用的字元
- **AC-6**：讓反斜線的比對重複掃描（8 萬個反斜線花了 34.7 秒）
- **AC-8**：操作輸出不逐行處理；合成一行；先截斷再遮蔽；讀取執行紀錄失敗的內容不遮蔽；視窗的共用入口、總覽、對話框的訊息、執行紀錄頁、`upgrade.log`、操作的詳細輸出各自不遮蔽

## 很長的行（AC-6）

約 8 萬字的一行，三次取最快（毫秒）：

| 重複的內容 | 修改前 | 修改後 |
|---|---|---|
| `a.` | 33.1 | 35.6 |
| `eyJa-` | 49.0 | 52.3 |
| `--key` | 55.5 | 57.5 |
| `中Bearer ` | 27.7 | 70.6 |
| `\n` | 30.0 | 70.7 |
| `\u001b[32m` 加 `sk-` | 26.6 | 60.6 |
| 真正的顏色碼加 `eyJa-` | 25.5 | 45.9 |
| 換頁與 `sk-` | 56.4 | 63.1 |
| JSON 格式的一般紀錄 | 28.3 | 62.0 |

共測 42 種內容，修改後最慢 70.7 毫秒，上限是 500 毫秒。2,000 行一般紀錄由 37.6 變成 66.7 毫秒，上限也是 500 毫秒。這些是執行紀錄頁的入口；操作輸出多看一次原文，內容也短得多，只由 `test_long_lines_do_not_stall` 以同樣的上限檢查。

## 認不出來的情況

安全說明列出的每一種，都用合成的金鑰在兩個入口實際執行，確認仍然認不出來；列為會遮蔽的寫法則都有遮蔽。

## 限制

- 沒有用真實的 Docker 確認容器自己輸出的顏色碼會原樣出現在 `docker compose logs --no-color`；測試直接把顏色碼放進假的輸出。
- 操作失敗的輸出只認得 `.env` 裡的密碼，另外寫在 Compose 設定裡的密碼認不出來。這在修改前就是如此，已寫進安全說明。
- `token: ` 後面的數字有 6 位以上時，沒有顏色的寫法原本就會遮蔽；AC-7 之後，寫成文字的顏色碼夾在中間時也一樣。
- 新舊版比較的腳本沒有放進 repo，組合的內容與檢查項目如上。
