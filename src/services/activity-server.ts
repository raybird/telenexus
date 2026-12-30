import http from 'node:http';
import { recordRuntimeIssue } from '../utils/errors.js';

export const ACTIVITY_PORT = 3041;

/**
 * 回報有沒有工作在執行（issue 0035）。桌面控制程式在停止服務或升級前，以 `docker compose exec` 在容器內讀取。
 * 只聽容器自己的 127.0.0.1，主機與其他容器都連不到；只有數量，沒有使用者與內容。
 * 和 Web Console 分開，所以 WEB_ENABLED=false 時也能查。
 */
export function startActivityServer(
  counts: () => { running: number; pending: number },
  port: number = ACTIVITY_PORT
): http.Server {
  const server = http.createServer((req, res) => {
    const found = req.method === 'GET' && req.url === '/activity';
    res.writeHead(found ? 200 : 404, { 'Content-Type': 'application/json' });
    res.end(JSON.stringify(found ? counts() : { error: 'Not found' }));
  });
  // 開不起來時服務照常執行，控制程式會顯示「無法判斷」
  server.on('error', (error) => recordRuntimeIssue('activity:listen', error));
  server.listen(port, '127.0.0.1');
  server.unref();
  return server;
}
