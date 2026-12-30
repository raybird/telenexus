export function createChatService(api) {
  return {
    streamMessage: (message, handlers) => api.streamChat(message, handlers),
    stop: (requestId) => api.sendJson('POST', '/api/chat/stop', { requestId })
  };
}
