import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import test from 'node:test';

// issue 0032 SCN-005：bot 的 cwd 是 /app/workspace，那裡沒有 dist/，技能文件改用映像內建的包裝命令。
// 映像內實跑（DB_PATH 指向的資料庫）在 Task 5.1；這裡守住 Dockerfile 的複製、檔案權限與包裝命令的行為。
const repo = new URL('../../', import.meta.url).pathname;
const dockerfile = readFileSync(join(repo, 'Dockerfile'), 'utf8');
const base = dockerfile.split('FROM node:22-slim AS base')[1]?.split('FROM base AS dev')[0] ?? '';

const WRAPPERS = [
  { command: 'telenexus-memory', script: 'scripts/telenexus-memory.sh', cli: 'memory-cli.js' },
  { command: 'telenexus-scheduler', script: 'scripts/telenexus-scheduler.sh', cli: 'scheduler-cli.js' },
] as const;

for (const { command, script, cli } of WRAPPERS) {
  test(`SCN-005 base stage 把 ${script} 複製成 /usr/local/bin/${command}，且在 git 裡可執行`, () => {
    assert.ok(base.includes(`COPY ${script} /usr/local/bin/${command}`), `base stage 要有 COPY ${script}`);
    const mode = spawnSync('git', ['ls-files', '-s', '--', script], { cwd: repo, encoding: 'utf8' }).stdout.slice(0, 6);
    assert.equal(mode, '100755', `${script} 要以 100755 追蹤，COPY 才會保留執行權限`);
  });

  test(`SCN-005 ${command} 從任何 cwd 都切到 APP_PROJECT_DIR 執行 dist/tools/${cli}，參數原樣傳遞`, () => {
    const root = mkdtempSync(join(tmpdir(), 'issue32-wrapper-'));
    try {
      const app = join(root, 'app');
      const elsewhere = join(root, 'workspace');
      mkdirSync(join(app, 'dist', 'tools'), { recursive: true });
      mkdirSync(elsewhere);
      writeFileSync(
        join(app, 'dist', 'tools', cli),
        'console.log(JSON.stringify({ cwd: process.cwd(), args: process.argv.slice(2) })); process.exit(Number(process.env.FAKE_EXIT || 0));\n',
      );
      const args = ['add', '早安 市場分析', '0 8 * * *', '含 "引號" 與 $HOME'];
      const result = spawnSync(join(repo, script), args, {
        cwd: elsewhere,
        env: { ...process.env, APP_PROJECT_DIR: app, FAKE_EXIT: '3' },
        encoding: 'utf8',
      });
      assert.equal(result.status, 3, `結束碼要原樣傳回：${result.stderr}`);
      assert.deepEqual(JSON.parse(result.stdout), { cwd: app, args });
    } finally {
      rmSync(root, { recursive: true, force: true });
    }
  });
}
