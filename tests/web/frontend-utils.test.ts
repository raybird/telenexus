// issue 0034：前端的純函式（不需要瀏覽器）。
import test from 'node:test';
import assert from 'node:assert/strict';
import { toStructuredStatus } from '../../src/web/server.js';
import path from 'node:path';
import { pathToFileURL } from 'node:url';

const load = (file: string) =>
  import(pathToFileURL(path.resolve(import.meta.dirname, '../../src/web/public/app', file)).href);
const { buildCron, describeCron, parseCron } = await load('utils/cron.js');
const { renderMarkdownToHtml } = await load('utils/markdown.js');
const { formatRunTime, runnerSuccessRate } = await load('utils/format.js');
const { createHistoryPager } = await load('utils/history-pager.js');
const { describeModelHealth } = await load('views/status.js');

test('issue 0038 AC-2、AC-5：狀態頁照實顯示模型健康，尚未檢查時不標成有問題', () => {
  const empty = {
    runtime: '',
    scheduler: '',
    error: '',
    runner: '',
    memory: '',
    memoria: '',
    memoryIntent: '',
    promptSession: ''
  };
  const shown = (health: string) => {
    const status = toStructuredStatus({ ...empty, provider: `- Model Health: ${health}` });
    return describeModelHealth((status.provider as { model_health?: string }).model_health);
  };
  assert.deepEqual(shown('✅ healthy'), { text: '正常', bad: false });
  assert.deepEqual(shown('尚未檢查這個模型'), { text: '尚未檢查這個模型', bad: false });
  assert.deepEqual(shown('🚨 failing (since 2026/12/31 下午1:20:31)'), {
    text: '🚨 failing (since 2026/12/31 下午1:20:31)',
    bad: true
  });
  assert.deepEqual(describeModelHealth(undefined), { text: '尚未檢查', bad: false });
  // AC-5：完全沒有檢查紀錄時，快照寫的是「(尚未檢查)」
  assert.deepEqual(shown('(尚未檢查)'), { text: '(尚未檢查)', bad: false });
});

test('SCN-006：每小時、每天、每週與自訂都產生對應的 cron', () => {
  assert.equal(buildCron({ mode: 'hourly', minute: '5' }), '5 * * * *');
  assert.equal(buildCron({ mode: 'daily', time: '09:05' }), '5 9 * * *');
  assert.equal(
    buildCron({ mode: 'weekly', time: '00:30', days: ['0', '3', '1'] }),
    '30 0 * * 0,1,3'
  );
  assert.equal(buildCron({ mode: 'custom', custom: ' */5 * * * * ' }), '*/5 * * * *');
});

test('SCN-006：沒填完整時回傳空字串，不會拼出錯的 cron', () => {
  assert.equal(buildCron({ mode: 'hourly', minute: '' }), '');
  assert.equal(buildCron({ mode: 'daily', time: '' }), '');
  assert.equal(buildCron({ mode: 'weekly', time: '09:00', days: [] }), '');
});

test('SCN-007：開啟表單再儲存，原本的 cron 一字不差', () => {
  const crons = [
    ['15 * * * *', 'hourly'],
    ['0 9 * * *', 'daily'],
    ['0 8 * * 1,4', 'weekly'],
    ['0 8 * * 4,1', 'custom'],
    ['0 8 * * 1,1', 'custom'],
    ['0 8 * * 7', 'custom'],
    ['0 8 * * 1-5', 'custom'],
    ['00 09 * * *', 'custom'],
    ['0  9 * * *', 'custom'],
    ['*/10 * * * *', 'custom'],
    ['0 9 1 * *', 'custom'],
    ['0 25 * * *', 'custom'],
    ['60 * * * *', 'custom']
  ];
  for (const [cron, mode] of crons) {
    const parsed = parseCron(cron);
    assert.equal(parsed.mode, mode, cron);
    assert.equal(buildCron(parsed), cron, cron);
  }
});

test('清單以中文描述頻率，認不出來的顯示原本的 cron', () => {
  assert.equal(describeCron('5 * * * *'), '每小時的 05 分');
  assert.equal(describeCron('30 9 * * *'), '每天 09:30');
  assert.equal(describeCron('0 8 * * 0,1,4'), '每週一、四、日 08:00');
  assert.equal(describeCron('0 9 * * 1-5'), '自訂：0 9 * * 1-5');
});

