export function escapeHtml(text) {
  return String(text || '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

export function formatTimestamp(ts) {
  try {
    return new Date(ts).toLocaleString('zh-TW');
  } catch {
    return String(ts || '');
  }
}

/** 排程的時間一律以排程使用的時區顯示，和瀏覽器所在的時區無關。 */
export function formatRunTime(ts, timeZone) {
  return new Intl.DateTimeFormat('zh-TW', {
    timeZone,
    month: 'numeric',
    day: 'numeric',
    weekday: 'short',
    hour: '2-digit',
    minute: '2-digit',
    hourCycle: 'h23'
  }).format(ts);
}

export function parsePercent(raw) {
  if (typeof raw !== 'string') return null;
  const matched = raw.match(/([0-9]+(?:\.[0-9]+)?)\s*%/);
  if (!matched) return null;
  const value = Number.parseFloat(matched[1]);
  return Number.isFinite(value) ? value : null;
}

export function toErrorMessage(error) {
  if (error instanceof Error) {
    return error.message;
  }
  return String(error || '未知的錯誤');
}
