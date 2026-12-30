import test from 'node:test';
import assert from 'node:assert/strict';
import type { AddressInfo } from 'node:net';
import { ExecutionQueue } from '../src/core/execution-queue.js';
import { startActivityServer } from '../src/services/activity-server.js';

test('issue 0035 SCN-004：回報所有使用者執行中與排隊中的工作數，不含內容', async () => {
  const queue = new ExecutionQueue();
  const server = startActivityServer(() => queue.counts(), 0);
  await new Promise((resolve) => server.once('listening', resolve));
  const address = server.address() as AddressInfo;
  const read = async () => {
    const response = await fetch(`http://127.0.0.1:${address.port}/activity`);
    return { status: response.status, body: (await response.json()) as unknown };
  };
  try {
    assert.equal(address.address, '127.0.0.1', '只在容器內看得到');
    assert.deepEqual(await read(), { status: 200, body: { running: 0, pending: 0 } });

    const finish: Array<() => void> = [];
    const work = () => new Promise<void>((resolve) => finish.push(resolve));
    const jobs = [
      queue.enqueue('a', 'chat', 'normal', work),
      queue.enqueue('a', 'scheduler-task', 'low', work),
      queue.enqueue('b', 'chat', 'normal', work)
    ];
    assert.deepEqual(await read(), { status: 200, body: { running: 2, pending: 1 } });

    finish.splice(0).forEach((done) => done());
    await new Promise((resolve) => setTimeout(resolve, 10));
    finish.splice(0).forEach((done) => done());
    await Promise.all(jobs);
    assert.deepEqual(await read(), { status: 200, body: { running: 0, pending: 0 } });

    const other = await fetch(`http://127.0.0.1:${address.port}/other`);
    assert.equal(other.status, 404);
  } finally {
    server.close();
  }
});
