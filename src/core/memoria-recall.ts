import http from 'http';
import https from 'https';
import { parsePositiveInt } from '../utils/env.js';
import { recordRuntimeIssue } from '../utils/errors.js';
import { emitEvent } from '../services/event-bus.js';
import { isDegradedRoute, recordMemoriaRecallTrace } from '../services/memoria-recall-telemetry.js';
import { createLogger } from './logger.js';
import {
  MIN_MATCHED_TOKENS,
  TOKEN_SPLIT_PATTERN,
  countMatchedContentTokens,
  stripFunctionWords
} from './memoria-recall-query.js';

const logger = createLogger('MemoriaRecall');

type RecallHit = {
  id?: string;
  snippet?: string;
  score?: number;
};

/** Memoria 1.x 的回應是 MemoriaResult envelope:hits 在 data[],recall_id 在 meta。 */
type RecallResponse = {
  data?: RecallHit[];
  /** 舊版相容:早期實作預期的頂層 hits 欄位。 */
  hits?: RecallHit[];
  meta?: {
    recall_id?: string;
    /** 實際走到的召回路由:hybrid_tree / hybrid_fallback / vector_unavailable … */
    route_mode?: string;
    fallback_used?: boolean;
    /** null = 該路由無法判斷匹配品質,與 0(判斷過、很差)是不同的意思。 */
    confidence?: number | null;
    /** lexical_coverage / unavailable / no_hits(Memoria issue-9)。 */
    confidence_basis?: string;
  };
};

export type MemoriaRecallHit = { id: string; snippet: string };

/** Memoria 回應 meta 的召回品質資訊,欄位缺席時以 'unknown' 補齊而非省略。 */
export type MemoriaRecallMetaInfo = {
  routeMode: string;
  fallbackUsed: boolean;
  confidence: number | null;
  confidenceBasis: string;
};

export type MemoriaRecallResult = {
  snippets: string[];
  /** UFL 關聯 id,回覆完成後可用 reportRecallOutcome 回報效用。 */
  recallId?: string;
  hits: MemoriaRecallHit[];
  /** 召回路由與信心基準;請求失敗時不帶此欄位。 */
  meta?: MemoriaRecallMetaInfo;
};

/** 把 envelope 的 meta 正規化;舊版 Memoria 沒有這些欄位時退回 'unknown'。 */
function interpretRecallMeta(meta: RecallResponse['meta']): MemoriaRecallMetaInfo {
  return {
    routeMode: meta?.route_mode ?? 'unknown',
    fallbackUsed: meta?.fallback_used === true,
    confidence: typeof meta?.confidence === 'number' ? meta.confidence : null,
    confidenceBasis: meta?.confidence_basis ?? 'unknown'
  };
}

function getRecallEnabled(): boolean {
  const raw = process.env.MEMORIA_RECALL_ENABLED?.trim().toLowerCase();
  if (!raw || raw === 'auto') {
    return Boolean(process.env.MEMORIA_ENDPOINT?.trim());
  }
  return raw === 'on' || raw === '1' || raw === 'true';
}

function getRecallEndpoint(): string {
  return process.env.MEMORIA_ENDPOINT?.trim() || 'http://memoria:3917';
}

/** 共用的 Memoria HTTP endpoint(recall 與 remember 共用同一個服務)。 */
export function getMemoriaEndpoint(): string {
  return getRecallEndpoint();
}

/**
 * Memoria 的語意查詢最多等 15 秒才退回字面搜尋。TeleNexus 先放棄的話連字面結果都拿不到,
 * v2.33 以前的 .env 留著 1500 時會每回合失去全部召回,所以 vector 模式不接受更低的值。
 */
const MIN_VECTOR_RECALL_TIMEOUT_MS = 20000;

function getRecallTimeoutMs(): number {
  const vector = getRecallMode() === 'vector';
  const configured = parsePositiveInt(
    process.env.MEMORIA_RECALL_TIMEOUT_MS,
    vector ? MIN_VECTOR_RECALL_TIMEOUT_MS : 1500
  );
  return vector ? Math.max(configured, MIN_VECTOR_RECALL_TIMEOUT_MS) : configured;
}

/** Compose 預設傳 vector。這裡維持 hybrid:索引守門只在 Memoria 映像內,其他部署方式不一定有。 */
function getRecallMode(): 'hybrid' | 'vector' {
  return process.env.MEMORIA_RECALL_MODE?.trim().toLowerCase() === 'vector' ? 'vector' : 'hybrid';
}

