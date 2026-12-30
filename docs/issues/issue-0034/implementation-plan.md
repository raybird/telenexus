# Implementation Plan - Issue 0034

規格、風險與檔案邊界以 [README](./README.md) 為準。所有步驟都等相關 Scenario 核准後才開始。

## 設計

- **對外開放位址**：Compose 的 `ports` 加上主機位址，由 `.env` 的新變數控制，預設 `127.0.0.1`。容器內的 `WEB_BIND` 維持 `0.0.0.0`，否則主機連不進容器。同一個值也傳進容器，供 SCN-004 判斷。
- **授權**：內網判斷只用 socket 的來源位址；請求帶有任何代理轉送標頭時不給免 token。
- **請求來源檢查**：所有 `/api/*` 在授權之後檢查主機名稱與 Origin。允許 localhost、IP 位址與 `.env` 登記的名稱；帶有效 Bearer token 的請求不受此限。
- **停止聊天**：每一則有自己的停止訊號（`src/core/turn-control.ts`）。原計畫是沿用 `/abort` 的 `executionQueue.cancel()`，實作時發現它會連同一位使用者正在執行與排隊中的排程一起清掉，所以改成只停這一則。關閉頁面不等於停止，回覆照常存入記憶。
- **排程預覽**：由後端用既有的 croner 驗證並計算下次執行時間，前端不自行解析 cron。頻率選單只負責產生 cron；無法對應選單的既有 cron 以「自訂」開啟，原字串不改寫。
- **模型 API**：重用 `src/core/model-config.ts`，套用時同樣要求模型在目前清單內。與 `/panel` 的 API 分開註冊，不改面板。

## 實作步驟

| 步驟 | 內容 | 驗收 | 相依 | 產出與完成判準 | 狀態 |
|---|---|---|---|---|---|
| 1 | 授權與請求來源檢查 | SCN-002、003 | 無 | 負向與允許案例的整合測試先紅後綠 | ✅ 已完成 |
| 2 | 預設只開放本機與未設 token 警告 | SCN-001、004 | 1 | Compose 測試通過；開發容器實測本機可連、區網位址不可連，設定後可連 | ✅ 已完成 |
| 3 | 模型 API 與模型頁 | SCN-008、009 | 1 | API 測試涵蓋清單失敗、不在清單與寫入失敗；畫面操作通過 | ✅ 已完成 |
| 4 | 排程預覽、表單與編輯 | SCN-006、007 | 1 | 測試涵蓋四種頻率、錯誤 cron 與原 cron 不變 | ✅ 已完成 |
| 5 | 聊天停止、失敗保留文字、設定頁 | SCN-005 | 1 | 測試證明停止後底層工作結束，下一則可以執行 | ✅ 已完成 |
| 6 | 導覽、樣式與狀態頁 | SCN-010 | 3、4、5 | 三種寬度的截圖與鍵盤操作紀錄；既有功能逐項檢查 | ✅ 已完成 |
| 7 | 文件、完整驗證與獨立審查 | 全部 | 1～6 | build、test、lint 全過；常青文件更新；審查 PASS | ⏳ 進行中 |

## 測試策略

- SCN-001～004：HTTP 整合測試與 Compose 設定測試，加一次開發容器實測。
- SCN-005～009：API 整合測試，opencode 與模型清單以測試替身注入，不呼叫真實模型。
- SCN-005～010：在 Orca browser 以合成資料操作並截圖，截圖不含真實對話。
- 啟動開發容器前先確認 `.env` 使用不同的 bot token 與連接埠。

## 完成證據

2026-12-30，分支 `feat/issue-0034-web-console`，Node.js 22.20.0。基準（`a8e597d`）：`npm test` 1025 項全過。

### 紅燈

實作前執行新測試，失敗原因都是行為還不存在：

