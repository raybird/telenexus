// issue 0034：排程表單的頻率選單 ↔ cron。只負責產生與辨認選單做得出來的寫法；
// 驗證與下次執行時間都由後端計算。

export const WEEKDAYS = [
  { value: 1, label: '一' },
  { value: 2, label: '二' },
  { value: 3, label: '三' },
  { value: 4, label: '四' },
  { value: 5, label: '五' },
  { value: 6, label: '六' },
  { value: 0, label: '日' }
];

const pad = (value) => String(value).padStart(2, '0');

/** 欄位沒填完整時回傳空字串。`time` 是 HH:MM。 */
export function buildCron({ mode, minute, time, days, custom }) {
  if (mode === 'custom') return (custom ?? '').trim();
  if (mode === 'hourly') {
    return minute === '' || minute === undefined ? '' : `${Number(minute)} * * * *`;
  }
  const [hour, min] = (time || '').split(':');
  if (!hour || !min) return '';
  if (mode === 'daily') return `${Number(min)} ${Number(hour)} * * *`;
  const sorted = [...new Set((days ?? []).map(Number))].sort((a, b) => a - b);
  return sorted.length > 0 ? `${Number(min)} ${Number(hour)} * * ${sorted.join(',')}` : '';
}

/** 選單無法一字不差還原的 cron 一律當成自訂，保留原字串。 */
export function parseCron(cron) {
  const parsed = matchPreset(cron);
  return parsed && buildCron(parsed) === cron ? parsed : { mode: 'custom', custom: cron };
}

function matchPreset(cron) {
  const hourly = /^([0-5]?\d) \* \* \* \*$/.exec(cron);
  if (hourly) return { mode: 'hourly', minute: String(Number(hourly[1])) };
  const timed = /^([0-5]?\d) ([01]?\d|2[0-3]) \* \* (\*|[0-6](?:,[0-6])*)$/.exec(cron);
  if (!timed) return null;
  const time = `${pad(timed[2])}:${pad(timed[1])}`;
  return timed[3] === '*'
    ? { mode: 'daily', time }
    : { mode: 'weekly', time, days: timed[3].split(',').map(Number) };
}

export function describeCron(cron) {
  const parsed = parseCron(cron);
  if (parsed.mode === 'hourly') return `每小時的 ${pad(parsed.minute)} 分`;
  if (parsed.mode === 'daily') return `每天 ${parsed.time}`;
  if (parsed.mode === 'weekly') {
    const names = WEEKDAYS.filter((day) => parsed.days.includes(day.value)).map((day) => day.label);
    return `每週${names.join('、')} ${parsed.time}`;
  }
  return `自訂：${cron}`;
}
