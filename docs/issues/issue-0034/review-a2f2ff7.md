# 審查報告

- 範圍：完整交付範圍（第一次審查）
- Reviewed BASE SHA：a8e597da728dc30c705a01a7fb9a983f1a9e9e7d
- Reviewed HEAD SHA：a2f2ff7f14a605900c7e27a17e33df5a05f2594d
- Reviewed patch-id：338cfab9f1c85456c6ddeaaa6c594241501d419f（已重算，相符）
- 獨立 reviewer：宿主隔離 subagent（general-purpose）
- 核准：核准 commit `a8e597d` 就是 BASE。BASE..HEAD 沒有改動 Gherkin，只改了「涉及檔案」、核准 commit、Timeline 與狀態。

**結論：RETURN TO execute-task，有 3 項 MUST FIX。** 存取檢查本身（SCN-002、003）沒有找到繞過方式。

## 問題與風險

### MUST FIX

**M1. 排程執行中送出較長的訊息，按「停止」沒有作用，要等排程跑完**
- 位置：`src/core/message-pipeline-chat.ts:153`、`src/core/message-pipeline.ts:215-221`
- 觸發條件：
  - 同一位使用者有工作正在執行，例如排程。
  - 這時從網頁送出會觸發摘要的訊息：超過 200 字、含程式碼區塊，或換行 6 次以上（`src/prompt/builder.ts:13`）。
  - 接著按「停止」。
- 原因：`persistUserMessage()` 會先把 `chat-summary` 排進同一個佇列並等它。這段沒有包 `waitUnlessStopped`，停止訊號要等摘要輪到時才會被檢查。
- 實測（真實 pipeline、佇列與 `shouldSummarize`，前面放一個執行中的排程）：
  - 短訊息在停止後 84 ms 收到 `stopped`。
  - 201 字的訊息，stop API 回 200，但要等排程在 3 秒後結束，第 3001 ms 才收到 `stopped`。
- 後果：畫面停在「停止中…」，按鈕停用，也不能送下一則，時間等於前面那個工作剩下的時間。排程逾時設定很長時，可能要等很久。
- 違反的判準：SCN-005「停止後……可以立刻送下一則訊息」。
- 為什麼測試沒抓到：`tests/web/chat-stop.test.ts` 的「排隊中的訊息可以停止」用的是 `shouldSummarize: () => false`。
- 建議：摘要還在排隊時收到停止就立刻離開；摘要已開始則等它收尾。使用者訊息照常存入記憶。補一個「會觸發摘要的訊息＋執行中的排程」的測試。

**M2. 對話載入中再選日期，整個分頁會凍結**
- 位置：`src/web/public/app/views/chat.js:171`（`jumpTo` 的 `while`），配合 `:120`（`loadOlder` 在 `loading` 時立刻返回）
- 觸發條件：任何一次載入還沒回來時觸發「跳到日期」。例如頁面剛開就選日期、捲到頂端正在載入時選日期，或連續改兩次日期。
- 原因：`loading` 為真時 `await loadOlder()` 立刻完成，`hasMore` 與 `oldest` 都不變。迴圈只剩 microtask，網路回應永遠輪不到處理。
- 實測（node 載入真正的 `chat.js`，用最小的 DOM 替身，歷史 API 延遲 30 ms）：
  - 單次跳轉正常，事件迴圈存活。
  - 初次載入中選日期，以及 5 ms 內改兩次日期，程序都卡死，6 秒後被 `timeout` 強制結束（exit 124）。
- 後果：分頁沒有回應，只能關掉，輸入到一半的文字與串流畫面都會消失。舊版有 15 次上限（BASE 的 `chat.js` `maxAttempts`），所以這是新引入的。
- 違反的判準：邏輯錯誤；SCN-010 的主要操作與既有功能要能使用。
- 推測（未用瀏覽器確認）：Chrome 的日期欄位以鍵盤逐位輸入時，可能每一位都觸發 `change`。這會讓連續觸發很常見，而且輸入年份途中的 `0002` 會被當成日期，載入全部歷史。
- 建議：讓 `loadOlder` 回傳進行中的 promise 供後來者等待；新的跳轉取消舊的；沒有進展就跳出，並設次數上限。

