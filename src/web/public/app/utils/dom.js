export function byId(container, selector) {
  const node = container.querySelector(selector);
  if (!node) {
    throw new Error(`Missing DOM node: ${selector}`);
  }
  return node;
}

/** 建立元素。文字一律以文字節點加入，不會被當成 HTML 解析。 */
export function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (value === undefined || value === null || value === false) continue;
    if (key.startsWith('on')) node.addEventListener(key.slice(2), value);
    else node.setAttribute(key, value === true ? '' : String(value));
  }
  node.append(...children.filter((child) => child !== null && child !== undefined));
  return node;
}

/** 顯示確認對話框，使用者按下確認才回傳 true；按 Esc 或取消回傳 false。 */
export function confirmAction({ title, body, confirmLabel }) {
  const dialog = byId(document, '#confirmDialog');
  byId(dialog, '#confirmTitle').textContent = title;
  byId(dialog, '#confirmBody').textContent = body;
  byId(dialog, '#confirmOk').textContent = confirmLabel;
  dialog.returnValue = '';
  dialog.showModal();
  return new Promise((resolve) => {
    dialog.addEventListener('close', () => resolve(dialog.returnValue === 'ok'), { once: true });
  });
}
