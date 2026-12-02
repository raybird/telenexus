import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { existsSync, mkdtempSync, readFileSync, readdirSync, rmSync, symlinkSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import test from 'node:test';

// issue 0032：出貨的內建技能內容（SCN-006、SCN-007、SCN-010 的靜態部分；映像內實跑在 Task 5.1）。
// 部署的 /app/skills 只來自 release bundle，而 bundle 是 git checkout 的 skills/（release.yml `cp -R skills`），
// 所以被 .gitignore 擋掉的檔案不會出貨。
const repo = new URL('..', import.meta.url).pathname;
const skills = join(repo, 'skills');

function git(...args: string[]) {
  return spawnSync('git', args, { cwd: repo, encoding: 'utf8' });
}

test('SCN-006 bmad-astrology-expert 不含 tests/ 與含私人資料的 _wife_chart.js', () => {
  assert.equal(existsSync(join(skills, 'bmad-astrology-expert', 'tests')), false);
  assert.equal(git('ls-files', '--', 'skills/**/_wife_chart.js').stdout, '');
  assert.equal(git('ls-files', '--', 'skills/bmad-astrology-expert/tests').stdout, '');
});

test('SCN-006 內建技能的 data/ 目錄不被 .gitignore 擋掉（bmad 的 assets/data/ 會被 require）', () => {
  for (const path of ['skills/bmad-astrology-expert/assets/data/star-database.yaml', 'skills/any-skill/data/x.json']) {
    const result = git('check-ignore', '--no-index', '-q', path);
    assert.equal(result.status, 1, `${path} 被 .gitignore 擋掉`);
  }
  // 根目錄的執行期 data/ 仍要忽略。
  assert.equal(git('check-ignore', '--no-index', '-q', 'data/moltbot.db').status, 0);
});

test('SCN-006 bmad-astrology-expert 的每個檔案都已追蹤', () => {
  const untracked = git('ls-files', '--others', '--ignored', '--exclude-standard', '--', 'skills/').stdout.trim();
  assert.equal(untracked, '', `skills/ 底下有被忽略的檔案：\n${untracked}`);
});

test('SCN-007 tao-of-opencode 已移除，SCN-010 create-ts-cli 已收進', () => {
  const names = readdirSync(skills);
  assert.ok(!names.includes('tao-of-opencode'));
  assert.ok(existsSync(join(skills, 'create-ts-cli', 'SKILL.md')));
  assert.equal(git('ls-files', '--', 'skills/tao-of-opencode').stdout, '');
});

// 專案層的 link 指向 /app/skills，node 以真實路徑找最近的 package.json；映像的 /app/package.json 是 "type": "module"，
// bmad 的 CommonJS 腳本會因此無法執行。以前複製到 workspace/.opencode/skills，上層是 opencode 建的無 type package.json。
test('SCN-006 經由 symlink 執行 bmad：generate_chart | render_chart_grid 成功（skills/ 底下的 .js 是 CommonJS）', () => {
  const work = mkdtempSync(join(tmpdir(), 'issue32-bmad-'));
  try {
    symlinkSync(join(skills, 'bmad-astrology-expert'), join(work, 'bmad-astrology-expert'), 'dir');
    const scripts = join(work, 'bmad-astrology-expert', 'scripts');
    const chart = spawnSync(process.execPath, [join(scripts, 'generate_chart.js'), '--year', '1980', '--month', '12', '--day', '28', '--hour', '午', '--gender', 'male'], { cwd: work, encoding: 'utf8' });
    assert.equal(chart.status, 0, chart.stderr);
    const grid = spawnSync(process.execPath, [join(scripts, 'render_chart_grid.js')], { cwd: work, input: chart.stdout, encoding: 'utf8' });
    assert.equal(grid.status, 0, grid.stderr);
    assert.match(grid.stdout, /命宮/);
  } finally {
    rmSync(work, { recursive: true, force: true });
  }
});

// SCN-005：技能文件只用包裝命令，子命令與 CLI 的定義逐一相符（CLI 增減子命令時這裡會提醒同步文件）。
for (const [skill, cli] of [['memory', 'memory-cli'], ['scheduler', 'scheduler-cli']] as const) {
  test(`SCN-005 ${skill} 技能只用 telenexus-${skill}，子命令與 src/tools/${cli}.ts 相符`, () => {
    const doc = readFileSync(join(skills, skill, 'SKILL.md'), 'utf8');
    assert.doesNotMatch(doc, /dist\/tools|Moltbot/);
    const documented = [...new Set([...doc.matchAll(new RegExp(`telenexus-${skill} ([a-z]+)`, 'g'))].map((m) => m[1]))].sort();
    const source = readFileSync(join(repo, 'src', 'tools', `${cli}.ts`), 'utf8');
    const defined = [...source.matchAll(/\.command\('([a-z]+)'/g)].map((m) => m[1]).sort();
    assert.deepEqual(documented, defined);
  });
}
