import { createState } from './state.js';
import { createApi } from './api.js';
import { normalizeRouteFromHash, ROUTE_TITLES } from './router.js';
import { parsePercent } from './utils/format.js';
import { byId } from './utils/dom.js';
import { createChatService } from './services/chat-service.js';
import { createMemoryService } from './services/memory-service.js';
import { createModelService } from './services/model-service.js';
import { createScheduleService } from './services/schedule-service.js';
import { createStatusService } from './services/status-service.js';
import { mountChatView } from './views/chat.js';
import { mountMemoryView } from './views/memory.js';
import { mountModelsView } from './views/models.js';
import { mountSchedulesView } from './views/schedules.js';
import { mountStatusView } from './views/status.js';

const REFRESH_MS = 15_000;

const appRoot = byId(document, '#app');
const menu = byId(document, '#menu');
const globalStatus = byId(document, '#globalStatus');
const globalAlert = byId(document, '#globalAlert');

const state = createState(JSON.parse(byId(document, '#appConfig').textContent));
const api = createApi(state);
const services = {
  chat: createChatService(api),
  memory: createMemoryService(api),
  models: createModelService(api),
  schedules: createScheduleService(api),
  status: createStatusService(api)
};

const mounts = {
  chat: mountChatView,
  schedules: mountSchedulesView,
  models: mountModelsView,
  memory: mountMemoryView,
  status: mountStatusView
};

/** 頁面只建立一次，切換時顯示或隱藏，所以聊天串流與輸入到一半的內容都會保留。 */
const views = new Map();
let activeRoute = null;

function renderRoute() {
  const route = normalizeRouteFromHash(window.location.hash);
  if (route === activeRoute) return;

  for (const link of menu.querySelectorAll('a')) {
    if (link.dataset.route === route) link.setAttribute('aria-current', 'page');
    else link.removeAttribute('aria-current');
  }
  document.title = `${ROUTE_TITLES[route]} - TeleNexus`;

  const previous = views.get(activeRoute);
  if (previous) {
    previous.hidden = true;
    previous.dispatchEvent(new CustomEvent('view:hide'));
  }

  let view = views.get(route);
  if (!view) {
    view = document.createElement('section');
    view.dataset.route = route;
    appRoot.append(view);
    mounts[route](view, { state, services });
    views.set(route, view);
  }
  view.hidden = false;
  activeRoute = route;
  view.dispatchEvent(new CustomEvent('view:show'));
}

function setHealth(name, text) {
  if (globalStatus.dataset.state === name) return;
  globalStatus.dataset.state = name;
  globalStatus.textContent = text;
}

function showAlert(level, text) {
  globalAlert.hidden = !text;
  globalAlert.classList.toggle('danger', level === 'danger');
  if (globalAlert.textContent !== text) globalAlert.textContent = text;
}

function describeProblem(structured) {
  const issues = structured.error?.recentIssues?.length ?? 0;
  if (issues >= state.config.errorThreshold) {
    return ['danger', `最近有 ${issues} 筆錯誤，詳情在「狀態」頁。`];
  }
  const gap = Number.parseInt(structured.memory?.archive_estimated_gap_recent_24h ?? '0', 10);
  if (gap > 10) return ['warn', `最近 24 小時有 ${gap} 筆對話還沒封存到記憶。`];
  const success = parsePercent(structured.runner?.success_rate);
  if (success !== null && success < state.config.runnerWarnThreshold) {
    return ['warn', `AI 執行成功率只有 ${success}%，低於 ${state.config.runnerWarnThreshold}%。`];
  }
  return ['warn', ''];
}

async function refreshGlobal() {
  try {
    await services.status.getHealth();
    setHealth('online', '服務正常');
    const data = await services.status.getStatus();
    showAlert(...describeProblem(data.structured ?? {}));
  } catch (error) {
    setHealth('offline', error.status === 401 ? '需要 token' : '連不到服務');
    showAlert('danger', error.message);
  }
}

function setupSettings() {
  const dialog = byId(document, '#settingsDialog');
  const form = byId(dialog, '#settingsForm');
  const tokenInput = byId(form, '#tokenInput');

  byId(document, '#settingsBtn').addEventListener('click', () => {
    tokenInput.value = state.getToken();
    form.elements.theme.value = state.getTheme();
    dialog.showModal();
  });
  byId(form, '#settingsCancel').addEventListener('click', () => dialog.close());
  form.addEventListener('submit', (event) => {
    event.preventDefault();
    state.setToken(tokenInput.value);
    state.setTheme(form.elements.theme.value);
    dialog.close();
    void refreshGlobal();
    // 目前的頁面可能因為沒有 token 而載入失敗，重新載入一次
    views.get(activeRoute)?.dispatchEvent(new CustomEvent('view:show'));
  });
}

function setupExposureWarning() {
  if (!state.config.exposedWithoutToken) return;
  const warning = byId(document, '#exposureWarning');
  warning.textContent =
    'Web Console 對其他裝置開放，但沒有設定 token，連得到的人都能操作。' +
    '請在 .env 設定 WEB_AUTH_TOKEN，或把 WEB_PUBLISH_ADDR 改回 127.0.0.1，再執行 docker compose up -d。';
  warning.hidden = false;
}

state.applyTheme();
setupSettings();
setupExposureWarning();
// 導覽用網址的 # 切換頁面，跳到內容的連結不能再改動它
byId(document, '#skipLink').addEventListener('click', (event) => {
  event.preventDefault();
  appRoot.focus();
});
renderRoute();
window.addEventListener('hashchange', renderRoute);
void refreshGlobal();
window.setInterval(() => void refreshGlobal(), REFRESH_MS);