/** Memoria 1.41.1 起 /v1/recall 的 top_k 超過 100 回 400(issue 0033),每次召回都會失敗。 */
const MAX_RECALL_TOP_K = 100;

function getRecallTopK(): number {
  const configured = parsePositiveInt(process.env.MEMORIA_RECALL_TOP_K, 5);
  if (configured <= MAX_RECALL_TOP_K) return configured;
  logger.warn('recall_top_k_clamped', { configured, used: MAX_RECALL_TOP_K });
  return MAX_RECALL_TOP_K;
}

/**
 * confidence 低於這個值的召回結果不注入 prompt(issue 0012)。預設 0.2 取自正式資料快照的抽樣:
 * 無關問題最高 0.143、相關問題最低 0.25。issue 0019 起 confidence 是對拿掉疑問詞與虛詞後的問句算的,
 * 另外還要求第一筆 snippet 含 MIN_MATCHED_TOKENS 個內容 token。設為 0 等於停用整個判準;
 * 不是 0～1 的數字時用預設值。
 */
const DEFAULT_RECALL_MIN_CONFIDENCE = 0.2;

function getRecallMinConfidence(): number {
  const raw = process.env.MEMORIA_RECALL_MIN_CONFIDENCE?.trim();
  if (!raw) return DEFAULT_RECALL_MIN_CONFIDENCE;
  const value = Number(raw);
  return Number.isFinite(value) && value >= 0 && value <= 1 ? value : DEFAULT_RECALL_MIN_CONFIDENCE;
}

export class MemoriaRecallClient {
  private readonly endpoint: string;
  private readonly timeoutMs: number;
  private readonly topK: number;
  private readonly project: string;

  constructor(options?: {
    endpoint?: string;
    timeoutMs?: number;
    topK?: number;
    project?: string;
  }) {
    this.endpoint = options?.endpoint ?? getRecallEndpoint();
    this.timeoutMs = options?.timeoutMs ?? getRecallTimeoutMs();
    this.topK = options?.topK ?? getRecallTopK();
    this.project = options?.project ?? 'TeleNexus';
  }

  async recall(query: string, scope?: string): Promise<string[]> {
    return (await this.recallWithMeta(query, scope)).snippets;
  }

