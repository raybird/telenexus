import assert from 'node:assert/strict';
import { existsSync, readFileSync } from 'node:fs';
import { join } from 'node:path';
import test from 'node:test';

// issue 0032 SCN-007、SCN-008：bot 的指引檔與開發 agent 的指引檔分開。根目錄 AGENTS.md 會被 `gitnexus analyze`
// 改寫，bot 讀的是 bot/AGENTS.md（compose 掛成 /app/workspace/AGENTS.md），tao-of-opencode 的區塊全部移除。
const repo = new URL('../../', import.meta.url).pathname;
const read = (path: string) => readFileSync(join(repo, path), 'utf8');
const BOT_GUIDE = 'bot/AGENTS.md';
const MOUNT = `./${BOT_GUIDE}:/app/workspace/AGENTS.md:ro`;

test('SCN-008 bot 指引檔存在，不含 GitNexus 區塊，記憶命令只用包裝命令', () => {
  assert.ok(existsSync(join(repo, BOT_GUIDE)), `${BOT_GUIDE} 不存在`);
  const guide = read(BOT_GUIDE);
  assert.doesNotMatch(guide, /gitnexus/i);
  assert.doesNotMatch(guide, /dist\/tools/);
  assert.match(guide, /telenexus-memory search/);
  assert.match(guide, /telenexus-memory forget/);
});

test('SCN-007 AGENTS.md、CLAUDE.md、bot 指引檔都沒有 tao-of-opencode 的區塊或引用', () => {
  for (const path of ['AGENTS.md', 'CLAUDE.md', BOT_GUIDE]) {
    if (!existsSync(join(repo, path))) assert.fail(`${path} 不存在`);
    assert.doesNotMatch(read(path), /tao:start|tao:end|tao-of-opencode|Orchestrator 協議/, path);
  }
});

for (const compose of ['docker-compose.yml', 'docker-compose.release.yml']) {
  test(`SCN-008 ${compose} 的兩個服務都把 bot 指引檔掛成 workspace 的 AGENTS.md，不再掛根目錄 AGENTS.md`, () => {
    const content = read(compose);
    assert.equal(content.split(MOUNT).length - 1, 2, `${compose} 要有兩處 ${MOUNT}`);
    assert.doesNotMatch(content, /- \.\/AGENTS\.md:/);
  });
}

test('SCN-008 release bundle 帶著 bot 指引檔，路徑與 compose 的掛載來源相同', () => {
  const release = read('.github/workflows/release.yml');
  assert.match(release, /mkdir -p [^\n]*dist\/telenexus-docker\/bot(\s|$)/m);
  assert.match(release, /cp bot\/AGENTS\.md dist\/telenexus-docker\/bot\/AGENTS\.md/);
  assert.doesNotMatch(release, /cp AGENTS\.md/);
});
