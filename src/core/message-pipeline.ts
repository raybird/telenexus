import type { Connector, UnifiedMessage } from '../types/index.js';
import type { AIAgent, AIAgentOptions } from './agent.js';
import type { AgentEvent, AgentStructuredResult } from './agent-result.js';
import type { CommandRouter } from './command-router.js';
import { executionQueue } from './execution-queue.js';
import {
  maybeSendSummaryFollowup,
  hasVisibleText,
  MARKER_ONLY_NOTICE,
  normalizeAgentResponse,
  persistModelResponse,
  persistUserMessage,
  preparePromptForAgent,
  toFoldedReply
} from './message-pipeline-chat.js';
import { type MessagePipelineContext } from './message-pipeline-context.js';
import type { MemoriaSyncTurn } from './memoria-sync.js';
import type { MemoryManager } from './memory.js';
import {
  consumePendingImages,
  deliverFileDirectives,
  parsePendingImageTtlMs,
  ThinkingMessenger,
  type PendingImageBundle
} from './message-pipeline-helpers.js';
import {
  maybeNotifyQueueAhead,
  runCommandPreflight,
  selectActiveAgent
} from './message-pipeline-preflight.js';
import { createLogger } from './logger.js';
import type { Scheduler } from './scheduler.js';
import { parseBool, parsePositiveInt } from '../utils/env.js';
import { TelegramStreamRenderer } from './telegram-stream-renderer.js';
import { randomUUID } from 'crypto';
import type { BuildPromptFn } from './prompt-build.js';
import { recordPromptSessionTrace } from '../services/prompt-session-telemetry.js';
import type { PromptTelemetry } from './message-pipeline-chat.js';
import { createVisibleEventFilter, parseMemoryIntent } from './memory-intent.js';
import { recordMemoryIntentTrace } from '../services/memory-intent-telemetry.js';
import { emitEvent } from '../services/event-bus.js';
import { buildReuseOutcome, reportRecallOutcome } from './memoria-recall.js';
import type { ChatSessionStore } from '../services/chat-session-store.js';
import {
  throwIfStopped,
  TurnStoppedError,
  waitUnlessStopped,
  type TurnControl
} from './turn-control.js';

type MessagePipelineOptions = {
  connector: Connector;
  resolveConnector?: (msg: UnifiedMessage) => Connector;
  commandRouter: CommandRouter;
  memory: MemoryManager;
  scheduler: Scheduler;
  userAgent: AIAgent;
  chatRunnerAgent: AIAgent;
  useRunnerForChat: boolean;
  chatRunnerPercent: number;
  chatRunnerOnlyUsers: Set<string>;
  shouldSummarize: (content: string) => boolean;
  buildPrompt: BuildPromptFn;
  enqueueMemoriaSync?: (turn: MemoriaSyncTurn) => void;
  /**
   * 每位使用者的聊天 session 綁定(issue 0012)。Telegram 與 Web 的 pipeline 要共用同一個實例:
   * 它每次寫入都把整份綁定寫回檔案,兩個實例會互相覆寫。沒有提供時每一回合都開新 session。
   */
  chatSessionStore?: ChatSessionStore;
  recordRuntimeIssue: (scope: string, error: unknown) => void;
  writeContextSnapshots: () => void;
};

