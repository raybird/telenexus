// issue 0034 步驟 5（SCN-005）：停止回覆要真的結束背後的工作，也不波及別人的工作。
import test from 'node:test';
import assert from 'node:assert/strict';
import type { AIAgent, AIAgentOptions } from '../../src/core/agent.js';
import type { AgentEvent, AgentStructuredResult } from '../../src/core/agent-result.js';
import { executionQueue } from '../../src/core/execution-queue.js';
import { withWebServer } from './helpers/web-server.js';

const sleep = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));
// eslint-disable-next-line @typescript-eslint/no-explicit-any
type Sse = { event: string; data: any };

/** 回覆會一直跑到被取消；取消後還要一段時間才真的結束，像終止子程序一樣。 */
class SlowAgent implements AIAgent {
  running = 0;
  prompts: string[] = [];
  signals: AbortSignal[] = [];
  chat = async () => 'unused';
  summarize = async () => 'summary';
  async streamChat(
    prompt: string,
    options: AIAgentOptions | undefined,
    onEvent: (event: AgentEvent) => Promise<void> | void
  ): Promise<AgentStructuredResult> {
    this.prompts.push(prompt);
    if (options?.signal) this.signals.push(options.signal);
    this.running += 1;
    try {
      if (prompt.includes('爆炸')) throw new Error('上游連線中斷');
      if (prompt.includes('限流')) {
        await onEvent({ type: 'done', text: '請稍後再試' });
        return {
          provider: 'opencode',
          text: '請稍後再試',
          failure: { kind: 'rate-limit', message: '429' }
        };
      }
      await onEvent({ type: 'delta', text: '開頭' });
      if (prompt.includes('短')) {
        await onEvent({ type: 'done', text: '完成' });
        return { provider: 'opencode', text: '完成' };
      }
      for (let i = 0; i < 400 && !options?.signal?.aborted; i += 1) await sleep(10);
      await sleep(60);
      await onEvent({ type: 'done', text: '⏹️ 任務已被使用者中止。' });
      return { provider: 'opencode', text: '⏹️ 任務已被使用者中止。' };
    } finally {
      this.running -= 1;
    }
  }
}

async function* readSse(res: Response): AsyncGenerator<Sse> {
  let buffer = '';
  for await (const chunk of res.body!.pipeThrough(new TextDecoderStream())) {
    buffer += chunk;
    for (let end = buffer.indexOf('\n\n'); end !== -1; end = buffer.indexOf('\n\n')) {
      const block = buffer.slice(0, end);
      buffer = buffer.slice(end + 2);
      yield {
        event: /^event: (.*)$/m.exec(block)?.[1] ?? '',
        data: JSON.parse(/^data: (.*)$/m.exec(block)?.[1] ?? '{}')
      };
    }
  }
}

const post = (url: string, body: unknown) =>
  fetch(url, {
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify(body)
  });

async function collect(res: Response): Promise<Sse[]> {
  const events: Sse[] = [];
  for await (const item of readSse(res)) events.push(item);
  return events;
}

test('SCN-005：停止後工作真的結束，可以立刻送下一則，也不記成系統錯誤', async () => {
  const agent = new SlowAgent();
  await withWebServer({ userAgent: agent }, async ({ base, memory, issues }) => {
    let last: Sse | undefined;
    let requestId = '';
    for await (const item of readSse(await post(`${base}/api/chat/stream`, { message: '長文' }))) {
      last = item;
      if (item.event === 'start') {
        requestId = item.data.requestId;
        assert.ok(requestId);
      }
      if (item.event === 'chunk') {
        assert.equal(agent.running, 1);
        assert.equal((await post(`${base}/api/chat/stop`, { requestId: 'unknown' })).status, 404);
        assert.equal(agent.signals[0]?.aborted, false, '別的編號不會停掉這一則');
        assert.equal((await post(`${base}/api/chat/stop`, { requestId })).status, 200);
      }
      // 收到結束事件時，底層工作已經結束
      if (item.event === 'stopped') assert.equal(agent.running, 0);
    }
    assert.equal(last?.event, 'stopped');
    assert.equal(executionQueue.getStatus('web-user').running, false);
    assert.deepEqual(issues, []);
    const roles = memory.getRecentMessages('web-user', 10).map((item) => item.role);
    assert.deepEqual(roles, ['user'], '停止的回覆不存成模型的回答');

    const next = await collect(await post(`${base}/api/chat/stream`, { message: '短' }));
    assert.equal(next.at(-1)?.event, 'done');
    assert.equal(next.at(-1)?.data.reply, '完成');
  });
});

