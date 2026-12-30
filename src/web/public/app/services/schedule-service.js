export function createScheduleService(api) {
  const path = (id) => `/api/schedules/${encodeURIComponent(String(id))}`;

  return {
    getAll: () => api.request('/api/schedules'),
    preview: (cron) => api.sendJson('POST', '/api/schedules/preview', { cron }),
    create: (payload) => api.sendJson('POST', '/api/schedules', payload),
    update: (id, payload) => api.sendJson('PUT', path(id), payload),
    remove: (id) => api.request(path(id), { method: 'DELETE' }),
    toggle: (id, isActive) => api.sendJson('POST', '/api/schedules/toggle', { id, isActive }),
    reload: () => api.request('/api/schedules/reload', { method: 'POST' }),
    triggerReflect: () => api.request('/api/reflect', { method: 'POST' })
  };
}