  /** 回傳 snippets 之外,同時保留 recall_id 與 hit id,供 UFL outcome 回報使用。失敗回空結果不 throw。 */
  async recallWithMeta(query: string, scope?: string): Promise<MemoriaRecallResult> {
    // 疑問詞與虛詞會讓無關問句碰巧拿到高 confidence(issue 0019);整句都是功能詞時改送原句
    const contentQuery = stripFunctionWords(query);
    const payload = {
      query: contentQuery || query,
      project: this.project,
      ...(scope ? { scope } : {}),
      top_k: this.topK,
      mode: getRecallMode()
    };

    const startedAt = Date.now();
    // 只留前綴；不是 `prefix:id` 格式時記 other，不把整串（可能是 ID）寫進資料庫
    const scopeKind = !scope
      ? 'none'
      : scope.includes(':')
        ? scope.slice(0, scope.indexOf(':'))
        : 'other';
    try {
      const { status, body } = await memoriaHttpRequest(
        this.endpoint,
        '/v1/recall',
        'POST',
        this.timeoutMs,
        payload
      );
      if (status < 200 || status >= 300) {
        throw new Error(`recall failed: HTTP ${status} ${body.slice(0, 200)}`);
      }

      const parsed = JSON.parse(body) as RecallResponse;
      const rawHits = parsed.data ?? parsed.hits ?? [];
      const snippets = rawHits.map((h) => h.snippet ?? '').filter((s) => s.trim().length > 0);
      const hits = rawHits.flatMap((h) =>
        h.id && h.snippet && h.snippet.trim().length > 0 ? [{ id: h.id, snippet: h.snippet }] : []
      );
      const recallId = parsed.meta?.recall_id;
      const meta = interpretRecallMeta(parsed.meta);
      const latencyMs = Date.now() - startedAt;
      // null 代表該路由無法判斷匹配品質,不能當成 0 擋掉。
      const minConfidence = getRecallMinConfidence();
      const matchedTokens = countMatchedContentTokens(contentQuery, snippets[0] ?? '');
      const droppedLowConfidence =
        rawHits.length > 0 &&
        meta.confidence !== null &&
        minConfidence > 0 &&
        // snippet 全部空白時本來就不會注入,不必再以內容 token 判定為丟棄
        (meta.confidence < minConfidence ||
          (snippets.length > 0 && matchedTokens < MIN_MATCHED_TOKENS));

      recordMemoriaRecallTrace({
        timestamp: startedAt,
        ok: true,
        hitCount: rawHits.length,
        latencyMs,
        scopeKind,
        droppedLowConfidence,
        injected: !droppedLowConfidence && snippets.length > 0,
        ...meta
      });
      emitEvent('memoria_recall', {
        ok: true,
        route_mode: meta.routeMode,
        fallback_used: meta.fallbackUsed,
        confidence: meta.confidence,
        confidence_basis: meta.confidenceBasis,
        hit_count: rawHits.length,
        latency_ms: latencyMs,
        ...(droppedLowConfidence
          ? {
              dropped_low_confidence: true,
              min_confidence: minConfidence,
              matched_tokens: matchedTokens,
              min_matched_tokens: MIN_MATCHED_TOKENS
            }
          : {})
      });
      // 語意索引服務不了、實際端出字面結果時要出聲——這種降級不講就是靜默降級。
      if (isDegradedRoute(meta.routeMode)) {
        logger.warn('recall_degraded', { routeMode: meta.routeMode, hits: rawHits.length });
        recordRuntimeIssue(
          `memoria:recall-degraded:${meta.routeMode}`,
          new Error(`Memoria 語意召回不可用,已退回字面召回 (route_mode=${meta.routeMode})`)
        );
      }

      if (droppedLowConfidence) {
        logger.info('recall_dropped_low_confidence', {
          confidence: meta.confidence,
          minConfidence,
          matchedTokens,
          hits: rawHits.length
        });
        return { snippets: [], hits: [], meta };
      }

      return { snippets, hits, meta, ...(recallId ? { recallId } : {}) };
    } catch (error) {
      const msg = error instanceof Error ? error.message : String(error);
      const latencyMs = Date.now() - startedAt;
      logger.warn('recall_failed', { err: msg });
      recordRuntimeIssue('memoria:recall', error);
      recordMemoriaRecallTrace({
        timestamp: startedAt,
        ok: false,
        routeMode: 'error',
        fallbackUsed: false,
        confidence: null,
        confidenceBasis: 'unknown',
        hitCount: 0,
        latencyMs,
        scopeKind,
        droppedLowConfidence: false,
        injected: false
      });
      emitEvent('memoria_recall', {
        ok: false,
        route_mode: 'error',
        latency_ms: latencyMs,
        error: msg
      });
      return { snippets: [], hits: [] };
    }
  }
}

/** 對 Memoria 服務發一次 HTTP 請求,回傳 { status, body }。逾時/連線失敗會 throw。 */
function memoriaHttpRequest(
  endpoint: string,
  pathname: string,
  method: 'GET' | 'POST',
  timeoutMs: number,
  payload?: unknown
): Promise<{ status: number; body: string }> {
  const url = new URL(`${endpoint}${pathname}`);
  const transport = url.protocol === 'https:' ? https : http;
  const body = payload === undefined ? undefined : JSON.stringify(payload);

  return new Promise((resolve, reject) => {
    const req = transport.request({
      protocol: url.protocol,
      hostname: url.hostname,
      port: url.port || undefined,
      path: `${url.pathname}${url.search}`,
      method,
      headers: body
        ? { 'Content-Type': 'application/json', 'Content-Length': Buffer.byteLength(body) }
        : {}
    });

    req.setTimeout(timeoutMs, () => {
      req.destroy(new Error(`Memoria request timed out after ${timeoutMs}ms`));
    });

    let text = '';
    req.on('response', (res) => {
      res.setEncoding('utf8');
      res.on('data', (chunk) => {
        text += chunk;
      });
      res.on('end', () => resolve({ status: res.statusCode ?? 0, body: text }));
    });
    req.on('error', reject);
    if (body) req.write(body);
    req.end();
  });
}

