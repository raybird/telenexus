// issue 0034：頁面外殼與靜態檔。
import test from 'node:test';
import assert from 'node:assert/strict';
import { rawRequest, withWebServer } from './helpers/web-server.js';

test('SCN-003：頁面不能被其他網站嵌入，也不載入外部資源', async () => {
  await withWebServer({}, async ({ port }) => {
    const res = await rawRequest(port, { path: '/' });
    assert.equal(res.status, 200);
    const csp = String(res.headers['content-security-policy'] ?? '');
    assert.match(csp, /frame-ancestors 'none'/);
    assert.match(csp, /script-src 'self'(;|$)/);
    assert.equal(res.headers['x-frame-options'], 'DENY');
    assert.doesNotMatch(res.body, /https?:\/\/(?!www\.w3\.org)/);
  });
});

test('處理請求時發生沒接住的例外：回 500 並留下紀錄，服務繼續運作', async () => {
  const listModels = async (): Promise<never> => {
    throw new Error('測試用例外');
  };
  await withWebServer({ listModels }, async ({ port, issues }) => {
    assert.equal((await rawRequest(port, { path: '/api/models' })).status, 500);
    assert.deepEqual(issues, ['web:request']);
    assert.equal((await rawRequest(port, {})).status, 200);
  });
});

test('SCN-004：對外開放又沒有 token 時，頁面設定帶有警告旗標', async () => {
  const configOf = (body: string) =>
    JSON.parse(
      /<script type="application\/json" id="appConfig">([\s\S]*?)<\/script>/.exec(body)?.[1] ?? ''
    );
  await withWebServer({ exposedWithoutToken: true }, async ({ port }) => {
    assert.equal(configOf((await rawRequest(port, { path: '/' })).body).exposedWithoutToken, true);
  });
  await withWebServer({}, async ({ port }) => {
    assert.equal(configOf((await rawRequest(port, { path: '/' })).body).exposedWithoutToken, false);
  });
});

test('SCN-010：頁面引用的每個模組與樣式都拿得到', async () => {
  await withWebServer({}, async ({ port }) => {
    const seen = new Set<string>();
    const visit = async (url: string): Promise<void> => {
      if (seen.has(url)) return;
      seen.add(url);
      const res = await rawRequest(port, { path: url });
      assert.equal(res.status, 200, url);
      for (const match of res.body.matchAll(/^(?:import|\} from) .*?'(\.[^']+)';$/gm)) {
        await visit(new URL(match[1] ?? '', `http://x${url}`).pathname);
      }
    };
    await visit('/app/styles.css');
    await visit('/app/main.js');
    assert.ok(seen.size >= 18, [...seen].join('\n'));
  });
});
