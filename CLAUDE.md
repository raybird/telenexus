# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

TeleNexus is a local AI assistant gateway that bridges Telegram to Opencode CLI agent. It provides scheduling, memory management, observability, and a dual-service runner architecture. The project uses TypeScript (ESM) with strict mode, SQLite for persistence, and Docker Compose for deployment.

## Common Commands

```bash
# Development — default is in Docker: same toolchain as the release image, hot reload
npm run docker:dev       # Start telenexus + agent-runner + memoria from the dev stage (tsx watch on mounted src/)
npm run dev              # Host alternative: main TeleNexus service (tsx watch) — runs sync-skills.mjs first
npm run dev:runner       # Host alternative: agent-runner service (tsx watch)
npm run build            # TypeScript compile + copy web assets
npm run lint             # ESLint on src/**/*.ts
npm run format           # Prettier on src/**/*.ts and *.md
npm run test             # Run all tests via `tsx --test tests/**/*.test.ts`

# Run a single test (tests may live in nested dirs under tests/)
npx tsx --test tests/memory-manager.test.ts

# Docker (production image built from source)
npm run docker:up:build     # Build and start both services
npm run docker:up:meta      # Build with git metadata and force recreate
npm run docker:up:nocache   # Full no-cache rebuild + force recreate
docker compose ps           # Check service status
docker compose logs -f telenexus  # Follow logs

# End-user install / upgrade (GHCR prebuilt images, see docs/installation.md)
bash scripts/install.sh --dry-run            # Preview install of latest release
bash scripts/install.sh --upgrade            # Upgrade deployment in current dir
npm run test:installer                       # Static checks for install.sh

# Linux desktop control app (issues 0035, 0036; host-side, needs GTK 4 + libadwaita, use the system Python)
bash desktop/install.sh [deployment dir]     # Install the icon; --remove to uninstall (run from a deployment, not this checkout)
bash scripts/install-desktop.sh [deployment dir]  # What the release's one-line installer runs: finds the deployment, installs the latest release
xvfb-run -a dbus-run-session -- /usr/bin/python3 -B -m unittest discover -s tests/desktop -p test_window.py   # Drive the real window against a fake docker
/usr/bin/python3 -B tests/desktop/real_docker.py <old tag> <new tag> ~/.cache   # Upgrade, fail and restore in an isolated Compose project

# Memory tooling (require `npm run build` first — these run dist/*)
npm run memory:health              # Memory health report
npm run memory:cli -- search "..." # Search / forget / inspect memory
npm run memory:seed-sar-anchors    # Seed SAR retrieval anchors
npm run memoria:migrate-legacy-scope -- --db <sessions.db>  # Move pre-2026-08-14 project:TeleNexus Memoria sessions to user:/scheduler: (preview; --write applies; deployment steps: docs/installation.md)

# Model availability probing (no build needed — plain .mjs, ships in the image)
npm run models:probe             # Probe the model in effect: data/ai-config.override.yaml (/set_model) over ai-config.yaml, same merge as config-loader
npm run models:probe:all         # Probe every chat model `opencode models` lists, 2 rounds each
npm run models:probe -- --models a,b --rounds 3   # Probe specific models
docker compose exec agent-runner node scripts/probe-models.mjs --all  # From a release deployment

# Skill harvesting (host-side, run inside this git checkout; issue 0025)
npm run skills:harvest                                   # List skills in workspace/.opencode/skills: new / modified builtin (with diff) / skipped (reason)
npm run skills:harvest -- --from ~/Documents/RunTelenexus/workspace   # Scan a deployment's workspace; baseline stays this repo's skills/ + git history
npm run skills:harvest -- --promote <name> [--force]     # Copy into skills/ (no commit; --force overwrites a same-name skill)

# Reports & release
npm run report:compare           # Execution-comparison report
npm run report:compare:24h       # Last 24h window
npm run release:patch|minor|major  # Bump version + release workflow
```

> `npm run dev`, `start`, and `dev:runner` all auto-run `scripts/sync-skills.mjs` before launching, which links each built-in skill into the workspace (see `skills/` under Configuration).

> `npm run docker:dev` layers `docker-compose.dev.yml` over `docker-compose.yml`: the `dev` stage of the Dockerfile, `src/` mounted read-only, `node_modules` inside the image (rerun it after changing dependencies — it passes `--build`). The dev container runs from source and has no compiled `/app/dist`, so the bot's built-in scheduler and memory skills (`telenexus-memory` / `telenexus-scheduler` run `dist/tools/*.js`) fail there; exercise those against the production image. Dev-only compose settings belong in `docker-compose.dev.yml`; `docker-compose.yml` must stay identical to `docker-compose.release.yml` apart from `build:`/`image:`. In the Dockerfile the production stage stays last, because `release.yml` and `docker-compose.yml` build without a target.