**M3. 照文件設定 token 後，Docker 健康檢查永遠失敗**
- 位置：`docker-compose.yml`、`docker-compose.release.yml` 的 telenexus `healthcheck`，`docker-compose.dev.yml` 同樣；`.env.example:106`
- 觸發條件：設了 `WEB_AUTH_TOKEN`，而 `WEB_TRUST_PRIVATE_NETWORK` 用新的預設 `false`。這正是 README、`docs/installation.md` 與畫面警告要使用者做的設定。
- 原因：健康檢查呼叫 `/api/health` 時沒有帶 token，SCN-002 又要求這種請求一律回 401。
- 實測（執行 compose 檔裡的那段指令，只換連接埠）：

| 設定 | 健康檢查 exit |
|---|---|
| 沒有 token | 0 |
| 有 token、信任內網 `false` | **1** |
| 有 token、信任內網 `true`（舊的 `.env.example`） | 0 |

- 後果：服務正常，容器卻一直顯示 unhealthy。舊的 `.env.example` 預設 `true`，不會遇到。issue 0035 會以健康狀態判斷升級成功，會受影響。安裝腳本結尾印出的 `curl -sf …/api/health` 也會失敗。
- 違反的判準：邏輯錯誤；README 列出的最大風險「檢查過嚴」。
- 建議：不要放寬 `/api/health`，那會違反 SCN-002。改健康檢查指令，讓它從容器環境變數帶 token，或把 401 視為服務存活。三份 compose 檔同步，並加測試。

### SHOULD FIX

**S1. 使用者按停止會被算成 AI 執行失敗**（讀程式確認，未實跑 runner）
- 位置：`src/runner.ts` 的 `/run/stream`，`throwIfAborted()` 後進入 `catch`，呼叫 `markRunnerResult({ ok: false })`
- 聊天預設走 runner。停止會中斷連線，runner 記成一次失敗，成功率因此下降。
- 後果：多按幾次停止，頁面上方可能出現「AI 執行成功率只有 X%」。這和 `message-pipeline.ts`「使用者自己停止不是故障，不進錯誤統計」的意圖不一致。
- 機制在 BASE 就存在（`/abort` 也會），但停止按鈕讓它變成日常情況。
- 建議：因呼叫端斷線而中止的不計入成功率，或在 audit 另外標示。

**S2. 直接在主機執行時，可能對外開放卻沒有警告**
- 位置：`src/main.ts:235`
- 觸發條件：以 `npm run dev` 或 `npm start` 執行，`.env` 同時有 `WEB_BIND=0.0.0.0`（舊範例的值）與 `WEB_PUBLISH_ADDR=127.0.0.1`（`docs/web-console-reference.md` 範例的值），而且沒有 token。
- 以相同判斷式驗證，結果是不警告；但主機執行時 `WEB_PUBLISH_ADDR` 沒有作用，實際上已對外開放。影響 SCN-004。
- 建議：只在容器內採用 `WEB_PUBLISH_ADDR`，否則看 `WEB_BIND`。

### NICE TO HAVE

- **N1** `src/web/request-guard.ts:72`：`WEB_ALLOWED_HOSTS=nexus.lan:3030` 這種帶連接埠的寫法永遠比對不到（實測 403），而錯誤訊息又叫人去登記。可以去掉連接埠，或在啟動時提醒。
- **N2** `src/web/server.ts:507` 起的 `getWebAppHtml()` 是上千行的舊版英文頁，只在缺少 `index.html` 時使用。它仍有聊天頁的 token 欄位、會載入外部字型，也沒有 SCN-004 的警告。建議換成簡短的錯誤頁；既有的 `tests/web-prompt-reason-label.test.ts` 依賴它，要一起處理。
- **N3** `docs/web-console-reference.md` 寫「底層工作結束後串流才送出 `stopped`」。走 runner 時，`src/core/agent.ts` 一斷線就回傳，不等 runner 的子程序結束。下一則會在 runner 的 lane 排隊，所以不會同時執行，但文字不精確。
- **N4** `scripts/install.sh --upgrade` 沒有提示存取範圍改變，只寫在 `docs/installation.md`。從手機使用的人升級後會直接連不到，可以在升級完成時加一行說明。

