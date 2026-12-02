---
name: memory
description: 搜尋與管理 TeleNexus 的長期對話記憶（搜尋、統計、摘要、標記影響度、遺忘最近訊息、清除）。
---

# Memory Management Skill - 記憶管理工具

### 概述
這組工具讓你可以管理自己的「長期記憶」。當你覺得對話脈絡不足、或是使用者要求你遺忘某些內容時，請使用此工具。

### 工具位置
```bash
telenexus-memory <指令>
```

`telenexus-memory` 是映像內建的命令，在任何目錄都能執行，讀的是 TeleNexus 的對話資料庫。使用者 ID 自動取自環境變數 `ALLOWED_USER_ID`，一般不必加 `--user`。

### 可用指令

#### 1. 搜尋記憶 (search)
當你需要回想過去的專案細節、使用者偏好或之前的對話內容時，請使用此指令。

```bash
telenexus-memory search "關鍵字" [--limit 5]
```

**範例**：
- 使用者問：「我們上次決定的 API 格式是什麼？」
- 你執行：`telenexus-memory search "API 格式"`

#### 2. 查看狀態 (stats)
查看目前記憶庫的使用狀況。

```bash
telenexus-memory stats
```

#### 3. 列出摘要記憶 (summaries)
列出已摘要的重要記憶，含影響度（impact 1～3）與標籤；`--impact` 只列出不低於該影響度的項目。

```bash
telenexus-memory summaries [--limit 10] [--impact 1]
```

#### 4. 標記影響度與標籤 (tag)
調整某則摘要記憶的影響度、標籤或摘要文字；ID 取自 `summaries` 輸出的 `#編號`。`--impact` 必填。

```bash
telenexus-memory tag <ID> --impact <1-3> [--tags 標籤1,標籤2] [--summary "新的摘要"]
```

**範例**：
- `telenexus-memory tag 128 --impact 3 --tags 偏好,報告格式`

#### 5. 遺忘最近對話 (forget)
當使用者說「當我沒說」、「修正剛才的資訊」或是你發現自己記住了錯誤的資訊時，可以使用此指令刪除最近的幾則對話。

```bash
telenexus-memory forget <數量>
```

**範例**：
- `telenexus-memory forget 2` (刪除最近 2 則訊息)

#### 6. 清除所有記憶 (clear)
**⚠️ 危險操作**：這會刪除該使用者的**所有**對話紀錄。通常只在使用者明確要求「重置所有記憶」時才使用。

```bash
telenexus-memory clear --force
```

### 最佳實踐
1. **主動搜尋**：不要只依賴被動提供的 Context。如果使用者的問題涉及之前的對話，請主動搜尋。
2. **自我修正**：如果你發現自己記錯了，或是使用者糾正了資訊，可以先用 `forget` 刪除錯誤記憶，再回答正確內容。
3. **標記重點**：使用者明確說某件事很重要時，用 `summaries` 找到對應記憶，再以 `tag` 提高影響度。
4. **隱私尊重**：當使用者要求刪除特定話題時，請務必執行。