test('執行時間以排程的時區顯示', () => {
  const at = Date.UTC(2026, 11, 31, 1, 30);
  assert.match(formatRunTime(at, 'Asia/Taipei'), /12\/31.*09:30/);
  assert.match(formatRunTime(at, 'America/New_York'), /12\/30.*20:30/);
});

test('Markdown 不會讓內容變成標籤或屬性；網址的 & 保持正確', () => {
  const html = renderMarkdownToHtml(
    '<img src=x onerror=alert(1)> [a](https://x.example/"onclick="alert(1)) [b](https://x.example/?p=1&q=2) [c](javascript:alert(1))'
  );
  assert.doesNotMatch(html, /<img/);
  assert.doesNotMatch(html, /"onclick/);
  assert.doesNotMatch(html, /href="javascript/);
  assert.match(html, /href="https:\/\/x\.example\/\?p=1&amp;q=2"/);
});

/** 時間由 `total` 往 1 遞減的歷史；每次讀取延遲 5 毫秒。 */
function historyOf(total: number) {
  const calls: number[] = [];
  const seen: number[] = [];
  const fetchPage = async (before: number, limit: number) => {
    calls.push(before);
    await new Promise((resolve) => setTimeout(resolve, 5));
    const newest = before ? before - 1 : total;
    const items = Array.from({ length: Math.min(limit, newest) }, (_, i) => ({
      timestamp: newest - i
    }));
    return { items, hasMore: newest > limit, nextBeforeTimestamp: items.at(-1)?.timestamp };
  };
  const onPage = (items: { timestamp: number }[]) =>
    void seen.push(...items.map((i) => i.timestamp));
  return { calls, seen, pager: createHistoryPager(fetchPage, onPage) };
}

test('SCN-010：載入中跳到日期會等同一個請求，不會卡死或重複載入', { timeout: 3000 }, async () => {
  const { calls, seen, pager } = historyOf(100);
  const first = pager.loadOlder(10);
  await pager.loadUntil((oldest: number) => oldest < 75, 10);
  await first;
  assert.deepEqual(calls, [0, 91, 81]);
  assert.deepEqual(
    seen,
    Array.from({ length: 30 }, (_, i) => 100 - i)
  );
});

test(
  'SCN-010：連續跳轉時較早的停下來；到底、沒有進展或讀取失敗也會結束',
  { timeout: 3000 },
  async () => {
    const twice = historyOf(100);
    let cancelled = false;
    const earlier = twice.pager.loadUntil(
      () => false,
      10,
      () => cancelled
    );
    cancelled = true;
    await Promise.all([earlier, twice.pager.loadUntil((oldest: number) => oldest < 85, 10)]);
    assert.equal(twice.calls.length, 2);

    const all = historyOf(25);
    await all.pager.loadUntil(() => false, 10);
    assert.equal(all.seen.length, 25);

    const stuck = createHistoryPager(
      async () => ({ items: [{ timestamp: 5 }], hasMore: true, nextBeforeTimestamp: 5 }),
      () => {}
    );
    await stuck.loadUntil(() => false, 10);

    let failures = 0;
    const failing = createHistoryPager(
      async () => {
        failures += 1;
        throw new Error('斷線');
      },
      () => {}
    );
    await assert.rejects(
      failing.loadUntil(() => false, 10),
      /斷線/
    );
    await assert.rejects(failing.loadOlder(10), /斷線/);
    assert.equal(failures, 2, '失敗後可以再試');
  }
);

test('runner 還沒有執行紀錄時沒有成功率，有失敗才顯示 0%', () => {
  const empty = {
    runtime: '',
    provider: '',
    scheduler: '',
    error: '',
    memory: '',
    memoria: '',
    memoryIntent: '',
    promptSession: ''
  };
  const rate = (runner: string) =>
    runnerSuccessRate(toStructuredStatus({ ...empty, runner }).runner);
  // runner 剛啟動就會寫出狀態檔，這時的 0.0% 不是失敗
  assert.equal(rate('- Total Requests: 0\n- Success Rate: 0.0%'), null);
  assert.equal(rate(''), null);
  assert.equal(rate('- Total Requests: 2\n- Success Rate: 0.0%'), 0);
  assert.equal(rate('- Total Requests: 3\n- Success Rate: 66.7%'), 66.7);
  assert.equal(runnerSuccessRate(undefined), null);
});
