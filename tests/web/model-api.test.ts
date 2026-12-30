// issue 0034 步驟 3（SCN-008、SCN-009）：Web Console 的模型 API。清單以測試替身注入，不呼叫 opencode。
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { loadAiConfig } from '../../src/core/config-loader.js';
import type { ModelListResult } from '../../src/core/model-config.js';
import { withWebServer } from './helpers/web-server.js';

const LISTED: ModelListResult = {
  ok: true,
  models: [
    { id: 'opencode/alpha', provider: 'opencode' },
    { id: 'nvidia/org/beta', provider: 'nvidia' }
  ]
};

const post = (url: string, body?: unknown) =>
  fetch(url, {
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    ...(body === undefined ? {} : { body: JSON.stringify(body) })
  });
// eslint-disable-next-line @typescript-eslint/no-explicit-any
const json = async (res: Response): Promise<any> => res.json();

test('SCN-008／009：查看、套用與還原，和新呼叫實際使用的模型一致', async () => {
  await withWebServer({ listModels: async () => LISTED }, async ({ base, dir }) => {
    fs.mkdirSync(path.join(dir, 'data'));
    const override = path.join(dir, 'data', 'ai-config.override.yaml');
    fs.writeFileSync(override, 'model: opencode/alpha\n');

    const before = await json(await fetch(`${base}/api/model`));
    assert.equal(before.model.model, 'opencode/alpha');
    assert.equal(before.model.source, 'override');

    const listed = await json(await fetch(`${base}/api/models`));
    assert.deepEqual(listed.models, LISTED.ok ? LISTED.models : []);
    assert.deepEqual(listed.providers, ['opencode', 'nvidia']);

    const applied = await post(`${base}/api/model/apply`, { model: 'nvidia/org/beta' });
    assert.equal(applied.status, 200);
    const body = await json(applied);
    assert.equal(body.previous, 'opencode/alpha');
    assert.equal(body.model.model, 'nvidia/org/beta');
    assert.equal(loadAiConfig().model, 'nvidia/org/beta');

    const reset = await json(await post(`${base}/api/model/reset`));
    assert.equal(reset.changed, true);
    assert.notEqual(reset.model.source, 'override');
    assert.equal(fs.existsSync(override), false);
    assert.equal((await json(await post(`${base}/api/model/reset`))).changed, false);
  });
});

test('SCN-009：不在清單、格式錯誤或內容不是 JSON 時拒絕，原設定不變', async () => {
  await withWebServer({ listModels: async () => LISTED }, async ({ base, dir }) => {
    fs.mkdirSync(path.join(dir, 'data'));
    const override = path.join(dir, 'data', 'ai-config.override.yaml');
    fs.writeFileSync(override, 'model: opencode/alpha\n');
    for (const body of [
      { model: 'opencode/unknown' },
      { model: 'no-slash' },
      { model: 5 },
      {},
      7
    ]) {
      const res = await post(`${base}/api/model/apply`, body);
      assert.equal(res.status, 400, JSON.stringify(body));
      assert.match((await json(res)).error, /模型/);
    }
    const broken = await fetch(`${base}/api/model/apply`, { method: 'POST', body: '{' });
    assert.equal(broken.status, 400);
    assert.equal(fs.readFileSync(override, 'utf8'), 'model: opencode/alpha\n');
  });
});

test('SCN-008／009：清單取得失敗時說明原因、不套用，目前模型照常顯示', async () => {
  const listModels = async (): Promise<ModelListResult> => ({ ok: false, error: 'spawn ENOENT' });
  await withWebServer({ listModels }, async ({ base, dir }) => {
    fs.mkdirSync(path.join(dir, 'data'));
    const override = path.join(dir, 'data', 'ai-config.override.yaml');
    fs.writeFileSync(override, 'model: opencode/alpha\n');
    for (const res of [
      await fetch(`${base}/api/models`),
      await post(`${base}/api/model/apply`, { model: 'opencode/alpha' })
    ]) {
      assert.equal(res.status, 502);
      assert.match((await json(res)).error, /清單.*spawn ENOENT/);
    }
    assert.equal((await json(await fetch(`${base}/api/model`))).model.model, 'opencode/alpha');
  });
});

test('SCN-009：寫入失敗時顯示原因，原設定不變', async () => {
  await withWebServer({ listModels: async () => LISTED }, async ({ base, dir }) => {
    // 設定檔的位置被目錄占住，所以寫不進去
    fs.mkdirSync(path.join(dir, 'data', 'ai-config.override.yaml'), { recursive: true });
    const res = await post(`${base}/api/model/apply`, { model: 'opencode/alpha' });
    assert.equal(res.status, 500);
    assert.match((await json(res)).error, /寫入.*沒有變/);
    assert.notEqual((await json(await fetch(`${base}/api/model`))).model.source, 'override');
  });
});
