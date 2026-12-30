# Issue 0034 - Web Console 改版：聊天、排程、模型頁，預設只開放本機

GitHub：https://github.com/raybird/telenexus/issues/34

## 概述

讓 Web Console 適合每天在桌面上使用：聊天可以停止、排程不必手寫 cron、能直接切換模型，並收緊網頁的存取範圍。維持純 HTML/CSS/JavaScript，不加前端框架。桌面圖示、啟停與升級由 [issue 0035](../issue-0035/README.md) 處理。

**不在範圍內**：多使用者與登入系統、API key 編輯、供應商登入、Telegram `/panel` 的行為、在網頁中啟停或升級服務。

## 現況

**現行 review**: [review-e4576f3.md](./review-e4576f3.md)

| 外部狀態 | 查證命令 | 上次結果 | 查證日期 |
|---|---|---|---|
| GitHub issue #34 | `gh issue view 34 --repo raybird/telenexus --json state -q .state` | OPEN | 2026-12-30 |

## 文件清單

- [implementation-plan.md](./implementation-plan.md)

## 關鍵差異

| 項目 | 變更前 | 變更後 |
|---|---|---|
| 連接埠 | 對所有網路介面開放 | 預設只開放本機，要對外開放須明確設定 |
| 內網免 token | 會參考請求自己宣稱的來源與主機名稱 | 只看實際連線來源，經代理轉送的一律要 token |
| 其他網站的請求 | 沒有檢查 | 沒帶有效 token 就拒絕 |
| 聊天 | 無法停止，token 欄位在聊天頁 | 可以停止，token 移到設定 |
| 排程 | 手寫 cron，用三個對話框編輯 | 選頻率、預覽執行時間，用同一張表單編輯 |
| 模型 | 沒有頁面 | 查看、篩選、套用、還原 |
| 狀態 | 直接列出原始快照 | 先顯示重點，快照收合 |

## 涉及檔案

```text
src/
├── web/server.ts             # 可改：授權、請求檢查、停止聊天、排程預覽、模型 API
├── web/（新檔）              # 可改：請求來源檢查獨立成可測試的模組
├── web/public/               # 可改：頁面、樣式與各 view
├── web/panel-*、panel-public/ # 不可觸及：Telegram 面板的公開面
├── core/model-config.ts      # 沿用，不改行為
├── core/turn-control.ts      # 新檔：只停止單一聊天回合
├── core/message-pipeline*.ts # 可改：接上停止訊號與失敗原因，Telegram 行為不變
├── runner.ts                 # 可改：呼叫端停止不計入成功率
├── core/scheduler.ts         # 可改：新增預覽執行時間
└── main.ts                   # 可改：傳入新設定
```

- `docker-compose.yml`、`docker-compose.release.yml` - 連接埠的開放位址，兩份同步
- `.env.example`、`docs/configuration-reference.md` - 新設定與預設值
- `docs/web-console-reference.md`、`docs/runtime-boundary-and-security.md`、`docs/installation.md`、`README.md`、`CLAUDE.md` - 行為與升級影響
- `tests/web/`、`tests/docker/` - 新增測試

## Gherkin 驗收劇本

```gherkin
Feature: 簡單好用而且預設安全的 Web Console

  @SCN-001
  Scenario: 預設只有本機連得到
    Given 部署的 .env 沒有設定對外開放的位址
    When 服務啟動
    Then 在同一台電腦可以開啟 Web Console
    And 區網的其他裝置連不到
    And 在 .env 明確設定對外開放後，其他裝置才連得到

  @SCN-002
  Scenario: 內網免 token 只依實際連線來源判斷
    Given 已設定 token
    When 請求只靠自己宣稱的來源或主機名稱表示來自內網
    Then 請求被拒絕，資料與設定不變
    And 經過代理轉送的請求一律要帶有效 token
    And 沒有開啟內網信任時，任何沒帶有效 token 的 API 請求都被拒絕

  @SCN-003
  Scenario: 其他網站不能藉由使用者的瀏覽器操作 Web Console
    Given 使用者的瀏覽器連得到 Web Console
    When 其他網站的頁面送出聊天、排程或模型的請求，或以未允許的主機名稱連入 API
    Then 沒帶有效 token 的請求被拒絕，聊天、排程與模型設定都不變
    And 以 localhost、IP 位址或已登記的主機名稱開啟時正常使用

  @SCN-004
  Scenario: 對外開放卻沒有 token 時提出警告
    Given Web Console 設定為對其他裝置開放且沒有設定 token
    When 服務啟動並開啟 Web Console
    Then 啟動 log 與畫面都顯示警告和設定 token 的方法

  @SCN-005
  Scenario: 聊天並停止回覆
    Given 使用者在聊天頁
    When 送出訊息，並在回覆途中按下停止
    Then 回覆逐步顯示，途中看得到停止按鈕
    And 停止後背後的工作真的結束，可以立刻送下一則訊息
    And 送出失敗時顯示原因，並保留原本輸入的文字
    And 聊天頁不顯示 token 欄位，改放在設定

  @SCN-006
  Scenario: 不必懂 cron 也能新增排程
    Given 使用者在排程頁
    When 選擇每小時、每天、每週或自訂 cron，並填寫名稱與內容
    Then 儲存前顯示接下來的執行時間
    And 儲存後清單立即出現這個排程與下次執行時間
    And 欄位空白或 cron 不正確時指出錯誤的欄位，而且不儲存

  @SCN-007
  Scenario: 修改、停用與刪除排程
    Given 已有一個排程
    When 使用者修改、停用或刪除它
    Then 修改在同一張表單完成，原本的 cron 不會因為開啟表單而改變
    And 取消修改時排程不變，儲存失敗時保留輸入內容
    And 刪除前先確認，並寫出排程名稱

  @SCN-008
  Scenario: 查看目前模型與可用清單
    Given 使用者在模型頁
    When 頁面載入，或使用者篩選供應商、搜尋模型
    Then 顯示目前有效的模型與來源，和後續新呼叫實際使用的相同
    And 顯示完整模型 ID，並說明列出不代表已確認可以呼叫
    And 清單取得失敗或為空時顯示明確結果，目前模型照常顯示

  @SCN-009
  Scenario: 套用模型與還原預設
    Given 使用者選了清單中的模型
    When 套用模型或還原預設
    Then 後續新呼叫使用新的設定，不需要重啟，進行中的工作不受影響
    And 套用前說明這是全域設定，也會影響 Telegram 與排程
    And 模型不在清單中或寫入失敗時顯示原因，原設定不變

  @SCN-010
  Scenario: 版面清楚，既有功能保留
    Given 視窗寬度為 480、900 或 1440 像素
    When 使用者切換聊天、排程、模型、記憶與狀態頁
    Then 介面文字為繁體中文，內容不超出視窗，主要操作可以只用鍵盤完成
    And 狀態頁先顯示重點，原始快照預設收合
    And 記憶搜尋、歷史、匯出與手動追蹤分析仍可使用
```

