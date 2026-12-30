import { executionQueue } from './execution-queue.js';
import { createLogger } from './logger.js';
import type { MemoriaSyncTurn } from './memoria-sync.js';
import { throwIfStopped, TurnStoppedError, waitUnlessStopped } from './turn-control.js';
import type { MemoryIntent } from './memory-intent.js';
import { parseMemoryIntent } from './memory-intent.js';
import type { ReplyParts } from './agent-result.js';
import type { FoldedReply } from '../types/index.js';
import type { MemoryManager } from './memory.js';
import type { MessagePipelineContext } from './message-pipeline-context.js';
import type {
  BuildPromptFn,
  MemoriaRecallMeta,
  PromptBuildResult,
  PromptMode
} from './prompt-build.js';
import { normalizePromptBuildResult, shouldIncludeMemoryContext } from './prompt-build.js';
import { inferSummaryMetadata } from './summary-metadata.js';
import { buildAttachmentPrompt, extractFileDirectives } from './message-pipeline-helpers.js';

type PreparePromptOptions = {
  context: MessagePipelineContext;
  fullPromptEvery: number;
  fullPromptCounterByUser: Map<string, number>;
  buildPrompt: BuildPromptFn;
  /** 這一回合接續綁定的聊天 session(issue 0012)。 */
  continuingSession: boolean;
  /**
   * 這一回合會開新 session(有綁定機制但沒有可接續的 session):比照 /new 用 full,
   * 新 session 裡沒有任何上下文,compact 與 minimal 都可能什麼都不帶。
   */
  opensNewSession: boolean;
};

export type PromptTelemetry = {
  promptMode: PromptMode | 'passthrough';
  promptSelectionReason: string;
  memoryContextLength: number;
  usedMemoryContext: boolean;
  memoryContextSectionCount: number;
};

function isLikelyMinimalFollowup(text: string): boolean {
  const trimmed = text.trim();
  if (!trimmed || trimmed.length > 60) {
    return false;
  }
  const newlineCount = (trimmed.match(/\n/g) || []).length;
  if (newlineCount > 1) {
    return false;
  }

  const normalized = trimmed.toLowerCase();
  if (
    /^(繼續|然後呢|接著|再來|補充一下|順便|那|所以|另外|然後|再|ok|okay|好|好的|繼續說|詳述一下|展開說明|細講一下)/.test(
      normalized
    )
  ) {
    return true;
  }

  if (/^(how|what|why|and|then|also|so)\b/.test(normalized) && trimmed.length <= 40) {
    return true;
  }

  if (/嗎\??$|呢\??$|吧\??$|？$|\?$/.test(trimmed) && trimmed.length <= 24) {
    return true;
  }

  return false;
}

type PersistUserMessageOptions = {
  memory: MemoryManager;
  context: MessagePipelineContext;
  shouldSummarize: (content: string) => boolean;
  /** 只停止這一則訊息（issue 0034）。 */
  stopSignal?: AbortSignal;
};

type PersistModelResponseOptions = {
  memory: MemoryManager;
  enqueueMemoriaSync?: (turn: MemoriaSyncTurn) => void;
  context: MessagePipelineContext;
  response: string;
  /** 模型本輪回報的記憶意圖;夠格時 memoria-sync 會多送一個萃取型事件。 */
  memoryIntent?: MemoryIntent;
};

type FollowupSummaryOptions = {
  enabled: boolean;
  context: MessagePipelineContext;
  response: string;
  minLength: number;
  maxLength: number;
  shouldSummarize: (content: string) => boolean;
  memory: MemoryManager;
  modelMessageTimestamp?: number;
  connectorSendMessage: (text: string) => Promise<void>;
};

const log = createLogger('message-pipeline.chat');

export const MARKER_ONLY_NOTICE = '模型這回合沒有產生文字回覆，請再問一次。';

/** agent 會在回覆前加上 `[Opencode]`,判斷有沒有文字時不能把它算進去。 */
export function hasVisibleText(text: string): boolean {
  return text.replace(/^\[Opencode\]/, '').trim().length > 0;
}

