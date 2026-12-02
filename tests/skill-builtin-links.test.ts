import assert from 'node:assert/strict';
import { spawn, spawnSync } from 'node:child_process';
import {
  cpSync,
  existsSync,
  lstatSync,
  mkdirSync,
  mkdtempSync,
  readFileSync,
  readdirSync,
  readlinkSync,
  rmSync,
  symlinkSync,
  writeFileSync,
} from 'node:fs';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import { pathToFileURL } from 'node:url';
import test from 'node:test';

// issue 0032：內建技能改以 symlink 接上 BUILTIN_SKILLS_DIR，部署 workspace 裡沒改過的舊副本退役。
// manifest 由本測試提供（BUILTIN_SKILL_MANIFESTS_DIR），檔案雜湊是以 sha256sum 另外算出的字面值。
const syncScript = resolve('scripts/sync-skills.mjs');

const ALPHA_V1_SKILL = '---\nname: alpha\ndescription: alpha 舊版\n---\nOLD\n';
const ALPHA_V1_HELPER = 'helper v1\n';
const GHOST_V1_SKILL = '---\nname: ghost\ndescription: 已退役\n---\nGHOST\n';
const MANIFESTS = {
  'alpha.json': {
    name: 'alpha',
    retired: false,
    versions: [
      {
        // 更早的版本，讓 a1a1a1a 是第二個版本：只認第一個版本的實作會漏掉它。
        id: 'a0a0a0a',
        sourceCommit: 'a0a0a0a000000000000000000000000000000000',
        directories: [],
        files: { 'SKILL.md': '0000000000000000000000000000000000000000000000000000000000000000' },
      },
      {
        id: 'a1a1a1a',
        sourceCommit: 'a1a1a1a000000000000000000000000000000000',
        directories: ['scripts'],
        files: {
          'SKILL.md': '1f47a78c21830e8f53793324d9de7590f205d29a212aea71e11c9dc877debd80',
          'scripts/helper.sh': '725176987ef1385eea7c652d40bb621480d92ed68223f0e14ef8c4a3b35b0a60',
        },
      },
    ],
  },
  'ghost.json': {
    name: 'ghost',
    retired: true,
    versions: [
      {
        id: 'g1g1g1g',
        sourceCommit: 'g1g1g1g000000000000000000000000000000000',
        directories: [],
        files: { 'SKILL.md': '5396c183dc162105fe3c76873620d151e81b43cf5f3d1ddf05626fd0dfa2d73b' },
      },
    ],
  },
};

function writeSkill(dir: string, name: string, body: string) {
  mkdirSync(dir, { recursive: true });
  writeFileSync(join(dir, 'SKILL.md'), `---\nname: ${name}\ndescription: ${name} 說明\n---\n${body}\n`);
}

function writeAlphaV1(dir: string) {
  mkdirSync(join(dir, 'scripts'), { recursive: true });
  writeFileSync(join(dir, 'SKILL.md'), ALPHA_V1_SKILL);
  writeFileSync(join(dir, 'scripts', 'helper.sh'), ALPHA_V1_HELPER);
}

function writeGhostV1(dir: string) {
  mkdirSync(dir, { recursive: true });
  writeFileSync(join(dir, 'SKILL.md'), GHOST_V1_SKILL);
}

/** 目錄樹的快照：檔案內容、子目錄、symlink 目標。 */
function snapshot(path: string): unknown {
  const stat = lstatSync(path);
  if (stat.isSymbolicLink()) return { link: readlinkSync(path) };
  if (stat.isFile()) return readFileSync(path, 'utf8');
  const result: Record<string, unknown> = {};
  for (const name of readdirSync(path).sort()) result[name] = snapshot(join(path, name));
  return result;
}

function linkTarget(path: string): string | null {
  try {
    return lstatSync(path).isSymbolicLink() ? readlinkSync(path) : null;
  } catch {
    return null;
  }
}

