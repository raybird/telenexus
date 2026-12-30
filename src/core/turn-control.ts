/**
 * issue 0034：呼叫端對單一聊天回合的控制，放在 `UnifiedMessage.raw`。
 *
 * 和 `/abort`（`executionQueue.cancel()`）不同：這裡只停止自己這一則，不會清掉同一位使用者
 * 正在執行的排程或排隊中的其他訊息。
 */
export type TurnControl = {
  stopSignal?: AbortSignal;
  /** 回合沒有正常得到答案時呼叫一次，在 pipeline 結束前。 */
  onTurnProblem?: (problem: TurnProblem) => void;
};

/** `degraded`：有回覆文字，但內容是逾時、限流或上游錯誤的說明。 */
export type TurnProblem =
  | { kind: 'stopped' }
  | { kind: 'failed'; message: string }
  | { kind: 'degraded' };

export class TurnStoppedError extends Error {
  constructor() {
    super('Turn stopped by user');
    this.name = 'TurnStoppedError';
  }
}

export function throwIfStopped(signal: AbortSignal | undefined): void {
  if (signal?.aborted) throw new TurnStoppedError();
}

/**
 * 等待 `work`；在 `canLeave()` 為真時被停止就立刻以 TurnStoppedError 結束，不等 `work`。
 * `canLeave()` 為假代表底層工作已經開始，要等它真的收尾。
 */
export async function waitUnlessStopped<T>(
  work: Promise<T>,
  signal: AbortSignal | undefined,
  canLeave: () => boolean = () => true
): Promise<T> {
  if (!signal) return work;
  let onAbort: () => void = () => {};
  const stopped = new Promise<never>((_resolve, reject) => {
    onAbort = () => {
      if (canLeave()) reject(new TurnStoppedError());
    };
    if (signal.aborted) onAbort();
    else signal.addEventListener('abort', onAbort, { once: true });
  });
  try {
    return await Promise.race([work, stopped]);
  } finally {
    signal.removeEventListener('abort', onAbort);
  }
}
