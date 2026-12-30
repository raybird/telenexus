import { el } from './dom.js';
import { renderMarkdownToHtml } from './markdown.js';

/** API 的歷史有新到舊與舊到新兩種順序；畫面一律由舊到新。 */
export function oldestFirst(items) {
  return [...(items ?? [])].sort((a, b) => Number(a.timestamp) - Number(b.timestamp));
}

export function setMessageBody(node, markdown) {
  // renderMarkdownToHtml 先跳脫所有文字，再加上自己的標籤
  node.innerHTML = renderMarkdownToHtml(markdown);
}

export function createMessage({ role, content, timeLabel }) {
  const isUser = String(role).toLowerCase() === 'user';
  const body = el('div', { class: 'message-body' });
  setMessageBody(body, content);
  const meta = el('div', { class: 'message-meta' }, `${isUser ? '你' : 'TeleNexus'}　${timeLabel}`);
  const node = el('article', { class: `message ${isUser ? 'user' : 'model'}` }, meta, body);
  return { node, meta, body };
}
