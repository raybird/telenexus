# 驗證紀錄 - Issue 0037 第一階段

2026-12-31，Ubuntu 26.04、GTK 4.22、libadwaita 1.9.1、Docker 28.1。視窗測試使用假的 `docker` 與暫時的家目錄，資料是合成的。範圍是 SCN-001～006 與 009；SCN-007、008 屬於第二階段，還沒有實作，側欄也沒有出現。

## 命令與結果

| 檢查 | 結果 |
|---|---|
| `npm test` | 1084 項全過（桌面程式的 Python 測試組合併計算） |
| `npx tsc --noEmit`、`npm run lint`、`npm run test:installer` | 通過 |
| `xvfb-run -a dbus-run-session -- /usr/bin/python3 -B -m unittest discover -s tests/desktop -p test_window.py` | 51 項全過（原有 25、新增 26） |
| `real_docker.py v2.45.0 v2.45.1`（隔離的 Compose 專案） | 備份失敗後恢復、升級、退回都通過；其他專案的容器沒有變化 |
| 用 v2.47.0 的 `installer.py` 安裝新版（暫時的家目錄） | 裝上的檔案與來源完全相同，含新增的 `style.css` 與圖示 |

## 各 Scenario 的證據

除了另外註明的，都在 `test_window.py` 的 `LookTest`。

| Scenario | 測試 |
|---|---|
| SCN-001 | `test_colors_match_the_web_console`、`test_text_contrast`（淺色、深色每一組文字與底色）、`test_own_colors_in_light_and_dark`（實際畫出來的顏色）、`test_punctuation_uses_the_same_font_as_the_text` |
| SCN-002 | `test_overview_shows_what_is_going_on`；`test_control.py` 的 `test_model_in_effect`、`test_running_since` |
| SCN-003 | `test_unreadable_information_is_not_guessed`、`test_main_button_is_what_is_needed_now`、`test_updates_page_works_without_docker`、`test_work_stays_current_while_the_app_is_updated`、`test_work_is_looked_up_again_when_an_upgrade_ends`、`test_late_answers_do_not_replace_newer_ones`、`test_work_is_not_looked_up_while_out_of_sight`、`test_unreadable_latest_backup_is_not_hidden` |
| SCN-004 | `test_backups_can_be_opened_and_copied`；`test_control.py` 的 `test_backups`、`test_incomplete_backup_is_marked`、`test_unreadable_backups_are_an_error`、`test_one_unreadable_backup_does_not_hide_the_others` |
| SCN-005 | `test_other_pages_stay_available_during_an_upgrade`、`test_updates_wait_for_a_running_stop`、`test_step_times_and_old_progress_files`、`test_interrupted_upgrade_shows_where_it_stopped`、`test_upgrading_a_stopped_deployment_does_not_claim_it_is_running`、`test_window_opened_while_the_upgrade_replaces_files`、`test_only_one_operation_at_a_time`、`test_failed_stop_is_mentioned_on_the_updates_page` |
| SCN-006 | `test_every_page_fits_the_smallest_window`（寬 360～1000、文字 1 與 1.5 倍，文字不能被省略）、`test_focus_stays_on_the_page_in_view`、`test_focus_stays_in_the_sidebar_when_it_covers_the_page`、`test_keyboard_reaches_everything_and_buttons_have_names` |
| SCN-009 | `WindowTest` 13 項、`SelfUpdateTest` 10 項、`RestartTest` 2 項：原有情境全部保留，只改了尋找元件的方式 |

畫面：[總覽淺色](./overview-light.webp)、[總覽深色](./overview-dark.webp)、[更新與備份](./updates.webp)、[升級中](./upgrade.webp)、[升級失敗](./upgrade-failed.webp)、[最小寬度](./narrow.webp)

## 反向檢查

在複本裡故意改壞 16 處，全部有測試失敗：配色與 Web Console 不同、對比不足、次要文字半透明、不指定中文字型、讀不到時顯示 0、把不完整的備份當成最近的備份、主要按鈕固定不變、替不完整的備份提供退回命令、升級中可以啟停、升級途中短暫讀不到就顯示錯誤、不接受沒有時間的舊進度檔、視窗變窄不改成直排、Tab 會切換頁面、override 不優先、不比對備份大小、步驟不記時間。

第一輪審查（[review-78636a3.md](../review-78636a3.md)）的 4 項 MUST FIX、6 項 SHOULD FIX 與 4 項 NICE TO HAVE 都已處理。針對這些修正再改壞 16 處，全部有測試失敗：不管頁面是否顯示就移動焦點、查看結果時不移動焦點、中斷的步驟寫成沒有執行、中斷時不說停在哪一步、套用新版本時不說服務暫停、服務停著仍說照常執行、更新桌面程式時不查工作數、升級後不重查工作數、晚到的更新結果仍跳出確認、啟動操作前不再檢查、確認期間不鎖按鈕、採用過時的狀態、採用過時的工作數、另一頁不提示、省略過長的模型名稱、一份備份讀不到就全部不顯示。

第二輪審查（[review-e9b44ec.md](../review-e9b44ec.md)）的發現也都已處理：最新的備份讀不到時，總覽顯示「無法取得」；不穩定的測試改成先停掉計時器，和另一個偶爾出錯的測試一起在負載下重複 24 次都通過；補上三處缺少的測試。相關的 5 處改壞後都有測試失敗。

## 測試過程發現並修正的問題

- 用 Tab 經過側欄時會切換頁面，鍵盤因此到不了總覽的內容。改成 Tab 直接到內容，方向鍵才切換（需要 GTK 4.18；更舊的版本維持 GTK 預設的行為）。
- libadwaita 以半透明顯示次要文字，實際對比比配色表的數值低。改用實色。
- 只設定語言時，英數字後面的標點仍取自別的字型。改成指明中文字型。

## 限制

- 沒有用真的螢幕閱讀器聽過，只檢查按鈕有文字或名稱、鍵盤到得了。
- 沒有 Noto 或思源字型的系統，標點仍可能取自不同字型。
- 高對比模式有另外的配色，沒有測試也沒有截圖。

## 發布後的實測（2026-12-31）

在虛擬螢幕開啟正式安裝的桌面程式，以滑鼠操作：

- v2.47.0 的視窗顯示「桌面程式有新版 v2.48.0」，按「更新」後約 2 秒完成，同一個程序自動重開成新版，管理的部署不變，容器沒有變化。
- 從新版視窗升級正式服務到 v2.48.0：全程約 2 分半，其中下載 2 分 13 秒、服務暫停約 20 秒；四個服務都健康，設定沒有變化。途中切到總覽再切回來都正常。
- 看到兩個小問題，記在 README 的 TBD-3：文字變短時上方可能留下一點殘影；升級換到下一步時，總覽的服務狀態最多晚 5 秒才更新。
