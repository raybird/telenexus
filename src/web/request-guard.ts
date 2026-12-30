import type http from 'node:http';
import net from 'node:net';
import { safeCompare } from '../utils/crypto.js';

/**
 * issue 0034：Web Console `/api/*` 的存取檢查。
 *
 * 1. 帶有效 token 的請求直接放行；其他網站與換過 DNS 的網頁都拿不到 token。
 * 2. 沒帶 token：設了 token 時，只有開啟內網信任、實際連線來源是內網，而且沒有經過代理轉送才放行。
 *    來源只看 socket，請求自己宣稱的位址與主機名稱都不算。
 * 3. 放行前再確認主機名稱與請求出處，避免其他網站借使用者的瀏覽器操作。
 */

export type RequestGuardOptions = {
  authToken?: string;
  trustPrivateNetwork: boolean;
  /** 除了 localhost 與 IP 位址之外允許的主機名稱（小寫，不含連接埠）。 */
  allowedHosts?: readonly string[];
};

export type GuardResult = { ok: true } | { ok: false; status: 401 | 403; error: string };

const FORWARDING_HEADERS = [
  'forwarded',
  'via',
  'x-forwarded-for',
  'x-forwarded-host',
  'x-forwarded-proto',
  'x-real-ip',
  'cf-connecting-ip'
];

const ALLOW: GuardResult = { ok: true };

export function checkApiRequest(
  req: http.IncomingMessage,
  queryToken: string | null,
  options: RequestGuardOptions
): GuardResult {
  if (options.authToken) {
    if (hasValidToken(req, queryToken, options.authToken)) return ALLOW;
    if (!options.trustPrivateNetwork || !isDirectPrivateConnection(req)) {
      return { ok: false, status: 401, error: 'Unauthorized' };
    }
  }

  const host = parseHost(req.headers.host);
  if (!host || !isAllowedHostname(host.hostname, options.allowedHosts ?? [])) {
    return {
      ok: false,
      status: 403,
      error: '不接受這個主機名稱。請改用 localhost 或 IP 位址，或在 WEB_ALLOWED_HOSTS 登記。'
    };
  }
  if (!isSameOrigin(req, host.host)) {
    return { ok: false, status: 403, error: '拒絕來自其他網站的請求。' };
  }
  return ALLOW;
}

/**
 * 主機上實際綁定的位址。容器內的 WEB_BIND 一定是 0.0.0.0，所以由 Compose 傳入 WEB_HOST_PUBLISH_ADDR；
 * 直接在主機執行時沒有它，`.env` 的 WEB_PUBLISH_ADDR 也沒有作用，以程式監聽的位址為準。
 */
export function resolvePublishAddress(env: NodeJS.ProcessEnv, bindHost: string): string {
  return env.WEB_HOST_PUBLISH_ADDR?.trim() || bindHost;
}

/** 不是只有本機連得到的位址，就算對外開放。 */
export function isLoopbackAddress(address: string): boolean {
  const value = address
    .trim()
    .toLowerCase()
    .replace(/^\[|\]$/g, '');
  return (
    value === 'localhost' || value === '::1' || (net.isIPv4(value) && value.startsWith('127.'))
  );
}

export function parseAllowedHosts(raw: string | undefined): string[] {
  return (
    (raw ?? '')
      .split(',')
      // 登記時常把連接埠一起寫上；檢查時只比對主機名稱
      .map((item) => item.trim().toLowerCase().replace(/:\d+$/, ''))
      .filter(Boolean)
  );
}

function hasValidToken(
  req: http.IncomingMessage,
  queryToken: string | null,
  authToken: string
): boolean {
  const header = req.headers.authorization ?? '';
  if (header.startsWith('Bearer ') && safeCompare(header.slice(7), authToken)) return true;
  return queryToken !== null && safeCompare(queryToken, authToken);
}

function isDirectPrivateConnection(req: http.IncomingMessage): boolean {
  if (FORWARDING_HEADERS.some((name) => req.headers[name] !== undefined)) return false;
  return isPrivateAddress(req.socket.remoteAddress ?? '');
}

function isPrivateAddress(raw: string): boolean {
  const ip = raw.startsWith('::ffff:') ? raw.slice('::ffff:'.length) : raw;
  if (net.isIPv4(ip)) {
    const [a = 0, b = 0] = ip.split('.').map(Number);
    return a === 127 || a === 10 || (a === 192 && b === 168) || (a === 172 && b >= 16 && b <= 31);
  }
  return net.isIPv6(ip) && (ip === '::1' || /^f[cd]/i.test(ip));
}

function parseHost(raw: string | undefined): { host: string; hostname: string } | null {
  if (!raw || /[\s/\\@?#]/.test(raw)) return null;
  try {
    const { host, hostname } = new URL(`http://${raw}`);
    return { host, hostname: hostname.replace(/^\[|\]$/g, '') };
  } catch {
    return null;
  }
}

// IP 位址不會被改指向別處（DNS rebinding），所以不必登記。
function isAllowedHostname(hostname: string, allowedHosts: readonly string[]): boolean {
  return hostname === 'localhost' || net.isIP(hostname) !== 0 || allowedHosts.includes(hostname);
}

function isSameOrigin(req: http.IncomingMessage, host: string): boolean {
  const site = req.headers['sec-fetch-site'];
  // same-site 包含同一台電腦上其他連接埠的網頁，一樣拒絕。none 是使用者自己開啟網址。
  if (site !== undefined && site !== 'same-origin' && site !== 'none') return false;
  const { origin } = req.headers;
  if (origin === undefined) return true;
  try {
    return new URL(origin).host === host;
  } catch {
    return false;
  }
}
