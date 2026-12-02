# 紫微斗數排盤計算模組（Skill 版）

## 模組定位

本文件是 **使用與規則說明**，不是程式碼鏡像。

- 計算實作唯一來源：`bmad-astrology-expert/scripts/`
- 任何命盤資料（星曜、宮位、四化）都必須來自腳本執行輸出
- 若腳本執行或解析失敗，必須停止分析並回報錯誤

## Source of Truth

- CLI 入口：`bmad-astrology-expert/scripts/generate_chart.js`
- 方盤排版：`bmad-astrology-expert/scripts/render_chart_grid.js`（只排版，不計算）
- HTML 命盤排版：`bmad-astrology-expert/scripts/render_chart_html.js`（只排版，不計算）
- 兩支排版腳本共用的輸入檢查：`bmad-astrology-expert/scripts/chart-render-input.js`
- 計算引擎：`bmad-astrology-expert/scripts/cubshuang-engine.js`
- 技能契約：`bmad-astrology-expert/SKILL.md`

> 本文件不再內嵌引擎程式碼，以避免與 `scripts/` 重複、分歧或版本漂移。

## 執行方式

### 基本命令

- 以 Node 執行 `bmad-astrology-expert/scripts/generate_chart.js`。
- 參數格式與示例請以 `bmad-astrology-expert/scripts/generate_chart.js` 檔案內用法說明為準。

### 參數說明

- `--year`: 出生年（西元）；完整出生日期支援 1900-01-31 至 2049-12-31
- `--month`: 出生月
- `--day`: 出生日
- `--hour`: 出生時（可用數字小時或地支）
- `--minute`: 出生分鐘（可選）
- `--gender`: `male` 或 `female`（必填，沒有預設值；未提供時腳本會報錯）
- `--location`: 地點（可選）；只原樣回傳於 `basicInfo.location`，**不參與計算**，不做經度、時區、真太陽時或日光節約時間校正
- `--lunar-mode`: 只接受 `shared`（可省略；legacy 農曆模式已於 v4.0.0 移除，傳入 `legacy` 會報錯）
- `--target-year`: 流年分析目標年份（可選，1900-2100）
- `--target-hour`: 流時的查詢時辰（可選，0-23，需搭配 `--target-date`）；未指定時流時採本命時辰，23 時依晚子時換日算隔日子時
- `--target-date`: 精確運限日期（可選，`YYYY-MM-DD`）；若與 `--target-year` 同時提供，年份必須一致
- `--no-extended`: 關閉 iztro 補充運限（補充運限**預設啟用**；見下方「擴充輸出」）

## 排盤前的資訊確認

必填、選填與不排盤的情況以 `SKILL.md`「排盤輸入契約」為準。操作上：

- 必填是公曆出生年月日、出生時間與性別；缺任何一項都先問使用者，腳本本身也會拒絕缺少 `--gender` 或 `--hour` 的輸入。
- 選填是想看的年份（`--target-year`）、日期與時辰（`--target-date`、`--target-hour`）與出生地（`--location`，只原樣顯示）。
- 時辰不明時不排盤：時辰決定命宮位置，命宮不同則整張盤不同，請使用者先確認出生時間。
- 只知道農曆生日時不排盤：`lunar-conversion.js` 只有公曆轉農曆，請使用者提供公曆生日，AI 不自行換算。
- 出生在 23:00–23:59（晚子時），或在台灣日光節約時間期間且接近時辰交界，排盤前主動向使用者確認。

## 輸出與下游規則

- CLI 會輸出 JSON，包含以下主要區塊：
  - `basicInfo`: 基本資訊（日期、命宮、身宮、五行局）
  - `palaceConfiguration`: 十二宮位配置（星曜、四化標記）
  - `fourTransformations`: 生年四化（化祿、化權、化科、化忌）
  - `majorCycles`: **大限資料**（十二個十年運，含起運歲數、順逆行方向、各限宮位與四化）
  - `annualFortune`: **流年資料**（僅在指定 `--target-year` 時輸出，含流年命宮、流年四化、當前大限對照、虛歲）
- 後續結構分析、規則建構、時間敘事等流程，必須使用此 JSON 作為唯一輸入
- 禁止依照文字規則自行推演未由腳本產生的命盤資訊

## 方盤輸出

給使用者看的命盤由 `render_chart_grid.js` 從排盤 JSON 排出，AI 把它的標準輸出原樣放進程式碼區塊，不手排。輸出格式與重點解讀的寫法以 `SKILL.md`「命盤輸出契約」為準。

