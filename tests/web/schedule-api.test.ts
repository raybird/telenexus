// issue 0034 步驟 4（SCN-006、SCN-007）：排程預覽、欄位檢查與下次執行時間。
import test from 'node:test';
import assert from 'node:assert/strict';
import { withWebServer } from './helpers/web-server.js';

const send = (url: string, method: string, body: unknown) =>
  fetch(url, {
    method,
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify(body)
  });
// eslint-disable-next-line @typescript-eslint/no-explicit-any
const json = async (res: Response): Promise<any> => res.json();

/** 台北時間固定是 UTC+8，用位移換算，不沿用程式的時區計算。 */
const taipei = (ms: number) => new Date(ms + 8 * 3600_000);

test('SCN-006：預覽依排程的時區列出接下來的執行時間', async () => {
  await withWebServer({}, async ({ base, memory }) => {
    const daily = await json(
      await send(`${base}/api/schedules/preview`, 'POST', { cron: '30 9 * * *' })
    );
    assert.equal(daily.timezone, 'Asia/Taipei');
    assert.equal(daily.runs.length, 3);
    for (const run of daily.runs) {
      assert.equal(taipei(run).getUTCHours(), 9);
      assert.equal(taipei(run).getUTCMinutes(), 30);
      assert.ok(run > Date.now());
    }
    assert.equal(daily.runs[1] - daily.runs[0], 24 * 3600_000);

    const weekly = await json(
      await send(`${base}/api/schedules/preview`, 'POST', { cron: '0 8 * * 1,4' })
    );
    for (const run of weekly.runs) assert.ok([1, 4].includes(taipei(run).getUTCDay()));

    const hourly = await json(
      await send(`${base}/api/schedules/preview`, 'POST', { cron: '15 * * * *' })
    );
    assert.equal(hourly.runs[1] - hourly.runs[0], 3600_000);
    assert.equal(memory.getUserSchedules('web-user').length, 0, '預覽不會建立排程');
  });
});

test('SCN-006：cron 不正確或永遠不會執行時指出 cron 欄位', async () => {
  await withWebServer({}, async ({ base, memory }) => {
    for (const cron of [
      '',
      'abc',
      '0 9 * *',
      '0 0 9 * * *',
      '61 * * * *',
      '0 25 * * *',
      '0 0 30 2 *'
    ]) {
      const preview = await send(`${base}/api/schedules/preview`, 'POST', { cron });
      assert.equal(preview.status, 400, cron);
      assert.ok((await json(preview)).fields.cron, cron);

      const create = await send(`${base}/api/schedules`, 'POST', { name: 'n', cron, prompt: 'p' });
      assert.equal(create.status, 400, cron);
      assert.deepEqual(Object.keys((await json(create)).fields), ['cron'], cron);
    }
    assert.equal(memory.getUserSchedules('web-user').length, 0);
  });
});

test('SCN-006：空白欄位逐一指出，而且不儲存', async () => {
  await withWebServer({}, async ({ base, memory }) => {
    const res = await send(`${base}/api/schedules`, 'POST', {
      name: ' ',
      cron: '0 9 * * *',
      prompt: ''
    });
    assert.equal(res.status, 400);
    assert.deepEqual(Object.keys((await json(res)).fields), ['name', 'prompt']);
    const wrongType = await send(`${base}/api/schedules`, 'POST', {
      name: 5,
      cron: null,
      prompt: []
    });
    assert.equal(wrongType.status, 400);
    assert.deepEqual(Object.keys((await json(wrongType)).fields), ['name', 'cron', 'prompt']);
    assert.equal(memory.getUserSchedules('web-user').length, 0);
  });
});

test('SCN-006／007：清單帶下次執行時間；停用後沒有；修改失敗時原排程不變', async () => {
  await withWebServer({}, async ({ base, memory }) => {
    const created = await json(
      await send(`${base}/api/schedules`, 'POST', {
        name: '早報',
        cron: '0 9 * * *',
        prompt: '整理新聞'
      })
    );
    const list = async () => json(await fetch(`${base}/api/schedules`));
    const first = await list();
    assert.equal(first.timezone, 'Asia/Taipei');
    assert.equal(taipei(first.items[0].nextRun).getUTCHours(), 9);

    const bad = await send(`${base}/api/schedules/${created.id}`, 'PUT', {
      name: 'x',
      cron: 'bad',
      prompt: 'y'
    });
    assert.equal(bad.status, 400);
    assert.equal(memory.getScheduleById(created.id)?.name, '早報');

    const good = await send(`${base}/api/schedules/${created.id}`, 'PUT', {
      name: '晚報',
      cron: '0 21 * * *',
      prompt: '整理新聞'
    });
    assert.equal(good.status, 200);
    assert.equal(taipei((await list()).items[0].nextRun).getUTCHours(), 21);

    await send(`${base}/api/schedules/toggle`, 'POST', { id: created.id, isActive: false });
    assert.equal((await list()).items[0].nextRun, null);
  });
});
