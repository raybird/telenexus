import test, { after, before } from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import http from 'node:http';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import type { AddressInfo } from 'node:net';
import { pathToFileURL } from 'node:url';
import { MemoriaRecallClient } from '../src/core/memoria-recall.js';

/**
 * Issue 0033 AC-2:Memoria 1.41.1 起 /v1/recall 的 top_k 必須是 1～100 的整數,否則回 400。
 * MEMORIA_RECALL_TOP_K 超過 100 時夾到 100;1～100 照原值;非正整數照舊用預設 5。
 */

let projectDir = '';
let savedProjectDir: string | undefined;
let savedTopK: string | undefined;
before(() => {
  savedProjectDir = process.env.APP_PROJECT_DIR;
  savedTopK = process.env.MEMORIA_RECALL_TOP_K;
  projectDir = fs.mkdtempSync(path.join(os.tmpdir(), 'telenexus-recall-topk-'));
  process.env.APP_PROJECT_DIR = projectDir;
});
after(() => {
  if (savedProjectDir === undefined) delete process.env.APP_PROJECT_DIR;
  else process.env.APP_PROJECT_DIR = savedProjectDir;
  if (savedTopK === undefined) delete process.env.MEMORIA_RECALL_TOP_K;
  else process.env.MEMORIA_RECALL_TOP_K = savedTopK;
  fs.rmSync(projectDir, { recursive: true, force: true });
});

/** 以 env 設定建立 client、送一次召回,回傳 Memoria 收到的 top_k。 */
async function sentTopK(envValue: string | undefined): Promise<unknown> {
  if (envValue === undefined) delete process.env.MEMORIA_RECALL_TOP_K;
  else process.env.MEMORIA_RECALL_TOP_K = envValue;
  let received: unknown;
  const server = http.createServer((req, res) => {
    let raw = '';
    req.on('data', (chunk) => (raw += chunk));
    req.on('end', () => {
      received = (JSON.parse(raw) as { top_k?: unknown }).top_k;
      res.writeHead(200, { 'Content-Type': 'application/json' });
      res.end(JSON.stringify({ data: [], meta: { route_mode: 'hybrid_tree', confidence: null } }));
    });
  });
  await new Promise<void>((resolve) => server.listen(0, resolve));
  const { port } = server.address() as AddressInfo;
  try {
    const client = new MemoriaRecallClient({
      endpoint: `http://127.0.0.1:${port}`,
      timeoutMs: 2000
    });
    await client.recallWithMeta('燈塔維修排程');
  } finally {
    await new Promise<void>((resolve) => server.close(() => resolve()));
  }
  return received;
}

test('MEMORIA_RECALL_TOP_K above 100 is clamped to 100 before it reaches Memoria', async () => {
  assert.equal(await sentTopK('200'), 100);
  assert.equal(await sentTopK('101'), 100);
});

test('MEMORIA_RECALL_TOP_K from 1 to 100 is sent unchanged', async () => {
  assert.equal(await sentTopK('1'), 1);
  assert.equal(await sentTopK('37'), 37);
  assert.equal(await sentTopK('100'), 100);
});

test('MEMORIA_RECALL_TOP_K that is not a positive integer falls back to 5', async () => {
  assert.equal(await sentTopK(undefined), 5);
  assert.equal(await sentTopK('0'), 5);
  assert.equal(await sentTopK('-3'), 5);
  assert.equal(await sentTopK('abc'), 5);
});

// 啟動時只該有一行警告:client 建立時算一次,initialized 的 log 沿用同一個值(review-4b40d77 N1)。
// logger 以 writeSync 直接寫 fd 2,所以在子程序裡數 stderr。
test('clamping logs one warning when the shared client starts', () => {
  const moduleUrl = pathToFileURL(
    path.resolve(import.meta.dirname, '../src/core/memoria-recall.ts')
  ).href;
  const run = spawnSync(
    process.execPath,
    [
      '--import',
      'tsx',
      '--input-type=module',
      '-e',
      `const m = await import(process.argv[1]); m.getMemoriaRecallClient();`,
      moduleUrl
    ],
    {
      encoding: 'utf8',
      env: {
        ...process.env,
        APP_PROJECT_DIR: projectDir,
        MEMORIA_RECALL_ENABLED: 'on',
        MEMORIA_ENDPOINT: 'http://127.0.0.1:9',
        MEMORIA_RECALL_TOP_K: '200'
      }
    }
  );
  assert.equal(run.status, 0, run.stderr);
  assert.equal(run.stderr.match(/recall_top_k_clamped/g)?.length, 1, run.stderr);
  assert.match(run.stdout, /initialized .*topK=100/);
});