function fixture() {
  const root = mkdtempSync(join(tmpdir(), 'issue32-skills-'));
  const source = join(root, 'app-skills');
  const manifests = join(root, 'manifests');
  const project = join(root, 'workspace', '.opencode', 'skills');
  const global = join(root, 'global', 'skills');
  // 新版的內建技能：alpha 有新內容，beta 是只有新版的技能。
  writeSkill(join(source, 'alpha'), 'alpha', 'NEW ALPHA');
  writeSkill(join(source, 'beta'), 'beta', 'BETA');
  mkdirSync(manifests, { recursive: true });
  for (const [file, content] of Object.entries(MANIFESTS)) writeFileSync(join(manifests, file), JSON.stringify(content));
  mkdirSync(project, { recursive: true });
  mkdirSync(global, { recursive: true });
  const env = {
    ...process.env,
    BUILTIN_SKILLS_DIR: source,
    BUILTIN_SKILL_MANIFESTS_DIR: manifests,
    OPENCODE_SKILLS_DIRS: `${project},${global}`,
    APP_PROJECT_DIR: root,
  };
  const run = () => {
    const result = spawnSync(process.execPath, [syncScript], { env, encoding: 'utf8' });
    assert.equal(result.status, 0, result.stderr);
    return `${result.stdout}${result.stderr}`;
  };
  const runAsync = () =>
    new Promise<{ code: number | null; output: string }>((resolveRun) => {
      const child = spawn(process.execPath, [syncScript], { env, stdio: ['ignore', 'pipe', 'pipe'] });
      let output = '';
      child.stdout.on('data', (d) => (output += d));
      child.stderr.on('data', (d) => (output += d));
      child.on('close', (code) => resolveRun({ code, output }));
    });
  const warnings = (output: string) => output.split('\n').filter((line) => line.includes('[SkillSync]') && /警告|保留|取代/.test(line));
  return {
    root,
    source,
    project,
    global,
    run,
    runAsync,
    warnings,
    retired: (target: string, name: string) => join(target, '..', 'retired-skills', name),
    close: () => rmSync(root, { recursive: true, force: true }),
  };
}

test('SCN-001 新部署：專案層為每個內建技能建指向來源的 symlink，全域層不放，重跑不變', () => {
  const f = fixture();
  try {
    const first = f.run();
    assert.equal(linkTarget(join(f.project, 'alpha')), join(f.source, 'alpha'));
    assert.equal(linkTarget(join(f.project, 'beta')), join(f.source, 'beta'));
    assert.deepEqual(readdirSync(f.global), []);
    assert.deepEqual(f.warnings(first), []);
    const before = snapshot(join(f.root, 'workspace'));
    const second = f.run();
    assert.deepEqual(snapshot(join(f.root, 'workspace')), before);
    assert.deepEqual(f.warnings(second), []);
  } finally {
    f.close();
  }
});

test('SCN-001 指向內建目錄但目標已不存在的 link 刪除，指向其他位置的斷 link 不動', () => {
  const f = fixture();
  try {
    symlinkSync(join(f.source, 'removed-skill'), join(f.project, 'removed-skill'));
    symlinkSync(join(f.root, 'elsewhere', 'gone'), join(f.project, 'user-link'));
    f.run();
    assert.equal(linkTarget(join(f.project, 'removed-skill')), null);
    assert.equal(existsSync(join(f.project, 'removed-skill')), false);
    assert.equal(linkTarget(join(f.project, 'user-link')), join(f.root, 'elsewhere', 'gone'));
  } finally {
    f.close();
  }
});

test('SCN-002 兩個目標裡與已出貨版本相同的副本退役，專案層換成 link，重跑不變', () => {
  const f = fixture();
  try {
    writeAlphaV1(join(f.project, 'alpha'));
    writeAlphaV1(join(f.global, 'alpha'));
    const original = snapshot(join(f.project, 'alpha'));
    const first = f.run();
    assert.equal(linkTarget(join(f.project, 'alpha')), join(f.source, 'alpha'));
    assert.equal(existsSync(join(f.global, 'alpha')), false);
    assert.deepEqual(snapshot(f.retired(f.project, 'alpha-a1a1a1a')), original);
    assert.deepEqual(snapshot(f.retired(f.global, 'alpha-a1a1a1a')), original);
    assert.match(first, /alpha/);
    assert.deepEqual(f.warnings(first), []);
    const before = snapshot(f.root);
    const second = f.run();
    assert.deepEqual(snapshot(f.root), before);
    assert.doesNotMatch(second, /alpha/);
  } finally {
    f.close();
  }
});

