import { byId, el } from '../utils/dom.js';
import { toErrorMessage } from '../utils/format.js';
import { createMessage, oldestFirst, setMessageBody } from '../utils/messages.js';

const NEAR_EDGE_PX = 80;
const PAGE_SIZE = 40;
const JUMP_PAGE_SIZE = 200;

const pad = (value) => String(value).padStart(2, '0');

function dayKey(timestamp) {
  const date = new Date(timestamp);
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
}

function dayLabel(timestamp) {
  if (dayKey(timestamp) === dayKey(Date.now())) return '今天';
  return new Date(timestamp).toLocaleDateString('zh-TW', {
    year: 'numeric',
    month: 'numeric',
    day: 'numeric',
    weekday: 'short'
  });
}

const timeLabel = (timestamp) =>
  new Date(timestamp).toLocaleTimeString('zh-TW', { hour: '2-digit', minute: '2-digit' });

export function mountChatView(container, { services }) {
  container.innerHTML = `
    <div class="chat">
      <div class="chat-head row">
        <h1>聊天</h1>
        <label for="jumpDate" class="push">跳到日期</label>
        <input id="jumpDate" type="date" />
        <button type="button" id="reloadChat">重新載入</button>
      </div>
      <div class="chat-stream" tabindex="0" role="region" aria-label="對話內容">
        <div class="messages"></div>
      </div>
      <form class="composer" aria-label="送出訊息">
        <div class="composer-row">
          <textarea id="chatInput" rows="1" aria-label="訊息" placeholder="輸入訊息" enterkeyhint="send" aria-describedby="chatStatus"></textarea>
          <button type="submit" class="primary" id="sendBtn">送出</button>
          <button type="button" class="danger" id="stopBtn" hidden>停止</button>
        </div>
        <p id="chatStatus" class="hint" role="status"></p>
      </form>
    </div>
  `;

  const IDLE_HINT = 'Enter 送出，Shift + Enter 換行';
  const stream = byId(container, '.chat-stream');
  const messages = byId(container, '.messages');
  const form = byId(container, '.composer');
  const input = byId(container, '#chatInput');
  const sendBtn = byId(container, '#sendBtn');
  const stopBtn = byId(container, '#stopBtn');
  const status = byId(container, '#chatStatus');
  const jumpDate = byId(container, '#jumpDate');

  let loaded = false;
  let loading = false;
  let hasMore = true;
  let oldest = 0;
  /** 進行中的回合：`{ requestId, stopRequested }`。 */
  let turn = null;

  const atBottom = () =>
    stream.scrollHeight - stream.scrollTop - stream.clientHeight < NEAR_EDGE_PX;
  const scrollToBottom = () => (stream.scrollTop = stream.scrollHeight);
  const setStatus = (text) => (status.textContent = text);

  function createDivider(timestamp) {
    return el('div', { class: 'divider', 'data-day': dayKey(timestamp) }, dayLabel(timestamp));
  }

  function buildRows(items) {
    const nodes = [];
    let day = '';
    for (const item of items) {
      if (dayKey(item.timestamp) !== day) {
        day = dayKey(item.timestamp);
        nodes.push(createDivider(item.timestamp));
      }
      nodes.push(createMessage({ ...item, timeLabel: timeLabel(item.timestamp) }).node);
    }
    return nodes;
  }

  function appendMessage(role, content) {
    const now = Date.now();
    const lastDivider = [...messages.querySelectorAll('.divider')].at(-1);
    if (lastDivider?.dataset.day !== dayKey(now)) messages.append(createDivider(now));
    const message = createMessage({ role, content, timeLabel: timeLabel(now) });
    messages.append(message.node);
    scrollToBottom();
    return message;
  }

  /** 載入更早的一頁，畫面停在原本看的位置。 */
  async function loadOlder(limit = PAGE_SIZE) {
    if (loading || !hasMore) return;
    loading = true;
    try {
      const data = await services.memory.getHistoryBefore(oldest, limit);
      const items = oldestFirst(data.items);
      hasMore = data.hasMore === true && items.length > 0;
      if (items.length === 0) return;
      oldest = Number(data.nextBeforeTimestamp) || Number(items[0].timestamp);

      const heightBefore = stream.scrollHeight;
      const topBefore = stream.scrollTop;
      const firstDivider = messages.querySelector('.divider');
      if (firstDivider?.dataset.day === dayKey(items.at(-1).timestamp)) firstDivider.remove();
      messages.prepend(...buildRows(items));
      stream.scrollTop = topBefore + stream.scrollHeight - heightBefore;
    } finally {
      loading = false;
    }
  }

  async function reload() {
    if (turn || loading) return;
    messages.replaceChildren();
    hasMore = true;
    oldest = 0;
    setStatus('載入對話中…');
    try {
      await loadOlder();
      loaded = true;
      if (!messages.hasChildNodes()) {
        messages.append(
          el('p', { class: 'muted', id: 'chatEmpty' }, '還沒有對話，從下面輸入第一則訊息。')
        );
      }
      scrollToBottom();
      setStatus(IDLE_HINT);
    } catch (error) {
      setStatus(`讀不到對話：${toErrorMessage(error)}`);
    }
  }

  async function jumpTo(day) {
    setStatus('尋找日期中…');
    while (hasMore && (!oldest || dayKey(oldest) >= day)) await loadOlder(JUMP_PAGE_SIZE);
    const dividers = [...messages.querySelectorAll('.divider')];
    const target = dividers.find((node) => node.dataset.day >= day) ?? dividers.at(-1);
    if (!target) {
      setStatus('還沒有對話。');
      return;
    }
    target.scrollIntoView({ block: 'start' });
    setStatus(
      target.dataset.day === day
        ? IDLE_HINT
        : `這一天沒有對話，已移到最接近的 ${target.textContent}。`
    );
  }

  function fitInput() {
    input.style.height = 'auto';
    input.style.height = `${Math.min(input.scrollHeight + 2, 200)}px`;
  }

  function setTurn(next) {
    turn = next;
    sendBtn.hidden = turn !== null;
    stopBtn.hidden = turn === null;
    stopBtn.disabled = false;
  }

  async function requestStop() {
    if (!turn) return;
    turn.stopRequested = true;
    stopBtn.disabled = true;
    setStatus('停止中…');
    // 還沒收到編號時，等 start 事件再送
    if (!turn.requestId) return;
    try {
      await services.chat.stop(turn.requestId);
    } catch (error) {
      // 404 代表剛好結束，畫面會收到結束事件
      if (error.status === 404) return;
      stopBtn.disabled = false;
      setStatus(`無法停止：${toErrorMessage(error)}`);
    }
  }

  async function send() {
    const text = input.value.trim();
    if (!text) return;
    if (turn) {
      setStatus('等這一則回覆完成，或按「停止」後再送出。');
      return;
    }

    input.value = '';
    fitInput();
    byIdOrNull('#chatEmpty')?.remove();
    appendMessage('user', text);
    const reply = appendMessage('model', '思考中…');
    let buffer = '';
    let outcome = null;
    let frame = 0;
    setTurn({ requestId: '', stopRequested: false });
    setStatus('思考中…');
    // 焦點留在輸入框：移到「停止」的話，多按一次 Enter 就會誤停
    input.focus();

    const draw = () => {
      frame = 0;
      const follow = atBottom();
      setMessageBody(reply.body, buffer);
      if (follow) scrollToBottom();
    };

    try {
      await services.chat.streamMessage(text, {
        start({ requestId }) {
          turn.requestId = requestId;
          if (turn.stopRequested) void requestStop();
        },
        status(payload) {
          if (!turn.stopRequested) setStatus(payload.text);
        },
        chunk(payload) {
          buffer += payload.text || '';
          if (!frame) frame = requestAnimationFrame(draw);
        },
        done(payload) {
          outcome = payload.failed ? 'failed' : 'done';
          buffer = payload.reply || '（沒有內容）';
        },
        stopped() {
          outcome = 'stopped';
        },
        error(payload) {
          outcome = 'failed';
          buffer = [buffer, `回覆失敗：${payload.error || '未知的錯誤'}`]
            .filter(Boolean)
            .join('\n\n');
        }
      });
      if (!outcome) {
        throw new Error('連線中斷，沒有收到完整的回覆。背景可能還在處理，稍後可以重新載入對話。');
      }
    } catch (error) {
      outcome = 'failed';
      buffer = [buffer, `沒有完成：${toErrorMessage(error)}`].filter(Boolean).join('\n\n');
    }

    cancelAnimationFrame(frame);
    setTurn(null);
    if (outcome === 'stopped') {
      buffer ||= '（沒有內容）';
      reply.meta.append('　已停止');
    }
    draw();
    if (outcome === 'failed') {
      reply.node.classList.add('failed');
      // 已經開始打下一則時不覆蓋；失敗的原文仍在上面的對話裡
      if (!input.value.trim()) {
        input.value = text;
        fitInput();
      }
      setStatus('沒有得到回覆，原本的文字已保留，可以修改後再送出。');
    } else {
      setStatus(outcome === 'stopped' ? '已停止，可以送下一則訊息。' : IDLE_HINT);
    }
    if (!container.hidden) input.focus();
  }

  const byIdOrNull = (selector) => container.querySelector(selector);

  form.addEventListener('submit', (event) => {
    event.preventDefault();
    void send();
  });
  input.addEventListener('keydown', (event) => {
    // 注音等輸入法用 Enter 選字時不送出
    if (event.key !== 'Enter' || event.shiftKey || event.isComposing) return;
    event.preventDefault();
    void send();
  });
  input.addEventListener('input', fitInput);
  stopBtn.addEventListener('click', () => void requestStop());
  byId(container, '#reloadChat').addEventListener('click', () => void reload());
  jumpDate.addEventListener('change', () => {
    if (!jumpDate.value) return;
    jumpTo(jumpDate.value).catch((error) => setStatus(`讀不到對話：${toErrorMessage(error)}`));
  });
  stream.addEventListener('scroll', () => {
    if (stream.scrollTop > NEAR_EDGE_PX || !loaded) return;
    loadOlder().catch((error) => setStatus(`讀不到更早的對話：${toErrorMessage(error)}`));
  });
  container.addEventListener('view:show', () => {
    if (loaded) scrollToBottom();
    else void reload();
  });
}
