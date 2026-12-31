# 驗證紀錄 - Issue 0037 第二階段

2026-12-31，Ubuntu 26.04、GTK 4.22、libadwaita 1.9.1、Docker 28.1。範圍是 SCN-007、008 與 TBD-3 的三個小問題；其他 Scenario 重跑原有測試，證據見[第一階段](./verification.md)。視窗測試使用假的 `docker` 與暫時的家目錄，資料是合成的。

## 命令與結果

| 檢查 | 結果 |
|---|---|
| `npm test` | 1084 項全過；和其他檢查同時執行、電腦負載很高時，`parseMemoryIntent` 的計時測試（和這次的變更無關）失敗過一次，單獨重跑通過（桌面程式的 Python 測試組合併計算，其中 `test_control` 48 項） |
| `npx tsc --noEmit`、`npm run lint`、`npm run test:installer` | 通過 |
| `test_window.py` | 68 項全過（第一階段 51、新增 17），分組同時執行 |
| 由 v2.48.0 的 `installer.py` 更新到新版（暫時的家目錄） | 裝上的檔案與來源完全相同；管理的部署保留。之後選深色，再以一行指令的流程重新安裝，部署與外觀都保留 |
| 以 `read_logs()` 讀一個執行中的真實部署（唯讀，只統計不輸出內容） | 0.23 秒，四個服務共 60 行；設定裡的密碼沒有出現在結果，也沒有誤遮一般文字 |

## 各 Scenario 的證據

| Scenario | 測試 |
|---|---|
| SCN-007 | `test_window.py`：`test_logs_by_service_reload_and_copy`、`test_logs_of_stopped_missing_and_unreadable_services`、`test_late_logs_do_not_replace_the_chosen_service`、`test_chosen_service_stays_while_it_exists`、`test_newest_logs_are_in_view`、`test_repeated_reloads_read_once`、`test_changing_service_hides_the_previous_logs`；`test_control.py`：`LogsTest` 10 項（含停止中、超過 500 行、過長的行、讀到一半失敗、歸位字元）、`RedactorTest` |
| SCN-008 | `test_window.py`：`test_appearance_applies_now_and_next_time`、`test_manage_another_deployment`、`test_wrong_folder_keeps_the_current_deployment`、`test_deployment_cannot_change_during_an_operation`、`test_missing_deployment_can_be_chosen_from_the_window`、`test_version_and_project_address`、`test_closed_window_ignores_late_answers`；`test_control.py`：`ConfigTest` |
| SCN-001、006 | 最小寬度、放大文字與鍵盤的測試加入兩個新頁面；`test_reload_keeps_the_keyboard_focus` |

畫面：[執行紀錄](./logs-light.webp)、[設定（深色）](./settings-dark.webp)

## TBD-3 的處理

| 問題 | 原因 | 處理與證據 |
|---|---|---|
| 文字變短時留下殘影 | GTK 的自動字型模式算出的文字範圍少 1 像素：重畫時清不到最上面那一排，「工」的上緣也被切掉。預設、GL 與 Cairo 三種繪圖方式都能重現，和指定中文字型無關 | 改用系統的字型設定（`gtk-font-rendering` 為 manual）。在五種字型微調設定下重現同一個步驟，都沒有殘影，「工」也完整。自動測試只檢查這個設定，畫面是人工看的 |
| 換步驟後服務狀態晚 5 秒 | 只靠定時查詢 | 換步驟時立即重查；上一次查詢還沒回來時，回來後補查一次：`test_services_are_read_again_when_the_step_changes` |
| `manifest.json` 沒有讀取權限時寫成「不完整」 | 和檔案損壞用同一種處理 | 改為「讀不到內容」：`test_one_unreadable_backup_does_not_hide_the_others` |

## 反向檢查

在複本裡故意改壞 23 處，全部有測試失敗：不遮蔽、先遮蔽再拿掉顏色碼、不看 Compose 裡的密碼、不讀 stderr、不依時間排序、不限行數、一個服務讀不到就全部失敗、設定互相蓋掉、採用看不懂的外觀、清單沒權限當成不完整、採用晚到的紀錄、同一頁重複讀取、讀取失敗仍留著舊紀錄、服務增減時換掉選擇、換步驟不重查、查詢中換步驟不補查、不保留外觀、開啟時不套用外觀、不檢查資料夾、操作中可以更改部署、更改按鈕不停用、舊視窗不關閉、恢復自動字型模式。

第一輪審查（[review-d8e8b57.md](../review-d8e8b57.md)）的 2 項 MUST FIX、4 項 SHOULD FIX 與 5 項 NICE TO HAVE 都已處理。針對這些修正再改壞 17 處，全部有測試失敗，沒改壞的對照組通過：不還原 `$$`、網址裡的 Telegram token、錯誤內容不遮蔽、不延後捲動、不捲動、遮蔽跨行、讀取時停用按鈕、換服務留著舊紀錄、網址開頭不限長度、分隔符號可有可無、讀不到設定檔仍寫入外觀、多行密碼不拆開、關閉後仍處理結果、總覽與紀錄頁用舊的說明、沒有結尾的控制碼吃掉整行、測試碰到執行者的設定。

第二輪審查（[review-5f5f1ed.md](../review-5f5f1ed.md)）的 2 項 MUST FIX、1 項 SHOULD FIX，以及 NICE TO HAVE 的 N2、N3 都已處理；N1 只修正模型名稱，其他少數一般文字仍寧可多遮。再改壞 6 處，全部有測試失敗，對照組通過：沒有時間的行不遮蔽、不沿用前面的時間、重複按時重複讀取、讀完不解除、JWT 樣式不限長度、不認命令列參數。

