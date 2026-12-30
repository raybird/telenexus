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
