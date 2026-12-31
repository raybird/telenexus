# Issue 0035 - Linux 桌面控制程式：狀態、啟停、備份後升級、開啟 Web Console

GitHub：https://github.com/raybird/telenexus/issues/35

## 概述

在 Linux 桌面提供小型控制程式，不開終端機就能查看狀態、啟停與升級 TeleNexus，並開啟 Web Console。以 Python、GTK4 與 libadwaita 製作，執行在容器外；不開連接埠，也不把 Docker socket 掛進容器。支援 Ubuntu GNOME，以 Ubuntu 26.04 驗收。

**不在範圍內**：首次安裝 TeleNexus、編輯 `.env`、系統匣圖示、桌面通知、開機自動開啟、自動升級、自動退回、自動清除舊備份、遠端主機、Windows 與 macOS。Web Console 改版由 [issue 0034](../issue-0034/README.md) 處理。

## 現況

**現行 review**: [review-7f8a642.md](./review-7f8a642.md)

| 外部狀態 | 查證命令 | 上次結果 | 查證日期 |
|---|---|---|---|
| GitHub issue #35 | `gh issue view 35 --repo raybird/telenexus --json state -q .state` | CLOSED | 2026-12-31 |
| 相依的 GitHub issue #34 | `gh issue view 34 --repo raybird/telenexus --json state -q .state` | CLOSED | 2026-12-30 |

## 文件清單

- [implementation-plan.md](./implementation-plan.md)
- [evidence/verification.md](./evidence/verification.md)

## 涉及檔案

```text
desktop/                      # 新增：控制程式、圖示、安裝與移除命令
src/services/activity-server.ts # 新增：容器內回報工作數量；src/runner.ts 的 /health 加上執行中數量
scripts/install.sh            # 沿用，沒有修改
.github/workflows/release.yml # 可改：把 desktop/ 放進 bundle
docker-compose*.yml           # 可改：健康檢查依 WEB_PORT，兩份同步
```

- `tests/desktop/`、`tests/docker/` - 新增測試
- `docs/installation.md`、`docs/runtime-boundary-and-security.md`、`ARCHITECTURE.md`、`README.md`、`CLAUDE.md` - 安裝、權限邊界與使用方式

## Gherkin 驗收劇本

```gherkin
Feature: 在 Linux 桌面啟停、升級並開啟 TeleNexus

  @SCN-001
  Scenario: 安裝桌面圖示
    Given 使用者在 Ubuntu GNOME 桌面，已有一個 TeleNexus 部署
    When 執行安裝桌面程式的命令
    Then 應用程式選單出現 TeleNexus，不需要系統管理員權限
    And 重複安裝不會產生第二個圖示，並提供移除的命令
    And 缺少 GTK4 或 libadwaita 時說明要安裝的套件，不留下無法開啟的圖示

  @SCN-002
  Scenario: 查看服務狀態
    Given 服務可能是執行中、部分異常或全部停止
    When 開啟控制視窗
    Then 顯示目前版本與每個服務的狀態，並自動更新
    And 服務全部停止時仍可開啟
    And Docker 無法使用、權限不足或找不到部署目錄時，分別說明原因與處理方法
    And 更改 WEB_PORT 後仍顯示正確的健康狀態

  @SCN-003
  Scenario: 啟動、停止與重新啟動
    Given 控制視窗顯示服務狀態
    When 使用者啟動、停止或重新啟動
    Then 只操作選定的 TeleNexus 部署，資料與 volume 都保留
    And 完成後依實際狀態顯示結果，失敗時顯示原因與輸出

  @SCN-004
  Scenario: 有工作執行中時先提醒
    Given 聊天或排程的工作正在執行
    When 使用者要停止、重新啟動或升級
    Then 先說明有工作會中斷，預設選項是取消
    And 使用者確認後才繼續
    And 無法判斷有沒有工作時照實說明，同樣要確認才繼續

  @SCN-005
  Scenario: 開啟主控台
    Given 使用者要開啟 Web Console
    When 按下開啟主控台
    Then 以沒有網址列的獨立視窗開啟，沒有支援的瀏覽器時改用預設瀏覽器
    And 服務還沒準備好時不開啟空白頁，並說明原因

  @SCN-006
  Scenario: 升級前確認版本
    Given 使用者按下檢查更新
    When 查詢最新正式版
    Then 顯示目前版本、目標版本與更新說明，確認後才開始
    And 已是最新版時不提供升級，查詢失敗時說明原因，不影響執行中的服務

  @SCN-007
  Scenario: 備份成功才升級
    Given 使用者已確認升級
    When 開始升級
    Then 先下載新映像，再停止服務，備份設定、data 與 Memoria、OpenCode 的 volume
    And 備份經過檢查可以讀取後才升級，檔案只有目前使用者可以讀取
    And 空間不足、下載或備份失敗時不升級，並恢復成升級前的服務狀態
    And 既有備份不會被覆寫或刪除

  @SCN-008
  Scenario: 確認升級結果
    Given 備份完成並已套用新版
    When 服務重新啟動
    Then 所有服務都健康而且版本等於目標版本，才顯示升級成功
    And 失敗或逾時時顯示原因、備份位置，以及針對原版本的退回步驟
    And 不自動退回，也不自動覆寫資料

  @SCN-009
  Scenario: 操作期間不重複執行
    Given 啟停或升級正在進行
    When 使用者再按其他操作、開啟第二個視窗或關閉視窗
    Then 不會同時執行兩個操作，並持續顯示目前步驟
    And 升級途中關閉視窗時先說明影響，升級不會因此停在一半
    And 升級紀錄保存在備份旁，不含 token 或密碼
```