/** 寫入一段對話記憶到 Memoria(POST /v1/remember)。失敗會 throw,讓呼叫端決定重試。 */
export async function rememberViaHttp(
  data: {
    id?: string;
    timestamp?: string;
    project?: string;
    scope?: string;
    summary?: string;
    events: unknown[];
  },
  options?: { endpoint?: string; timeoutMs?: number }
): Promise<void> {
  const endpoint = options?.endpoint ?? getMemoriaEndpoint();
  const timeoutMs = options?.timeoutMs ?? 20000;
  const { status, body } = await memoriaHttpRequest(
    endpoint,
    '/v1/remember',
    'POST',
    timeoutMs,
    data
  );
  if (status < 200 || status >= 300) {
    throw new Error(`remember failed: HTTP ${status} ${body.slice(0, 200)}`);
  }
}

// 與 Memoria SDK(dist 內 tokenizeQuery/tokenCoverage)相同的斷詞與覆蓋率計算,
// 確保回報的 utility_score 與官方 adapter 語意一致:CJK 連續字串視為單一 token。

/** 計算 snippet 的 token 有多少比例出現在 text 中(0~1)。 */
export function tokenCoverage(snippet: string, text: string): number {
  const tokens = Array.from(
    new Set(
      snippet
        .toLowerCase()
        .split(TOKEN_SPLIT_PATTERN)
        .map((t) => t.trim())
        .filter((t) => t.length >= 2)
    )
  );
  if (tokens.length === 0) return 0;
  const haystack = text.toLowerCase();
  let found = 0;
  for (const token of tokens) {
    if (haystack.includes(token)) found += 1;
  }
  return found / tokens.length;
}

export type RecallOutcomePayload = {
  signal: string;
  utility_score?: number;
  used?: boolean;
  hits?: { id: string; utility_score: number }[];
};

/** 以「hit snippet 在助理回覆中的 token 覆蓋率」組出 reuse outcome(同 Memoria 官方 adapter 的 implicit 訊號)。 */
export function buildReuseOutcome(
  hits: MemoriaRecallHit[],
  assistantText: string
): RecallOutcomePayload {
  const perHit = hits.map((h) => ({
    id: h.id,
    utility_score: tokenCoverage(h.snippet, assistantText)
  }));
  const utilityScore = perHit.length > 0 ? Math.max(...perHit.map((p) => p.utility_score)) : 0;
  return { signal: 'reuse', utility_score: utilityScore, hits: perHit };
}

/** 回報 recall 效用(POST /v1/recall/:id/outcome)。失敗不 throw,記 runtime issue 後回傳 false。 */
export async function reportRecallOutcome(
  recallId: string,
  outcome: RecallOutcomePayload,
  options?: { endpoint?: string; timeoutMs?: number }
): Promise<boolean> {
  const endpoint = options?.endpoint ?? getMemoriaEndpoint();
  const timeoutMs = options?.timeoutMs ?? 3000;
  try {
    const { status, body } = await memoriaHttpRequest(
      endpoint,
      `/v1/recall/${encodeURIComponent(recallId)}/outcome`,
      'POST',
      timeoutMs,
      outcome
    );
    if (status < 200 || status >= 300) {
      throw new Error(`recall outcome failed: HTTP ${status} ${body.slice(0, 200)}`);
    }
    return true;
  } catch (error) {
    const msg = error instanceof Error ? error.message : String(error);
    logger.warn('recall_outcome_failed', { recallId, err: msg });
    recordRuntimeIssue('memoria:recall-outcome', error);
    return false;
  }
}

/** 探測 Memoria 服務是否可達(GET /v1/health)。不 throw,回傳 boolean。 */
export async function pingMemoriaEndpoint(options?: {
  endpoint?: string;
  timeoutMs?: number;
}): Promise<boolean> {
  const endpoint = options?.endpoint ?? getMemoriaEndpoint();
  const timeoutMs = options?.timeoutMs ?? 1500;
  try {
    const { status } = await memoriaHttpRequest(endpoint, '/v1/health', 'GET', timeoutMs);
    return status >= 200 && status < 300;
  } catch {
    return false;
  }
}

let _singleton: MemoriaRecallClient | null = null;

export function getMemoriaRecallClient(): MemoriaRecallClient | null {
  if (!getRecallEnabled()) return null;
  if (!_singleton) {
    _singleton = new MemoriaRecallClient();
    logger.info('initialized', {
      endpoint: getRecallEndpoint(),
      topK: getRecallTopK(),
      timeoutMs: getRecallTimeoutMs(),
      minConfidence: getRecallMinConfidence()
    });
  }
  return _singleton;
}
