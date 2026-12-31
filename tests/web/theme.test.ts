import assert from 'node:assert/strict';
import { afterEach, describe, test } from 'node:test';

const { createState } = await import(
  new URL('../../src/web/public/app/state.js', import.meta.url).href
);

/** 模擬瀏覽器：只有 state.js 用到的部分。 */
function openPage(search: string, saved: Record<string, string> = {}) {
  const store = new Map(Object.entries(saved));
  const attributes = new Map<string, string>();
  const location = { pathname: '/', search, hash: '#/status' };
  const urls: string[] = [];
  Object.assign(globalThis, {
    window: {
      location,
      history: { replaceState: (_s: unknown, _t: string, url: string) => urls.push(url) },
      localStorage: {
        getItem: (key: string) => store.get(key) ?? null,
        setItem: (key: string, value: string) => store.set(key, value),
        removeItem: (key: string) => store.delete(key)
      }
    },
    document: {
      documentElement: {
        setAttribute: (name: string, value: string) => attributes.set(name, value),
        removeAttribute: (name: string) => attributes.delete(name)
      }
    }
  });
  const state = createState();
  state.applyTheme();
  return { state, store, urls, shown: () => attributes.get('data-theme') };
}

describe('Web Console 的外觀（issue 0037）', () => {
  afterEach(() => {
    delete (globalThis as Record<string, unknown>).window;
    delete (globalThis as Record<string, unknown>).document;
  });

  test('網址帶入的外觀優先，但不蓋掉存下來的選擇', () => {
    const page = openPage('?theme=dark', { telenexus_theme: 'light' });
    assert.equal(page.shown(), 'dark');
    assert.equal(page.state.getTheme(), 'dark');
    page.state.setTheme('dark'); // 只改 token、外觀沒有變
    assert.equal(page.store.get('telenexus_theme'), 'light');
    assert.deepEqual(page.urls, []);
  });

  test('在主控台改外觀後，以那個選擇為準，網址不再指定', () => {
    const page = openPage('?theme=dark');
    page.state.setTheme('light');
    assert.equal(page.shown(), 'light');
    assert.equal(page.store.get('telenexus_theme'), 'light');
    assert.deepEqual(page.urls, ['/#/status']);
    page.state.setTheme('system');
    assert.equal(page.shown(), undefined);
    assert.equal(page.store.has('telenexus_theme'), false);
  });

  test('另一個分頁改過外觀後，在這裡儲存也會換成同一個', () => {
    const page = openPage('', { telenexus_theme: 'light' });
    page.store.set('telenexus_theme', 'dark'); // 另一個分頁改的
    assert.equal(page.shown(), 'light');
    page.state.setTheme('dark');
    assert.equal(page.shown(), 'dark');
  });

  test('沒有帶入或看不懂時，使用原本的設定', () => {
    for (const search of ['', '?theme=', '?theme=purple', '?theme=system']) {
      assert.equal(openPage(search).shown(), undefined, search);
      assert.equal(openPage(search, { telenexus_theme: 'dark' }).shown(), 'dark', search);
    }
  });
});