## Gherkin 核准紀錄

- **核准 commit**: `a8e597d`
- **核准來源**: 2026-12-30 使用者回覆「好，開這兩個 issue 並寫好驗收條件」，授權建立 issue 與撰寫驗收條件。同日使用者看過條列後回覆「核准」（SCN-001～009）

全部 Scenario 於 2026-12-30 核准

## 風險與首要驗證

- **最大風險**：備份不完整卻繼續升級，造成記憶、排程或認證遺失；或操作到別的 Compose 專案。
- **風險等級與理由**：High；涉及停止服務、資料備份與難以還原的升級。
- **首要驗證**：先完成不含畫面的操作核心，在獨立命名的測試部署用合成資料走一次備份、升級與還原，並逐一注入下載、空間、備份與健康檢查失敗。
- **選擇理由**：資料安全由操作順序決定，在畫面完成前就能驗證，也不碰正式部署。
- **完成證據**：備份還原後的合成資料與升級前一致；每種失敗都停在正確步驟並恢復原本的服務狀態；其他 Compose 專案沒有變化。

## 待確認事項

| 編號 | 事項 | 狀態 | 影響 |
|---|---|---|---|
| TBD-1 | 有工作執行中時，提醒後可以選擇繼續，或一律禁止操作 | 已解決（2026-12-30）：使用者選擇照建議，先提醒、可以選擇繼續，預設是取消 | SCN-004 |
| TBD-2 | 核准 SCN-001～009 | 已解決（2026-12-30）：使用者回覆「核准」 | 全部 Scenario 核准前不開始實作 |
| TBD-3 | 正式部署第一次用控制程式升級的時機 | 已解決（2026-12-31）：使用者決定升級到 v2.47.0 時進行。以控制程式的升級流程執行（從命令列啟動，沒有經過視窗），備份並檢查後套用，四個服務都恢復健康 | SCN-007 的成功路徑已在正式部署確認；SCN-008 的失敗處理仍以測試部署的證據為準 |
| TBD-4 | 覆審建議 R1（下載時收到的終止要求可能被忽略）、R2（失敗輸出先截斷再遮蔽）是否在合併前修正 | 已解決（2026-12-31）：使用者選擇合併前修正，連同該次覆審的其他建議 | 修正後再做一次增量覆審，通過才合併 |

## Timeline

| 日期 | 異動 |
|---|---|
| 2026-12-30 | 建立，驗收條件待核准 |
| 2026-12-30 | 核准 SCN-001～009 |
| 2026-12-30 | 實作步驟 1～5 與文件，待獨立審查 |
| 2026-12-30 | 第一次審查退回（M1～M3），連同 S1～S8 修正，待覆審 |
| 2026-12-30 | 增量覆審 PASS，R1、R2 待使用者決定 |
| 2026-12-31 | 使用者回覆「好，修好後覆審通過就合併到 main 並推送」；R1、R2 與其他建議已修正，待覆審 |
| 2026-12-31 | 增量覆審 review-7f8a642 判 PASS，沒有新的建議，計畫步驟 6 完成 |
| 2026-12-31 | 依使用者決定以 fast-forward 併入 main 並推送；發版、升級正式部署與關閉 #35 另行決定 |
| 2026-12-31 | 隨 v2.46.0 發布並關閉 #35；正式部署升級到 v2.47.0 時第一次使用控制程式的升級流程 |

---
**建立日期**: 2026-12-30  
**分級**: Medium  
**風險**: High  
**狀態**: 已完成
