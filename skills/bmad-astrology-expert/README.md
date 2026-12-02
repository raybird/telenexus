# BMAD Astrology Expert

全能型紫微斗數 AI 助理技能包。

## 概述

這是一個單一的、自包含的 Skill，整合了完整的紫微斗數分析能力：

- **排盤計算**：使用 cubshuang/ZiWeiDouShu v5 引擎
- **結構分析**：命盤結構和星曜配置分析
- **規則建構**：命理規則驗證與格局識別
- **時間敘事**：大限流年分析與生活化解釋
- **觸機占卜**：三種觸機占卜方式
- **易經占卜**：64卦占卜與觸機易經整合
- **袁天罡稱骨**：八字骨重計算與分級解讀

## Source of Truth

- 命盤計算唯一實作來源在 `scripts/`：
  - `scripts/generate_chart.js`（CLI 入口）
  - `scripts/cubshuang-engine.js`（核心計算引擎）
- 給使用者看的方盤由 `scripts/render_chart_grid.js` 從上述 JSON 排出（只排版，不計算）。
- 需要在瀏覽器裡看、存檔或分享時，由 `scripts/render_chart_html.js` 把同一份 JSON 轉成完整自足的 HTML 檔（只排版，不計算）。
- 所有命盤分析應以 CLI 輸出 JSON 為基礎，不應以文檔內容自行推算。

## 目錄結構

```
bmad-astrology-expert/
├── SKILL.md             # 主技能定義 (入口)
├── scripts/             # 命盤計算程式（source of truth）
│   ├── generate_chart.js
│   ├── render_chart_grid.js   # 把排盤 JSON 排成 4×4 方盤
│   ├── render_chart_html.js   # 把排盤 JSON 排成 HTML 命盤
│   ├── chart-render-input.js  # 上面兩支排版腳本共用的輸入檢查
│   └── cubshuang-engine.js
├── tests/               # Skill 執行期回歸測試
│   └── p0-regressions.js
├── references/          # 專業知識手冊
│   ├── chart-calculator.md
│   ├── bazi-weight-calculator.md
│   ├── structure-analyst.md
│   ├── rule-constructor.md
│   ├── time-narrator.md
│   ├── trigger-analyst.md
│   └── iching-diviner.md
└── assets/              # 資源檔案
    ├── templates/       # 提示詞模板
    └── data/            # 數據資源
```

## 使用方式

將整個 `bmad-astrology-expert` 資料夾放入您的 Skills 目錄即可。Agent 會自動載入 `SKILL.md` 並根據需要查閱 `references/` 中的專業手冊。

### 命盤 CLI 快速用法

查看參數說明：

```bash
node bmad-astrology-expert/scripts/generate_chart.js --help
```

排盤範例：

```bash
node bmad-astrology-expert/scripts/generate_chart.js --year 1980 --month 12 --day 28 --hour 11 --minute 45 --gender male --location 台南
```

說明：

- `--year --month --day --hour` 為必要參數；出生日期支援 1900-01-31 至 2049-12-31
- 輸出為 JSON，後續分析流程請以此輸出為唯一基礎
- 可選 `--lunar-mode shared`（唯一可用值；legacy 農曆模式已於 v4.0.0 移除）
- 同時提供 `--target-year` 與 `--target-date` 時，兩者年份必須一致

產生給使用者看的方盤（輸入契約與重點解讀的格式見 `SKILL.md`）：

```bash
node bmad-astrology-expert/scripts/generate_chart.js --year 1980 --month 12 --day 28 --hour 11 --minute 45 --gender male \
  | node bmad-astrology-expert/scripts/render_chart_grid.js
```

使用者要求 HTML 時，把命盤存成 HTML 檔（使用時機見 `SKILL.md`「命盤輸出契約」）：

```bash
node bmad-astrology-expert/scripts/generate_chart.js --year 1980 --month 12 --day 28 --hour 11 --minute 45 --gender male \
  | node bmad-astrology-expert/scripts/render_chart_html.js --output chart.html
```

### 稱骨 CLI 快速用法

查看參數說明：

```bash
node bmad-astrology-expert/scripts/generate_bazi_weight.js --help
```

稱骨範例：

```bash
node bmad-astrology-expert/scripts/generate_bazi_weight.js --year 1990 --month 5 --day 15 --hour 14 --minute 30 --gender male
```

稱骨歌來源與模式：

- 目前歌訣來源採台灣版本：`https://8558.tw/html/2011/07/news_ggu.html`
- 詳解來源採台灣版本：`https://www.com1.tw/gu/chapter2`
- 可選 `--interpretation-mode tier|song|detail|both`（預設 `both`）

## 授權

基於 BMAD Astrology Framework v3.0.0+

## 版本對照

- **版本唯一來源**：`bmad-astrology-expert/SKILL.md` 的 `metadata.version`

目前版本：`v3.2.2`（Framework 與 Skill 版號已統一）

說明：

- 命盤計算行為以 `bmad-astrology-expert/scripts/` 為唯一實作真相來源。

## 免責聲明

本技能提供的命理分析僅供參考，不構成專業建議。