> When another deployment runs on the same host, the dev `.env` needs a different bot's `TELEGRAM_TOKEN` and a different `WEB_PORT` (e.g. `3031`). Two pollers on one token make Telegram answer 409 and neither receives messages.

## Architecture

### Dual-Service Model

The system runs two Docker services that share volumes (`data/`, `workspace/`, `ai-config.yaml`, `skills/`):

- **telenexus** (`src/main.ts`): Orchestrator service — handles Telegram ingress, command routing, scheduling, memory, Web Console, and dispatches AI tasks either locally or to the runner.
- **agent-runner** (`src/runner.ts`): Standalone HTTP service (port 8787) that executes Opencode CLI commands. Provides `/run`, `/health`, and `/stats` endpoints.

A third service, **tunnel-manager** (`src/tunnel-manager.ts`, same image, issue 0030), starts and stops a cloudflared Quick Tunnel on demand for the `/panel` model panel. It reads no `.env`, mounts no `data/`, publishes no ports, and shares only the `tunnel_key` volume with telenexus (read-only there; agent-runner does not mount it). Like telenexus and agent-runner it gets `KILL` in its cap set: the root-run init cannot forward SIGTERM to the non-root main process without it (issue 0031). telenexus also needs the `exec` at the end of the `start` script, because the image runs `npm start` and dash does not pass the signal on to node.

Chat traffic routing is controlled by `CHAT_USE_RUNNER_PERCENT` (0-100) with per-user whitelisting. The runner has a circuit breaker pattern (`RUNNER_FAILURE_THRESHOLD` / `RUNNER_COOLDOWN_MS`) with automatic local fallback.

### Message Flow

1. `TelegramConnector` receives message → converts to `UnifiedMessage`
2. `CommandRouter` checks for built-in commands (`/start`, `/reset`, `/new`, `/add_schedule`, `/model`, `/models`, `/set_model`, etc.) or passthrough commands (`/compress`, `/compact`, `/clear` — forwarded to CLI)
3. Non-command messages enter `createMessagePipeline()` which: builds prompt with memory context, routes to appropriate agent (local vs runner), manages thinking-placeholder UX, handles `[[SEND_FILE:]]` directives, and triggers optional summary follow-ups
4. `DynamicAIAgent` reads `ai-config.yaml` at each call and delegates to `OpencodeAgent`
5. Responses are stored in `MemoryManager` (SQLite) and optionally synced to Memoria

### Key Modules