export function normalizeAgentResponse(rawResponse: string): {
  rawResponse: string;
  response: string;
  directives: ReturnType<typeof extractFileDirectives>['directives'];
} {
  const { cleanedText, directives } = extractFileDirectives(rawResponse);
  return {
    rawResponse,
    response: cleanedText || rawResponse,
    directives
  };
}

/**
 * 把 replyParts 轉成要顯示的摺疊版面（issue 0028）。每段做與全文相同的 SEND_FILE 與
 * MEMORY_INTENT 移除；要送的檔案與記下的 intent 仍以全文的解析為準，這裡只決定顯示。
 * 清掉標記後沒有過程或結論為空時回 undefined，由呼叫端照舊送全文。
 */
export function toFoldedReply(parts: ReplyParts | undefined): FoldedReply | undefined {
  if (!parts) {
    return undefined;
  }
  const clean = (text: string): string =>
    parseMemoryIntent(extractFileDirectives(text).cleanedText).cleanedResponse.trim();
  const conclusion = clean(parts.conclusion);
  const process = parts.process.map(clean).filter(Boolean);
  // 結論帶 [Opencode] 前綴,只剩前綴時也算沒有結論:摺起來會讓使用者只看到前綴。
  if (!hasVisibleText(conclusion) || process.length === 0) {
    return undefined;
  }
  return { conclusion, process };
}

/** 被停止時不產生摘要：還在排隊就立刻離開，已經開始則等它收尾。 */
async function summarizeUserMessage(
  context: MessagePipelineContext,
  stopSignal: AbortSignal | undefined
): Promise<string | undefined> {
  let started = false;
  const work = executionQueue.enqueue(context.userId, 'chat-summary', 'normal', async () => {
    throwIfStopped(stopSignal);
    started = true;
    const summary = await context.activeAgent.summarize(
      context.msg.content,
      ...(stopSignal ? [{ signal: stopSignal }] : [])
    );
    throwIfStopped(stopSignal);
    return summary;
  });
  try {
    return await waitUnlessStopped(work, stopSignal, () => !started);
  } catch (error) {
    // 訊息本身照常存入記憶，由 pipeline 接著結束這一則
    if (error instanceof TurnStoppedError) return undefined;
    throw error;
  }
}

export async function persistUserMessage(options: PersistUserMessageOptions): Promise<void> {
  let userSummary: string | undefined;
  const { context } = options;

  if (!context.isPassthroughCommand && options.shouldSummarize(context.msg.content)) {
    log.info('user-summary.requested', {
      userId: context.userId,
      length: context.msg.content.length
    });
    userSummary = await summarizeUserMessage(context, options.stopSignal);
  }

  options.memory.addMessage(
    context.userId,
    'user',
    context.msg.content,
    inferSummaryMetadata(context.msg.content, userSummary)
  );
}

