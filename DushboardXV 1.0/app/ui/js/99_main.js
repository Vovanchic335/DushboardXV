/* ===== Старт ===== */
async function runBoot() {
  screenBoot();
  const r = await bridge.call('boot');
  if (!r.ok) { screenMessage('blocked', {code: r.code || 'E-JS'}); return; }
  S.appVersion = r.app_version;
  S.versionOk = r.version_ok;
  S.versionNewer = !!r.version_newer;
  S.boot = r;
  if (r.state === 'ok') screenLogin();
  else screenMessage(r.state, r);
}

async function enterMain() {
  const r = await bridge.call('get_dashboard');
  if (!r.ok) { toast(r.error || 'Не удалось загрузить настройки', 'err'); return; }
  applyIdentity(r);
  S.cfg = r.config; S.personal = r.personal;
  S.appVersion = r.app_version; S.versionOk = r.version_ok; S.versionNewer = !!r.version_newer;
  const last = S.cfg.tabs.find(t => t.id === S.personal.tab) || S.cfg.tabs[0];
  S.tabId = last.id; S.sectionId = last.section;
  S.edit = false; S.data = {}; S.cats = {};
  await refreshPeriod();
  applyTheme(themeOf(S.cfg, S.personal));
  applyFont(S.personal);
  await bridge.call('window_mode', 'main');
  renderDashboard();
  castWatchStart();
  startAutoRefresh();
}

document.addEventListener('keydown', e => {
  if (S.kiosk && !S.overlay) {
    if (e.key === 'Escape') { exitKiosk(); return; }
    if (e.key === 'ArrowRight') { kioskStep(1); return; }
    if (e.key === 'ArrowLeft') { kioskStep(-1); return; }
  }
  if (e.key === 'Escape') closeOverlay();
});
window.addEventListener('error', e => console.error('JS error:', e.message));

(async function main() {
  screenBoot();
  const ready = await bridge.waitReady();
  if (!ready) { screenMessage('blocked', {code: 'E-BRIDGE'}); return; }
  runBoot();
})();
