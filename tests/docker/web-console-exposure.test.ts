// issue 0034 步驟 2（SCN-001、SCN-004）：Web Console 預設只開放本機。
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import yaml from 'js-yaml';
import { isLoopbackAddress, parseAllowedHosts } from '../../src/web/request-guard.js';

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
      services.telenexus?.environment?.WEB_PUBLISH_ADDR,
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
  assert.deepEqual(parseAllowedHosts(' Nexus.lan, ,b.example '), ['nexus.lan', 'b.example']);
});
