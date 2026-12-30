import { spawn } from 'node:child_process';
import assert from 'node:assert/strict';
import path from 'node:path';
import test from 'node:test';

// 桌面控制程式的核心只用 Python 標準函式庫，不需要 GTK；讓它跟著 npm test 一起執行。
const ROOT = path.resolve(import.meta.dirname, '../..');

for (const file of ['test_control.py', 'test_upgrade.py']) {
  test(`issue 0035 桌面控制程式：${file}`, { concurrency: true }, async () => {
    const child = spawn(
      'python3',
      ['-B', '-m', 'unittest', 'discover', '-s', 'tests/desktop', '-p', file],
      { cwd: ROOT, stdio: ['ignore', 'ignore', 'pipe'] }
    );
    let output = '';
    child.stderr.on('data', (chunk) => (output += chunk));
    const code = await new Promise((resolve) => child.on('close', resolve));
    assert.equal(code, 0, output);
    assert.match(output, /Ran [1-9]\d* tests/);
  });
}
