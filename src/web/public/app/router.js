export const ROUTE_TITLES = {
  chat: '聊天',
  schedules: '排程',
  models: '模型',
  memory: '記憶',
  status: '狀態'
};

export function normalizeRouteFromHash(hash) {
  const route = (hash || '').trim().replace(/^#\/?/, '').split('?')[0];
  return Object.hasOwn(ROUTE_TITLES, route) ? route : 'chat';
}
