import fs from 'fs';
import path from 'path';
import dotenv from 'dotenv';
import { TelegramConnector } from './connectors/telegram.js';
import { CommandRouter } from './core/command-router.js';
import { terminateAllChildren } from './core/process-runner.js';
import { executionQueue } from './core/execution-queue.js';
import { DynamicAIAgent } from './core/agent.js';
import { MemoryManager } from './core/memory.js';
import { MemoriaSyncBridge } from './core/memoria-sync.js';
import { createMessagePipeline } from './core/message-pipeline.js';
import { Scheduler } from './core/scheduler.js';
import { startWebServer } from './web/server.js';
import {
  isLoopbackAddress,
  parseAllowedHosts,
  resolvePublishAddress
} from './web/request-guard.js';
import { PanelSessions } from './web/panel-auth.js';
import { startActivityServer } from './services/activity-server.js';
import { startPanelServer, type PanelServerHandle } from './web/panel-server.js';
import { PanelController } from './services/panel-controller.js';
import { TunnelClient } from './tunnel/tunnel-client.js';
import { parseBool, parsePositiveInt, parseNumber } from './utils/env.js';
import {
  loadChatPromptConfig,
  validateAiConfig,
  loadProviderStatus,
  warnIfRetiredMemoryPolicyLines
} from './config/ai-config.js';
import { shouldSummarize, buildMemoryContextAsync, buildChatPrompt } from './prompt/builder.js';
import { buildMemoriaCapabilityHint } from './prompt/memoria-capability.js';
import { getMemoriaRecallClient } from './core/memoria-recall.js';
import { recordRuntimeIssue, getRecentIssues } from './utils/errors.js';
import { writeContextSnapshots, writeSchedulerHealth } from './services/context-snapshots.js';
import { resolveContextDir, resolveModelHealthStatePath } from './utils/paths.js';
import { startModelHealthCheck, isRealSuccessEvent } from './services/model-health-check.js';
import {
  createOpencodeRetentionDeps,
  loadRetentionConfig,
  shouldMainRunRetention,
  startOpencodeSessionRetention
} from './services/opencode-session-retention.js';
import { ChatSessionStore } from './services/chat-session-store.js';
import { loadAiConfig } from './core/config-loader.js';
import { warnIfMemoryBackfillConfigured } from './services/retired-memory-backfill.js';
import { startErrorAlerter } from './services/error-alerter.js';
import { startIssueStore } from './services/issue-store.js';
import { startRecallMetricsStore } from './services/recall-metrics-store.js';
import { readAppVersion } from './utils/app-version.js';
import { initEventProjector } from './services/event-projector.js';
import { PinnedStatusManager } from './services/pinned-status-manager.js';
import { countRecentErrors, startPinnedStatus } from './services/pinned-status.js';
import { addEventHook } from './services/event-bus.js';
import {
  shouldIncludeMemoryContext,
  type MemoriaRecallMeta,
  type PromptBuildOptions,
  type PromptBuildResult,
  type PromptMode
} from './core/prompt-build.js';
import type { UnifiedMessage } from './types/index.js';

// 載入環境變數
dotenv.config();

function getContextRefreshMs(): number {
  return parsePositiveInt(process.env.CONTEXT_REFRESH_MS, 60000);
}

function getChatRunnerPercent(): number {
  const raw = process.env.CHAT_USE_RUNNER_PERCENT?.trim();
  if (!raw) return 0;
  const parsed = Number.parseInt(raw, 10);
  if (!Number.isFinite(parsed)) return 0;
  return Math.min(100, Math.max(0, parsed));
}

function getRunnerFailureThreshold(): number {
  return parsePositiveInt(process.env.RUNNER_FAILURE_THRESHOLD, 3);
}

function getRunnerCooldownMs(): number {
  const raw = process.env.RUNNER_COOLDOWN_MS?.trim();
  if (!raw) return 60000;
  const parsed = Number.parseInt(raw, 10);
  if (!Number.isFinite(parsed) || parsed < 1000) return 60000;
  return parsed;
}

