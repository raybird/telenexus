import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';

const dockerfile = fs.readFileSync(
  path.resolve(import.meta.dirname, '../../docker/memoria.Dockerfile'),
  'utf8'
);

// Memoria 3.0.0 起 serve 預設只聽 127.0.0.1。漏設時容器內的 healthcheck 照樣是 healthy,
// 只有 telenexus 從另一個容器連不上,所以在這裡擋。
test('memoria 映像讓其他容器連得到服務', () => {
  const env = dockerfile.match(/^ENV (?:.*\\\n)*.*$/m)?.[0] ?? '';
  assert.match(env, /\bMEMORIA_HOST=0\.0\.0\.0\b/);
});

test('memoria 映像釘死確切版本', () => {
  assert.match(dockerfile, /npm install -g @raybird\.chen\/memoria@\d+\.\d+\.\d+$/m);
});