| Path                                         | Responsibility                                                                                                                                                                                                          |
| -------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `src/core/agent.ts`                          | `AIAgent` interface, `DynamicAIAgent` proxy with runner support and circuit breaker                                                                                                                                     |
| `src/core/config-loader.ts`                  | Unified AI config reader — merges `ai-config.yaml` + `data/ai-config.override.yaml`; single source of truth for both services                                                                                           |
| `src/core/message-pipeline.ts`               | Main chat pipeline: prompt assembly, execution queue, file directives, image attachment bundling                                                                                                                        |
| `src/core/command-router.ts`                 | Slash command registry with passthrough whitelist from `ai-config.yaml`                                                                                                                                                 |
| `src/core/scheduler.ts`                      | Cron-based scheduling with silence-timer reflection system. Runs tasks via `chatStructured()` and sends every result through `sendFoldedReply()` (MarkdownV2, header line `🕐 [排程: 名稱]`); retry checks and memory use the full text |
| `src/core/memory.ts`                         | `MemoryManager` — SQLite-backed chat history, schedules, and full-text search                                                                                                                                           |
| `src/core/execution-queue.ts`                | Per-user priority queue (high/normal/low) ensuring serial execution per user                                                                                                                                            |
| `src/core/memoria-recall-query.ts`           | Recall criterion (issue 0019): strips question/function words before `/v1/recall`; injects only when confidence ≥ `MEMORIA_RECALL_MIN_CONFIDENCE` and the top snippet has ≥2 non-digit query tokens                     |
| `src/core/memoria-sync.ts`                   | Background sync bridge — POSTs each turn to the Memoria HTTP service (`/v1/remember` at `MEMORIA_ENDPOINT`); hook-queue retained as offline retry buffer. No local CLI spawn.                                           |
| `src/prompt/memoria-capability.ts`           | Memory-intent reporting across full, compact and minimal chat modes; only explicit preferences, adopted decisions and verified techniques qualify. |
| `src/core/memory-intent.ts`                  | `[[MEMORY_INTENT:` is reserved: `parseMemoryIntent()` removes it anywhere in the final text and takes the intent only from the trailing block, because a mid-text block may be a quoted example. Text it cannot identify as a marker stays: exposing a marker beats silently losing the reply. `createVisibleEventFilter()` filters events in the pipeline's `eventHandler`, the one place every stream consumer shares. |
| `docker/memoria-entrypoint.mjs`, `docker/memoria-vector-ingest.mjs` | Local semantic indexing, on by default: independent cursor, resumable batch transactions, single-thread inference and pauses under the container's 0.5 CPU quota. Indexes chat memories only: `scheduler:` sessions, their memory nodes and decisions are never embedded, because chat recall only queries `user:` (they were 98% of the store). No DiskANN index: it took ~82 KB per row and its top 15 matched an exact scan only 88% of the time. The first pass after start drops an old index and scheduler rows, then `VACUUM`s. |
| `docker/memoria-vector-recall.mjs` | Answers Memoria's vector queries (`MEMORIA_VECTOR_RECALL_CMD`). Empty without loading the model until the first full index finishes, or when disabled; then exact-scans for the 100 nearest and drops cosine distance above `MEMORIA_VECTOR_MAX_DISTANCE`. Memoria's vector rows carry no confidence, so `memoria-recall.ts` cannot filter them. Uses one ONNX thread: the default pool follows the host's cores and took 7.2s per query at 0.5 CPU against 2.9s. |
| `src/core/opencode.ts`                       | Wraps `opencode run` subprocess calls; fail-fast on upstream 429 via stderr abort pattern; turns upstream `error` events into `upstream-error` failures                                                                 |
| `src/core/opencode-event-parser.ts`          | Shared Opencode JSON event schema — `interpretEvent()` used by both stream and non-stream paths; `findUpstreamError()` shared with the model health probe                                                               |
| `src/core/cli-agent-base.ts`                 | Base class for CLI agents: stream lifecycle, heartbeat, smart empty-output classification (`no_events` / `tool_only` / `text_filtered_out`)                                                                             |
| `src/services/event-bus.ts`                  | `emitEvent(type, payload)` — append-only NDJSON to `workspace/context/events.jsonl`; daily rotate + 7-day purge; in-process pub/sub hooks                                                                               |
| `src/services/event-projector.ts`            | Subscribes to event-bus; triggers immediate context snapshot refresh on key lifecycle events                                                                                                                            |
| `src/services/error-alerter.ts`              | Sliding-window error alerter; pushes Telegram message to `ALLOWED_USER_ID` when a scope crosses threshold                                                                                                               |
| `src/services/issue-store.ts`                | Persists `recordRuntimeIssue` events to SQLite `runtime_issues` table (7-day retention)                                                                                                                                 |
| `src/services/recall-metrics-store.ts`       | Persists each chat Memoria recall outcome to SQLite `memoria_recall_events` (30-day retention, no query/snippet/user id); summarized per app version in `memoria-status.md`                                             |
| `src/telegram/render/markdown-v2.ts`         | MarkdownV2 渲染（remark-parse AST→MarkdownV2 entities）；用於 streamer finalize 與 pinned message。不丟內容（issue 0027）：子清單每層縮 2 空白、符號 `•`/`◦`/`▪`，編號保留起始號碼；`#`/`##` 粗體加底線、其餘標題粗體；不認得的節點以原文跳脫輸出，只有 think 標籤不輸出；巢狀引言攤平成一層，引言裡的程式碼轉成純文字。不載入 GFM：單個 `~` 會被當刪除線 |
| `src/telegram/render/folded-reply.ts`        | issue 0028：`buildFoldedMessages()`，聊天與排程共用的「結論在前、過程摺疊」版面（`**>過程`…`||`，寫法經 Bot API 實測）。過程的每則訊息都附原文純文字，`sendChunkRaw()` 遇 parse error 改送它：直接重送已渲染的 MarkdownV2 會露出 `**>`、`||`。過程只在回合結果帶 `replyParts`（`src/core/reply-parts.ts`：以 tool-calls 結束的 step 為過程、最後一個 step 為結論）時出現；每段都要出現在清洗後的全文裡才分段，否則照舊送全文 |
| `src/services/chat-session-store.ts`         | 每位使用者的聊天 session 綁定（`data/chat-session-state.json`）；聊天一律以 `-s <綁定 id>` 接續，`-c` 會接進排程或探針的 session                                                                                        |
| `src/services/opencode-session-retention.ts` | 每小時刪除 TeleNexus 目錄下超過保留期（預設 30 天）的 opencode session，保留綁定中的聊天 session，可回收空間達兩成且全庫閒置 5 分鐘時 `VACUUM` 並截斷 WAL；runner 一律執行，telenexus 只在沒有 `RUNNER_ENDPOINT` 時執行 |
| `src/core/model-config.ts`                   | issue 0030：`/model`、`/models`、`/set_model`、`/reset_model` 與模型面板共用的設定服務。有效模型與來源取自 `describeAiConfigModel()`（`loadAiConfig()` 同一套合併規則）；套用只接受 `isModelId()` 格式，面板另要求在 `opencode models` 清單內；override 以暫存檔加 rename 寫入 |
| `src/web/panel-server.ts`                    | issue 0030：面板專用 HTTP 伺服器（容器內 3040），Quick Tunnel 只接這裡，它就是整個公開面：`/panel/health`、`/panel/` 靜態頁（`src/web/panel-public/`，嚴格 CSP）、`/panel-api/login` 與需要 Bearer 憑證的 `state`／`models`／`apply`／`reset`，其餘 404。授權只看憑證，不看來源 IP、`WEB_AUTH_TOKEN` 或 `WEB_TRUST_PRIVATE_NETWORK`；憑證不接受網址參數 |
| `src/web/panel-auth.ts`                      | issue 0030：驗 Mini App `initData`（`WebAppData` HMAC、10 分鐘有效、未來 60 秒容忍、只接受 `ALLOWED_USER_ID`），換發只存在記憶體的憑證，網址換代或入口關閉時全部作廢 |
| `src/services/panel-controller.ts`           | issue 0030：`/panel` 的生命週期。Tunnel 就緒且外部健康檢查通過才設選單按鈕；選單設定失敗就停 Tunnel；Tunnel 狀態輪詢連續失敗兩次、換代、30 分鐘沒有驗證過的請求（寫入中不算）或 `/panel_close` 時關閉；啟動時 `boot()` 停掉殘留 Tunnel、還原選單，不記 runtime issue |
| `src/tunnel/*`、`src/tunnel-manager.ts`      | issue 0030：tunnel-manager 服務。`tunnel-manager.ts` 管 cloudflared 子程序與狀態機（`generation` 在進出就緒時遞增），`tunnel-api.ts` 是以 `x-tunnel-key` 認證的內部 API（金鑰每次啟動重產），`tunnel-client.ts` 是 telenexus 端的客戶端 |
| `src/services/interaction-guard.ts`          | 多步驟互動的 per-user in-memory state；`CommandRouter` 在 dispatch 前 consult，`/abort` 自動 clear                                                                                                                      |
| `src/services/pinned-status-manager.ts`      | 維護釘選訊息（節流 5s）；`pinned-status.ts` 接事件與快照計時器，`Recent errors (24h)` 取自 `runtime_issues`；`PINNED_STATUS_ENABLED=false` 可停用                                                                       |
| `src/connectors/telegram.ts`                 | Telegraf-based connector implementing `Connector` interface                                                                                                                                                             |
| `src/web/server.ts`                          | Built-in Web Console (HTTP, default port 3030; Compose publishes it on `WEB_PUBLISH_ADDR`, default `127.0.0.1`). Vanilla JS frontend in `src/web/public/`, no build step |
| `src/web/request-guard.ts`                   | issue 0034：`/api/*` 的存取檢查。有效 token 直接放行；否則內網信任只看 socket 來源、帶代理轉送標頭就不算內網，再核對主機名稱（localhost、IP、`WEB_ALLOWED_HOSTS`）與請求出處。新增 `/api/*` 路由不必自己檢查，但要放在這道檢查之後 |
| `src/services/activity-server.ts`            | issue 0035：容器內 `127.0.0.1:3041/activity` 只回報執行中與排隊中的工作數，桌面控制程式在停止或升級前以 `docker compose exec` 讀取；和 Web Console 分開，`WEB_ENABLED=false` 時也有 |
| `desktop/`                                   | issue 0035～0037：Linux 桌面控制程式，在主機上執行，隨 bundle 發布。操作核心只用 Python 標準函式庫（`deployment.py`、`upgrade.py`、`worker.py`、`installer.py` 等），只有 `app.py`、`overview.py`、`updates.py`、`log_view.py`、`settings.py`、`operation.py`、`theme.py`、`widgets.py` 可以用 GTK：`installer.py` 要在缺少 GTK 的電腦上說明該裝什麼。配色的數值來自 `src/web/public/app/styles.css`，改一邊要改另一邊（`test_window.py` 會比對）；顏色只寫在 `theme.py`。容器的輸出要經過 `Redactor` 才能顯示，而且先遮蔽再截斷。操作在獨立程序執行並持有檔案鎖，視窗只讀進度檔。安裝與更新桌面程式一律走 `installer.py`（不蓋掉較新的版本、替換時不能有打不開的瞬間）。不可執行 `down`、`rm`、`prune`。測試：`tests/desktop/`，以假的 `docker` 跟著 `npm test` 執行；視窗測試 `test_window.py` 與真實 Docker 測試 `real_docker.py` 手動執行 |
| `src/core/turn-control.ts`                   | issue 0034：呼叫端停止單一聊天回合（`raw.stopSignal`）與得知失敗原因（`raw.onTurnProblem`）。和 `/abort` 的 `executionQueue.cancel()` 不同：後者會清掉同一位使用者正在執行的排程。使用者停止不記 runtime issue |
| `src/types/index.ts`                         | Shared interfaces: `UnifiedMessage`, `Connector`, `UserProfile`                                                                                                                                                         |