test('SCN-002 已退役技能的副本退役；部署的內建目錄殘留它時也不建 link', () => {
  const f = fixture();
  try {
    writeGhostV1(join(f.source, 'ghost'));
    writeGhostV1(join(f.project, 'ghost'));
    f.run();
    assert.equal(existsSync(join(f.project, 'ghost')), false);
    assert.equal(linkTarget(join(f.project, 'ghost')), null);
    assert.equal(readFileSync(join(f.retired(f.project, 'ghost-g1g1g1g'), 'SKILL.md'), 'utf8'), GHOST_V1_SKILL);
  } finally {
    f.close();
  }
});

const kept: Array<[string, (f: ReturnType<typeof fixture>) => void]> = [
  [
    '內容改過',
    (f) => {
      writeAlphaV1(join(f.project, 'alpha'));
      writeFileSync(join(f.project, 'alpha', 'SKILL.md'), `${ALPHA_V1_SKILL}USER EDIT\n`);
    },
  ],
  [
    '多了檔案',
    (f) => {
      writeAlphaV1(join(f.project, 'alpha'));
      writeFileSync(join(f.project, 'alpha', 'notes.md'), 'mine\n');
    },
  ],
  [
    '目錄內含 symlink',
    (f) => {
      writeAlphaV1(join(f.project, 'alpha'));
      symlinkSync(join(f.root, 'outside'), join(f.project, 'alpha', 'linked'));
    },
  ],
  [
    '指向其他位置的 symlink',
    (f) => {
      writeAlphaV1(join(f.root, 'my-alpha'));
      symlinkSync(join(f.root, 'my-alpha'), join(f.project, 'alpha'));
    },
  ],
  [
    'retired-skills 已有同名備份',
    (f) => {
      writeAlphaV1(join(f.project, 'alpha'));
      writeAlphaV1(f.retired(f.project, 'alpha-a1a1a1a'));
    },
  ],
];

for (const [kind, arrange] of kept) {
  test(`SCN-003 專案層的 alpha ${kind}：原地保留、不建 link、警告寫明取代了內建版本，其他技能照常`, () => {
    const f = fixture();
    try {
      arrange(f);
      const before = snapshot(join(f.project, 'alpha'));
      const output = f.run();
      assert.deepEqual(snapshot(join(f.project, 'alpha')), before);
      const warning = f.warnings(output).find((line) => line.includes('alpha'));
      assert.ok(warning, `沒有 alpha 的警告：\n${output}`);
      assert.match(warning, /取代/);
      assert.ok(warning.includes(join(f.source, 'alpha')), `警告沒有寫內建路徑：${warning}`);
      assert.equal(linkTarget(join(f.project, 'beta')), join(f.source, 'beta'));
      f.run();
      assert.deepEqual(snapshot(join(f.project, 'alpha')), before);
    } finally {
      f.close();
    }
  });
}

test('SCN-003 與內建技能不同名的技能不受影響，也不印訊息', () => {
  const f = fixture();
  try {
    writeSkill(join(f.project, 'stock-analysis'), 'stock-analysis', 'MINE');
    writeSkill(join(f.root, 'memoria-src'), 'memoria-memory-sync', 'EXTERNAL');
    symlinkSync(join(f.root, 'memoria-src'), join(f.project, 'memoria-memory-sync'));
    writeSkill(join(f.global, 'fiscal'), 'fiscal', 'GLOBAL');
    const before = [snapshot(join(f.project, 'stock-analysis')), snapshot(join(f.project, 'memoria-memory-sync')), snapshot(join(f.global, 'fiscal'))];
    const output = f.run();
    assert.deepEqual(
      [snapshot(join(f.project, 'stock-analysis')), snapshot(join(f.project, 'memoria-memory-sync')), snapshot(join(f.global, 'fiscal'))],
      before,
    );
    assert.doesNotMatch(output, /stock-analysis|memoria-memory-sync|fiscal/);
  } finally {
    f.close();
  }
});