function getRunnerRequestTimeoutMs(): number {
  const raw = process.env.RUNNER_REQUEST_TIMEOUT_MS?.trim();
  if (!raw) return 1900000;
  const parsed = Number.parseInt(raw, 10);
  if (!Number.isFinite(parsed) || parsed < 10000) return 1900000;
  return parsed;
}

function getWebEnabled(): boolean {
  return parseBool(process.env.WEB_ENABLED, true);
}

function getWebBindHost(): string {
  return process.env.WEB_BIND?.trim() || '127.0.0.1';
}

function getWebPort(): number {
  return parsePositiveInt(process.env.WEB_PORT, 3030);
}

// issue 0030：模型面板專用連接埠。Compose 只在 Docker 內網開放（不列入 ports:），由 Quick Tunnel 對外。
function getPanelEnabled(): boolean {
  return parseBool(process.env.PANEL_ENABLED, true);
}

function getPanelBindHost(): string {
  return process.env.PANEL_BIND?.trim() || '127.0.0.1';
}

function getPanelPort(): number {
  return parsePositiveInt(process.env.PANEL_PORT, 3040);
}

function getWebTrustPrivateNetwork(): boolean {
  return parseBool(process.env.WEB_TRUST_PRIVATE_NETWORK, false);
}

function getWebAlertErrorThreshold(): number {
  const raw = process.env.WEB_ALERT_ERROR_THRESHOLD?.trim();
  if (!raw) return 1;
  const parsed = Number.parseInt(raw, 10);
  if (!Number.isFinite(parsed) || parsed < 0) return 1;
  return parsed;
}

function getWebAlertRunnerSuccessWarnThreshold(): number {
  const value = parseNumber(process.env.WEB_ALERT_RUNNER_SUCCESS_WARN_THRESHOLD, 80);
  return Math.min(100, Math.max(0, value));
}

function getChatRunnerOnlyUsers(defaultUserId?: string): Set<string> {
  const raw = process.env.CHAT_USE_RUNNER_ONLY_USERS?.trim();
  if (!raw) {
    return defaultUserId ? new Set<string>([defaultUserId]) : new Set<string>();
  }
  return new Set(
    raw
      .split(',')
      .map((item) => item.trim())
      .filter((item) => item.length > 0)
  );
}