export function createMessagePipeline(options: MessagePipelineOptions) {
  const log = createLogger('message-pipeline');
  const pendingNewSessionUsers = new Set<string>();
  const fullPromptCounterByUser = new Map<string, number>();
  const pendingImageByUser = new Map<string, PendingImageBundle>();
  const pendingImageTtlMs = parsePendingImageTtlMs(process.env.IMAGE_ATTACHMENT_PENDING_TTL_MS);
  const maxSendFileBytes = 45 * 1024 * 1024;
  const summaryFollowupEnabled = parseBool(process.env.SUMMARY_FOLLOWUP_ENABLED, true);
  const telegramStreamingEnabled = parseBool(process.env.TELEGRAM_STREAMING_ENABLED, true);
  const fullPromptEvery = parsePositiveInt(process.env.CHAT_FULL_PROMPT_EVERY, 6);
  const summaryFollowupMinLength = parsePositiveInt(process.env.SUMMARY_FOLLOWUP_MIN_LENGTH, 500);
  const summaryFollowupMaxLength = parsePositiveInt(process.env.SUMMARY_FOLLOWUP_MAX_LENGTH, 320);
  const thinkingMessages = [
    '🤔 思考中...',
    '🧠 正在理解問題...',
    '🔍 搜尋相關資訊...',
    '⚡ 處理中...',
    '💭 組織回答...',
    '🎯 分析脈絡...'
  ];

  return async (incomingMsg: UnifiedMessage): Promise<void> => {
    const now = Date.now();
    const requestId = randomUUID();
    let msg = incomingMsg;
    const connector = options.resolveConnector?.(msg) || options.connector;
    const streamResponse =
      (msg.raw as { streamResponse?: (event: AgentEvent) => Promise<void> | void } | undefined)
        ?.streamResponse || null;
    const { stopSignal, onTurnProblem } = (msg.raw ?? {}) as TurnControl;
    const attachmentCount = msg.attachments?.length || 0;
    log.info('message.received', {
      platform: msg.sender.platform,
      sender: msg.sender.name,
      userId: msg.sender.id,
      requestId,
      attachments: attachmentCount,
      content: msg.content
    });
    emitEvent('request_start', { requestId, userId: msg.sender.id, platform: msg.sender.platform });
    const userId = msg.sender.id;
    const targetChatId = msg.chatId || userId;

    const pendingImageResult = consumePendingImages(
      msg,
      pendingImageByUser,
      now,
      pendingImageTtlMs
    );
    if (pendingImageResult.kind === 'stored') {
      await connector.sendMessage(
        targetChatId,
        '📎 已收到圖片。請再傳一則文字描述你要我做的事，我會搭配圖片一起處理。'
      );
      return;
    }
    msg = pendingImageResult.message;

    const preflight = await runCommandPreflight({
      msg,
      connector,
      commandRouter: options.commandRouter,
      memory: options.memory,
      scheduler: options.scheduler,
      pendingNewSessionUsers,
      writeContextSnapshots: options.writeContextSnapshots
    });
    if (preflight.handled) {
      return;
    }

    const baseContext = preflight.context as Pick<
      MessagePipelineContext,
      'msg' | 'connector' | 'userId' | 'targetChatId' | 'isPassthroughCommand' | 'forceNewSession'
    >;
    const telegramContext = msg.telegram;
    const nativeDraft =
      telegramContext?.chatType === 'private' &&
      telegramContext.updateId !== 0 &&
      connector.sendMessageDraft
        ? {
            draftId: telegramContext.updateId,
            ...(telegramContext.messageThreadId !== undefined
              ? { messageThreadId: telegramContext.messageThreadId }
              : {})
          }
        : undefined;
    const telegramStreamRenderer =
      !streamResponse &&
      telegramStreamingEnabled &&
      msg.sender.platform === 'telegram' &&
      !baseContext.isPassthroughCommand
        ? new TelegramStreamRenderer(connector, targetChatId, {
            thinkingMessages,
            ...(nativeDraft ? { nativeDraft } : {}),
            ...(telegramContext?.messageThreadId !== undefined
              ? { messageThreadId: telegramContext.messageThreadId }
              : {})
          })
        : null;

    await maybeNotifyQueueAhead(baseContext);

    const { context, useRunnerThisMessage, bucket, isWhitelisted } = selectActiveAgent({
      baseContext,
      userId: msg.sender.id,
      messageId: msg.id,
      useRunnerForChat: options.useRunnerForChat,
      chatRunnerOnlyUsers: options.chatRunnerOnlyUsers,
      chatRunnerPercent: options.chatRunnerPercent,
      chatRunnerAgent: options.chatRunnerAgent,
      userAgent: options.userAgent
    });
    log.info('agent.selected', {
      mode: useRunnerThisMessage ? 'runner' : 'local',
      bucket,
      canaryPercent: options.chatRunnerPercent,
      whitelistMatched: isWhitelisted,
      userId: context.userId
    });

    const thinkingMessenger = new ThinkingMessenger(
      context.connector,
      context.targetChatId,
      thinkingMessages
    );
    if (telegramStreamRenderer) {
      await telegramStreamRenderer.start();
    } else if (!streamResponse) {
      await thinkingMessenger.start();
    }
    let promptLength = 0;
    let promptTelemetry: PromptTelemetry = {
      promptMode: context.isPassthroughCommand ? 'passthrough' : 'compact',
      promptSelectionReason: context.isPassthroughCommand ? 'passthrough-command' : 'not-built-yet',
      memoryContextLength: 0,
      usedMemoryContext: false,
      memoryContextSectionCount: 0
    };

    try {
      await persistUserMessage({
        memory: options.memory,
        context,
        shouldSummarize: options.shouldSummarize,
        ...(stopSignal ? { stopSignal } : {})
      });
      throwIfStopped(stopSignal);

      const sessionStore = options.chatSessionStore;
      // prompt 在排隊前組好,所以這裡先依目前的綁定決定要不要放「近期對話」;
      // 實際送出前會再讀一次綁定。組裝時接續、送出時沒有綁定,就以「不接續」重組。
      // 反方向(組裝時沒有綁定、送出時前一則已綁定)刻意保留:以 -s 接續又帶近期對話,只是內容重複。
      const continuingSession =
        !context.forceNewSession && Boolean(sessionStore?.get(context.userId));
      const opensNewSession = Boolean(sessionStore) && !continuingSession;
      const { promptForAgent, telemetry, memoriaRecall, rebuildForNewSession } =
        await waitUnlessStopped(
          preparePromptForAgent({
            context,
            fullPromptEvery,
            fullPromptCounterByUser,
            buildPrompt: options.buildPrompt,
            continuingSession,
            opensNewSession
          }),
          stopSignal
        );
      promptLength = promptForAgent.length;
      promptTelemetry = telemetry;

      if (context.isPassthroughCommand) {
        log.info('prompt.passthrough', { userId: context.userId, prompt: promptForAgent });
      } else {
        log.info('prompt.sent', {
          userId: context.userId,
          requestId,
          length: promptForAgent.length,
          mode: telemetry.promptMode,
          reason: telemetry.promptSelectionReason,
          memoryContextLength: telemetry.memoryContextLength,
          memoryContextSectionCount: telemetry.memoryContextSectionCount
        });
      }

      let turnStarted = false;
      const turn = executionQueue.enqueue(
        userId,
        'chat',
        'high',
        async ({ signal: queueSignal }) => {
          // 排隊時就被停止的訊息，輪到時不執行
          throwIfStopped(stopSignal);
          turnStarted = true;
          const signal = stopSignal ? AbortSignal.any([queueSignal, stopSignal]) : queueSignal;
          const toVisibleEvent = createVisibleEventFilter();
          const eventHandler = async (rawEvent: AgentEvent): Promise<void> => {
            const event = toVisibleEvent(rawEvent);
            if (!event) {
              return;
            }
            if (streamResponse) {
              await streamResponse(event);
            }
            if (telegramStreamRenderer) {
              await telegramStreamRenderer.handleEvent(event);
            }
          };

          const runTurn = async (
            prompt: string,
            sessionId?: string
          ): Promise<AgentStructuredResult> => {
            const turnOpts: AIAgentOptions = {
              isPassthroughCommand: context.isPassthroughCommand,
              forceNewSession: context.forceNewSession,
              ...(sessionId ? { sessionId } : {}),
              autoRecoveryNotice: true
            };
            if ((streamResponse || telegramStreamRenderer) && context.activeAgent.streamChat) {
              return context.activeAgent.streamChat(prompt, { ...turnOpts, signal }, eventHandler);
            }
            if (context.activeAgent.chatStructured) {
              return context.activeAgent.chatStructured(prompt, turnOpts);
            }
            return {
              provider: 'opencode',
              text: await context.activeAgent.chat(prompt, turnOpts)
            };
          };
          // 開新 session 時 prompt 要含「近期對話」:以接續組裝的版本在新 session 裡沒有上下文。
          const promptForNewSession = async (): Promise<string> =>
            rebuildForNewSession ? rebuildForNewSession() : promptForAgent;

          // 以綁定的 session 接續;/new 時 forceNewSession 優先,開新 session 後改綁。
          // /new 先清掉舊綁定:這一回合若逾時、限流或被中止而拿不到 session,下一則也不會接回舊的。
          if (context.forceNewSession) {
            sessionStore?.clear(context.userId);
          }
          const boundSessionId = context.forceNewSession
            ? undefined
            : sessionStore?.get(context.userId);
          let result = await runTurn(
            boundSessionId ? promptForAgent : await promptForNewSession(),
            boundSessionId
          );
          if (result.failure?.kind === 'session-missing') {
            // opencode 沒有送出任何請求、也沒有發事件給畫面,直接改開新 session 重跑。
            sessionStore?.clear(context.userId);
            options.recordRuntimeIssue(
              'chat-session:missing',
              new Error(`bound session ${boundSessionId} not found; started a new session`)
            );
            result = await runTurn(await promptForNewSession());
          }
          if (result.sessionId) {
            sessionStore?.set(context.userId, result.sessionId);
          }
          throwIfStopped(stopSignal);
          return result;
        }
      );
      const turnResult = await waitUnlessStopped(turn, stopSignal, () => !turnStarted);
      if (turnResult.failure) {
        onTurnProblem?.({ kind: 'degraded' });
      }

      const { response, directives } = normalizeAgentResponse(turnResult.text);
      const { cleanedResponse: parsedResponse, intent: memoryIntent } = parseMemoryIntent(response);
      // 只有標記的回覆仍保留 session 綁定與 intent,使用者則需要知道這回合沒有答案。
      const markerOnly =
        directives.length === 0 && parsedResponse !== response && !hasVisibleText(parsedResponse);
      const cleanedResponse = markerOnly ? MARKER_ONLY_NOTICE : parsedResponse;
      // 顯示用的摺疊版面(issue 0028);儲存、摘要與 recall 回報仍用上面的全文。
      const foldedReply = markerOnly ? undefined : toFoldedReply(turnResult.replyParts);
      if (markerOnly) {
        options.recordRuntimeIssue(
          'opencode:empty-output:marker_only',
          new Error('model replied with only a memory intent marker')
        );
        await streamResponse?.({ type: 'done', text: MARKER_ONLY_NOTICE });
      }

      log.info('response.received', {
        userId: context.userId,
        requestId,
        length: cleanedResponse.length,
        directives: directives.length
      });

      if (memoryIntent) {
        recordMemoryIntentTrace({
          requestId,
          timestamp: Date.now(),
          userId: context.userId,
          channel: context.msg.sender.platform || 'unknown',
          promptMode: promptTelemetry.promptMode,
          intent: memoryIntent
        });
        // 耐久紀錄:上面那份是記憶體內的 50 筆滾動,重啟就歸零,回答不了
        // 「模型到底會不會回報意圖」。DecisionMade/SkillLearned 完全依賴這個回報,
        // 所以把三個決定閘門的欄位寫進 events.jsonl(保留 7 天),讓採用率可被量測。
        emitEvent('memory_intent', {
          requestId,
          userId: context.userId,
          level: memoryIntent.level,
          confidence: memoryIntent.confidence,
          has_summary: Boolean(memoryIntent.summary?.trim())
        });
      }

      recordPromptSessionTrace({
        requestId,
        timestamp: now,
        channel: context.msg.sender.platform || 'unknown',
        userId: context.userId,
        executionMode: useRunnerThisMessage ? 'runner' : 'local',
        promptMode: promptTelemetry.promptMode,
        promptSelectionReason: promptTelemetry.promptSelectionReason,
        promptLength,
        memoryContextLength: promptTelemetry.memoryContextLength,
        memoryContextSectionCount: promptTelemetry.memoryContextSectionCount,
        usedMemoryContext: promptTelemetry.usedMemoryContext,
        forceNewSession: context.forceNewSession,
        isPassthroughCommand: context.isPassthroughCommand,
        durationMs: Date.now() - now,
        responseLength: cleanedResponse.length,
        ok: true
      });

      const modelMessageTimestamp = persistModelResponse({
        memory: options.memory,
        context,
        response: cleanedResponse,
        ...(memoryIntent ? { memoryIntent } : {}),
        ...(options.enqueueMemoriaSync ? { enqueueMemoriaSync: options.enqueueMemoriaSync } : {})
      });

      // UFL:回覆完成後以 fire-and-forget 回報本次 recall 的效用(reuse 覆蓋率)。
      if (memoriaRecall && !cleanedResponse.startsWith('Error')) {
        void reportRecallOutcome(
          memoriaRecall.recallId,
          buildReuseOutcome(memoriaRecall.hits, cleanedResponse)
        );
      }

      if (telegramStreamRenderer) {
        await telegramStreamRenderer.finalize(cleanedResponse, foldedReply);
      } else if (!streamResponse) {
        await thinkingMessenger.stop();
        await thinkingMessenger.deliverFinalResponse(cleanedResponse, foldedReply);
      }

      if (directives.length > 0) {
        await deliverFileDirectives(
          context.connector,
          context.targetChatId,
          directives,
          maxSendFileBytes
        );
      }

      maybeSendSummaryFollowup({
        enabled: summaryFollowupEnabled,
        context,
        response: cleanedResponse,
        minLength: summaryFollowupMinLength,
        maxLength: summaryFollowupMaxLength,
        shouldSummarize: options.shouldSummarize,
        memory: options.memory,
        connectorSendMessage: (text) => context.connector.sendMessage(context.targetChatId, text),
        ...(typeof modelMessageTimestamp === 'number' ? { modelMessageTimestamp } : {})
      });

      emitEvent('request_done', { requestId, userId: msg.sender.id, durationMs: Date.now() - now });
      options.writeContextSnapshots();
    } catch (error) {
      const stopped = error instanceof TurnStoppedError;
      if (stopped) {
        log.info('message.stopped', { userId: msg.sender.id, requestId });
      } else {
        log.error('message.failed', { userId: msg.sender.id, error });
      }
      recordPromptSessionTrace({
        requestId,
        timestamp: now,
        channel: msg.sender.platform || 'unknown',
        userId: msg.sender.id,
        executionMode: useRunnerThisMessage ? 'runner' : 'local',
        promptMode: promptTelemetry.promptMode,
        promptSelectionReason: promptTelemetry.promptSelectionReason,
        promptLength,
        memoryContextLength: promptTelemetry.memoryContextLength,
        memoryContextSectionCount: promptTelemetry.memoryContextSectionCount,
        usedMemoryContext: promptTelemetry.usedMemoryContext,
        forceNewSession: context.forceNewSession,
        isPassthroughCommand: context.isPassthroughCommand,
        durationMs: Date.now() - now,
        ok: false
      });
      emitEvent('request_error', {
        requestId,
        userId: msg.sender.id,
        durationMs: Date.now() - now,
        ...(stopped ? { stopped: true } : {})
      });
      // 使用者自己停止不是故障，不進錯誤統計與告警
      if (!stopped) {
        options.recordRuntimeIssue('message-processing', error);
      }
      options.writeContextSnapshots();
      onTurnProblem?.(
        stopped
          ? { kind: 'stopped' }
          : { kind: 'failed', message: error instanceof Error ? error.message : String(error) }
      );
      const errorMsg = 'Sorry, I encountered an error while exercising my powers.';

      if (telegramStreamRenderer) {
        await telegramStreamRenderer.fail(errorMsg);
      } else if (!streamResponse) {
        await thinkingMessenger.stop();
        await thinkingMessenger.deliverFinalResponse(errorMsg);
      }
    }
  };
}