test('SCN-002 telenexus 與 agent-runner 同時同步：一份備份、一個 link、沒有警告', async () => {
  const f = fixture();
  try {
    writeAlphaV1(join(f.project, 'alpha'));
    const results = await Promise.all([f.runAsync(), f.runAsync()]);
    for (const { code, output } of results) {
      assert.equal(code, 0, output);
      assert.deepEqual(f.warnings(output), [], output);
    }
    assert.equal(linkTarget(join(f.project, 'alpha')), join(f.source, 'alpha'));
    assert.deepEqual(readdirSync(join(f.project, '..', 'retired-skills')), ['alpha-a1a1a1a']);
  } finally {
    f.close();
  }
});

test('SCN-002 掃描途中另一個服務已把副本搬到備份、還沒建 link：不警告，補上 link', () => {
  const f = fixture();
  try {
    writeAlphaV1(join(f.project, 'alpha'));
    const candidate = join(f.project, 'alpha');
    const backup = f.retired(f.project, 'alpha-a1a1a1a');
    // 列完 alpha 的目錄之後、讀檔之前，模擬另一個服務完成搬移（尚未建 link）。
    const hook = join(f.root, 'move-during-scan.mjs');
    writeFileSync(
      hook,
      [
        "import fs from 'node:fs';",
        'const readdir = fs.readdirSync;',
        'let fired = false;',
        'fs.readdirSync = function (dir, ...rest) {',
        '  const result = readdir.call(this, dir, ...rest);',
        `  if (!fired && String(dir) === ${JSON.stringify(candidate)}) {`,
        '    fired = true;',
        `    fs.mkdirSync(${JSON.stringify(join(f.project, '..', 'retired-skills'))}, { recursive: true });`,
        `    fs.renameSync(${JSON.stringify(candidate)}, ${JSON.stringify(backup)});`,
        '  }',
        '  return result;',
        '};',
      ].join('\n'),
    );
    const result = spawnSync(process.execPath, ['--import', pathToFileURL(hook).href, syncScript], {
      env: { ...process.env, BUILTIN_SKILLS_DIR: f.source, BUILTIN_SKILL_MANIFESTS_DIR: join(f.root, 'manifests'), OPENCODE_SKILLS_DIRS: `${f.project},${f.global}`, APP_PROJECT_DIR: f.root },
      encoding: 'utf8',
    });
    assert.equal(result.status, 0, result.stderr);
    const output = `${result.stdout}${result.stderr}`;
    assert.ok(existsSync(backup), '掛勾要真的搬走副本');
    assert.deepEqual(f.warnings(output), [], output);
    assert.doesNotMatch(output, /未處理/);
    assert.equal(linkTarget(candidate), join(f.source, 'alpha'));
  } finally {
    f.close();
  }
});

// 2026-12-02 審查 S3：建 link 不依賴能否雜湊來源。來源路徑經過 symlink、或內建技能裡含 symlink 時照樣建 link。
test('SCN-001 BUILTIN_SKILLS_DIR 經過 symlink、內建技能裡含 symlink：照樣建 link，沒有警告', () => {
  const f = fixture();
  try {
    symlinkSync(join(f.source, 'alpha', 'SKILL.md'), join(f.source, 'beta', 'alias.md'));
    const viaLink = join(f.root, 'linked-source');
    symlinkSync(f.source, viaLink, 'dir');
    const result = spawnSync(process.execPath, [syncScript], {
      env: { ...process.env, BUILTIN_SKILLS_DIR: viaLink, BUILTIN_SKILL_MANIFESTS_DIR: join(f.root, 'manifests'), OPENCODE_SKILLS_DIRS: `${f.project},${f.global}`, APP_PROJECT_DIR: f.root },
      encoding: 'utf8',
    });
    assert.equal(result.status, 0, result.stderr);
    const output = `${result.stdout}${result.stderr}`;
    assert.deepEqual(f.warnings(output), [], output);
    assert.equal(linkTarget(join(f.project, 'alpha')), join(viaLink, 'alpha'));
    assert.equal(linkTarget(join(f.project, 'beta')), join(viaLink, 'beta'));
  } finally {
    f.close();
  }
});

