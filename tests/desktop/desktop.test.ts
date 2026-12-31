import { spawn } from 'node:child_process';
import assert from 'node:assert/strict';
import path from 'node:path';
import test, { describe } from 'node:test';

// 桌面控制程式的核心只用 Python 標準函式庫，不需要 GTK；讓它跟著 npm test 一起執行。
// 和桌面程式一樣用系統的 Python；pyenv 編譯的可能缺少 ctypes 或 GTK
const PYTHON = '/usr/bin/python3';
const ROOT = path.resolve(import.meta.dirname, '../..');

const SUITES = [
  'test_control',
  'test_install',
  'test_one_line',
  'test_self_update.ReplaceTest',
  'test_self_update.UpdateAppTest',
  'test_self_update.RefreshAfterUpgradeTest',
  'test_self_update.WorkerProcessTest',
  // 每個案例都要走一次升級，分開同時跑
  'test_upgrade.SuccessTest',
  'test_upgrade.FailureBeforeInstallTest',
  'test_upgrade.UnexpectedErrorTest',
  'test_upgrade.TerminationTest',
  'test_upgrade.FailureAfterInstallTest',
  'test_upgrade.RestoreTest',
  'test_upgrade.WorkTest'
];

describe('issue 0035、0036 桌面控制程式', { concurrency: true }, () => {
  for (const suite of SUITES) {
    test(suite, async () => {
      const child = spawn(PYTHON, ['-B', '-m', 'unittest', suite], {
        cwd: path.join(ROOT, 'tests/desktop'),
        stdio: ['ignore', 'ignore', 'pipe']
      });
      let output = '';
      child.stderr.on('data', (chunk) => (output += chunk));
      const code = await new Promise((resolve) => child.on('close', resolve));
      assert.equal(code, 0, output);
      assert.match(output, /Ran [1-9]\d* tests?/);
    });
  }
});
