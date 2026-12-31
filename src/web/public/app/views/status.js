import { byId, el } from '../utils/dom.js';
import { runnerSuccessRate, toErrorMessage } from '../utils/format.js';

const SNAPSHOTS = [
  ['runtime', '執行環境'],
  ['provider', '模型供應'],
  ['scheduler', '排程'],
  ['runner', 'AI 執行服務'],
  ['error', '錯誤'],
  ['memory', '記憶'],
  ['memoria', 'Memoria 長期記憶'],
  ['memoryIntent', '記憶判斷'],
  ['promptSession', '提示與對話階段']
];

const YES_NO = { yes: '正常', no: '連不到' };

/** 尚未檢查不是問題，不標成紅色。 */
export function describeModelHealth(raw) {
  const text = !raw ? '尚未檢查' : raw.includes('✅') ? '正常' : raw;
  return { text, bad: text !== '正常' && !text.startsWith('尚未檢查') };
}

export function mountStatusView(container, { services }) {
  container.innerHTML = `
    <div class="view">
      <header class="view-head">
        <h1>狀態</h1>
        <button type="button" class="push" id="refreshStatus">重新整理</button>
        <p id="statusInfo" role="status"></p>
      </header>
      <dl class="facts" id="facts"></dl>
      <section class="stack" aria-labelledby="issuesTitle">
        <h2 id="issuesTitle">最近的錯誤</h2>
        <ul class="list" id="issues"></ul>
      </section>
      <details class="snapshots">
        <summary>原始快照</summary>
        <div id="snapshots"></div>
      </details>
    </div>
  `;

  const info = byId(container, '#statusInfo');
  const facts = byId(container, '#facts');
  const issues = byId(container, '#issues');
  const snapshots = byId(container, '#snapshots');

  function showFacts(data) {
    const { provider = {}, scheduler = {}, runner = {}, memoria = {}, error = {} } = data;
    const recent = error.recentIssues ?? [];
    const health = describeModelHealth(provider.model_health);
    const memoriaState = YES_NO[memoria.endpoint_reachable] ?? '不明';
    const rows = [
      ['目前模型', provider.model ?? '不明'],
      ['模型健康檢查', health.text, health.bad],
      ['啟用中的排程', `${scheduler.activeSchedules ?? 0} 個`],
      ['AI 執行成功率', runnerSuccessRate(runner) === null ? '還沒有紀錄' : runner.success_rate],
      ['長期記憶服務', memoriaState, memoriaState === '連不到'],
      ['最近的錯誤', `${recent.length} 筆`, recent.length > 0]
    ];
    facts.replaceChildren(
      ...rows.map(([name, value, bad]) =>
        el('div', { class: bad ? 'bad' : undefined }, el('dt', {}, name), el('dd', {}, value))
      )
    );
    issues.replaceChildren(
      ...(recent.length > 0
        ? recent.map((item) =>
            el(
              'li',
              { class: 'issue' },
              el('div', { class: 'muted' }, `${item.at}　${item.scope}`),
              item.message
            )
          )
        : [el('li', { class: 'muted' }, '沒有錯誤。')])
    );
  }

  async function load() {
    try {
      const data = await services.status.getStatus();
      showFacts(data.structured ?? {});
      snapshots.replaceChildren(
        ...SNAPSHOTS.map(([key, name]) =>
          el(
            'details',
            {},
            el('summary', {}, name),
            el('pre', { tabindex: 0 }, data.snapshots?.[key] || '（沒有資料）')
          )
        )
      );
      info.textContent = `更新於 ${new Date().toLocaleTimeString('zh-TW')}`;
    } catch (error) {
      info.textContent = `讀不到狀態：${toErrorMessage(error)}`;
    }
  }

  byId(container, '#refreshStatus').addEventListener('click', () => void load());
  container.addEventListener('view:show', () => void load());
}