test('SCN-004 技能索引列出專案層的每個技能（含 symlink 接上的），不列已退役技能', () => {
  const f = fixture();
  try {
    writeGhostV1(join(f.source, 'ghost'));
    writeSkill(join(f.project, 'stock-analysis'), 'stock-analysis', 'MINE');
    writeSkill(join(f.root, 'memoria-src'), 'memoria-memory-sync', 'EXTERNAL');
    symlinkSync(join(f.root, 'memoria-src'), join(f.project, 'memoria-memory-sync'));
    symlinkSync(join(f.root, 'elsewhere', 'gone'), join(f.project, 'dangling'));
    f.run();
    const agents = readFileSync(join(f.project, '..', 'AGENTS.md'), 'utf8');
    const summary = readFileSync(join(f.root, 'workspace', 'context', 'skills-summary.md'), 'utf8');
    for (const index of [agents, summary]) {
      for (const name of ['alpha', 'beta', 'stock-analysis', 'memoria-memory-sync']) assert.match(index, new RegExp(`\\b${name}\\b`));
      assert.doesNotMatch(index, /ghost|dangling/);
    }
    assert.match(agents, /\.opencode\/skills\/alpha\/SKILL\.md/);
  } finally {
    f.close();
  }
});

// issue 0032 Task 3.4：出貨的 manifest 要涵蓋目前 skills/ 的內容。以 repo 實際的 skills/ 與 manifest 驗證：
// 部署裡有與目前出貨版本完全相同的實體副本（例如有人把 link 換成複製），以 manifest 的版本 id 退役並換成 link。
const repoSkills = resolve('skills');
const repoManifests = resolve('scripts/builtin-skill-manifests');
const shallow = spawnSync('git', ['rev-parse', '--is-shallow-repository'], { encoding: 'utf8' }).stdout.trim() === 'true';

test('Task 3.4 manifest 與 git 歷史一致（改了 skills/ 底下的技能要重跑 build-skill-manifests 並提交）', { skip: shallow && '淺複製沒有完整歷史' }, () => {
  const result = spawnSync(process.execPath, ['scripts/build-skill-manifests.mjs', '--check'], { encoding: 'utf8' });
  assert.equal(result.status, 0, result.stderr);
});

test('SCN-002 專案層有與目前出貨版本完全相同的實體副本：以 manifest 的版本 id 退役並換成 link', () => {
  const root = mkdtempSync(join(tmpdir(), 'issue32-current-'));
  try {
    const project = join(root, 'workspace', '.opencode', 'skills');
    mkdirSync(project, { recursive: true });
    const names = readdirSync(repoSkills, { withFileTypes: true })
      .filter((entry) => entry.isDirectory() && existsSync(join(repoSkills, entry.name, 'SKILL.md')))
      .map((entry) => entry.name);
    assert.ok(names.length >= 7, `skills/ 底下的技能太少：${names.join(', ')}`);
    for (const name of names) cpSync(join(repoSkills, name), join(project, name), { recursive: true });
    const result = spawnSync(process.execPath, [syncScript], {
      env: { ...process.env, BUILTIN_SKILLS_DIR: repoSkills, OPENCODE_SKILLS_DIRS: project, APP_PROJECT_DIR: root },
      encoding: 'utf8',
    });
    assert.equal(result.status, 0, result.stderr);
    assert.doesNotMatch(result.stdout + result.stderr, /取代|未處理|無法自動遷移/);
    const retired = readdirSync(join(root, 'workspace', '.opencode', 'retired-skills')).sort();
    const expected = names
      .map((name) => {
        const manifest = JSON.parse(readFileSync(join(repoManifests, `${name}.json`), 'utf8')) as { versions: Array<{ id: string }> };
        return `${name}-${manifest.versions.at(-1)!.id}`;
      })
      .sort();
    assert.deepEqual(retired, expected);
    for (const name of names) assert.equal(linkTarget(join(project, name)), join(repoSkills, name));
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});
