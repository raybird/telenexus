import { byId, el } from '../utils/dom.js';
import { toErrorMessage } from '../utils/format.js';

const SOURCE_LABELS = {
  override: '自行設定（data/ai-config.override.yaml）',
  base: '預設（ai-config.yaml）',
  none: '沒有指定，由 opencode 決定'
};

export function mountModelsView(container, { services }) {
  container.innerHTML = `
    <div class="view">
      <header class="view-head">
        <h1>模型</h1>
        <p>這是全域設定：套用或還原之後，網頁聊天、Telegram 與排程的新工作都會用新的模型，不必重啟。進行中的工作不受影響。</p>
      </header>
      <section class="current-model row" aria-labelledby="currentTitle">
        <div>
          <h2 id="currentTitle" class="muted">目前使用</h2>
          <div class="model-id mono" id="currentModel">讀取中…</div>
          <div class="muted" id="currentSource"></div>
        </div>
        <button type="button" class="push" id="resetModel" disabled>還原預設</button>
      </section>
      <p id="modelStatus" role="status" hidden></p>
      <form class="stack" id="modelForm">
        <div class="row">
          <h2>可用清單</h2>
          <button type="button" class="push" id="reloadModels">重新整理清單</button>
        </div>
        <p class="muted">清單由 opencode 提供。列在上面不代表已經確認可以呼叫，額度或權限不足時仍會失敗。</p>
        <search class="filters">
          <div class="field">
            <label for="providerFilter">供應商</label>
            <select id="providerFilter"></select>
          </div>
          <div class="field">
            <label for="modelQuery">搜尋</label>
            <input id="modelQuery" type="search" autocomplete="off" autocapitalize="none" spellcheck="false" />
          </div>
        </search>
        <fieldset>
          <legend id="modelCount" role="status"></legend>
          <div class="list model-list" id="modelList"></div>
        </fieldset>
        <div class="actions">
          <button type="submit" class="primary" id="applyModel" disabled>套用模型</button>
        </div>
      </form>
    </div>
  `;

  const form = byId(container, '#modelForm');
  const list = byId(container, '#modelList');
  const count = byId(container, '#modelCount');
  const provider = byId(container, '#providerFilter');
  const query = byId(container, '#modelQuery');
  const status = byId(container, '#modelStatus');
  const resetBtn = byId(container, '#resetModel');
  const applyBtn = byId(container, '#applyModel');
  const reloadBtn = byId(container, '#reloadModels');

  let current = {};
  let models = [];
  let selected = '';
  let listLoaded = false;
  let busy = false;

  function setStatus(text) {
    status.textContent = text;
    status.hidden = !text;
  }

  function updateButtons() {
    resetBtn.disabled = busy || current.source !== 'override';
    applyBtn.disabled = busy || !selected || selected === current.model;
  }

  function showCurrent(model) {
    current = model;
    byId(container, '#currentModel').textContent = model.model ?? '由 opencode 決定';
    byId(container, '#currentSource').textContent =
      `來源：${SOURCE_LABELS[model.source] ?? '不明'}`;
    updateButtons();
  }

  function showList() {
    const text = query.value.trim().toLowerCase();
    const shown = models.filter(
      (item) =>
        (!provider.value || item.provider === provider.value) &&
        item.id.toLowerCase().includes(text)
    );
    // 看不到的選項不能被套用
    if (!shown.some((item) => item.id === selected)) selected = '';
    count.textContent = `共 ${models.length} 個，顯示 ${shown.length} 個`;
    list.replaceChildren(
      ...(shown.length > 0
        ? shown.map((item) =>
            el(
              'label',
              {},
              el('input', {
                type: 'radio',
                name: 'model',
                value: item.id,
                checked: item.id === selected
              }),
              el('span', { class: 'model-id mono' }, item.id),
              item.id === current.model ? el('span', { class: 'muted' }, '目前使用') : null
            )
          )
        : [
            el('p', { class: 'muted' }, models.length > 0 ? '沒有符合條件的模型。' : '清單是空的。')
          ])
    );
    updateButtons();
  }

  async function loadCurrent() {
    try {
      showCurrent((await services.models.getState()).model);
      if (listLoaded) showList();
    } catch (error) {
      setStatus(`讀不到目前的模型：${toErrorMessage(error)}`);
    }
  }

  async function loadList() {
    reloadBtn.disabled = true;
    count.textContent = '讀取清單中…';
    try {
      const data = await services.models.getList();
      models = data.models;
      const previous = provider.value;
      provider.replaceChildren(
        new Option('全部', ''),
        ...data.providers.map((name) => new Option(name, name))
      );
      provider.value = data.providers.includes(previous) ? previous : '';
      listLoaded = true;
      showList();
    } catch (error) {
      models = [];
      selected = '';
      listLoaded = false;
      count.textContent = '沒有清單';
      list.replaceChildren(el('p', {}, toErrorMessage(error)));
      updateButtons();
    } finally {
      reloadBtn.disabled = false;
    }
  }

  async function change(doing, action) {
    busy = true;
    updateButtons();
    setStatus(doing);
    try {
      const data = await action();
      showCurrent(data.model);
      if (listLoaded) showList();
      setStatus(`之後的新工作會使用 ${data.model.model ?? 'opencode 決定的模型'}。`);
    } catch (error) {
      setStatus(`沒有變更：${toErrorMessage(error)}`);
    } finally {
      busy = false;
      updateButtons();
    }
  }

  form.addEventListener('submit', (event) => {
    event.preventDefault();
    // 在搜尋欄按 Enter 只是要搜尋，不套用
    if (event.submitter !== applyBtn || document.activeElement === query || !selected) return;
    const model = selected;
    void change('套用中…', () => services.models.apply(model));
  });
  list.addEventListener('change', (event) => {
    selected = event.target.value;
    updateButtons();
  });
  provider.addEventListener('change', showList);
  query.addEventListener('input', showList);
  resetBtn.addEventListener('click', () => void change('還原中…', () => services.models.reset()));
  reloadBtn.addEventListener('click', () => void loadList());
  container.addEventListener('view:show', () => {
    void loadCurrent();
    if (!listLoaded) void loadList();
  });
}
