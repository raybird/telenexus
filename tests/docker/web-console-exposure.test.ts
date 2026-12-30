// issue 0034 步驟 2（SCN-001、SCN-004）：Web Console 預設只開放本機。
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { spawn } from 'node:child_process';
import yaml from 'js-yaml';
import { withWebServer } from '../web/helpers/web-server.js';
import {
  isLoopbackAddress,
  parseAllowedHosts,
  resolvePublishAddress
} from '../../src/web/request-guard.js';

const ROOT = path.resolve(import.meta.dirname, '../..');
type Compose = {
  services: Record<string, { ports?: string[]; environment?: Record<string, string> }>;
};

for (const file of ['docker-compose.yml', 'docker-compose.release.yml']) {
  test(`SCN-001：${file} 的 Web Console 預設只綁本機，其他服務不對主機開放`, () => {
    const { services } = yaml.load(fs.readFileSync(path.join(ROOT, file), 'utf8')) as Compose;
    assert.deepEqual(services.telenexus?.ports, [
      '${WEB_PUBLISH_ADDR:-127.0.0.1}:${WEB_PORT:-3030}:${WEB_PORT:-3030}'
    ]);
    assert.equal(
      services.telenexus?.environment?.WEB_HOST_PUBLISH_ADDR,
      '${WEB_PUBLISH_ADDR:-127.0.0.1}'
    );
    for (const [name, service] of Object.entries(services)) {
      if (name !== 'telenexus') assert.equal(service.ports, undefined, name);
    }
  });
}

test('SCN-001：.env.example 沒有替使用者開放對外連線', () => {
  const lines = fs.readFileSync(path.join(ROOT, '.env.example'), 'utf8').split('\n');
  assert.ok(!lines.some((line) => /^WEB_(PUBLISH_ADDR|BIND)=/.test(line)));
});

test('SCN-004：只有本機位址不算對外開放', () => {
  for (const value of ['127.0.0.1', '127.0.1.1', '::1', '[::1]', 'localhost']) {
    assert.equal(isLoopbackAddress(value), true, value);
  }
  for (const value of ['0.0.0.0', '::', '192.168.1.5', 'nexus.lan', '127.evil.example']) {
    assert.equal(isLoopbackAddress(value), false, value);
  }
  // 直接在主機執行時，WEB_PUBLISH_ADDR 沒有作用，看程式監聽的位址
  assert.equal(resolvePublishAddress({ WEB_PUBLISH_ADDR: '127.0.0.1' }, '0.0.0.0'), '0.0.0.0');
  assert.equal(
    resolvePublishAddress({ WEB_HOST_PUBLISH_ADDR: '127.0.0.1' }, '0.0.0.0'),
    '127.0.0.1'
  );
});

test('SCN-003：登記主機名稱時可以帶連接埠', () => {
  assert.deepEqual(parseAllowedHosts(' Nexus.lan:3030, ,b.example '), ['nexus.lan', 'b.example']);
});

for (const file of ['docker-compose.yml', 'docker-compose.release.yml', 'docker-compose.dev.yml']) {
  test(`SCN-002：${file} 的健康檢查在必須帶 token 時仍判定服務正常，服務停了才失敗`, async () => {
    type Health = { services: Record<string, { healthcheck?: { test: string[] } }> };
    const source = fs
      .readFileSync(path.join(ROOT, file), 'utf8')
      .replaceAll(/!(reset|override)\b/g, '');
    const { services } = yaml.load(source) as Health;
    const [, command = '', ...args] = services.telenexus?.healthcheck?.test ?? [];
    const run = (port: number) =>
      new Promise<number | null>((resolve) => {
        const replaced = args.map((arg) =>
          arg.replace('${WEB_PORT:-3030}', String(port)).replace(':3030/', `:${port}/`)
        );
        spawn(command, replaced, { stdio: 'ignore' }).on('close', resolve);
      });
    let used = 0;
    await withWebServer({ authToken: 'secret' }, async ({ port }) => {
      used = port;
      assert.equal(await run(port), 0);
    });
    await withWebServer({}, async ({ port }) => assert.equal(await run(port), 0));
    assert.equal(await run(used), 1);
  });
}
