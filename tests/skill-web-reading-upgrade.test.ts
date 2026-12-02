import assert from 'node:assert/strict';
import { spawn, spawnSync } from 'node:child_process';
import { cpSync, existsSync, lstatSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, readlinkSync, rmSync, symlinkSync, utimesSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import { pathToFileURL } from 'node:url';
import test from 'node:test';

// issue 0024 SCN-008：現有部署的 workspace 已經有 web-reading，sync-skills 只補缺少的目錄，
// 所以要靠雜湊比對把「沒被改過的已出貨舊版」換成新版。
// issue 0032（2026-12-02）：內建技能改以 symlink 接上 BUILTIN_SKILLS_DIR，不再複製新版。沒改過的舊版改成
// 退役到 retired-skills/ 後在專案層（第一個目標）建 link，全域層只退役。客製、symlink、備份碰撞、
// 競態與暫存清理的語意不變；「複製新版、失敗回滾」的案例改成退役失敗時的隔離。
// 舊版 fixture 是 718cc8b 的 skills/web-reading/SKILL.md 原檔（sha256 03821d8d…，與維護者正式部署的副本相同）。
const syncScript = resolve('scripts/sync-skills.mjs');
const legacySource = resolve('tests/fixtures/legacy-web-reading');
const backupName = 'web-reading-718cc8b';
const NEW_SKILL = '---\nname: web-reading\ndescription: 公開網頁閱讀\n---\nNEW GUIDANCE WITH MOLI\n';

function snapshot(dir: string): Record<string, string> {
  const result: Record<string, string> = {};
  for (const entry of readdirSync(dir, { withFileTypes: true })) {
    const path = join(dir, entry.name);
    if (entry.isDirectory()) {
      for (const [name, content] of Object.entries(snapshot(path))) result[`${entry.name}/${name}`] = content;
    } else if (entry.isFile()) result[entry.name] = readFileSync(path, 'utf8');
  }
  return result;
}

function fixture() {
  const root = mkdtempSync(join(tmpdir(), 'issue24-skills-'));
  const source = join(root, 'source');
  const targets = [join(root, 'workspace', '.opencode', 'skills'), join(root, 'global', 'skills')];
  mkdirSync(join(source, 'web-reading'), { recursive: true });
  writeFileSync(join(source, 'web-reading', 'SKILL.md'), NEW_SKILL);
  for (const target of targets) mkdirSync(target, { recursive: true });
  const env = { ...process.env, BUILTIN_SKILLS_DIR: source, OPENCODE_SKILLS_DIRS: targets.join(','), APP_PROJECT_DIR: root };
  const run = () => {
    const result = spawnSync(process.execPath, [syncScript], { env, encoding: 'utf8' });
    assert.equal(result.status, 0, result.stderr);
    return result;
  };
  const runAsync = () => new Promise<{ code: number | null; output: string }>((resolveRun) => {
    const child = spawn(process.execPath, [syncScript], { env, stdio: ['ignore', 'pipe', 'pipe'] });
    let output = '';
    child.stdout.on('data', (d) => { output += d; });
    child.stderr.on('data', (d) => { output += d; });
    child.on('close', (code) => resolveRun({ code, output }));
  });
  const backup = (target: string) => join(target, '..', 'retired-skills', backupName);
  return { root, source, targets, run, runAsync, backup, close: () => rmSync(root, { recursive: true, force: true }) };
}

/** 專案層的 web-reading 是指向來源的 symlink，全域層沒有 web-reading。 */
function assertLinkedOnlyInProject(f: ReturnType<typeof fixture>) {
  const project = join(f.targets[0]!, 'web-reading');
  assert.ok(lstatSync(project).isSymbolicLink(), '專案層要是 symlink');
  assert.equal(readlinkSync(project), join(f.source, 'web-reading'));
  assert.equal(existsSync(join(f.targets[1]!, 'web-reading')), false, '全域層不放內建技能');
}

test('SCN-008 沒有 web-reading：專案層建 link，全域層不放，重跑不變', () => {
  const f = fixture();
  try {
    f.run();
    f.run();
    assertLinkedOnlyInProject(f);
    assert.deepEqual(snapshot(join(f.targets[0]!, 'web-reading')), { 'SKILL.md': NEW_SKILL });
    for (const target of f.targets) assert.equal(existsSync(f.backup(target)), false);
  } finally { f.close(); }
});

test('SCN-008 與已出貨舊版雜湊相同：舊版備份到 retired-skills，專案層換成 link，重跑不變', () => {
  const f = fixture();
  try {
    for (const target of f.targets) cpSync(legacySource, join(target, 'web-reading'), { recursive: true });
    const legacy = snapshot(legacySource);
    const first = f.run();
    assert.match(first.stdout + first.stderr, /web-reading/);
    f.run();
    assertLinkedOnlyInProject(f);
    assert.deepEqual(snapshot(join(f.targets[0]!, 'web-reading')), { 'SKILL.md': NEW_SKILL });
    for (const target of f.targets) assert.deepEqual(snapshot(f.backup(target)), legacy);
    const index = readFileSync(join(f.targets[0]!, '..', 'AGENTS.md'), 'utf8');
    assert.match(index, /web-reading/);
  } finally { f.close(); }
});

const CUSTOMIZED: Array<[string, (dir: string) => void]> = [
  ['SKILL.md 被改過', (dir) => { writeFileSync(join(dir, 'SKILL.md'), readFileSync(join(dir, 'SKILL.md'), 'utf8') + '\nUSER NOTE\n'); }],
  ['多了檔案', (dir) => { writeFileSync(join(dir, 'notes.md'), 'USER FILE\n'); }],
  ['多了目錄', (dir) => { mkdirSync(join(dir, 'references')); }],
];

for (const [name, customize] of CUSTOMIZED) {
  test(`SCN-008 有客製內容（${name}）：原地保留並警告，重跑不變`, () => {
    const f = fixture();
    try {
      for (const target of f.targets) {
        cpSync(legacySource, join(target, 'web-reading'), { recursive: true });
        customize(join(target, 'web-reading'));
      }
      const before = f.targets.map((target) => snapshot(join(target, 'web-reading')));
      const first = f.run();
      assert.match(first.stderr, /web-reading/);
      f.run();
      for (const [i, target] of f.targets.entries()) {
        assert.deepEqual(snapshot(join(target, 'web-reading')), before[i]);
        assert.equal(existsSync(f.backup(target)), false);
      }
    } finally { f.close(); }
  });
}

test('SCN-008 web-reading 是指向舊版的 symlink：不跟著連結改動，原地保留並警告', () => {
  const f = fixture();
  try {
    const outside = join(f.root, 'outside-web-reading');
    cpSync(legacySource, outside, { recursive: true });
    for (const target of f.targets) symlinkSync(outside, join(target, 'web-reading'));
    const first = f.run();
    assert.match(first.stderr, /web-reading/);
    assert.deepEqual(snapshot(outside), snapshot(legacySource));
    for (const target of f.targets) assert.equal(existsSync(f.backup(target)), false);
  } finally { f.close(); }
});

test('SCN-008 備份已存在而 workspace 仍是舊版：不覆寫備份，保留並警告', () => {
  const f = fixture();
  try {
    for (const target of f.targets) {
      cpSync(legacySource, join(target, 'web-reading'), { recursive: true });
      mkdirSync(f.backup(target), { recursive: true });
      writeFileSync(join(f.backup(target), 'SKILL.md'), 'EARLIER BACKUP\n');
    }
    const first = f.run();
    assert.match(first.stderr, /web-reading/);
    for (const target of f.targets) {
      assert.deepEqual(snapshot(join(target, 'web-reading')), snapshot(legacySource));
      assert.deepEqual(snapshot(f.backup(target)), { 'SKILL.md': 'EARLIER BACKUP\n' });
    }
  } finally { f.close(); }
});

test('SCN-008 已經是與新版相同的實體副本：不警告，備份後專案層換成 link', () => {
  const f = fixture();
  try {
    for (const target of f.targets) cpSync(join(f.source, 'web-reading'), join(target, 'web-reading'), { recursive: true });
    const result = f.run();
    assert.doesNotMatch(result.stderr, /web-reading/);
    assertLinkedOnlyInProject(f);
    for (const target of f.targets) {
      assert.deepEqual(snapshot(join(target, '..', 'retired-skills', 'web-reading-current')), { 'SKILL.md': NEW_SKILL });
      assert.equal(existsSync(f.backup(target)), false);
    }
  } finally { f.close(); }
});

test('SCN-008 telenexus 與 agent-runner 同時同步：只有一份備份、專案層是 link', async () => {
  for (let round = 0; round < 5; round += 1) {
    const f = fixture();
    try {
      for (const target of f.targets) cpSync(legacySource, join(target, 'web-reading'), { recursive: true });
      const results = await Promise.all([f.runAsync(), f.runAsync()]);
      for (const r of results) assert.equal(r.code, 0, r.output);
      assertLinkedOnlyInProject(f);
      for (const target of f.targets) {
        assert.deepEqual(snapshot(f.backup(target)), snapshot(legacySource));
        assert.deepEqual(readdirSync(join(target, '..', 'retired-skills')), [backupName]);
      }
    } finally { f.close(); }
  }
});

// 2026-11-12 審查 S1：web-reading 的升級不能讓其他技能的同步中止。
test('S1 來源沒有 web-reading：其他技能照常同步，不中止', () => {
  const f = fixture();
  try {
    rmSync(join(f.source, 'web-reading'), { recursive: true, force: true });
    mkdirSync(join(f.source, 'scheduler'), { recursive: true });
    writeFileSync(join(f.source, 'scheduler', 'SKILL.md'), '---\nname: scheduler\ndescription: x\n---\n');
    const result = f.run();
    assert.doesNotMatch(result.stdout + result.stderr, /\[SkillSync\] Failed/);
    assert.doesNotMatch(result.stdout + result.stderr, /web-reading/, '沒有新版可接不是錯誤');
    assert.equal(readlinkSync(join(f.targets[0]!, 'scheduler')), join(f.source, 'scheduler'));
  } finally { f.close(); }
});

test('S1 內建技能來源目錄不存在：照舊只說明找不到來源，不中止', () => {
  const f = fixture();
  try {
    rmSync(f.source, { recursive: true, force: true });
    const result = f.run();
    assert.doesNotMatch(result.stdout + result.stderr, /\[SkillSync\] Failed/);
    assert.doesNotMatch(result.stdout + result.stderr, /web-reading 未升級/, '沒有新版可換不是錯誤');
    assert.match(result.stdout, /Builtin skills source not found/);
  } finally { f.close(); }
});

test('S1 退役時備份失敗：警告並保留舊版，其他技能照常同步', () => {
  const f = fixture();
  try {
    mkdirSync(join(f.source, 'scheduler'), { recursive: true });
    writeFileSync(join(f.source, 'scheduler', 'SKILL.md'), '---\nname: scheduler\ndescription: x\n---\n');
    const target = f.targets[0]!;
    cpSync(legacySource, join(target, 'web-reading'), { recursive: true });
    // retired-skills 是一般檔案，建立備份目錄會失敗。
    writeFileSync(join(target, '..', 'retired-skills'), 'not a directory');
    const result = f.run();
    assert.doesNotMatch(result.stdout + result.stderr, /\[SkillSync\] Failed/);
    assert.match(result.stdout + result.stderr, /web-reading 未處理，保留原本的版本/);
    assert.deepEqual(snapshot(join(target, 'web-reading')), snapshot(legacySource), '舊版原地保留');
    assert.equal(readlinkSync(join(target, 'scheduler')), join(f.source, 'scheduler'));
  } finally { f.close(); }
});

// 2026-11-12 第三次審查 S-C 驗的是「新版複製到一半失敗時舊版回到原處」。issue 0032 起不再複製新版，
// 退役只有一次改名：改名失敗時舊版留在原處、不建 link，下次啟動照常退役。
// 新版保留大於 2048 bytes 的內容，讓 AC-1 的掛勾情境沿用同一個 fixture。
const BIG_SKILL = `${NEW_SKILL}${'網頁閱讀指引。'.repeat(400)}\n`;

function legacyFixture() {
  const f = fixture();
  writeFileSync(join(f.source, 'web-reading', 'SKILL.md'), BIG_SKILL);
  const target = f.targets[0]!;
  cpSync(legacySource, join(target, 'web-reading'), { recursive: true });
  const env = { ...process.env, BUILTIN_SKILLS_DIR: f.source, OPENCODE_SKILLS_DIRS: target, APP_PROJECT_DIR: f.root };
  const spawnWith = (command: string, args: string[]) => {
    const result = spawnSync(command, args, { env, encoding: 'utf8' });
    assert.equal(result.status, 0, result.stderr);
    return result.stdout + result.stderr;
  };
  const retired = join(target, '..', 'retired-skills');
  const leftovers = () => (existsSync(retired) ? readdirSync(retired).filter((name) => name !== backupName) : []);
  return { ...f, target, spawnWith, retired, leftovers };
}

test('S-C 舊版改名到備份時失敗：舊版留在原處、不建 link，下次啟動照常退役', () => {
  const f = legacyFixture();
  try {
    const hook = join(f.root, 'fail-retire-rename.mjs');
    writeFileSync(hook, [
      "import fs from 'node:fs';",
      'const rename = fs.renameSync;',
      "fs.renameSync = (from, to) => {",
      "  if (String(to).endsWith('web-reading-718cc8b')) throw Object.assign(new Error('EIO: injected retire failure'), { code: 'EIO' });",
      '  return rename(from, to);',
      '};',
    ].join('\n'));
    const output = f.spawnWith(process.execPath, ['--import', pathToFileURL(hook).href, syncScript]);
    assert.match(output, /web-reading 未處理，保留原本的版本.*EIO/);
    assert.deepEqual(snapshot(join(f.target, 'web-reading')), snapshot(legacySource), '舊版留在原處');
    assert.equal(lstatSync(join(f.target, 'web-reading')).isSymbolicLink(), false);
    assert.equal(existsSync(f.backup(f.target)), false);
    f.spawnWith(process.execPath, [syncScript]);
    assertRetiredOnce(f);
  } finally { f.close(); }
});

// issue 0026 AC-1：另一個服務在本服務掃描期間換上新版時，本服務不能誤報「新版未套用」。
// issue 0032 起「換上新版」是退役舊版並建 link，誤報的判準沿用。
// 以 --import 掛勾在 B 的指定檔案操作時，同步跑完整個 A，固定重現兩種交錯。
function raceHook(f: ReturnType<typeof legacyFixture>, method: 'readFileSync' | 'lstatSync' | 'readdirSync' | 'existsSync' | 'renameSync', path: string, after: boolean) {
  const hook = join(f.root, `race-${method}.mjs`);
  const log = join(f.root, `race-${method}.log`);
  writeFileSync(hook, [
    "import fs from 'node:fs';",
    "import { spawnSync } from 'node:child_process';",
    `const original = fs.${method};`,
    'let fired = false;',
    'const runOther = () => {',
    '  fired = true;',
    "  const other = spawnSync(process.execPath, [process.argv[1]], { encoding: 'utf8' });",
    `  fs.writeFileSync(${JSON.stringify(log)}, other.stdout + other.stderr);`,
    '};',
    `fs.${method} = function (file, ...rest) {`,
    `  const hit = !fired && String(file) === ${JSON.stringify(path)};`,
    after ? '  const result = original.call(this, file, ...rest);\n  if (hit) runOther();\n  return result;' : '  if (hit) runOther();\n  return original.call(this, file, ...rest);',
    '};',
  ].join('\n'));
  const output = f.spawnWith(process.execPath, ['--import', pathToFileURL(hook).href, syncScript]);
  assert.ok(existsSync(log), '掛勾要真的觸發另一個服務');
  return { output, other: readFileSync(log, 'utf8') };
}

function assertRetiredOnce(f: ReturnType<typeof legacyFixture>) {
  assert.equal(readlinkSync(join(f.target, 'web-reading')), join(f.source, 'web-reading'));
  assert.deepEqual(snapshot(join(f.target, 'web-reading')), { 'SKILL.md': BIG_SKILL });
  assert.deepEqual(snapshot(f.backup(f.target)), snapshot(legacySource));
  assert.deepEqual(f.leftovers(), [], '沒有留下暫存目錄');
}

const FALSE_ALARM = /有自訂內容|已存在|未套用|取代|未處理|無法自動遷移/;

test('AC-1 B 讀到舊版之後、判斷之前，A 換上新版：B 不誤報，安靜結束', () => {
  const f = legacyFixture();
  try {
    const r = raceHook(f, 'readFileSync', join(f.target, 'web-reading', 'SKILL.md'), true);
    assert.match(r.other, /Retired builtin web-reading/);
    assert.doesNotMatch(r.output, FALSE_ALARM);
    assertRetiredOnce(f);
  } finally { f.close(); }
});

test('AC-1 B 判定是舊版之後、檢查備份之前，A 換上新版：B 不誤報，安靜結束', () => {
  const f = legacyFixture();
  try {
    // issue 0032 起以 existsSync 檢查備份（原本是 lstatSync），掛勾點跟著換，交錯的時機不變。
    const r = raceHook(f, 'existsSync', f.backup(f.target), false);
    assert.match(r.other, /Retired builtin web-reading/);
    assert.doesNotMatch(r.output, FALSE_ALARM);
    assertRetiredOnce(f);
  } finally { f.close(); }
});

// 2026-12-02 issue 0032 審查 S1：B 檢查完備份、改名之前，A 已退役並建好 link。B 把 link 改名到既有備份會得到 EISDIR，
// 不能印成「未處理」。
test('AC-1 B 改名到備份之前，A 已退役並換成 link：B 不誤報，安靜結束', () => {
  const f = legacyFixture();
  try {
    const r = raceHook(f, 'renameSync', join(f.target, 'web-reading'), false);
    assert.match(r.other, /Retired builtin web-reading/);
    assert.doesNotMatch(r.output, FALSE_ALARM);
    assertRetiredOnce(f);
  } finally { f.close(); }
});

// issue 0026 AC-3：被殺時留下的暫存目錄，超過 1 小時才清，只認 .web-reading-new-* 目錄。
test('AC-3 啟動時清掉超過 1 小時的 web-reading 暫存，其他東西不動', () => {
  const f = legacyFixture();
  try {
    const twoHoursAgo = new Date(Date.now() - 2 * 60 * 60 * 1000);
    const make = (name: string, old: boolean, file = false) => {
      const p = join(f.retired, name);
      if (file) writeFileSync(p, 'x\n');
      else { mkdirSync(p, { recursive: true }); writeFileSync(join(p, 'SKILL.md'), `${name}\n`); }
      if (old) utimesSync(p, twoHoursAgo, twoHoursAgo);
    };
    mkdirSync(f.retired, { recursive: true });
    make('.web-reading-new-OLD123', true);
    make('.web-reading-new-NEW456', false);
    make('.web-reading-new', true);
    make('.web-reading-newer-ABC789', true);
    make('.web-reading-new-FILE00', true, true);
    make('agent-browser', true);
    f.spawnWith(process.execPath, [syncScript]);
    assert.deepEqual(readdirSync(f.retired).sort(), [
      '.web-reading-new', '.web-reading-new-FILE00', '.web-reading-new-NEW456', '.web-reading-newer-ABC789', 'agent-browser', backupName,
    ].sort());
  } finally { f.close(); }
});

test('AC-3 retired-skills 是 symlink：不跟著連結刪東西', () => {
  const f = legacyFixture();
  try {
    const elsewhere = join(f.root, 'elsewhere');
    const stale = join(elsewhere, '.web-reading-new-OLD123');
    mkdirSync(stale, { recursive: true });
    const twoHoursAgo = new Date(Date.now() - 2 * 60 * 60 * 1000);
    utimesSync(stale, twoHoursAgo, twoHoursAgo);
    symlinkSync(elsewhere, f.retired);
    f.spawnWith(process.execPath, [syncScript]);
    assert.ok(existsSync(stale), '連結另一端的目錄不能被刪');
  } finally { f.close(); }
});

test('AC-1 新版有多個檔案，B 列完舊版目錄、讀檔之前 A 換上新版：B 不誤報，安靜結束', () => {
  const f = legacyFixture();
  try {
    // 新版多一個子目錄：B 的掃描會混到舊版的目錄清單與新版的檔案內容，新舊都對不上。
    mkdirSync(join(f.source, 'web-reading', 'references'), { recursive: true });
    writeFileSync(join(f.source, 'web-reading', 'references', 'moli.md'), 'Moli 參考\n');
    const r = raceHook(f, 'readdirSync', join(f.target, 'web-reading'), true);
    assert.match(r.other, /Retired builtin web-reading/);
    assert.doesNotMatch(r.output, FALSE_ALARM);
    assert.equal(readlinkSync(join(f.target, 'web-reading')), join(f.source, 'web-reading'));
    assert.deepEqual(snapshot(join(f.target, 'web-reading')), { 'SKILL.md': BIG_SKILL, 'references/moli.md': 'Moli 參考\n' });
    assert.deepEqual(snapshot(f.backup(f.target)), snapshot(legacySource));
  } finally { f.close(); }
});