- `tests/web/request-guard.test.ts` 9 項有 6 項失敗。自稱來自內網的請求、其他網站的請求與未登記的主機名稱都被接受；格式錯誤的 `Host` 讓請求卡住直到逾時。原本就正確的 3 項（直接連線免 token、沒帶 token 被拒、同站請求正常）維持通過，作為對照。
- `tests/web/model-api.test.ts` 4 項、`tests/web/schedule-api.test.ts` 4 項全部失敗，`tests/web/chat-stop.test.ts` 逾時。
- 既有的 `tests/docker/tunnel-manager-compose.test.ts` 把連接埠寫死成舊的預設值，隨 SCN-001 更新；它要保護的「面板連接埠不對主機開放」不變。

### 綠燈

| 驗收 | 證據 |
|---|---|
| SCN-001 | `tests/docker/web-console-exposure.test.ts`；兩份 Compose 檔的解析結果都是 `host_ip: 127.0.0.1`。暫時容器實測：沒設定時本機 200、區網位址連不上；`WEB_PUBLISH_ADDR=0.0.0.0` 後兩者都是 200。容器用合成資料，沒有 bot token，測完已移除 |
| SCN-002、003 | `tests/web/request-guard.test.ts`，對實際啟動的伺服器送請求 |
| SCN-004 | `tests/docker/web-console-exposure.test.ts`、`tests/web/page-shell.test.ts`；瀏覽器確認警告文字 |
| SCN-005 | `tests/web/chat-stop.test.ts`；瀏覽器以鍵盤送出、停止、再送出，伺服器 log 顯示代理工作已中止 |
| SCN-006、007 | `tests/web/schedule-api.test.ts`、`tests/web/frontend-utils.test.ts`；瀏覽器新增、欄位錯誤、編輯自訂 cron 後字串不變、刪除預設取消 |
| SCN-008、009 | `tests/web/model-api.test.ts`；瀏覽器篩選、搜尋、套用、還原與清單失敗 |
| SCN-010 | 五個頁面在三種寬度都沒有元素超出視窗：[1440](./evidence/ui-1440.webp)、[900](./evidence/ui-900.webp)、[480](./evidence/ui-480.webp)（合成資料）；鍵盤順序與焦點框；匯出、搜尋、翻頁可用 |

`npm test` 1067 項全過（含審查後新增的 8 項），`npm run build`、`npm run lint` 與 `npm run test:installer` 通過。

### 第一次審查後的修正

[review-a2f2ff7.md](./review-a2f2ff7.md) 退回，三項必修都先重現再修正：

| 發現 | 修正前 | 修正後 |
|---|---|---|
| M1 會先產生摘要的訊息，前面有工作時按停止沒有作用 | 新測試「摘要還在排隊時也能立刻停止」失敗 | 摘要還在排隊就立刻離開，已開始則中止並等它收尾；訊息照常存入記憶 |
| M2 載入中跳到日期會讓分頁卡死 | 審查者的重現腳本兩種情境都逾時（exit 124） | 分頁讀取抽成 `utils/history-pager.js`，同時只有一個請求，新的跳轉取消舊的，沒有進展就結束；三種情境都正常，另有單元測試與瀏覽器確認 |
| M3 設了 token 後 Docker 健康檢查永遠失敗 | 執行三份 Compose 檔的健康檢查指令，三項測試失敗 | 401 也算服務正常；服務停止時仍判定失敗 |

建議項目 S1、S2、N1、N3、N4 一併修正。N2（只在缺少 `index.html` 時使用的舊版備用頁）沒有處理：正常安裝不會用到，移除要連同既有測試一起改，不在這次範圍。

S1 的取捨：runner 分不出呼叫端是停止還是逾時，兩者都不再計入成功率，audit 以 `reason: caller-disconnected` 標示；呼叫端逾時仍由 telenexus 記錄為執行問題。

### 限制

- 沒有呼叫真實模型，也沒有用正式部署驗證；升級後要在正式環境再確認一次。
- 停止時底層子程序的終止沿用既有機制與測試，這次的測試以替身確認訊號送達與等待收尾。
- GitNexus 在這個環境沒有索引，影響範圍以搜尋呼叫點確認。