### Configuration

2026-10-04：公開網頁閱讀先用 webfetch，JS 正文使用內建 `telenexus_browser`。2026-11-12（issue 0024）：兩者之間多了 `telenexus-moli-fetch`（`scripts/moli-fetch.sh`，呼叫映像內建的 Moli），Moli 結束碼非 0 或讀不到正文時才開 Chrome；`src/core/opencode.ts` 只合併工作 env；`scripts/browser-mcp-launcher.mjs` 管理各工作 MCP／Chrome／profile 收尾，容器 init 回收退出的孤兒。取消沿 HTTP 傳至 runner，使用者取消不觸發 local fallback。設定覆寫與安全限制見 `docs/configuration-reference.md`、`docs/runtime-boundary-and-security.md`。

- **`ai-config.yaml`**: Runtime AI provider selection (opencode), model override, passthrough command whitelist, chat prompt assembly config
- **`.env`**: Telegram token, allowed user ID, runner settings, web console settings, Memoria sync options, error alerter / schedule timeout knobs (`ERROR_ALERT_THRESHOLD`, `ERROR_ALERT_WINDOW_MS`, `ERROR_ALERT_COOLDOWN_MS`, `SCHEDULE_TASK_TIMEOUT_MS`)
- **`skills/`**: Built-in skills. Since issue 0032 `scripts/sync-skills.mjs` does not copy them: on startup it creates `workspace/.opencode/skills/{name} -> /app/skills/{name}` symlinks in the first `OPENCODE_SKILLS_DIRS` target only, moves real copies identical to a shipped version into `retired-skills/{name}-{id}` (every target), and keeps customized copies with a warning. It also generates `workspace/context/skills-summary.md` (one-line-per-skill index injected into full prompts). Shipped versions come from `scripts/builtin-skill-manifests/`: after changing anything under `skills/`, commit, then run `node scripts/build-skill-manifests.mjs` and commit its output (`tests/skill-builtin-links.test.ts` fails until you do). The version ids are commit SHAs, so a squash or rebase merge needs the script rerun on the target branch. `skills/package.json` makes skill `.js` files CommonJS: the symlinks resolve to `/app/skills`, whose nearest `package.json` would otherwise be `/app/package.json` (`type: module`). Skills call the CLIs through `telenexus-memory` / `telenexus-scheduler` (`scripts/telenexus-*.sh`, on PATH in the image), never `dist/tools` paths, because the bot's cwd is `/app/workspace`.
- **`bot/AGENTS.md`**: The bot's own guide, mounted as `/app/workspace/AGENTS.md` and shipped in the bundle. The root `AGENTS.md` is for coding agents only.

