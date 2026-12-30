export function createMemoryService(api) {
  const query = (params) => new URLSearchParams(params).toString();

  return {
    search: (text, limit = 20) =>
      api.request(`/api/memory/search?${query({ q: text, limit: String(limit) })}`),
    getHistory: (offset = 0, limit = 12) =>
      api.request(`/api/memory/history?${query({ offset: String(offset), limit: String(limit) })}`),
    /** 比 `before`（毫秒）更早的訊息；沒有給就從最新的開始。 */
    getHistoryBefore: (before, limit) =>
      api.request(
        `/api/memory/history?${query({
          limit: String(limit),
          ...(before ? { beforeTimestamp: String(Math.floor(before)) } : {})
        })}`
      ),
    streamUpdates: (handlers, onEnd) => api.openSse('/api/memory/stream', handlers, onEnd),
    exportAs: (format) =>
      api.download(`/api/memory/export?${query({ format })}`, `telenexus-memory.${format}`)
  };
}
