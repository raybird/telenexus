# Implementation Plan - Issue 0035

規格、風險與檔案邊界以 [README](./README.md) 為準。所有步驟都等相關 Scenario 核准後才開始；步驟 4 之後在 issue 0034 完成後進行。

## 設計

- **分層**：操作核心（狀態、啟停、備份、升級）不依賴 GTK，可以單獨測試；GTK 視窗只負責顯示與確認。
- **部署目錄**：安裝桌面圖示時記錄絕對路徑。每次操作前確認 `docker-compose.yml` 是 TeleNexus 部署，再以該目錄執行 `docker compose`。不執行任何會移除 volume 的命令。
- **執行中的工作**：telenexus 的執行佇列與 runner 的執行中數量目前都只在記憶體裡，對外沒有 API 可查。新增只回報數量的查詢，由 `docker compose exec` 在容器內讀取，不對主機公開。舊版沒有這個查詢時視為無法判斷。
- **升級順序**：查版本、檢查空間、下載新映像、停止服務、備份、檢查備份、執行目標版本的 `install.sh --upgrade --version {tag}`、等待健康、核對版本。
- **installer 來源**：使用目標版本 tag 的 `install.sh`，不用部署目錄裡的舊副本。執行時不連接終端機，讓它採用升級的預設答案。
- **volume 名稱**：從 `docker compose config` 與容器實際掛載取得完整名稱，不自行組短名稱，避免備份到新建的空 volume。
- **備份內容**：Compose 檔與 override、`.env`、`ai-config.yaml`、`skills/`、`bot/`、`data/`、Memoria 與 OpenCode 的 volume。`workspace/` 升級時不覆蓋，不列入備份，畫面會說明。
- **關閉視窗**：升級在獨立程序執行並寫入進度檔；重新開啟視窗時接續顯示。以檔案鎖防止同時操作。

## 實作步驟

| 步驟 | 內容 | 驗收 | 相依 | 產出與完成判準 | 狀態 |
|---|---|---|---|---|---|
| 1 | 備份、升級與失敗處理的操作核心 | SCN-006、007、008 | 無 | 獨立測試部署完成一次升級與還原；失敗案例逐一通過 | ✅ 已完成（2026-12-30，[驗證紀錄](./evidence/verification.md)） |
| 2 | 執行中工作的查詢與健康檢查連接埠 | SCN-002、004 | 無 | 有工作、無工作、舊版無法判斷三種測試通過 | ✅ 已完成（2026-12-30，[驗證紀錄](./evidence/verification.md)） |
| 3 | 狀態、啟停與操作鎖 | SCN-002、003、004、009 | 1、2 | 測試證明只影響選定部署且不會同時執行 | ✅ 已完成（2026-12-30，[驗證紀錄](./evidence/verification.md)） |
| 4 | GTK 視窗與開啟主控台 | SCN-002～009 | 3、issue 0034 | 實際視窗操作與截圖；服務全停時可以開啟 | ✅ 已完成（2026-12-30，[驗證紀錄](./evidence/verification.md)） |
| 5 | 桌面圖示安裝、移除與 bundle | SCN-001 | 4 | 重複安裝與移除測試通過；bundle 內容測試通過 | ✅ 已完成（2026-12-30，[驗證紀錄](./evidence/verification.md)） |
| 6 | 文件、完整驗證與獨立審查 | 全部 | 1～5 | build、test、lint、`test:installer` 全過；審查 PASS | 🔄 文件與驗證完成，審查建議已修正，待覆審（[驗證紀錄](./evidence/verification.md)） |

## 測試策略

- 操作核心以假的 `docker` 與下載來源測試順序、失敗與輸出遮蔽。
- 另以獨立目錄、獨立 Compose 專案名稱與合成資料做一次真實 Docker 測試，不使用正式部署的 token、連接埠或 volume。
- 視窗在 Ubuntu 26.04 的 GNOME 桌面實際操作；安裝圖示以暫時的家目錄測試後再做一次實機確認。
- 首次用於正式部署由使用者決定時機。
