// issue 0034：Web Console 整合測試共用的伺服器。資料庫、context 與設定目錄都是暫存目錄，不碰開發者的 data/。
import fs from 'node:fs';
import http from 'node:http';
import net from 'node:net';
import os from 'node:os';
import path from 'node:path';
import { startWebServer } from '../../../src/web/server.js';
import { MemoryManager } from '../../../src/core/memory.js';
import { Scheduler } from '../../../src/core/scheduler.js';
import type { AIAgent } from '../../../src/core/agent.js';

export type WebOptions = Parameters<typeof startWebServer>[0];

export const silentAgent: AIAgent = {
  chat: async () => 'ok',
  summarize: async () => 'summary'
};

async function freePort(): Promise<number> {
  return new Promise((resolve, reject) => {
    const probe = net.createServer();
    probe.on('error', reject);
    probe.listen(0, '127.0.0.1', () => {
      const { port } = probe.address() as net.AddressInfo;
      probe.close(() => resolve(port));
    });
  });
}

export type WebFixture = {
  port: number;
  base: string;
  dir: string;
  memory: MemoryManager;
  scheduler: Scheduler;
  issues: string[];
};

export async function withWebServer(
  overrides: Partial<WebOptions>,
  fn: (fixture: WebFixture) => Promise<void>
): Promise<void> {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'telenexus-web-0034-'));
  const env: Record<string, string> = {
    DB_PATH: path.join(dir, 'test.db'),
    DB_DIR: dir,
    APP_PROJECT_DIR: dir,
    TZ: 'Asia/Taipei'
  };
  const previous = Object.fromEntries(Object.keys(env).map((key) => [key, process.env[key]]));
  Object.assign(process.env, env);

  const memory = new MemoryManager();
  const agent = overrides.userAgent ?? silentAgent;
  const scheduler = new Scheduler(memory, agent, { name: 'test' } as never);
  const issues: string[] = [];
  const port = await freePort();
  const server = startWebServer({
    enabled: true,
    host: '127.0.0.1',
    port,
    trustPrivateNetwork: false,
    alertErrorThreshold: 1,
    alertRunnerSuccessWarnThreshold: 80,
    defaultUserId: 'web-user',
    commandRouter: {
      handleMessage: async () => false,
      isPassthroughCommand: () => false
    } as never,
    memory,
    scheduler,
    userAgent: agent,
    chatRunnerAgent: agent,
    useRunnerForChat: false,
    chatRunnerPercent: 0,
    chatRunnerOnlyUsers: new Set<string>(),
    shouldSummarize: () => false,
    buildPrompt: (message: string) => `PROMPT:${message}`,
    recordRuntimeIssue: (scope: string) => void issues.push(scope),
    writeContextSnapshots() {},
    ...overrides
  });

  try {
    await fn({ port, base: `http://127.0.0.1:${port}`, dir, memory, scheduler, issues });
  } finally {
    scheduler.shutdown();
    await server.close();
    for (const [key, value] of Object.entries(previous)) {
      if (value === undefined) delete process.env[key];
      else process.env[key] = value;
    }
    fs.rmSync(dir, { recursive: true, force: true });
  }
}

/** fetch 不能改 Host 與 Sec-Fetch-*，所以用 http.request 直接送。 */
export function rawRequest(
  port: number,
  options: { method?: string; path?: string; headers?: Record<string, string>; body?: string }
): Promise<{ status: number; headers: http.IncomingHttpHeaders; body: string }> {
  return new Promise((resolve, reject) => {
    const req = http.request(
      {
        host: '127.0.0.1',
        port,
        method: options.method ?? 'GET',
        path: options.path ?? '/api/health',
        headers: options.headers ?? {},
        agent: false
      },
      (res) => {
        const chunks: Buffer[] = [];
        res.on('data', (chunk: Buffer) => chunks.push(chunk));
        res.on('end', () =>
          resolve({
            status: res.statusCode ?? 0,
            headers: res.headers,
            body: Buffer.concat(chunks).toString('utf8')
          })
        );
      }
    );
    req.on('error', reject);
    req.end(options.body);
  });
}
