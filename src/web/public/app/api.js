function parseJsonSafe(res) {
  return res.json().catch(() => ({}));
}

/** 伺服器拒絕時丟出的錯誤：`status` 是 HTTP 狀態碼，`fields` 是各欄位的錯誤說明。 */
async function toApiError(res) {
  const data = await parseJsonSafe(res);
  const message =
    res.status === 401
      ? '需要有效的 token，請到「設定」填寫。'
      : data.error || `要求失敗（HTTP ${res.status}）`;
  return Object.assign(new Error(message), { status: res.status, fields: data.fields });
}

async function fetchOrExplain(path, options) {
  try {
    return await fetch(path, options);
  } catch (error) {
    if (options.signal?.aborted) throw error;
    throw new Error('連不到 TeleNexus，請確認服務正在執行。');
  }
}

function parseSseEvent(eventText) {
  const lines = eventText.split('\n');
  let eventName = 'message';
  let dataText = '';
  for (const line of lines) {
    if (line.startsWith('event:')) {
      eventName = line.slice(6).trim();
    } else if (line.startsWith('data:')) {
      dataText += line.slice(5).trim();
    }
  }
  if (!dataText) {
    return null;
  }
  let payload = {};
  try {
    payload = JSON.parse(dataText);
  } catch {
    payload = {};
  }
  return { eventName, payload };
}

async function consumeSseResponse(res, handlers, signal) {
  const decoder = new TextDecoder('utf-8');
  const reader = res.body.getReader();
  let buffer = '';

  while (true) {
    if (signal?.aborted) {
      break;
    }
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    let splitIndex = buffer.indexOf('\n\n');
    while (splitIndex !== -1) {
      const eventText = buffer.slice(0, splitIndex);
      buffer = buffer.slice(splitIndex + 2);
      const event = parseSseEvent(eventText);
      if (event && handlers && typeof handlers[event.eventName] === 'function') {
        handlers[event.eventName](event.payload);
      }
      splitIndex = buffer.indexOf('\n\n');
    }
  }
}

export function createApi(state) {
  function withToken(headers = {}) {
    const token = state.getToken();
    return token ? { ...headers, Authorization: `Bearer ${token}` } : headers;
  }

  async function send(path, options = {}) {
    const res = await fetchOrExplain(path, {
      cache: 'no-store',
      ...options,
      headers: withToken(options.headers)
    });
    if (!res.ok) throw await toApiError(res);
    return res;
  }

  const request = async (path, options) => parseJsonSafe(await send(path, options));

  const sendJson = (method, path, body = {}) =>
    request(path, {
      method,
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body)
    });

  async function streamChat(message, handlers) {
    const res = await send('/api/chat/stream', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ message })
    });
    await consumeSseResponse(res, handlers);
  }

  /** 開始接收事件；回傳停止接收的函式。連線結束或失敗時呼叫一次 `onEnd`。 */
  function openSse(path, handlers, onEnd) {
    const controller = new AbortController();
    void (async () => {
      try {
        const res = await send(path, { signal: controller.signal });
        await consumeSseResponse(res, handlers, controller.signal);
      } catch {
        // 即時更新中斷不影響操作；下次顯示頁面時會重新連線
      } finally {
        onEnd();
      }
    })();
    return () => controller.abort();
  }

  /** 以標頭帶 token 下載，不把 token 放進網址。 */
  async function download(path, filename) {
    const blob = await (await send(path)).blob();
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = filename;
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 10_000);
  }

  return { request, sendJson, streamChat, openSse, download };
}