test('SCN-005：排隊中的訊息可以停止，不影響正在執行的排程', async () => {
  const agent = new SlowAgent();
  await withWebServer({ userAgent: agent }, async ({ base }) => {
    let finishSchedule: () => void = () => {};
    let scheduleAborted = false;
    const schedule = executionQueue.enqueue('web-user', 'scheduler-task', 'low', ({ signal }) => {
      signal.addEventListener('abort', () => (scheduleAborted = true));
      return new Promise<string>((resolve) => (finishSchedule = () => resolve('排程完成')));
    });

    let last: Sse | undefined;
    for await (const item of readSse(await post(`${base}/api/chat/stream`, { message: '長文' }))) {
      last = item;
      if (item.event === 'start') {
        await sleep(80);
        await post(`${base}/api/chat/stop`, { requestId: item.data.requestId });
      }
    }
    assert.equal(last?.event, 'stopped', '不必等排程跑完');
    finishSchedule();
    assert.equal(await schedule, '排程完成');
    assert.equal(scheduleAborted, false);
    await sleep(30);
    assert.deepEqual(agent.prompts, [], '停止的訊息輪到時不會再執行');
  });
});

for (const summaryStarted of [false, true]) {
  const when = summaryStarted ? '摘要進行中' : '摘要還在排隊';
  test(`SCN-005：會先產生摘要的訊息，${when}時也能立刻停止，訊息仍存入記憶`, async () => {
    const agent = new SlowAgent();
    let summaries = 0;
    agent.summarize = async (_text?: string, options?: AIAgentOptions) => {
      summaries += 1;
      for (let i = 0; i < 300 && !options?.signal?.aborted; i += 1) await sleep(10);
      return 'summary';
    };
    await withWebServer(
      { userAgent: agent, shouldSummarize: () => true },
      async ({ base, memory }) => {
        let finishSchedule: () => void = () => {};
        const schedule = summaryStarted
          ? Promise.resolve('')
          : executionQueue.enqueue(
              'web-user',
              'scheduler-task',
              'low',
              () => new Promise<string>((resolve) => (finishSchedule = () => resolve('')))
            );
        // 沒有修好時不要讓測試卡住，改由下面的時間判定失敗
        const giveUp = setTimeout(() => finishSchedule(), 3000);

        let stoppedAt = 0;
        let last: Sse | undefined;
        for await (const item of readSse(
          await post(`${base}/api/chat/stream`, { message: '長文' })
        )) {
          last = item;
          if (item.event === 'start') {
            await sleep(80);
            stoppedAt = Date.now();
            await post(`${base}/api/chat/stop`, { requestId: item.data.requestId });
          }
        }
        assert.equal(last?.event, 'stopped');
        assert.ok(Date.now() - stoppedAt < 1000, '不必等前面的工作或摘要跑完');
        assert.equal(summaries, summaryStarted ? 1 : 0);
        assert.deepEqual(
          memory.getRecentMessages('web-user', 10).map((item) => item.content),
          ['長文']
        );
        clearTimeout(giveUp);
        finishSchedule();
        await schedule;
        await sleep(30);
        assert.equal(summaries, summaryStarted ? 1 : 0, '輪到時不再產生摘要');
        assert.deepEqual(agent.prompts, []);
      }
    );
  });
}

test('SCN-005：失敗時回報原因；降級的回覆標示為失敗', async () => {
  const agent = new SlowAgent();
  await withWebServer({ userAgent: agent }, async ({ base }) => {
    const failed = (await collect(await post(`${base}/api/chat/stream`, { message: '爆炸' }))).at(
      -1
    );
    assert.equal(failed?.event, 'error');
    assert.match(failed?.data.error, /上游連線中斷/);

    const degraded = (await collect(await post(`${base}/api/chat/stream`, { message: '限流' }))).at(
      -1
    );
    assert.equal(degraded?.event, 'done');
    assert.equal(degraded?.data.reply, '請稍後再試');
    assert.equal(degraded?.data.failed, true);
  });
});

test('SCN-005：關閉頁面不等於停止，回覆照常存入記憶', async () => {
  const agent = new SlowAgent();
  await withWebServer({ userAgent: agent }, async ({ base, memory }) => {
    const abort = new AbortController();
    const res = await fetch(`${base}/api/chat/stream`, {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify({ message: '短' }),
      signal: abort.signal
    });
    assert.equal(res.status, 200);
    abort.abort();
    for (let i = 0; i < 100 && memory.getRecentMessages('web-user', 10).length < 2; i += 1) {
      await sleep(10);
    }
    assert.deepEqual(
      memory
        .getRecentMessages('web-user', 10)
        .map((item) => item.role)
        .sort(),
      ['model', 'user']
    );
  });
});
