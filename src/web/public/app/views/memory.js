import { byId, el } from '../utils/dom.js';
import { formatTimestamp, toErrorMessage } from '../utils/format.js';
import { createMessage, oldestFirst } from '../utils/messages.js';

const PAGE_SIZE = 12;

export function mountMemoryView(container, { services }) {
  container.innerHTML = `
    <div class="view">
      <header class="view-head">
        <h1>記憶</h1>
        <button type="button" class="push" id="exportJson">匯出 JSON</button>
        <button type="button" id="exportCsv">匯出 CSV</button>
        <p>TeleNexus 記得的所有對話。</p>
      </header>
      <p id="memoryStatus" role="status" hidden></p>
      <section class="stack" aria-labelledby="searchTitle">
        <h2 id="searchTitle">搜尋</h2>
        <search>
          <form class="row" id="searchForm">
            <label for="searchInput">關鍵字</label>
            <input id="searchInput" type="search" style="flex: 1; width: 0" />
            <button type="submit">搜尋</button>
          </form>
        </search>
        <p id="searchInfo" class="muted" role="status" hidden></p>
        <div class="messages" id="searchList" hidden></div>
      </section>
      <section class="stack" aria-labelledby="historyTitle">
        <div class="row">
          <h2 id="historyTitle">歷史對話</h2>
          <span id="pageInfo" class="muted push"></span>
          <button type="button" id="newerPage">較新</button>
          <button type="button" id="olderPage">較舊</button>
        </div>
        <div class="messages" id="historyList"></div>
      </section>
    </div>
  `;

  const status = byId(container, '#memoryStatus');
  const searchInput = byId(container, '#searchInput');
  const searchInfo = byId(container, '#searchInfo');
  const searchList = byId(container, '#searchList');
  const historyList = byId(container, '#historyList');
  const pageInfo = byId(container, '#pageInfo');
  const newerBtn = byId(container, '#newerPage');
  const olderBtn = byId(container, '#olderPage');

  let offset = 0;
  let stopUpdates = null;

  function setStatus(text) {
    status.textContent = text;
    status.hidden = !text;
  }

  function toNodes(items) {
    return oldestFirst(items).map(
      (item) => createMessage({ ...item, timeLabel: formatTimestamp(item.timestamp) }).node
    );
  }

  async function loadHistory() {
    try {
      const data = await services.memory.getHistory(offset, PAGE_SIZE);
      const nodes = toNodes(data.items);
      historyList.replaceChildren(
        ...(nodes.length > 0 ? nodes : [el('p', { class: 'muted' }, '還沒有對話。')])
      );
      const pages = Math.max(1, Math.ceil(Number(data.total || 0) / PAGE_SIZE));
      pageInfo.textContent = `第 ${offset / PAGE_SIZE + 1} / ${pages} 頁，共 ${data.total} 則`;
      newerBtn.disabled = offset === 0;
      olderBtn.disabled = data.hasMore !== true;
      setStatus('');
    } catch (error) {
      setStatus(`讀不到歷史對話：${toErrorMessage(error)}`);
    }
  }

  async function search() {
    const text = searchInput.value.trim();
    searchInfo.hidden = false;
    searchList.hidden = true;
    if (!text) {
      searchInfo.textContent = '請輸入關鍵字。';
      return;
    }
    searchInfo.textContent = '搜尋中…';
    try {
      const { items = [] } = await services.memory.search(text);
      searchInfo.textContent =
        items.length > 0
          ? `找到 ${items.length} 則`
          : `沒有找到「${text}」，可以試試較短的關鍵字。`;
      searchList.replaceChildren(...toNodes(items));
      searchList.hidden = items.length === 0;
    } catch (error) {
      searchInfo.textContent = `搜尋失敗：${toErrorMessage(error)}`;
    }
  }

  function turnPage(delta) {
    offset = Math.max(0, offset + delta);
    void loadHistory();
  }

  function exportAs(format) {
    setStatus('匯出中…');
    services.memory
      .exportAs(format)
      .then(() => setStatus('已下載。'))
      .catch((error) => setStatus(`匯出失敗：${toErrorMessage(error)}`));
  }

  byId(container, '#searchForm').addEventListener('submit', (event) => {
    event.preventDefault();
    void search();
  });
  newerBtn.addEventListener('click', () => turnPage(-PAGE_SIZE));
  olderBtn.addEventListener('click', () => turnPage(PAGE_SIZE));
  byId(container, '#exportJson').addEventListener('click', () => exportAs('json'));
  byId(container, '#exportCsv').addEventListener('click', () => exportAs('csv'));

  container.addEventListener('view:show', () => {
    void loadHistory();
    stopUpdates ??= services.memory.streamUpdates(
      {
        // 正在看較舊的頁時不換頁
        update: () => void (offset === 0 && loadHistory())
      },
      () => (stopUpdates = null)
    );
  });
  container.addEventListener('view:hide', () => stopUpdates?.());
}
