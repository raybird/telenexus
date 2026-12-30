export function createStatusService(api) {
  return {
    getHealth: () => api.request('/api/health'),
    getStatus: () => api.request('/api/status')
  };
}
