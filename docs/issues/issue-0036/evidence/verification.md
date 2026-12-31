# 驗證紀錄 - Issue 0036

2026-12-31，Ubuntu 26.04、GTK 4.22、libadwaita 1.9.1、Docker 28.1。所有安裝都在暫時的家目錄，資料是合成的。

## 命令與結果

| 檢查 | 結果 |
|---|---|
| `npm test` | 1083 項全過 |
| `npx tsc --noEmit`、`npm run lint`、`npm run test:installer` | 通過 |
| `xvfb-run -a dbus-run-session -- /usr/bin/python3 -B -m unittest discover -s tests/desktop -p test_window.py` | 22 項全過（原有 13、新增 9） |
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

故意改壞 13 處，全部有測試失敗：不核對雜湊、缺雜湊仍下載、接受預發布、可以降版、先刪除再替換、略過自我檢查、更新時改變部署、不查版本相符、自行挑選部署、不看停止的容器、腳本不核對雜湊、腳本不用最新正式版、升級後無條件覆蓋。

## 過程中發現並修正

- 讀取來源目錄出錯時，`Path.glob` 不會報錯，會裝出缺少檔案的版本；改用會報錯的列舉方式。
- 測試用的假 docker 同時被多個程序執行時，會讀到寫到一半的狀態檔（300 次有 3 次），造成偶發失敗；加上檔案鎖後為 0。

## 限制

- 一行指令與自我更新還沒有對真正的 release 走完：要等包含它的版本發布，再發布下一版。發布前以假的 GitHub 回應模擬。
- 檔案系統不支援一次對調兩個目錄時，改為兩次改名；剛好在中間被強制結束的話，要重新執行一行指令。ext4、btrfs、xfs、tmpfs 都支援。
