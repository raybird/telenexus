---
name: scheduler
description: 管理 TeleNexus 的排程任務（cron）：新增、列出、刪除、更新、通知重載、查看排程健康狀態。
---

# Scheduler Tool - 排程管理工具

### 概述

你可以透過執行 CLI 工具來管理使用者的排程任務。所有排程會持久化到 SQLite 資料庫，並在主程序中自動執行。

### 工具位置

```bash
telenexus-scheduler <指令>
```

`telenexus-scheduler` 是映像內建的命令，在任何目錄都能執行，讀寫的是 TeleNexus 的排程資料庫。

### 可用指令

#### 1. 新增排程

```bash
telenexus-scheduler add <名稱> <Cron表達式> <提示詞>
```

**範例**：

```bash
telenexus-scheduler add "晨間報告" "0 9 * * *" "請生成今日市場分析報告"
```

**Cron 表達式格式**：

- `分 時 日 月 週`
- 範例：
  - `0 9 * * *` - 每天早上 9:00
  - `0 17 * * *` - 每天下午 5:00
  - `0 9,17 * * *` - 每天 9:00 和 17:00
  - `*/30 * * * *` - 每 30 分鐘

#### 2. 列出所有排程

```bash
telenexus-scheduler list
```

#### 3. 刪除排程

```bash
telenexus-scheduler remove <ID>
```

**範例**：

```bash
telenexus-scheduler remove 1
```

#### 4. 更新排程（名稱 / 時間 / Prompt）

```bash
telenexus-scheduler update <ID> <名稱> <Cron表達式> <提示詞>
```

**範例**：

```bash
telenexus-scheduler update 3 "BTC 六小時報告" "0 */6 * * *" "請提供 BTC 六小時市場分析，含重點與建議"
```

> 建議流程：先 `list` 找到 ID，再執行 `update`。

#### 5. 通知主程序重載（reload）

`add`、`update`、`remove` 會自動通知主程序，一般不必手動執行；排程看起來沒有生效時再用。

```bash
telenexus-scheduler reload
```

#### 6. 查看排程健康狀態（health）

顯示主程序最後一次載入排程的時間、載入數量與觸發來源；找不到健康紀錄時 exit 1（主程序可能沒在執行）。

```bash
telenexus-scheduler health
```

### 工作流程

1. 當使用者要求設定定時任務時，使用 `add` 指令建立排程
2. 當使用者要求修改既有排程時，使用 `update` 指令（避免 remove + add 造成 ID 變動）
3. 工具會自動將變更寫入資料庫
4. 工具會自動通知主程序 reload（優先 HTTP、失敗時 signal）
5. 主程序收到通知後會即時重載排程，無需重啟

### 注意事項

- 所有排程都會在主程序重啟後自動載入
- 如果主程序未執行，排程會在下次啟動時生效
- 使用者 ID 會自動從環境變數 `ALLOWED_USER_ID` 讀取
- 更新 cron 時，系統會重建該 ID 的 job，正常情況不會長期重複疊加
- 若更新瞬間剛好命中觸發點，舊規則可能多執行一次（短暫 race），後續會以新 cron 為準

### 使用範例

**情境：使用者說「我想要在早上8:00與下午5:00收到市場分析報告」**

你應該執行：

```bash
telenexus-scheduler add "早安市場分析" "0 8 * * *" "請分析今日市場動態並提供重點摘要"
telenexus-scheduler add "晚間市場分析" "0 17 * * *" "請分析今日市場動態並提供重點摘要"
```
