import {
  applyModel,
  isModelId,
  listModels as defaultListModels,
  readModelState,
  resetModel,
  type ModelListResult
} from '../core/model-config.js';

/**
 * issue 0034：Web Console 的模型 API。與 Telegram 面板（panel-server.ts）共用 model-config 的讀寫規則，
 * 但入口與授權各自獨立：這裡由 request-guard 把關，面板走公開網址、只認自己的登入憑證。
 */

export type ApiResult = { status: number; body: Record<string, unknown> };
export type ListModels = () => Promise<ModelListResult>;

export async function handleModelRequest(
  method: string,
  pathname: string,
  readBody: () => Promise<unknown>,
  listModels: ListModels = defaultListModels
): Promise<ApiResult | null> {
  if (method === 'GET' && pathname === '/api/model') {
    return ok({ model: readModelState() });
  }
  if (method === 'GET' && pathname === '/api/models') {
    const listed = await listModels();
    if (!listed.ok) return listFailed(listed.error);
    const providers = [...new Set(listed.models.map((item) => item.provider))];
    return ok({ models: listed.models, providers });
  }
  if (method === 'POST' && pathname === '/api/model/apply') {
    return apply(await readBody(), listModels);
  }
  if (method === 'POST' && pathname === '/api/model/reset') {
    const result = resetModel();
    if (!result.ok) return writeFailed(result.message);
    return ok({
      changed: result.changed,
      ...(result.previous ? { previous: result.previous } : {}),
      model: readModelState()
    });
  }
  return null;
}

async function apply(body: unknown, listModels: ListModels): Promise<ApiResult> {
  const id = body && typeof body === 'object' && 'model' in body ? body.model : undefined;
  if (typeof id !== 'string' || !isModelId(id)) return fail(400, '模型 ID 格式不正確。');
  // 只能套用目前清單裡的模型；清單取不到就不寫
  const listed = await listModels();
  if (!listed.ok) return listFailed(listed.error);
  const result = applyModel(id, { available: listed.models.map((item) => item.id) });
  if (!result.ok) {
    return result.error === 'write-failed'
      ? writeFailed(result.message)
      : fail(400, '這個模型不在目前的清單裡，請重新整理清單後再選。');
  }
  return ok({
    ...(result.previous ? { previous: result.previous } : {}),
    model: readModelState()
  });
}

const ok = (body: Record<string, unknown>): ApiResult => ({
  status: 200,
  body: { ok: true, ...body }
});
const fail = (status: number, error: string): ApiResult => ({
  status,
  body: { ok: false, error }
});
const listFailed = (reason: string) => fail(502, `取不到模型清單，設定沒有變。原因：${reason}`);
const writeFailed = (reason: string) =>
  fail(500, `寫入設定失敗，原本的設定沒有變。原因：${reason}`);