### Prompt Modes

`src/core/prompt-build.ts` selects one of four modes per turn (rather than always sending full context):

- **full** — periodic full prompt + memory context injection; also injects live system summary (active schedules, recent error count, memory size) and skills index into the prompt so Opencode sees them without needing to read files
- **compact** — lightweight follow-up prompt; memory context only injected when the message clearly needs prior rules/decisions/settings
- **minimal** — short follow-ups; adds only the memory-intent hint and the web-reading order to the user message
- **passthrough** — slash command forwarded verbatim to the underlying CLI, no TeleNexus wrapping

full, compact and minimal all carry a 【網頁讀取】 block (webfetch → `telenexus-moli-fetch` → `telenexus_browser`, stop at the first layer that returns the body). The model often answers without loading the `web-reading` skill (9 of 20 turns in issue 0024's real-model runs), and without the block those turns never used Moli. Scheduled-task prompts do not carry it.

Long-term context comes from two sources: the SQLite memory store (with SAR — Summary-Aware Retrieval) and the optional Memoria HTTP service (installed via npm `@raybird.chen/memoria`, data in the `memoria_data` volume; recall + sync both over `MEMORIA_ENDPOINT`).

### Observability

Context snapshots are auto-written to `workspace/context/` as markdown — `runtime-status`, `provider-status`, `scheduler-status`, `error-summary`, `memory-status`, `memoria-status`, `prompt-session-status`, `memory-intent-status`, `runner-status`, plus `runner-audit.log`. Refresh interval is `CONTEXT_REFRESH_MS` (default 60s), but key lifecycle events also trigger an immediate refresh via `event-projector`. The Web Console `#/status` page reads these files directly — they are the canonical system-state view, not `src/`.

**Event stream** — `emitEvent(type, payload)` (`src/services/event-bus.ts`) appends NDJSON to `workspace/context/events.jsonl`. Events are rotated daily and retained for 7 days. `tail -f workspace/context/events.jsonl` shows live lifecycle: `request_start → opencode_start → opencode_done → request_done`. Covered emit points:

- `message-pipeline.ts`: `request_start` / `request_done` / `request_error`
- `opencode.ts`: `opencode_start` / `opencode_done`
- `scheduler.ts`: `schedule_fire` / `schedule_done` / `schedule_fail`
- `runner.ts`: `runner_request_start` / `runner_request_done` / `runner_request_error`
- `errors.ts` (via `recordRuntimeIssue`): `runtime_issue`

**Error pipeline** — `recordRuntimeIssue(scope, err)` fans out to four subscribers:

1. **In-memory** `recentIssues[]` (20-entry buffer, 60s dedupe) — rendered into `error-summary.md`
2. **`IssueStore`** (`src/services/issue-store.ts`) — persists to SQLite `runtime_issues` table; 7-day retention; surfaced as `Past 24h by Scope (persisted)` and `Rate-limit Issues (24h)` in `error-summary.md`
3. **`ErrorAlerter`** (`src/services/error-alerter.ts`) — sliding-window counter per scope; pushes Telegram alert to `ALLOWED_USER_ID` when ≥`ERROR_ALERT_THRESHOLD` events in `ERROR_ALERT_WINDOW_MS`; respects `ERROR_ALERT_COOLDOWN_MS` between alerts
4. **`EventBus`** (`src/services/event-bus.ts`) — emits `runtime_issue` to `events.jsonl` and in-process subscribers

When adding new error handling, always emit `recordRuntimeIssue('<subsystem>:<reason>', err)` rather than only `console.error`, so it lands in all four observability surfaces.

**Empty output handling** — `cli-agent-base.ts` classifies empty stream output into three cases instead of blindly re-running:

- `no_events`: no JSON parsed at all → returns "Opencode 沒有任何輸出，請重試。"
- `tool_only`: tool calls ran but no text reply → sends follow-up in same session
- `text_filtered_out`: text was stripped by `cleanOutput` → returns warning, raw content in verbose log

All three cases emit `recordRuntimeIssue('${provider}:empty-output:${reason}', ...)` for tracking. A turn whose stdout carries an upstream `error` event never reaches this classification — see the next paragraph. The classification runs only after every stdout batch has been processed: batches are handled in arrival order on one promise chain and the `close` handler awaits it, because `onEvent` callbacks (Telegram edits) are slow and a `close` that does not wait sees a turn with its last lines missing. That wait must never be what keeps a turn alive: the stream timeout and the user's abort both release it, and abort / timeout / rate-limit results skip it altogether (their text is fixed). A callback that throws fails the turn whether it throws before or during the wait.

**Upstream error events** — when upstream rejects a request (410, 426, 401, …) opencode prints a single `{"type":"error","error":{"name":"APIError","data":{"statusCode":…}}}` event and no text. `interpretEvent()` surfaces it as `upstreamError`, and both the stream and non-stream paths turn it into `failure: { kind: 'upstream-error', statusCode }` via `CliAgentBase.buildUpstreamErrorResult()`: the user sees the status code, `runner-audit.log` records `ok:false`, and a `${provider}:upstream-error:${statusCode}` runtime issue is recorded. On the non-stream path `opencode_done` also carries `upstreamError: true`, so `isRealSuccessEvent()` does not let the turn exempt the next health probe (the stream path never emits `opencode_done`, so it has nothing to feed the exemption with). The rule is "an error event means the turn failed" regardless of which status code it is — enumerating codes is what let 410 (2026-09-08) and 426 (2026-09-17) pass as success. `classifyUpstreamStatus()` in `src/core/rate-limit.ts` only chooses the wording. The exit code is not part of the judgement: opencode 1.15 exits 0 on an upstream error, 1.18 exits 1, the event is the same. An `error` event may lack `statusCode` (`UnknownError` for a nonexistent model); it is still a failure.

**Degraded results** — timeouts, upstream rate limits and upstream errors are converted into friendly text and resolve _normally_, so to a caller they look identical to success. `AgentStructuredResult.failure` (`{ kind: 'timeout' | 'rate-limit' | 'upstream-error' }`) is the only thing distinguishing them; `deriveRunOutcome()` (`src/core/run-outcome.ts`) turns it into the `ok` flag the runner writes to `runner-audit.log` and `runner-status.md`. It deliberately does **not** feed `DynamicAIAgent`'s circuit breaker — that breaker means "the runner is broken, run locally instead", but an upstream 429 hits local execution just as hard.

**Upstream 429 fail-fast** — opencode writes upstream errors only to `~/.local/share/opencode/log/*.log`; with `--format json` nothing reaches stdout or stderr while it is stuck. Every opencode invocation therefore passes `--print-logs --log-level ERROR`, which is what makes `abortOnStderr` able to see a 429 at all (~1s instead of burning the full `OPENCODE_TASK_TIMEOUT_MS`). The matcher lives in `src/core/rate-limit.ts` (`UPSTREAM_RATE_LIMIT_PATTERN`) and is shared by the stream and non-stream paths. It has two generations of branches. Older opencode (verified on 1.15.10) echoed the whole request body in `--print-logs`, so those branches only accept structured fields (`"statusCode":429`) — a loose `\b429\b` would abort healthy runs whose market data happens to contain "429". In opencode 1.18 (verified on 1.18.0, 1.18.17 and 1.18.34) the log is logfmt with **no status code and no request body**; while opencode retries, stdout stays empty, so the only live signal is `message="stream error" … small=false … error.error="AI_APICallError: <upstream message>"`. That branch matches rate-limit wording inside the `error.error` field of the main agent's line (`small=true` is the title agent on a different model). Upstream wording outside the list is not caught: the turn backs off until `OPENCODE_TASK_TIMEOUT_MS` and is recorded as a timeout. The free-tier quota running out (`Free usage limit reached`, issue 0023) is in the list as `usage limit reached`; `UPSTREAM_QUOTA_EXHAUSTED_PATTERN` / `isUpstreamQuotaExhausted()` then pick a separate reply (the quota is shared by the whole account, so other free models are blocked too — no "try later" and no HTTP 429 wording) and the runtime issue scope `opencode:quota-exhausted` instead of `opencode:rate-limit`. `failure.kind` stays `rate-limit`. `scripts/probe-models.mjs` keeps an intentional copy of that regex — it must run in a release image with no source and no build, so it cannot import the TypeScript; change both together (`tests/probe-models-script.test.ts` compares the two source strings; the same holds for its `QUOTA_EXHAUSTED_PATTERN` copy).

**Model health check** — `defaultProbe` (`src/services/model-health-check.ts`) runs with `--format json --print-logs`. An upstream `error` event with a status code makes the probe unhealthy whatever the code is: 429 alerts as `rate-limited`, 410 as model-invalid, 426 as `client-outdated` (the alert says to upgrade opencode, not to switch models), anything else as `upstream-error`; the status code is part of the failure signature, so a change of code alerts immediately. The free-tier quota running out is checked before everything else: the probe kills opencode as soon as stderr shows it (stdout has no event, and opencode would only keep retrying until the timeout, which reports `unknown`) and alerts as `quota-exhausted`, with the upstream sentence as the message so every later probe has the same signature; `npm run models:probe` likewise ends that round and shows `⛔ 額度用完`. A generic 429 is not aborted early. A run that exits 0 is still reported as `rate-limited` when it needed `RATE_LIMIT_DEGRADED_THRESHOLD` or more retries. Exit code alone is not health: a model that needs five 429 retries to answer "Reply with exactly: OK" will hit the timeout on a real scheduled task. After the probe ends it deletes the session it created (`opencode session delete`), so hourly probes do not pile up in `opencode.db`; when stdout has no event (timeout, quota exhausted) it cannot find the session id and leaves the session to retention (issue 0023 TBD-2). Use `npm run models:probe` to evaluate replacements — never a bare `ping`, since 429 is metered on token volume and a minimal prompt can pass on a model that fails under a full prompt + tool definitions.

**opencode pin** — the `Dockerfile` pins `opencode-ai` so images are reproducible, but upstream raises the minimum client version for the free tier on its own schedule (HTTP 426), which turns a pin into a timed failure. Bumping the pin is routine maintenance, not an incident response. Before bumping, run `bash scripts/check-opencode-skill-loading.sh <new image>` (built-in skills depend on symlinked project skills loading, dangling links being ignored, and project skills shadowing global ones) and re-capture the samples in `tests/fixtures/opencode/` with the new version (method: `docs/issues/issue-0008/evidence/step1-compat-probe.md`) — between 1.15.10 and 1.18.34 the event schema stayed compatible, but the exit code on upstream errors and the `--print-logs` format both changed, and either one silently breaks a judgement that depends on it.

### Further Reading

- `ARCHITECTURE.md` — fuller module map and data-flow diagrams
- `docs/configuration-reference.md` — config & runner/session details
- `docs/web-console-reference.md` — Web Console API & views
- `docs/summary-aware-retrieval-plan.md` — memory / SAR design
- `docs/runtime-boundary-and-security.md` — runtime boundary notes
- `bot/AGENTS.md` — the bot's own soul/style principles (Traditional Chinese), mounted as the bot workspace's `AGENTS.md`; the root `AGENTS.md` is for coding agents and its GitNexus block is rewritten by `gitnexus analyze`

## Code Conventions

- ESM modules (`"type": "module"` in package.json, `module: "nodenext"` in tsconfig)
- All imports must use `.js` extension (e.g., `import { Foo } from './foo.js'`)
- TypeScript strict mode with `noUncheckedIndexedAccess`, `exactOptionalPropertyTypes`, `noUnusedLocals`, `noUnusedParameters`
- Tests use Node.js built-in `node:test` and `node:assert/strict` — no external test framework
- Commit messages: imperative verb, focused on one topic (e.g., `add command router`, `fix scheduler reload`)
- Primary language for UI strings and comments: Traditional Chinese (Taiwan)

<!-- gitnexus:start -->

# GitNexus — Code Intelligence

This project is indexed by GitNexus as **telenexus** (6441 symbols, 10375 relationships, 300 execution flows). Use the GitNexus MCP tools to understand code, assess impact, and navigate safely.

> If any GitNexus tool warns the index is stale, run `npx gitnexus analyze` in terminal first.

## Always Do

- **MUST run impact analysis before editing any symbol.** Before modifying a function, class, or method, run `gitnexus_impact({target: "symbolName", direction: "upstream"})` and report the blast radius (direct callers, affected processes, risk level) to the user.
- **MUST run `gitnexus_detect_changes()` before committing** to verify your changes only affect expected symbols and execution flows.
- **MUST warn the user** if impact analysis returns HIGH or CRITICAL risk before proceeding with edits.
- When exploring unfamiliar code, use `gitnexus_query({query: "concept"})` to find execution flows instead of grepping. It returns process-grouped results ranked by relevance.
- When you need full context on a specific symbol — callers, callees, which execution flows it participates in — use `gitnexus_context({name: "symbolName"})`.

## Never Do

- NEVER edit a function, class, or method without first running `gitnexus_impact` on it.
- NEVER ignore HIGH or CRITICAL risk warnings from impact analysis.
- NEVER rename symbols with find-and-replace — use `gitnexus_rename` which understands the call graph.
- NEVER commit changes without running `gitnexus_detect_changes()` to check affected scope.

## Resources

| Resource                                   | Use for                                  |
| ------------------------------------------ | ---------------------------------------- |
| `gitnexus://repo/telenexus/context`        | Codebase overview, check index freshness |
| `gitnexus://repo/telenexus/clusters`       | All functional areas                     |
| `gitnexus://repo/telenexus/processes`      | All execution flows                      |
| `gitnexus://repo/telenexus/process/{name}` | Step-by-step execution trace             |

## CLI

| Task                                         | Read this skill file                                        |
| -------------------------------------------- | ----------------------------------------------------------- |
| Understand architecture / "How does X work?" | `.claude/skills/gitnexus/gitnexus-exploring/SKILL.md`       |
| Blast radius / "What breaks if I change X?"  | `.claude/skills/gitnexus/gitnexus-impact-analysis/SKILL.md` |
| Trace bugs / "Why is X failing?"             | `.claude/skills/gitnexus/gitnexus-debugging/SKILL.md`       |
| Rename / extract / split / refactor          | `.claude/skills/gitnexus/gitnexus-refactoring/SKILL.md`     |
| Tools, resources, schema reference           | `.claude/skills/gitnexus/gitnexus-guide/SKILL.md`           |
| Index, status, clean, wiki CLI commands      | `.claude/skills/gitnexus/gitnexus-cli/SKILL.md`             |

<!-- gitnexus:end -->