## 已查核維度

### 驗收與證據

| 驗收 | 結論 |
|---|---|
| SCN-001 | 通過。`docker compose config` 實測：預設與空值都是 `127.0.0.1`；`0.0.0.0`、`::`、`[::]` 都能解析。暫時容器的連線實測沿用實作者紀錄 |
| SCN-002 | 通過。轉送標頭、錯誤 token、各種 Host 都被拒絕 |
| SCN-003 | 通過。測試之外，也對示範站送了 Origin、Host、Sec-Fetch-Site 三種請求，都是 403 |
| SCN-004 | Docker 部署通過；主機執行見 S2 |
| SCN-005 | **不通過**（M1）。短訊息停止、失敗原因、保留文字、關閉頁面不停止都正確 |
| SCN-006、007 | 通過。另外試了 11 種 cron，包含 2 月 29 日、2 月 30 日、`L`、`MON`、小數與負數；最慢 21 ms |
| SCN-008、009 | 通過。與 `/panel` 共用 `model-config.ts`，套用前重新核對清單 |
| SCN-010 | **不通過**（M2）。截圖看過 1440 與 480 兩種寬度，沒有內容超出視窗 |

### 測試與證據真偽

- 在 HEAD 重跑：`npm test` 1059 項全過，lint 與 `tsc --noEmit` 通過。沒有執行 `npm run build`，它會寫入 worktree。
- 把新測試放到 BASE 上執行，紅燈屬實：模型 4 項與排程 4 項全部失敗。`request-guard` 有 5 項失敗、3 項通過，之後卡到逾時。文件寫「9 項有 6 項失敗」，差的 1 項可能是逾時的檔案本身，不視為不實。
- 沒有發現弱化既有測試。`tunnel-manager-compose.test.ts` 的修改對應 SCN-001。

### 相關失敗面

- **存取檢查繞過**：試過 `localhost.`、`evil@127.0.0.1`、`127.0.0.1#x`、十進位與十六進位 IP、`/app/..%2f` 路徑跳脫、不同寫法的 Origin。結果都合理；IP 的變形寫法會被接受，但它們不受 DNS rebinding 影響。
- **跨站 GET**：以區網 IP 的 http 開啟時，瀏覽器可能不送 `Sec-Fetch-Site`，跨站 GET 就可能通過檢查（推測，未用瀏覽器確認）。GET 路由只讀，其他網站也讀不到回應，不影響 SCN-003。
- **Telegram 行為**：沒有 `stopSignal` 時，所有新分支都不生效，`summarize()` 的參數也與原本相同。Telegram 的 `raw` 是訊息物件，不會帶這些欄位。判定不變。
- **停止的波及範圍**：不會中止同一位使用者的排程，排隊中的訊息輪到時不執行。
- **XSS**：對話內容先跳脫再轉 HTML，沒有找到跳出屬性的方式，另有 CSP 擋住 inline script。
- **壞資料**：資料庫裡有不合法 cron 時，清單仍回 200，該筆 `nextRun` 為 `null`。

### 架構與品質

- `request-guard`、`turn-control`、`schedule-input`、`model-routes` 的邊界清楚；沒有動到 `panel-*`。
- 兩份 compose 檔同步。
- 模型 API 與面板 API 有少量相似的外層程式，核心邏輯共用，不算過度重複。
- 常青文件已依 `project.md` 更新。`CHANGELOG.md` 依流程在發版時處理。

### 豁免、待確認與限制

- 沒有 Gate 豁免；TBD-1、TBD-2 都已解決。
- 依指示沒有使用瀏覽器，也沒有啟動 compose 服務。M2 以真正的前端模組加 DOM 替身重現；版面與鍵盤操作依截圖、程式與實作者紀錄判斷。
- 沒有呼叫真實模型，也沒有實跑 runner。

## 流程判定

**RETURN TO execute-task**

修正 M1～M3 並補上對應測試後，可依 `review-evidence.md`「增量覆審」處理。
