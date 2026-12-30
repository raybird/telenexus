/**
 * 由新到舊分頁讀取歷史對話，同一時間只送出一個請求。
 * `fetchPage(before, limit)` 是讀取 API；`onPage(items)` 收到每一頁（依 API 的順序）。
 */
export function createHistoryPager(fetchPage, onPage) {
  let oldest = 0;
  let hasMore = true;
  let inflight = null;

  async function fetchNext(limit) {
    const data = await fetchPage(oldest, limit);
    const items = data.items ?? [];
    hasMore = data.hasMore === true && items.length > 0;
    if (items.length === 0) return;
    oldest =
      Number(data.nextBeforeTimestamp) || Math.min(...items.map((item) => Number(item.timestamp)));
    onPage(items);
  }

  /** 正在載入時，後來的呼叫等同一個請求，不會立刻返回。 */
  function loadOlder(limit) {
    if (inflight) return inflight;
    if (!hasMore) return Promise.resolve();
    inflight = fetchNext(limit).finally(() => (inflight = null));
    return inflight;
  }

  return {
    loadOlder,
    isLoading: () => inflight !== null,
    /** 從最新的一頁重新開始；載入中不能呼叫。 */
    reset() {
      oldest = 0;
      hasMore = true;
    },
    /** 往前載入到 `reached(最舊的時間)` 成立或沒有更早的；`cancelled()` 成立時提早結束。 */
    async loadUntil(reached, limit, cancelled = () => false) {
      while (hasMore && !cancelled() && !(oldest && reached(oldest))) {
        const before = oldest;
        await loadOlder(limit);
        // API 沒有往前推進時不能一直重試
        if (hasMore && oldest === before) return;
      }
    }
  };
}
