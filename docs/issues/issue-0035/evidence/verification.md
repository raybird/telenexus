# 驗證紀錄

2026-12-30，Ubuntu 26.04、GTK 4.22、libadwaita 1.9、Docker 28.1、Compose 2.35。全部使用合成資料；沒有使用正式部署的 token、連接埠或 volume。

## 自動測試（跟著 `npm test`）

| 檔案 | 內容 | 驗收 |
|---|---|---|
| `tests/desktop/test_upgrade.py` | 以假的 `docker` 走完整升級；下載、空間、停止、備份、備份檢查、installer、健康、版本逐一注入失敗，含磁碟寫滿與非預期錯誤；真的執行產生的 `restore.sh`，含重複執行、部署檔損壞、備份損壞、volume 使用中 | SCN-004、007、008、009 |
| `tests/desktop/test_control.py` | 狀態、各種 Docker 問題、同名專案、啟停、工作判斷、操作鎖、關閉視窗後繼續、更新查詢、遮蔽 | SCN-002～006、009 |
| `tests/desktop/test_install.py` | 執行 `release.yml` 真正的打包步驟，在含空白、引號、`$`、`%` 的家目錄安裝兩次、移除、缺少 GTK | SCN-001 |
| `tests/activity-server.test.ts`、`tests/runner-disconnect-cancel.test.ts` | 主服務與 runner 回報的工作數 | SCN-004 |
| `tests/docker/web-console-exposure.test.ts` | 健康檢查跟著 `WEB_PORT`；`WEB_ENABLED=false` 時改查 3041 | SCN-002 |

結果：`npm test` 1077 項全過、`npm run lint`、`npm run build`、`npm run test:installer` 都通過。

**反向確認**：把操作核心改壞 18 處各跑一次（例如不停止就備份、失敗不恢復、不看 `tar` 結束碼、不核對版本、紀錄不遮蔽、把無法判斷當成閒置、不核對工作目錄、沒有鎖），其中 1 處是對照組（沒有改動），其餘 17 處都有測試失敗。「不看 `tar` 結束碼」起初只被另一個不穩定的測試碰巧擋下，已補上專屬測試並重跑確認。健康檢查測試對 `6d115de` 的 Compose 檔失敗，對現在的通過。

**第一次審查後**（[review-dfde8a0.md](../review-dfde8a0.md)，M1～M3、S1～S8）：每項修正都先補測試，再逐項把修正拿掉確認測試會失敗，共 18 處。其中 2 處起初沒被抓到（寫紀錄失敗、`COMPOSE_*` 環境變數），補強測試後重跑確認。

## 視窗（`tests/desktop/test_window.py`，手動執行）

虛擬螢幕加上假的 `docker`，實際按按鈕與對話框，13 項全過。畫面：[狀態與提醒](./window-status.webp)、[升級](./window-upgrade.webp)。

過程中找到並修正：停止完成後會先閃出舊狀態；打勾圖示在標準主題裡不存在；失敗時退回命令被擠到畫面外；視窗查詢進度時可能讓操作誤判為重複執行。

## 真實 Docker（`tests/desktop/real_docker.py v2.45.0 v2.45.1`，手動執行）

獨立的 Compose 專案、連接埠 3990、假 token，並把 Telegram 網址指回本機。

1. 啟動 v2.45.0，在 `data/` 與三個 volume 放入合成資料。
2. 備份途中失敗：四個服務恢復成 v2.45.0 且健康，資料相同。
3. 升級到 v2.45.1：12 秒，四個服務健康且版本正確，資料相同，備份檔 0600，紀錄沒有 token。
4. 改掉資料、清空 `docker-compose.yml` 後執行產生的 `restore.sh`：回到 v2.45.0，資料、擁有者與權限和升級前相同，備份檔沒有變化，改掉的 `data/` 保留在旁邊。
5. 其他專案的容器與 volume 前後完全相同；測試專案已清除。

## 這個分支的映像加真實視窗

以分支建置的映像，`WEB_PORT=4555`：

- 四個服務健康，主控台網址正確。
- 閒置時工作數 0；送出聊天後 1，結束後回到 0。查詢用的 3041 只聽容器的 `127.0.0.1`。
- 用安裝好的 `.desktop` 啟動；再開一次仍只有一個視窗。
- 開啟主控台：Chromium 以沒有網址列的獨立視窗開啟；連不到時說明原因，不開視窗。

## 限制

- 視窗在虛擬螢幕操作，還沒有在使用者的 GNOME 桌面點選圖示。
- 升級只在兩個現有版本間驗證，資料量很小；正式部署第一次使用見 README 的 TBD-3。
- 桌面程式隨升級自動更新，要到包含 `desktop/` 的版本發布後才能端到端驗證。
