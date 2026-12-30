// issue 0034 步驟 1（SCN-002、SCN-003）：對實際啟動的 Web Console 送請求，確認誰進得來。
import test from 'node:test';
import assert from 'node:assert/strict';
import { rawRequest, withWebServer } from './helpers/web-server.js';

const TOKEN = 'test-token-0034';
const SCHEDULE = JSON.stringify({ name: '入侵', cron: '0 9 * * *', prompt: 'x' });

test('SCN-002：開啟內網信任時，實際從本機連入的請求不必帶 token', async () => {
  await withWebServer({ authToken: TOKEN, trustPrivateNetwork: true }, async ({ port }) => {
    assert.equal((await rawRequest(port, {})).status, 200);
  });
});

test('SCN-002：請求自稱來自內網不算數，經代理轉送的一律要 token', async () => {
  await withWebServer({ authToken: TOKEN, trustPrivateNetwork: true }, async ({ port, memory }) => {
    const forwarded: Record<string, string>[] = [
      { 'x-forwarded-for': '192.168.1.5' },
      { 'x-forwarded-for': '203.0.113.9' },
      { forwarded: 'for=192.168.1.5' },
      { 'x-real-ip': '10.0.0.2' },
      { 'x-forwarded-host': 'localhost' },
      { 'cf-connecting-ip': '127.0.0.1' },
      { via: '1.1 proxy' }
    ];
    for (const headers of forwarded) {
      const res = await rawRequest(port, {
        method: 'POST',
        path: '/api/schedules',
        headers: { ...headers, 'content-type': 'application/json' },
        body: SCHEDULE
      });
      assert.equal(res.status, 401, JSON.stringify(headers));
    }
    assert.equal(memory.getUserSchedules('web-user').length, 0);

    const withToken = await rawRequest(port, {
      headers: { 'x-forwarded-for': '203.0.113.9', authorization: `Bearer ${TOKEN}` }
    });
    assert.equal(withToken.status, 200);
  });
});

test('SCN-002：沒有開啟內網信任時，沒帶有效 token 一律拒絕', async () => {
  await withWebServer({ authToken: TOKEN }, async ({ port }) => {
    const attempts: Record<string, string>[] = [
      {},
      { host: 'localhost' },
      { host: '127.0.0.1' },
      { 'x-forwarded-for': '127.0.0.1' },
      { authorization: 'Bearer wrong' },
      { authorization: TOKEN }
    ];
    for (const headers of attempts) {
      for (const path of [
        '/api/health',
        '/api/status',
        '/api/memory/export',
        '/api/debug/version'
      ]) {
        assert.equal((await rawRequest(port, { path, headers })).status, 401, path);
      }
    }
    assert.equal((await rawRequest(port, { path: '/api/health?token=wrong' })).status, 401);
    assert.equal((await rawRequest(port, { path: `/api/health?token=${TOKEN}` })).status, 200);
    assert.equal(
      (await rawRequest(port, { headers: { authorization: `Bearer ${TOKEN}` } })).status,
      200
    );
  });
});

for (const config of [
  { name: '沒有設定 token', options: {} },
  { name: '有 token 並開啟內網信任', options: { authToken: TOKEN, trustPrivateNetwork: true } }
]) {
  test(`SCN-003：其他網站的頁面不能操作（${config.name}）`, async () => {
    await withWebServer(config.options, async ({ port, memory }) => {
      const host = `127.0.0.1:${port}`;
      const foreign: Record<string, string>[] = [
        { origin: 'https://evil.example' },
        { origin: 'null' },
        { origin: 'http://127.0.0.1:1' },
        { origin: `http://localhost:${port}` },
        { 'sec-fetch-site': 'cross-site' },
        // 同一台電腦上另一個連接埠的網頁算 same-site，一樣不能操作
        { 'sec-fetch-site': 'same-site' }
      ];
      for (const headers of foreign) {
        for (const target of ['/api/schedules', '/api/chat', '/api/chat/stream', '/api/reflect']) {
          const res = await rawRequest(port, {
            method: 'POST',
            path: target,
            // text/plain 是瀏覽器不必先問過伺服器就能跨站送出的格式
            headers: { host, 'content-type': 'text/plain', ...headers },
            body: target === '/api/schedules' ? SCHEDULE : JSON.stringify({ message: 'hi' })
          });
          assert.equal(res.status, 403, `${target} ${JSON.stringify(headers)}`);
        }
        const read = await rawRequest(port, {
          path: '/api/memory/export',
          headers: { host, ...headers }
        });
        assert.equal(read.status, 403);
      }
      assert.equal(memory.getUserSchedules('web-user').length, 0);
      assert.equal(memory.getStats('web-user').totalMessages, 0);
    });
  });
}

test('SCN-003：只接受 localhost、IP 位址與已登記的主機名稱', async () => {
  await withWebServer({ allowedHosts: ['nexus.lan'] }, async ({ port }) => {
    const statusFor = async (host: string) =>
      (await rawRequest(port, { headers: { host } })).status;
    for (const host of [
      `localhost:${port}`,
      'localhost',
      `127.0.0.1:${port}`,
      '192.168.1.20:3030',
      `[::1]:${port}`,
      'nexus.lan:3030',
      'NEXUS.LAN'
    ]) {
      assert.equal(await statusFor(host), 200, host);
    }
    for (const host of [
      'rebind.example',
      `rebind.example:${port}`,
      'localhost.evil.example',
      '127.0.0.1.evil.example',
      'evil-nexus.lan'
    ]) {
      assert.equal(await statusFor(host), 403, host);
    }
  });
});

test('SCN-003：同一個網站的頁面、直接開啟與指令工具正常使用；帶有效 token 時不限主機名稱', async () => {
  await withWebServer({ authToken: TOKEN, trustPrivateNetwork: true }, async ({ port }) => {
    const host = `127.0.0.1:${port}`;
    const allowed: Record<string, string>[] = [
      { host },
      { host, 'sec-fetch-site': 'none' },
      { host, 'sec-fetch-site': 'same-origin' },
      { host, origin: `http://${host}` },
      { host: 'nexus.example', authorization: `Bearer ${TOKEN}` },
      {
        host: 'nexus.example',
        origin: 'https://nexus.example',
        'x-forwarded-for': '203.0.113.9',
        authorization: `Bearer ${TOKEN}`
      }
    ];
    for (const headers of allowed) {
      assert.equal((await rawRequest(port, { headers })).status, 200, JSON.stringify(headers));
    }
  });
});

test('格式錯誤的網址或主機名稱回 4xx，服務繼續運作', async () => {
  await withWebServer({}, async ({ port }) => {
    for (const request of [
      { path: '//' },
      { path: '/app/%' },
      { path: '/api/health', headers: { host: 'a b' } }
    ]) {
      const { status } = await rawRequest(port, request);
      assert.ok(status >= 400 && status < 500, `${request.path} → ${status}`);
    }
    assert.equal((await rawRequest(port, {})).status, 200);
  });
});
