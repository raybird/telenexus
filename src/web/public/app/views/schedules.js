import { buildCron, describeCron, parseCron, WEEKDAYS } from '../utils/cron.js';
import { byId, confirmAction, el } from '../utils/dom.js';
import { formatRunTime, toErrorMessage } from '../utils/format.js';

const PREVIEW_DELAY_MS = 250;
const DEFAULT_CRON = '0 9 * * *';

export function mountSchedulesView(container, { services }) {
  container.innerHTML = `
    <div class="view">
      <header class="view-head">
        <h1>排程</h1>
        <button type="button" class="push" id="reloadSchedules">重新載入</button>
        <button type="button" class="primary" id="addSchedule">新增排程</button>
        <p>時間到了會自動執行，結果送到 Telegram。</p>
      </header>
      <p id="scheduleStatus" role="status" hidden></p>
      <ul class="list" id="scheduleList"></ul>
      <section class="row">
        <div>
          <h2>手動追蹤分析</h2>
          <p class="muted">立刻檢查最近的對話有沒有需要追蹤的事。平常會自動執行。</p>
        </div>
        <button type="button" class="push" id="reflectBtn">立即分析</button>
      </section>
    </div>

    <dialog id="scheduleDialog" aria-labelledby="scheduleTitle">
      <form class="stack" novalidate>
        <h2 id="scheduleTitle"></h2>
        <div class="field">
          <label for="scheduleName">名稱</label>
          <input id="scheduleName" name="name" required aria-describedby="nameError" autofocus />
          <p class="field-error" id="nameError"></p>
        </div>
        <fieldset>
          <legend>執行時間</legend>
          <div class="choices">
            <label><input type="radio" name="mode" value="hourly" /> 每小時</label>
            <label><input type="radio" name="mode" value="daily" /> 每天</label>
            <label><input type="radio" name="mode" value="weekly" /> 每週</label>
            <label><input type="radio" name="mode" value="custom" /> 自訂 cron</label>
          </div>
        </fieldset>
        <div class="field" data-for="hourly">
          <label for="scheduleMinute">每小時的第幾分鐘</label>
          <input id="scheduleMinute" name="minute" type="number" min="0" max="59" aria-describedby="cronError" />
        </div>
        <fieldset data-for="weekly">
          <legend>星期</legend>
          <div class="choices" id="weekdays"></div>
        </fieldset>
        <div class="field" data-for="daily weekly">
          <label for="scheduleTime">時間</label>
          <input id="scheduleTime" name="time" type="time" aria-describedby="cronError" />
        </div>
        <div class="field" data-for="custom">
          <label for="scheduleCron">cron</label>
          <input id="scheduleCron" name="custom" class="mono" autocomplete="off" spellcheck="false" aria-describedby="cronHint cronError" />
          <p class="hint" id="cronHint">五個欄位：分 時 日 月 星期，例如 0 9 * * 1-5 是週一到週五 09:00。</p>
        </div>
        <p class="field-error" id="cronError"></p>
        <div class="preview" id="cronPreview" role="status"></div>
        <div class="field">
          <label for="schedulePrompt">要執行的內容</label>
          <textarea id="schedulePrompt" name="prompt" rows="5" required aria-describedby="promptError"></textarea>
          <p class="field-error" id="promptError"></p>
        </div>
        <p class="field-error" id="formError" role="alert"></p>
        <div class="actions">
          <button type="button" id="cancelSchedule">取消</button>
          <button type="submit" class="primary">儲存</button>
        </div>
      </form>
    </dialog>
  `;

  const list = byId(container, '#scheduleList');
  const status = byId(container, '#scheduleStatus');
  const dialog = byId(container, '#scheduleDialog');
  const form = byId(dialog, 'form');
  const saveBtn = byId(form, 'button[type="submit"]');
  const preview = byId(form, '#cronPreview');
  const formError = byId(form, '#formError');
  const fields = form.elements;
  byId(form, '#weekdays').append(
    ...WEEKDAYS.map((day) =>
      el('label', {}, el('input', { type: 'checkbox', name: 'days', value: day.value }), day.label)
    )
  );

  let timeZone;
  /** 正在編輯的排程；新增時是 null。 */
  let editing = null;
  let initialValues = '';
  let previewTimer = 0;
  let previewRun = 0;

  function setStatus(text) {
    status.textContent = text;
    status.hidden = !text;
  }

  async function run(doing, action) {
    setStatus(doing);
    try {
      setStatus((await action()) ?? '');
    } catch (error) {
      setStatus(toErrorMessage(error));
    }
  }

  // ── 清單 ──

  function describeNextRun(item) {
    if (!item.is_active) return '已停用';
    return item.nextRun ? `下次執行：${formatRunTime(item.nextRun, timeZone)}` : '沒有下次執行時間';
  }

  function createItem(item) {
    const button = (label, action, className) =>
      el(
        'button',
        {
          type: 'button',
          class: className,
          'aria-label': `${label}「${item.name}」`,
          onclick: action
        },
        label
      );
    return el(
      'li',
      { class: `schedule${item.is_active ? '' : ' paused'}` },
      el('h2', {}, item.name),
      el(
        'div',
        {},
        `${describeCron(item.cron)}　`,
        el('span', { class: 'muted' }, describeNextRun(item))
      ),
      el('div', { class: 'schedule-prompt' }, item.prompt),
      el(
        'div',
        { class: 'actions' },
        button('編輯', () => openForm(item)),
        button(item.is_active ? '停用' : '啟用', () => toggle(item)),
        button('刪除', () => remove(item), 'danger-text')
      )
    );
  }

  async function load() {
    const data = await services.schedules.getAll();
    timeZone = data.timezone;
    const items = data.items ?? [];
    list.replaceChildren(
      ...(items.length > 0
        ? items.map(createItem)
        : [el('li', { class: 'muted' }, '還沒有排程。按「新增排程」建立第一個。')])
    );
  }

  const toggle = (item) =>
    run('更新中…', async () => {
      await services.schedules.toggle(item.id, !item.is_active);
      await load();
      return `已${item.is_active ? '停用' : '啟用'}「${item.name}」。`;
    });

  async function remove(item) {
    const confirmed = await confirmAction({
      title: `刪除排程「${item.name}」？`,
      body: '刪除後不會再執行，也無法復原。只是暫時不用的話，可以改按「停用」。',
      confirmLabel: '刪除'
    });
    if (!confirmed) return;
    await run('刪除中…', async () => {
      await services.schedules.remove(item.id);
      await load();
      return `已刪除「${item.name}」。`;
    });
  }

  // ── 表單 ──

  function readForm() {
    const cron = buildCron({
      mode: fields.mode.value,
      minute: fields.minute.value,
      time: fields.time.value,
      days: [...fields.days].filter((box) => box.checked).map((box) => box.value),
      custom: fields.custom.value
    });
    return { name: fields.name.value.trim(), cron, prompt: fields.prompt.value.trim() };
  }

  function showModeFields() {
    for (const node of form.querySelectorAll('[data-for]')) {
      node.hidden = !node.dataset.for.split(' ').includes(fields.mode.value);
    }
  }

  function setFieldError(name, message = '') {
    const inputs = name === 'cron' ? [fields.minute, fields.time, fields.custom] : [fields[name]];
    byId(form, `#${name}Error`).textContent = message;
    for (const input of inputs) {
      if (message) input.setAttribute('aria-invalid', 'true');
      else input.removeAttribute('aria-invalid');
    }
  }

  function showErrors(errors) {
    const missingDay =
      fields.mode.value === 'weekly' && ![...fields.days].some((box) => box.checked);
    setFieldError('name', errors.name);
    setFieldError('cron', errors.cron && missingDay ? '請至少選一天。' : errors.cron);
    setFieldError('prompt', errors.prompt);
    const invalid = [...form.querySelectorAll('[aria-invalid="true"]')].find(
      (node) => node.offsetParent !== null
    );
    invalid?.focus();
  }

  async function updatePreview() {
    const current = ++previewRun;
    const { cron } = readForm();
    if (!cron) {
      preview.textContent = '填好執行時間後，這裡會列出接下來的執行時間。';
      return;
    }
    let content;
    try {
      const data = await services.schedules.preview(cron);
      content = [
        el('strong', {}, `接下來的執行時間（${data.timezone}）`),
        el('ul', {}, ...data.runs.map((at) => el('li', {}, formatRunTime(at, data.timezone))))
      ];
    } catch (error) {
      content = [toErrorMessage(error)];
    }
    // 較早送出的查詢可能較晚回來
    if (current === previewRun) preview.replaceChildren(...content);
  }

  function openForm(item) {
    editing = item;
    const parsed = parseCron(item?.cron ?? DEFAULT_CRON);
    form.reset();
    byId(form, '#scheduleTitle').textContent = item ? `編輯「${item.name}」` : '新增排程';
    fields.name.value = item?.name ?? '';
    fields.prompt.value = item?.prompt ?? '';
    fields.mode.value = parsed.mode;
    fields.minute.value = parsed.minute ?? '0';
    fields.time.value = parsed.time ?? '09:00';
    fields.custom.value = item?.cron ?? DEFAULT_CRON;
    for (const box of fields.days) box.checked = parsed.days?.includes(Number(box.value)) ?? false;
    showModeFields();
    showErrors({});
    formError.textContent = '';
    initialValues = JSON.stringify(readForm());
    void updatePreview();
    dialog.showModal();
  }

  async function save() {
    const payload = readForm();
    saveBtn.disabled = true;
    formError.textContent = '';
    try {
      if (editing) await services.schedules.update(editing.id, payload);
      else await services.schedules.create(payload);
    } catch (error) {
      if (error.fields) showErrors(error.fields);
      else formError.textContent = `沒有儲存：${toErrorMessage(error)}`;
      return;
    } finally {
      saveBtn.disabled = false;
    }
    dialog.close();
    await run('', async () => {
      await load();
      return `已儲存「${payload.name}」。`;
    });
  }

  form.addEventListener('submit', (event) => {
    event.preventDefault();
    void save();
  });
  form.addEventListener('input', (event) => {
    // 改過的欄位先清掉錯誤，下次儲存再檢查
    if (event.target === fields.name || event.target === fields.prompt) {
      setFieldError(event.target.name);
      return;
    }
    setFieldError('cron');
    showModeFields();
    clearTimeout(previewTimer);
    previewTimer = setTimeout(() => void updatePreview(), PREVIEW_DELAY_MS);
  });
  // 誤按 Esc 時不丟掉已經輸入的內容；按「取消」才放棄
  dialog.addEventListener('cancel', (event) => {
    if (JSON.stringify(readForm()) === initialValues) return;
    event.preventDefault();
    formError.textContent = '有還沒儲存的修改。要放棄請按「取消」。';
  });
  byId(form, '#cancelSchedule').addEventListener('click', () => dialog.close());

  byId(container, '#addSchedule').addEventListener('click', () => openForm(null));
  byId(container, '#reloadSchedules').addEventListener(
    'click',
    () =>
      void run('重新載入中…', async () => {
        await services.schedules.reload();
        await load();
        return '已重新載入所有排程。';
      })
  );
  byId(container, '#reflectBtn').addEventListener('click', async (event) => {
    const button = event.currentTarget;
    button.disabled = true;
    await run('分析中，可能需要幾分鐘…', async () => {
      await services.schedules.triggerReflect();
      return '分析完成；有需要追蹤的事會送到 Telegram。';
    });
    button.disabled = false;
  });
  container.addEventListener('view:show', () => {
    load().catch((error) => setStatus(`讀不到排程：${toErrorMessage(error)}`));
  });
}