```bash
node bmad-astrology-expert/scripts/generate_chart.js --year 1980 --month 12 --day 28 --hour 11 --minute 45 --gender male --target-year 2026 \
  | node bmad-astrology-expert/scripts/render_chart_grid.js
node bmad-astrology-expert/scripts/render_chart_grid.js --input chart.json
```

- 4×4 方盤，十二宮依地支位置排列：上排巳午未申，下排寅丑子亥，左欄辰卯，右欄酉戌；格寬以全形字 2 欄計算，整張 77 欄。
- 每格由上而下：干支、宮名（身宮加 `〔身〕`）、主星一行一顆、其餘星曜（`StarB`、`Star6`、`StarC` 各自成行，放不下時換行）、最後一行是該宮的大限歲數。
- 生年四化寫在星名後，例如 `天同化忌`。主星的廟旺陷寫成 `天同(陷)化忌`，取自 `extended.starBrightness`，只標十四主星。
- extended 不可用時（`--no-extended`、`extended.error`、`_consistencyCheck.match` 為 false）不標廟旺陷，方盤最後一行改為「廟旺陷無法由命盤資料驗證」。
- 中央是公曆與農曆生日、性別、出生地（有提供時）、命宮、身宮、五行局與生年四化。
- 方盤下方是起運歲數與順逆行；JSON 有 `annualFortune` 時另列流年干支、虛歲、流年命宮、流年四化與所在大限。流月、流日、流時不在方盤內。
- 對齊以等寬字型、全形字佔 2 欄為前提：終端機可以對齊；網頁上的 Markdown 程式碼區塊可能因字型而沒有對齊，內容不受影響。
- 輸入無法排成方盤時（空輸入、不是 JSON、`calculationStatus` 不是 `SUCCESS`、十二宮不完整、方盤要顯示的欄位缺漏或型別不符、要顯示的文字含換行或 Tab 等控制字元），腳本在 stderr 說明原因並以非 0 結束，不輸出方盤；此時回報錯誤並停止。排盤腳本因參數錯誤而沒有輸出時，管線後段同樣以非 0 結束。

重點解讀、完整命書與流年正文採白話敘述。命盤依據與來源集中在文末，依 `SKILL.md` 的「查核資料」標示。

## HTML 命盤

使用者要求 HTML、網頁版，或要把命盤存檔、分享時，以 `render_chart_html.js` 把同一份排盤 JSON 轉成 HTML 檔。使用時機與交付方式以 `SKILL.md`「命盤輸出契約」為準。

```bash
node bmad-astrology-expert/scripts/generate_chart.js --year 1980 --month 12 --day 28 --hour 11 --minute 45 --gender male --target-year 2026 \
  | node bmad-astrology-expert/scripts/render_chart_html.js --output chart.html
node bmad-astrology-expert/scripts/render_chart_html.js --input chart.json --output chart.html
```

- 輸出是一份完整自足的 HTML 文件：樣式內嵌，不含 script，不引用任何外部資源。存檔後用瀏覽器開啟即可。
- 防止輸入的文字變成標記，靠的是文字跳脫（見下）。Content-Security-Policy 是另一層保護：禁止執行腳本、載入外部資源、送出表單與改變基底網址；它擋不住頁面導覽（例如 `<meta refresh>` 或連結），所以跳脫不能省。
- 方盤是 4 列 4 欄的表格，宮位位置與文字方盤相同，中央區域佔中間 2×2；格線與欄寬由樣式決定，不依賴字型的字寬。
- 資料項目與文字方盤相同：每格由上而下是干支、宮名（身宮加 `〔身〕`）、主星一行一顆、其餘星曜（`StarB`、`Star6`、`StarC` 各自成行）、該宮的大限歲數；中央是基本資料；下方是起運、順逆行、流年摘要與廟旺陷說明。流月、流日、流時不在其中。
- 輔助標示：四化的文字「化祿／化權／化科／化忌」照常顯示，另以顏色區分（祿琥珀、權紫、科綠、忌紅）；主星加粗；命宮所在格有底色，身宮所在格有框線。顏色只用來區分，不代表命理判斷。配色跟隨系統的淺色／深色設定。
- 廟旺陷的規則與方盤相同：extended 不可用時不標示，並註明「廟旺陷無法由命盤資料驗證」。
- 螢幕寬度不足時，方盤維持 4 列 4 欄，在方盤區域內橫向捲動。
- 來自排盤 JSON 的文字（出生地、星名等）一律跳脫後只當成文字顯示，不會變成標籤。
- `--output <路徑>`：整份 HTML 產生完成後才寫檔，標準輸出沒有內容；轉換失敗時不建立也不覆寫該檔。未指定時 HTML 輸出到標準輸出。
- 無法轉換的輸入與方盤腳本相同（兩支腳本共用 `chart-render-input.js` 的檢查）：在 stderr 說明原因並以非 0 結束，不輸出命盤。唯一的差異是文字方盤因格寬而拒絕的過長文字，HTML 會排出，並在格子內換行。
- 轉換成功時腳本沒有任何提示文字；加上 `--output` 時標準輸出是空的。解讀用的排盤 JSON 要另外取得，廟旺陷是否可用以 JSON 的 `extended._consistencyCheck.match` 判斷。