export async function preparePromptForAgent(options: PreparePromptOptions): Promise<{
  promptForAgent: string;
  telemetry: PromptTelemetry;
  memoriaRecall?: MemoriaRecallMeta;
  /**
   * 以「不接續」重新組裝同一則訊息的 prompt(同一個模式,不推進 full prompt 計數)。
   * 只在以接續組裝、而實際改開新 session 時需要;passthrough 或本來就不接續時沒有。
   */
  rebuildForNewSession?: () => Promise<string>;
}> {
  const { context } = options;
  let promptForAgent = context.msg.content.trim();
  let memoriaRecall: MemoriaRecallMeta | undefined;
  let rebuildForNewSession: (() => Promise<string>) | undefined;
  let telemetry: PromptTelemetry = {
    promptMode: 'passthrough',
    promptSelectionReason: 'passthrough-command',
    memoryContextLength: 0,
    usedMemoryContext: false,
    memoryContextSectionCount: 0
  };

  if (!context.isPassthroughCommand) {
    const currentCounter = options.fullPromptCounterByUser.get(context.userId) || 0;
    const shouldUseFullPrompt =
      context.forceNewSession ||
      options.opensNewSession ||
      currentCounter % options.fullPromptEvery === 0;
    const shouldUseMinimal =
      !shouldUseFullPrompt &&
      currentCounter > 0 &&
      !context.msg.attachments?.length &&
      !shouldIncludeMemoryContext('compact', context.msg.content) &&
      isLikelyMinimalFollowup(context.msg.content);
    const promptMode: PromptMode = shouldUseFullPrompt
      ? 'full'
      : shouldUseMinimal
        ? 'minimal'
        : 'compact';
    const attachmentPrompt = buildAttachmentPrompt(context.msg.attachments);
    const withAttachments = (prompt: string): string =>
      attachmentPrompt ? `${prompt}\n\n${attachmentPrompt}` : prompt;
    const build = async (
      mode: PromptMode,
      continuingSession: boolean
    ): Promise<PromptBuildResult> =>
      normalizePromptBuildResult(
        await options.buildPrompt(context.msg.content, context.userId, mode, {
          continuingSession
        }),
        mode
      );
    const promptResult = await build(promptMode, options.continuingSession);
    if (options.continuingSession) {
      // 改開新 session 時同樣比照 /new 用 full。
      rebuildForNewSession = async () => withAttachments((await build('full', false)).prompt);
    }
    promptForAgent = promptResult.prompt;
    memoriaRecall = promptResult.memoriaRecall;
    telemetry = {
      promptMode: promptResult.mode,
      promptSelectionReason: context.forceNewSession
        ? 'force-new-session'
        : options.opensNewSession
          ? 'new-session'
          : promptMode === 'full'
            ? 'periodic-full'
            : promptMode === 'minimal'
              ? 'minimal-followup'
              : 'compact-followup',
      memoryContextLength: promptResult.memoryContextLength,
      usedMemoryContext: promptResult.usedMemoryContext,
      memoryContextSectionCount: promptResult.memoryContextSectionCount
    };
    options.fullPromptCounterByUser.set(context.userId, currentCounter + 1);
    promptForAgent = withAttachments(promptForAgent);
  }

  return {
    promptForAgent,
    telemetry,
    ...(memoriaRecall ? { memoriaRecall } : {}),
    ...(rebuildForNewSession ? { rebuildForNewSession } : {})
  };
}

export function persistModelResponse(options: PersistModelResponseOptions): number | undefined {
  const { context } = options;
  if (!options.response || options.response.startsWith('Error')) {
    return undefined;
  }

  const modelMessageTimestamp = options.memory.addMessage(
    context.userId,
    'model',
    options.response
  );

  options.enqueueMemoriaSync?.({
    userId: context.userId,
    userMessage: context.msg.content,
    modelMessage: options.response,
    platform: context.msg.sender.platform,
    isPassthroughCommand: context.isPassthroughCommand,
    forceNewSession: context.forceNewSession,
    ...(options.memoryIntent ? { memoryIntent: options.memoryIntent } : {})
  });

  return modelMessageTimestamp;
}

export function maybeSendSummaryFollowup(options: FollowupSummaryOptions): void {
  const { context } = options;
  const shouldSendSummaryFollowup =
    options.enabled &&
    !context.isPassthroughCommand &&
    options.response.length >= options.minLength &&
    options.shouldSummarize(options.response) &&
    !options.response.startsWith('Error');

  if (!shouldSendSummaryFollowup) {
    return;
  }

  void (async () => {
    try {
      log.info('followup-summary.requested', {
        userId: context.userId,
        responseLength: options.response.length
      });
      const summary = await executionQueue.enqueue(
        context.userId,
        'chat-followup-summary',
        'low',
        () => context.activeAgent.summarize(options.response)
      );
      const normalized = summary.trim();
      if (!normalized) {
        return;
      }
      const brief =
        normalized.length > options.maxLength
          ? normalized.slice(0, options.maxLength - 3) + '...'
          : normalized;
      if (typeof options.modelMessageTimestamp === 'number') {
        options.memory.updateMessageMetadata(
          context.userId,
          'model',
          options.modelMessageTimestamp,
          inferSummaryMetadata(options.response, normalized)
        );
      }
      await options.connectorSendMessage(`📝 補充摘要\n${brief}`);
    } catch (error) {
      log.warn('followup-summary.failed', { userId: context.userId, error });
    }
  })();
}
