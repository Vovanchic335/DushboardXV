/* ТОЛЬКО ДЛЯ РАЗРАБОТКИ (dev_server.py): имитация pywebview в обычном браузере.
   В сборку для пользователей не входит. */
window.__closeNoop = true;
window.pywebview = {
  api: new Proxy({}, {
    get(_, name) {
      if (typeof name !== 'string' || name === 'then') return undefined;
      return async (...args) => {
        const r = await fetch('/api/' + name, {
          method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({args}),
        });
        return r.json();
      };
    },
  }),
};