## Gherkin 核准紀錄

- **核准 commit**: `a8e597d`
- **核准來源**: 2026-12-30 使用者回覆「好，開這兩個 issue 並寫好驗收條件」，授權建立 issue 與撰寫驗收條件。同日使用者看過條列後回覆「核准」（SCN-001～010）

全部 Scenario 於 2026-12-30 核准

## 風險與首要驗證

- **最大風險**：存取檢查有漏洞，讓未授權的人或其他網站能聊天、改排程或改模型；或檢查過嚴，讓正常使用者打不開。
- **風險等級與理由**：High；涉及權限，而且會改變既有部署的對外開放行為。
- **首要驗證**：先寫授權與請求來源的負向整合測試，對實際啟動的 HTTP 伺服器送出請求；再以開發容器確認連接埠只開在本機。
- **選擇理由**：這些風險在 HTTP 層就能直接重現，不必等畫面完成。
- **完成證據**：SCN-001～003 的拒絕案例全部被拒絕且資料不變，允許案例全部通過；新測試在修改前的程式上為紅燈。

## 待確認事項

| 編號 | 事項 | 狀態 | 影響 |
|---|---|---|---|
| TBD-1 | 預設只開放本機，會不會影響使用者平常從手機或其他電腦開啟 Web Console | 已解決（2026-12-30）：使用者回覆「不會」，照建議預設只開放本機 | SCN-001、SCN-004 |
| TBD-2 | 核准 SCN-001～010 | 已解決（2026-12-30）：使用者回覆「核准」 | 全部 Scenario 核准前不開始實作 |
| TBD-3 | 審查建議 N5：排程逾時不再計入「AI 執行成功率」，要不要讓呼叫端傳入中止原因，只排除使用者停止 | 不影響本次交付；是否處理由使用者決定 | 排程逾時仍有錯誤紀錄與 Telegram 通知 |
| TBD-4 | 審查建議 N6：runner 剛重啟、還沒有請求時，畫面會顯示成功率 0% 的警示 | 已解決（2026-12-30）：使用者決定發版前修正，請求總數是 0 時顯示「還沒有紀錄」、不警示 | 第一次成功後消失，改版前就有 |
| TBD-5 | 審查建議 N2：缺少首頁檔案時才出現的舊版備用頁要不要移除 | 不影響本次交付；是否處理由使用者決定 | 正常安裝不會用到 |

## Timeline

| 日期 | 異動 |
|---|---|
| 2026-12-30 | 建立，驗收條件待核准 |
| 2026-12-30 | 核准 SCN-001～010 |
| 2026-12-30 | 實作步驟 1～6 完成；停止聊天改用單則的停止訊號，不沿用 `/abort`（原因見 implementation-plan） |
| 2026-12-30 | 第一次獨立審查退回，三項必修與五項建議已修正，待覆審 |
| 2026-12-30 | 增量覆審 review-e4576f3 判 PASS，計畫步驟 7 完成；三項建議列為 TBD-3～TBD-5 |
| 2026-12-30 | 依使用者決定以 fast-forward 併入 main 並推送；發版、升級正式部署與關閉 #34 另行決定 |
| 2026-12-30 | 使用者決定修正 TBD-4 後發版並升級正式部署；修正直接提交 main，獨立審查 review-397c516 判 PASS；審查指出的更新紀錄錯誤（反向代理說明）已在發版前改正 |

---
**建立日期**: 2026-12-30  
**分級**: Medium  
**風險**: High  
**狀態**: 已完成
