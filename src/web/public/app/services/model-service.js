export function createModelService(api) {
  return {
    getState: () => api.request('/api/model'),
    getList: () => api.request('/api/models'),
    apply: (model) => api.sendJson('POST', '/api/model/apply', { model }),
    reset: () => api.sendJson('POST', '/api/model/reset')
  };
}