## 測試過程發現並修正的問題

- 紀錄沒有使用等寬字型：建立元件時指定的樣式蓋掉了它。
- 紀錄含歸位字元時，後面那一段沒有時間，第一輪修正後它的第一段文字沒有遮蔽。改成先確認時間格式，不符合就整行遮蔽，並沿用前面的時間。
- 鍵盤焦點移到側欄時會重複選取同一頁，因此多讀一次紀錄。
- 一般關閉視窗後，晚回來的查詢結果仍會讓舊視窗再查一次，測試因此偶爾在收尾時出錯。改成關閉後就不處理；相關的 4 項測試以 6 份同時、各 3 次重複，都通過。
- 「專案網址」的圖示不在標準圖示集，改用標準圖示。

## 限制

- 選擇資料夾的測試用替身；審查者以 GTK 內建的視窗實際選過一次，系統 portal 的視窗沒有測過。
- 認不出來的密碼見 [安全說明](../../../runtime-boundary-and-security.md#桌面控制程式issue-0035)；聊天編號與訊息片段不會遮蔽。頁面會提醒分享前先確認。
- 升級會重建容器，重建之前的紀錄由 Docker 刪除，看不到。
- 更新到正式發布的版本，要等發版後才能在正式安裝上實測。

## 發布後的實測（2026-12-31）

在虛擬螢幕開啟正式安裝的桌面程式，以滑鼠操作：

- v2.48.0 的視窗按「更新」後約 2 秒換成 v2.49.0 並自動重開，管理的部署不變，容器沒有變化；安裝的檔案和發布檔相同。
- 執行紀錄讀得到四個服務的紀錄，停在最新的一行；設定頁顯示正確的部署與版本。
- 從新版視窗升級正式服務到 v2.49.0：全程約 2 分半，其中下載 2 分 13 秒、服務暫停約 19 秒；四個服務都健康，設定與排程沒有變化。
- 進入備份步驟約 2 秒後的截圖，總覽已顯示四個服務「已停止」。
- 舊版視窗看得到的殘影與「工」上緣被切掉都消失了。標題由長變短時仍留下幾個極淡的像素，記在 README 的 TBD-5。

## SCN-010 主控台使用相同的外觀

| 檢查 | 結果 |
|---|---|
| `tests/web/theme.test.ts` 4 項 | 網址帶入的外觀優先而且不蓋掉存下來的選擇；在主控台改外觀後以那個選擇為準，網址不再指定；另一個分頁改過後，在這裡儲存也會套用；沒有帶入或看不懂時用原本的設定 |
| `test_window.py` 的 `test_console_uses_the_chosen_appearance` | 深色、淺色各帶入對應的網址，跟隨系統時不帶 |
| Chromium 開啟頁面（系統是淺色、假的 API） | 沒有參數是淺色，`?theme=dark` 是深色 |

已經開著的主控台不會跟著變，要從桌面程式重新開啟；設定頁有說明。審查者另外在真實頁面操作過只改 token、重新整理與切換頁面，都維持帶入的外觀。v2.49.0 以前的服務會忽略這個參數，頁面照常開啟。

## SCN-011 模型沒有回應

| 檢查 | 結果 |
|---|---|
| `tests/model-health-check.test.ts` 新增 4 項 | 狀態記下測的模型；換模型後成功仍會通知恢復；換了模型仍失敗時起始時間重算並再通知一次；升級前沒有記模型的狀態沿用原本的時間、不重複通知；停用檢查時清掉舊結果 |
| `test_control.py` 的 `test_model_problem` | 失敗種類的說明；正常、測的是別的模型、舊版服務沒有記模型、內容看不懂或檔案不存在時都不提示 |
| `test_window.py` 新增 2 項 | 顯示「沒有回應，今天 00:05 起」；「更換」開到 `#/models`，並帶入外觀；換模型後提示立刻消失；全部服務或只有主服務停止時不顯示舊結果；全部停止時也沒有「更換」 |
| 最小視窗與放大文字 | 長模型名稱加上提示，在 360～1000 px 與 1.5 倍文字都沒有被切掉 |
| `npm test`、`npx tsc --noEmit`、`npm run lint`、`npm run test:installer` | 1092 項全過，其他都通過 |
| `test_window.py` | 71 項全過 |

限制：模型恢復後，提示最多要等到下一次檢查（預設一小時）才會消失。額度用完與限流分別顯示「額度用完」與「使用量受限」，因為這兩種情況模型其實有回應。

## v2.50.0 發布後的實測（2026-12-31）

以已安裝的桌面程式的更新程序（`telenexus_desktop.worker`，和視窗按鈕執行的相同）操作，沒有經過視窗。

| 檢查 | 結果 |
|---|---|
| 桌面程式 v2.49.0 → v2.50.0 | 約 2 秒；管理的部署與外觀設定不變，安裝的檔案和發布的內容相同 |
| 正式部署升級 | 成功；主控台中斷約 11 秒，備份已核對可以讀取，四個服務都健康且版本正確 |
| 設定與排程 | `.env`、`ai-config.yaml` 與模型設定不變，5 個排程都在 |
| 模型 | 狀態檔有記下模型名稱，健康檢查正常；桌面程式沒有誤報 |
| 正式主控台開啟 `/?theme=dark#/models` | 深色，直接顯示模型頁與可用清單 |