async function bootstrap() {
  console.log('🚀 Starting TeleNexus (YOLO Agent + Stream UX)...');

  const TELEGRAM_TOKEN = process.env.TELEGRAM_TOKEN;
  const ALLOWED_USER_ID = process.env.ALLOWED_USER_ID;

  if (!TELEGRAM_TOKEN || !ALLOWED_USER_ID) {
    console.error('❌ Missing environment variables.');
    process.exit(1);
  }

  validateAiConfig();

  // 初始化元件
  const telegram = new TelegramConnector(TELEGRAM_TOKEN, [ALLOWED_USER_ID]);
  const userAgent = new DynamicAIAgent();
  const runnerEndpoint = process.env.RUNNER_ENDPOINT?.trim();
  const runnerToken = process.env.RUNNER_SHARED_SECRET?.trim();

  if (runnerEndpoint && !runnerToken) {
    console.warn(
      '[Security] RUNNER_ENDPOINT 已設定但 RUNNER_SHARED_SECRET 為空,Runner 通訊未受保護。'
    );
  }
  const runnerFailureThreshold = getRunnerFailureThreshold();
  const runnerCooldownMs = getRunnerCooldownMs();
  const runnerRequestTimeoutMs = getRunnerRequestTimeoutMs();
  const useRunnerForSchedule =
    process.env.SCHEDULE_USE_RUNNER === 'true' && Boolean(runnerEndpoint);
  const chatRunnerPercent = getChatRunnerPercent();
  const chatRunnerOnlyUsers = getChatRunnerOnlyUsers(ALLOWED_USER_ID);
  const useRunnerForChat = chatRunnerPercent > 0 && Boolean(runnerEndpoint);
  const runnerOptions = runnerEndpoint
    ? {
        runnerEndpoint,
        ...(runnerToken ? { runnerToken } : {}),
        runnerFailureThreshold,
        runnerCooldownMs,
        runnerTimeoutMs: runnerRequestTimeoutMs,
        preferRunner: true,
        fallbackToLocal: true
      }
    : undefined;
  const schedulerAgent = useRunnerForSchedule
    ? new DynamicAIAgent('ai-config.yaml', runnerOptions)
    : userAgent;
  const chatRunnerAgent = useRunnerForChat
    ? new DynamicAIAgent('ai-config.yaml', runnerOptions)
    : userAgent;
  console.log(
    `[System] Scheduler execution mode: ${useRunnerForSchedule ? `runner (${runnerEndpoint})` : 'local'}`
  );
  console.log(
    `[System] Chat runner canary: ${useRunnerForChat ? `${chatRunnerPercent}% via ${runnerEndpoint}` : 'disabled'}`
  );
  if (chatRunnerOnlyUsers.size > 0) {
    console.log(`[System] Chat runner whitelist: ${Array.from(chatRunnerOnlyUsers).join(', ')}`);
  }
  const memory = new MemoryManager();
  let memoriaSync: MemoriaSyncBridge;
  const writeContextSnapshotsFn = () => {
    writeContextSnapshots(memory, { memoriaStatus: memoriaSync.getStatus() });
  };
  memoriaSync = new MemoriaSyncBridge({
    onStatusChange: () => {
      writeContextSnapshotsFn();
    }
  });
  const enqueueMemoriaSyncFn = (turn: Parameters<typeof memoriaSync.enqueueTurn>[0]) => {
    memoriaSync.enqueueTurn(turn);
  };
  const scheduler = new Scheduler(memory, schedulerAgent, telegram, enqueueMemoriaSyncFn);
  startIssueStore(memory);
  startRecallMetricsStore(memory, { appVersion: readAppVersion() });
  startErrorAlerter({ connector: telegram, adminUserId: ALLOWED_USER_ID });
  initEventProjector(writeContextSnapshotsFn);
  const commandRouter = new CommandRouter();
  let contextRefreshTimer: NodeJS.Timeout | null = null;
  let modelHealthCheck: { stop: () => void } | null = null;
  let opencodeRetention: { stop: () => void } | null = null;
  const webEnabled = getWebEnabled();
  const webHost = getWebBindHost();
  const webPort = getWebPort();
  const webAuthToken = process.env.WEB_AUTH_TOKEN?.trim();

  const webPublishAddr = resolvePublishAddress(process.env, webHost);
  const webExposedWithoutToken = webEnabled && !webAuthToken && !isLoopbackAddress(webPublishAddr);

  if (webExposedWithoutToken) {
    console.warn(
      `[Security] Web Console 對其他裝置開放（${webPublishAddr}），但沒有設定 token，連得到的人都能操作。` +
        '請在 .env 設定 WEB_AUTH_TOKEN，或把 WEB_PUBLISH_ADDR 改回 127.0.0.1，再重建服務。'
    );
  }
  const webUserId = process.env.WEB_USER_ID?.trim() || ALLOWED_USER_ID;
  const webTrustPrivateNetwork = getWebTrustPrivateNetwork();
  const webAlertErrorThreshold = getWebAlertErrorThreshold();
  const webAlertRunnerSuccessWarnThreshold = getWebAlertRunnerSuccessWarnThreshold();

  const memoriaRecallClient = getMemoriaRecallClient();

  const buildPromptFn = async (
    userMessage: string,
    userId: string,
    mode: PromptMode = 'full',
    buildOptions: PromptBuildOptions = {}
  ): Promise<PromptBuildResult> => {
    const promptConfig = loadChatPromptConfig();
    let memoriaRecallMeta: MemoriaRecallMeta | undefined;
    const memoryContext = shouldIncludeMemoryContext(mode, userMessage)
      ? await buildMemoryContextAsync(
          memory,
          userId,
          userMessage,
          memoriaRecallClient
            ? async (q, s) => {
                const result = await memoriaRecallClient.recallWithMeta(q, s);
                if (result.recallId && result.hits.length > 0) {
                  memoriaRecallMeta = { recallId: result.recallId, hits: result.hits };
                }
                return result.snippets;
              }
            : null,
          // 接續綁定的 session 時最近幾回合已在 session 裡(issue 0012)。
          { includeRecentConversation: buildOptions.continuingSession !== true }
        )
      : '';
    const memoriaStatus = memoriaSync.getStatus();
    const memoriaCapabilityHint = buildMemoriaCapabilityHint(memoriaStatus.available);

    let systemSummary = '';
    let skillsHint = '';
    if (mode === 'full') {
      const activeSchedules = memory.getActiveSchedules();
      const fifteenMinAgo = Date.now() - 15 * 60 * 1000;
      const recentIssueCount = getRecentIssues().filter(
        (issue) => issue.timestamp >= fifteenMinAgo
      ).length;
      const msgTotal = memory.getMessagesPage(userId, 0, 1).total;
      systemSummary = [
        `- 活躍排程：${activeSchedules.length} 個`,
        `- 最近 15 分鐘異常：${recentIssueCount} 筆`,
        `- 記憶庫：${msgTotal} 條訊息`
      ].join('\n');

      try {
        const skillsSummaryPath = path.join(resolveContextDir(), 'skills-summary.md');
        skillsHint = fs.readFileSync(skillsSummaryPath, 'utf-8').trim();
      } catch {
        // best-effort: skip if file not yet generated
      }
    }

    return {
      prompt: buildChatPrompt(
        promptConfig,
        userMessage,
        memoryContext,
        mode,
        memoriaCapabilityHint,
        systemSummary,
        skillsHint
      ),
      mode,
      memoryContextLength: memoryContext.length,
      usedMemoryContext: memoryContext.trim().length > 0,
      memoryContextSectionCount: (memoryContext.match(/^【/gm) || []).length,
      ...(memoriaRecallMeta ? { memoriaRecall: memoriaRecallMeta } : {})
    };
  };

  // Telegram 與 Web 的 pipeline 共用同一個實例:它每次寫入都把整份綁定寫回檔案。
  const chatSessionStore = new ChatSessionStore();

  const handleIncomingMessage = createMessagePipeline({
    connector: telegram,
    commandRouter,
    memory,
    scheduler,
    userAgent,
    chatRunnerAgent,
    useRunnerForChat,
    chatRunnerPercent,
    chatRunnerOnlyUsers,
    shouldSummarize,
    buildPrompt: buildPromptFn,
    enqueueMemoriaSync: enqueueMemoriaSyncFn,
    chatSessionStore,
    recordRuntimeIssue,
    writeContextSnapshots: writeContextSnapshotsFn
  });

  const stopContextRefresh = () => {
    if (contextRefreshTimer) {
      clearInterval(contextRefreshTimer);
      contextRefreshTimer = null;
    }
  };

  startActivityServer(() => executionQueue.counts());

  const webServer = startWebServer({
    enabled: webEnabled,
    host: webHost,
    port: webPort,
    ...(webAuthToken ? { authToken: webAuthToken } : {}),
    trustPrivateNetwork: webTrustPrivateNetwork,
    allowedHosts: parseAllowedHosts(process.env.WEB_ALLOWED_HOSTS),
    exposedWithoutToken: webExposedWithoutToken,
    alertErrorThreshold: webAlertErrorThreshold,
    alertRunnerSuccessWarnThreshold: webAlertRunnerSuccessWarnThreshold,
    defaultUserId: webUserId,
    commandRouter,
    memory,
    scheduler,
    userAgent,
    chatRunnerAgent,
    useRunnerForChat,
    chatRunnerPercent,
    chatRunnerOnlyUsers,
    shouldSummarize,
    buildPrompt: buildPromptFn,
    enqueueMemoriaSync: enqueueMemoriaSyncFn,
    chatSessionStore,
    recordRuntimeIssue,
    writeContextSnapshots: writeContextSnapshotsFn
  });

  const panelSessions = new PanelSessions();
  let panelServer: PanelServerHandle | null = null;
  const panelController = getPanelEnabled()
    ? new PanelController({
        client: new TunnelClient({
          baseUrl: process.env.TUNNEL_MANAGER_URL?.trim() || 'http://tunnel-manager:8790',
          keyFile: process.env.TUNNEL_KEY_FILE?.trim() || '/run/telenexus-tunnel/key'
        }),
        menu: {
          show: (url) => telegram.setPanelMenuButton(ALLOWED_USER_ID, url),
          reset: () => telegram.setPanelMenuButton(ALLOWED_USER_ID, null)
        },
        sessions: panelSessions,
        notify: (text) => telegram.sendMessage(ALLOWED_USER_ID, text),
        panelAvailable: () => panelServer !== null
      })
    : null;
  if (panelController) {
    commandRouter.setPanel({
      adminUserId: ALLOWED_USER_ID,
      open: () => panelController.open(),
      close: (reason) => panelController.close(reason)
    });
    try {
      panelServer = await startPanelServer({
        host: getPanelBindHost(),
        port: getPanelPort(),
        botToken: TELEGRAM_TOKEN,
        allowedUserId: ALLOWED_USER_ID,
        sessions: panelSessions,
        onActivity: () => panelController.touch(),
        beginWrite: () => panelController.beginWrite()
      });
      console.log(`[Panel] Listening on ${getPanelBindHost()}:${panelServer.port}`);
    } catch (error) {
      // 面板起不來不影響 Bot 本身；/panel 會回報入口無法使用。
      recordRuntimeIssue('panel:start-failed', error);
    }
  }
  const closeServers = () => {
    panelController?.stopTimers();
    const closing = Promise.allSettled([
      webServer.close(),
      panelServer?.close() ?? Promise.resolve()
    ]);
    // 有連線卡住時 server.close() 會一直等；給 3 秒上限就走（與 runner 一致），
    // 不然每次 docker stop 都要等滿寬限再被 SIGKILL（issue 0031）。
    const limit = new Promise<void>((resolve) => setTimeout(resolve, 3000).unref());
    return Promise.race([closing, limit]);
  };

  // 註冊優雅關閉處理器。容器裡要靠 compose 的 KILL capability 與 start 腳本的 exec，
  // init 轉送的 SIGTERM 才送得到這裡（issue 0031）。
  const shutdown = () => {
    console.log('\n[System] Shutting down gracefully...');
    stopContextRefresh();
    modelHealthCheck?.stop();
    opencodeRetention?.stop();
    scheduler.shutdown();
    // 子程序是 detached 的,不會跟著終端機的 Ctrl-C 一起收到 SIGINT,要明確收掉。
    const terminated = terminateAllChildren();
    if (terminated > 0) {
      console.log(`[System] Terminated ${terminated} child process tree(s)`);
    }
    void closeServers().finally(() => process.exit(0));
  };
  process.on('SIGINT', shutdown);
  process.on('SIGTERM', shutdown);

  process.on('SIGUSR1', async () => {
    try {
      console.log('\n[System] Received SIGUSR1, reloading schedules...');
      await scheduler.reload();
      writeSchedulerHealth('signal:SIGUSR1', memory);
      writeContextSnapshotsFn();
    } catch (error) {
      console.error('[System] Failed handling SIGUSR1 reload:', error);
      recordRuntimeIssue('signal:SIGUSR1', error);
      writeContextSnapshotsFn();
    }
  });

  // 設定訊息處理邏輯
  telegram.onMessage(async (msg: UnifiedMessage) => {
    await handleIncomingMessage(msg);
  });

  // 啟動連接器 (確保 bot instance 存在)
  await telegram.initialize();

  void telegram
    .syncBotCommands(commandRouter.getBotCommands())
    .catch((error: unknown) =>
      console.warn('[Telegram] 同步指令選單失敗：', error instanceof Error ? error.message : error)
    );

  // issue 0030：重啟後記憶體憑證都失效了，先收掉殘留的 Tunnel 與選單按鈕，再開始閒置／狀態檢查。
  if (panelController) {
    void panelController
      .boot()
      .catch((error: unknown) => console.warn('[Panel] boot cleanup failed:', error))
      .finally(() => panelController.startTimers());
  }

  // 模型健康檢查:必須在 connector 就緒後才啟動,否則告警無處可去。
  // 非阻塞 —— startModelHealthCheck 內部自行排程,不 await 首次探測。
  {
    let lastOpencodeSuccessAt: number | null = null;
    addEventHook((type, payload) => {
      if (isRealSuccessEvent(type, payload)) {
        lastOpencodeSuccessAt = Date.now();
      }
    });

    modelHealthCheck = startModelHealthCheck({
      connector: telegram,
      adminUserId: ALLOWED_USER_ID,
      resolveModel: () => loadAiConfig().model,
      statePath: resolveModelHealthStatePath(),
      enabled: parseBool(process.env.MODEL_HEALTH_CHECK_ENABLED, true),
      intervalMs: parsePositiveInt(process.env.MODEL_HEALTH_CHECK_INTERVAL_MS, 60 * 60 * 1000),
      timeoutMs: parsePositiveInt(process.env.MODEL_HEALTH_CHECK_TIMEOUT_MS, 120 * 1000),
      remindMs: parsePositiveInt(process.env.MODEL_HEALTH_REMIND_MS, 6 * 60 * 60 * 1000),
      lastSuccessAt: () => lastOpencodeSuccessAt
    });
  }

  // opencode session 保留期清理（issue 0009）：兩個服務共用 opencode 的資料，有 runner 時由 runner 負責。
  if (shouldMainRunRetention(runnerEndpoint)) {
    opencodeRetention = startOpencodeSessionRetention(
      loadRetentionConfig(),
      createOpencodeRetentionDeps(() => executionQueue.isIdle())
    );
  }

  // 啟動排程器 (可能需要發送歡迎訊息)
  await scheduler.init();
  writeSchedulerHealth('startup:init', memory);
  writeContextSnapshotsFn();
  warnIfMemoryBackfillConfigured();
  warnIfRetiredMemoryPolicyLines();

  let pinnedStatus: { refresh: () => void } | null = null;
  if (parseBool(process.env.PINNED_STATUS_ENABLED, true)) {
    pinnedStatus = await startPinnedStatus(new PinnedStatusManager(telegram, ALLOWED_USER_ID), {
      model: () => loadProviderStatus().model,
      activeSchedules: () => memory.getActiveSchedules().length,
      memorySize: () => memory.getMessagesPage(ALLOWED_USER_ID, 0, 1).total,
      recentErrors: () => countRecentErrors(memory)
    });
  }

  const contextRefreshMs = getContextRefreshMs();
  contextRefreshTimer = setInterval(() => {
    writeContextSnapshotsFn();
    pinnedStatus?.refresh();
  }, contextRefreshMs);
  contextRefreshTimer.unref();
  console.log(`[System] Context snapshots auto-refresh every ${contextRefreshMs}ms`);
}

bootstrap().catch((err) => {
  console.error('❌ Fatal Error:', err);
});

// Trigger restart to load new schedules
