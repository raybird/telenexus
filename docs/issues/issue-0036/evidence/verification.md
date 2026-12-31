# 驗證紀錄 - Issue 0036

2026-12-31，Ubuntu 26.04、GTK 4.22、libadwaita 1.9.1、Docker 28.1。所有安裝都在暫時的家目錄，資料是合成的。

## 命令與結果

| 檢查 | 結果 |
|---|---|
| `npm test` | 1084 項全過 |
| `npx tsc --noEmit`、`npm run lint`、`npm run test:installer` | 通過 |
| `xvfb-run -a dbus-run-session -- /usr/bin/python3 -B -m unittest discover -s tests/desktop -p test_window.py` | 25 項全過（原有 13、新增 12） |
| `real_docker.py v2.45.0 v2.45.1`（隔離的 Compose 專案） | 備份失敗後恢復、升級、退回都通過；其他專案的容器沒有變化 |

## 各 Scenario 的證據

| Scenario | 測試 |
|---|---|
| SCN-001 | `test_one_line.py`：舊版部署、重複安裝、只執行 `docker ps` 與 `inspect`、部署檔沒有變化；另以唯讀方式在一個真實部署上確認找得到 |
| SCN-002 | `test_one_line.py`：沒有、一個、兩個部署；有終端機時詢問、沒有時列出並停止；指定目錄 |
| SCN-003 | `test_one_line.py`、`test_install.py`、`test_self_update.py`：缺少套件、斷線、內容不符、腳本只下載一部分 |
| SCN-004 | `test_window.py`：版本、橫幅、只查一次、查詢失敗不提示 |
| SCN-005 | `test_window.py`：按下更新、沒有任何服務操作、操作進行中不顯示橫幅；`RestartTest` 以真的程序確認換成新版並持續執行 |
| SCN-006 | `test_self_update.py`：在安裝過程的每個檔案操作強制結束或回報錯誤，留下的都是完整的舊版或新版；視窗可以再試一次 |
| SCN-007 | `test_window.py`：先更新再回到升級確認；失敗時取消與繼續 |
| SCN-008 | `test_self_update.py`：較舊的與沒有版本的都不會覆蓋較新的，管理的部署仍可更改 |
| SCN-009 | `test_self_update.py`、`test_one_line.py`：草稿、預發布、缺少或不符的 SHA-256；`test_install.py` 執行 `release.yml` 真正的打包步驟 |

畫面：[window-update.png](./window-update.png)

## 反向檢查

故意改壞 13 處，全部有測試失敗：不核對雜湊、缺雜湊仍下載、接受預發布、可以降版、先刪除再替換、略過自我檢查、更新時改變部署、不查版本相符、自行挑選部署、不看停止的容器、腳本不核對雜湊、腳本不用最新正式版、升級後無條件覆蓋。這些是在第一輪審查之前做的。

第一輪審查（[review-b570400.md](../review-b570400.md)）的修正，每一項都先確認新測試在 `b570400` 的程式上會失敗，修正後才通過：

| 發現 | 測試 |
|---|---|
| M1 載入目前目錄的 Python 檔 | `test_files_in_the_current_directory_are_not_loaded`（一行指令與操作程序各一個） |
| M2 有不同版本的更新結果時，視窗打不開 | `test_window_opened_with_the_old_program_restarts_once`、`test_window_newer_than_the_finished_update_does_not_restart`、真的程序的 `test_update_finished_before_the_window_opened` |
| M3 升級後安裝沒有核對過的桌面程式 | `RefreshAfterUpgradeTest` |
| S1 自我檢查的內容和安裝的不同 | `test_later_version_may_bring_new_kinds_of_files`、`test_version_that_needs_files_outside_its_folder` |
| S2 沒有權限讀取別人的部署 | `test_deployment_of_another_user_is_skipped` |
| N1 寫不進選單時留下一半的安裝 | `test_menu_that_cannot_be_written` |

S3、S4 是文件與提示文字；移動部署目錄後的做法由 `test_moved_deployment` 確認（修正前後行為相同，改的是說明）。

## 過程中發現並修正

- 讀取來源目錄出錯時，`Path.glob` 不會報錯，會裝出缺少檔案的版本；改用會報錯的列舉方式。
- 測試用的假 docker 同時被多個程序執行時，會讀到寫到一半的狀態檔（300 次有 3 次），造成偶發失敗；加上檔案鎖後為 0。

## 限制

- 一行指令與自我更新還沒有對真正的 release 走完：要等包含它的版本發布，再發布下一版。發布前以假的 GitHub 回應模擬。
- v2.46.0 部署目錄裡的 `desktop/install.sh` 不比較版本，執行它會換回沒有自我更新的舊版；已發布的腳本無法修改，再執行一次一行指令就能恢復。
- 服務升級時，`scripts/install.sh` 自己下載的部署檔沒有核對雜湊，這是既有行為，不在本案範圍。
- 檔案系統不支援一次對調兩個目錄時，改為兩次改名；剛好在中間被強制結束的話，要重新執行一行指令。ext4、btrfs、xfs、tmpfs 都支援。
