/* ===== Связь с Python (pywebview) ===== */
const bridge = {
  async waitReady(timeoutMs = 15000) {
    const t0 = Date.now();
    while (Date.now() - t0 < timeoutMs) {
      if (window.pywebview && window.pywebview.api && typeof window.pywebview.api.boot === 'function') return true;
      await new Promise(r => setTimeout(r, 50));
    }
    return false;
  },
  async call(name, ...args) {
    try {
      const r = await window.pywebview.api[name](...args);
      return r == null ? {ok: false, error: 'Пустой ответ от программы'} : r;
    } catch (e) {
      return {ok: false, error: String(e)};
    }
  },
};
