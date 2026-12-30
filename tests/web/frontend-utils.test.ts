// issue 0034：前端的純函式（不需要瀏覽器）。
import test from 'node:test';
import assert from 'node:assert/strict';
import path from 'node:path';
import { pathToFileURL } from 'node:url';

const load = (file: string) =>
  import(pathToFileURL(path.resolve(import.meta.dirname, '../../src/web/public/app', file)).href);
const { buildCron, describeCron, parseCron } = await load('utils/cron.js');
const { renderMarkdownToHtml } = await load('utils/markdown.js');
const { formatRunTime } = await load('utils/format.js');

test('SCN-006：每小時、每天、每週與自訂都產生對應的 cron', () => {
  assert.equal(buildCron({ mode: 'hourly', minute: '5' }), '5 * * * *');
  assert.equal(buildCron({ mode: 'daily', time: '09:05' }), '5 9 * * *');
  assert.equal(
    buildCron({ mode: 'weekly', time: '00:30', days: ['0', '3', '1'] }),
    '30 0 * * 0,1,3'
  );
  assert.equal(buildCron({ mode: 'custom', custom: ' */5 * * * * ' }), '*/5 * * * *');
});

test('SCN-006：沒填完整時回傳空字串，不會拼出錯的 cron', () => {
  assert.equal(buildCron({ mode: 'hourly', minute: '' }), '');
  assert.equal(buildCron({ mode: 'daily', time: '' }), '');
  assert.equal(buildCron({ mode: 'weekly', time: '09:00', days: [] }), '');
});

test('SCN-007：開啟表單再儲存，原本的 cron 一字不差', () => {
  const crons = [
    ['15 * * * *', 'hourly'],
    ['0 9 * * *', 'daily'],
    ['0 8 * * 1,4', 'weekly'],
    ['0 8 * * 4,1', 'custom'],
    ['0 8 * * 1,1', 'custom'],
    ['0 8 * * 7', 'custom'],
    ['0 8 * * 1-5', 'custom'],
    ['00 09 * * *', 'custom'],
    ['0  9 * * *', 'custom'],
    ['*/10 * * * *', 'custom'],
    ['0 9 1 * *', 'custom'],
    ['0 25 * * *', 'custom'],
    ['60 * * * *', 'custom']
  ];
  for (const [cron, mode] of crons) {
    const parsed = parseCron(cron);
    assert.equal(parsed.mode, mode, cron);
    assert.equal(buildCron(parsed), cron, cron);
  }
});

test('清單以中文描述頻率，認不出來的顯示原本的 cron', () => {
  assert.equal(describeCron('5 * * * *'), '每小時的 05 分');
  assert.equal(describeCron('30 9 * * *'), '每天 09:30');
  assert.equal(describeCron('0 8 * * 0,1,4'), '每週一、四、日 08:00');
  assert.equal(describeCron('0 9 * * 1-5'), '自訂：0 9 * * 1-5');
});

test('執行時間以排程的時區顯示', () => {
  const at = Date.UTC(2026, 11, 31, 1, 30);
  assert.match(formatRunTime(at, 'Asia/Taipei'), /12\/31.*09:30/);
  assert.match(formatRunTime(at, 'America/New_York'), /12\/30.*20:30/);
});

test('Markdown 不會讓內容變成標籤或屬性；網址的 & 保持正確', () => {
  const html = renderMarkdownToHtml(
    '<img src=x onerror=alert(1)> [a](https://x.example/"onclick="alert(1)) [b](https://x.example/?p=1&q=2) [c](javascript:alert(1))'
  );
  assert.doesNotMatch(html, /<img/);
  assert.doesNotMatch(html, /"onclick/);
  assert.doesNotMatch(html, /href="javascript/);
  assert.match(html, /href="https:\/\/x\.example\/\?p=1&amp;q=2"/);
});