## 擴充輸出（dual-engine 補充，預設啟用）

輸出 JSON **預設**含 `extended` 區塊，由 vendored iztro 引擎產生 cubshuang 未提供的補充運限。
加 `--no-extended` 可關閉，取得純主盤輸出。

- `extended._consistencyCheck`: iztro 自算盤 vs cubshuang 主盤的命宮/身宮/五行局/紫微位置，以及二十顆有廟旺陷星曜的位置（`starPositions`）比對結果；提供 `--target-year` 時另比對流年干支（`horoscopeYear`）
- `extended.starBrightness[]`: 星曜廟旺陷 `{star, branch, brightness}`，涵蓋十四主星與文昌、文曲、擎羊、陀羅、火星、鈴星；`brightness` 為 廟、旺、得、利、平、不、陷 之一（得=得地、不=不得地），僅收錄兩引擎位置一致的星
- `extended.natalSpirits[]`: 每宮的長生十二神、博士十二神、將前十二神、歲前十二神、小限歲數
- `extended.horoscope`（需 `--target-year` 或 `--target-date`）: 大限(decadal) / 小限(minorYear) / 流年(yearly) / 流月(monthly) / 流日(daily) / 流時(hourly)，含流耀動星

規則：

- **主排盤唯一真理來源仍是 `scripts/cubshuang-engine.js`**；`extended.*` 僅為補充，不得覆寫主盤結論。
- `extended` 為確定性輸出：同輸入產生同 `extended`，determinism 不受影響。
- 需要與舊版 byte-identical 比對時，用 `--no-extended` 取得純主盤。
- 若 `extended._consistencyCheck.match` 為 `false`，代表兩引擎分歧，停止採用該筆 `extended` 並回報。
- iztro vendored 來源與升級方式見 `scripts/vendor/iztro/UPGRADE.md`。

## Determinism（可重現性）

同一組輸入條件，在同一版本的腳本與資料表下，應得到相同命盤輸出。

建議檢查：使用同一組輸入連續執行兩次 `bmad-astrology-expert/scripts/generate_chart.js`，再比對兩份輸出 JSON 是否完全一致。

期望結果：兩份輸出內容一致。

## 已知版本背景（摘要）

- 引擎來源：cubshuang/ZiWeiDouShu
- 本專案實作基於對齊 demo 行為的策略（含 Place12 索引方式修正）
- 具體邏輯與修正細節以 `scripts/cubshuang-engine.js` 內註解與實作為準

## 維護原則

1. **不要在 reference 內複製引擎程式碼**
2. 需要更新計算邏輯時，只改 `scripts/`
3. 文檔僅描述「如何使用」與「行為契約」
4. 每次改動 `scripts/` 或 `assets/data/` 後，應做 smoke + determinism 檢查
5. 改動 `render_chart_grid.js` 後執行 `node bmad-astrology-expert/tests/chart-grid.js`；方盤格式有意變更時同步修改 `tests/fixtures/chart-grid/handmade/` 的人工基準方盤，再以 `--update` 重建文字快照
6. 改動 `render_chart_html.js` 後執行 `node bmad-astrology-expert/tests/chart-html.js`；HTML 的格式或樣式有意變更時先改 `tests/fixtures/chart-html/handmade/` 的手寫基準 HTML，再以 `--update` 重建快照
7. 改動 `chart-render-input.js` 後，上述兩個測試都要執行

## 常見錯誤處理

- 參數缺漏：補齊必要參數後重跑
- JSON 解析失敗：視為執行失敗，停止後續解盤
- 結果不一致：先檢查是否有版本/參數/環境差異，再檢查腳本變更

## 相關文件

- `bmad-astrology-expert/SKILL.md`
- `bmad-astrology-expert/README.md`
- `AGENTS.md`
