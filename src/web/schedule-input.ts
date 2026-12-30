import type { CronPreview } from '../core/scheduler.js';

export type ScheduleInput = { name: string; cron: string; prompt: string };
export type ScheduleFieldErrors = Partial<Record<keyof ScheduleInput, string>>;

const text = (value: unknown): string => (typeof value === 'string' ? value.trim() : '');

/** issue 0034：逐欄檢查排程輸入，讓表單能指出是哪一欄有問題。 */
export function parseScheduleInput(
  body: unknown,
  previewCron: (cron: string) => CronPreview
): { input: ScheduleInput; errors: ScheduleFieldErrors } {
  const raw = (body && typeof body === 'object' ? body : {}) as Record<string, unknown>;
  const input = { name: text(raw.name), cron: text(raw.cron), prompt: text(raw.prompt) };
  const errors: ScheduleFieldErrors = {};
  if (!input.name) errors.name = '請填寫名稱。';
  const cronError = checkCron(input.cron, previewCron);
  if (cronError) errors.cron = cronError;
  if (!input.prompt) errors.prompt = '請填寫要執行的內容。';
  return { input, errors };
}

export function checkCron(
  cron: string,
  previewCron: (cron: string) => CronPreview
): string | undefined {
  if (!cron) return '請填寫執行時間。';
  try {
    return previewCron(cron).runs.length > 0
      ? undefined
      : '這個時間永遠不會執行，請檢查日期與月份。';
  } catch {
    return 'cron 格式不正確，需要五個欄位：分 時 日 月 星期。';
  }
}
