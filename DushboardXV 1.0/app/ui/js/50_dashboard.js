/* ===== Главное окно: вкладки, сетка виджетов, режим настройки ===== */
const WTYPES = {   // как в app/config/models.py (Python всё равно перепроверяет)
  kpi:      {title: 'Показатель',            w: 3, h: 4,  min_w: 2, min_h: 3},
  progress: {title: 'Полосы прогресса',      w: 5, h: 6,  min_w: 3, min_h: 4},
  vbar:     {title: 'Цилиндр прогресса',     w: 4, h: 8,  min_w: 3, min_h: 5},
  stages:   {title: 'Этапы',                 w: 5, h: 10, min_w: 3, min_h: 6},
  line:     {title: 'График-линия',          w: 7, h: 10, min_w: 4, min_h: 6},
  bars:     {title: 'Столбцы по категориям', w: 7, h: 10, min_w: 4, min_h: 6},
  table:    {title: 'Таблица',               w: 7, h: 10, min_w: 4, min_h: 5},
  pie:      {title: 'Круговая диаграмма',    w: 4, h: 10, min_w: 3, min_h: 6},
  columns:  {title: 'Столбчатая диаграмма',  w: 6, h: 10, min_w: 3, min_h: 6},
  gauge:    {title: 'Спидометр',             w: 4, h: 8,  min_w: 3, min_h: 5},
  pbar:     {title: 'Прогресс-бар',          w: 6, h: 4,  min_w: 3, min_h: 3},
  fpy:      {title: 'FPY (брак, %)',         w: 4, h: 5,  min_w: 3, min_h: 4},
  custom:   {title: 'Свой виджет',           w: 4, h: 6,  min_w: 2, min_h: 3},
  hbars:    {title: 'Горизонтальные полосы', w: 6, h: 10, min_w: 3, min_h: 5},
  eff:      {title: 'Эффективность',         w: 4, h: 6,  min_w: 2, min_h: 4},
};
const REFRESH_CHOICES = [[30, '30 сек'], [60, '1 мин'], [300, '5 мин'], [900, '15 мин']];
let _refreshTimer = null, _rotateTimer = null;

const MAX_Y = 400;
const tabCols = t => (t && t.cols) || COLS;
/* Размеры по умолчанию и минимумы заданы для 12 столбцов; при другом числе столбцов пересчитываются */
const scaleW = (t, n) => Math.min(tabCols(t), Math.max(1, Math.round(n * tabCols(t) / COLS)));
const GAP = 16;
const tabsOfSection = () => S.cfg.tabs.filter(t => t.section === S.sectionId);
const curTab = () => S.cfg.tabs.find(t => t.id === S.tabId && t.section === S.sectionId) || tabsOfSection()[0];
const canEditAny = () => ['edit_layout', 'add_widgets', 'edit_widgets', 'manage_tabs'].some(can);
const isHidden = w => (S.personal.hidden || []).includes(w.id);

/* ---------- сохранение ---------- */
const flushSave = (() => {
  let timer = null, pending = false, busy = null;
  async function save() {
    const r = await bridge.call('save_shared_config', S.cfg);
    if (!r.ok) {
      toast(r.error || 'Не удалось сохранить настройки', 'err');
      const d = await bridge.call('get_dashboard');                 // откатываем на то, что реально сохранено
      if (d.ok) { S.cfg = d.config; if (!S.cfg.tabs.some(t => t.id === S.tabId)) S.tabId = null; renderDashboard(); }
      return;
    }
    S.cfg.revision = r.config.revision;
  }
  async function run() {
    clearTimeout(timer); timer = null;
    if (busy) await busy;                                           // не обгоняем сохранение, которое уже идёт
    if (!pending) return;
    pending = false;
    busy = save();
    try { await busy; } finally { busy = null; }
  }
  run.later = () => { pending = true; clearTimeout(timer); timer = setTimeout(run, 700); };
  return run;
})();
const saveConfigSoon = () => flushSave.later();

const savePersonalSoon = debounce(async () => {
  const r = await bridge.call('save_personal', S.personal);
  if (!r.ok) toast(r.error || 'Не удалось сохранить', 'err');
}, 500);

/* ---------- данные виджетов ---------- */
async function loadWidget(w, quiet) {
  if (!quiet || !S.data[w.id]) { S.data[w.id] = {loading: true}; repaintWidget(w); }
  await flushSave();                         // только что созданный виджет сначала должен сохраниться, иначе Python его ещё не знает
  const r = await bridge.call('get_widget_data', w.id, S.personal.period);
  S.data[w.id] = r.ok ? {ok: true, data: r.data} : {ok: false, error: r.error, not_ready: r.not_ready};
  repaintWidget(w);
  markUpdated();
}
function markUpdated() {
  S.updatedAt = new Date();
  const el = document.getElementById('upd-time');
  if (el) el.textContent = S.updatedAt.toLocaleTimeString('ru-RU', {hour: '2-digit', minute: '2-digit', second: '2-digit'});
}
function loadTab(quiet) {
  const t = curTab();
  if (t) t.widgets.forEach(w => { if (!isHidden(w) || S.edit) loadWidget(w, quiet); });
}

function repaintWidget(w) {
  const card = document.querySelector(`.card[data-id="${w.id}"]`);
  if (!card) return;
  const wb = card.querySelector('.wb');
  const st = S.data[w.id];
  let nodes;
  if (!st || st.loading) nodes = loadingBox(w);
  else if (!st.ok) nodes = errorBox(w, st, () => loadWidget(w));
  else {
    const ctx = {cats: S.cats[w.id] || null, setCats: l => { S.cats[w.id] = l; repaintWidget(w); }, keep: v => { S.cats[w.id] = v; }};
    try { nodes = WIDGETS[w.type].render(w, st.data, ctx); }
    catch (e) { console.error(e); nodes = errorBox(w, {error: 'Не удалось нарисовать виджет'}, () => loadWidget(w)); }
  }
  wb.replaceChildren(...nodes);
}

/* ---------- каркас ---------- */
function sectionDropdown() {
  const secs = S.cfg.sections;
  const cur = secs.find(x => x.id === S.sectionId) || secs[0];
  const total = secs.find(x => x.kind === 'total');
  const plain = secs.filter(x => x.kind !== 'total');
  const item = (x, sub) => h('button', {role: 'menuitem', class: x.id === cur.id ? 'cur' : '', onclick: () => switchSection(x.id)},
    x.id === cur.id ? icon('check') : null, x.title, sub ? h('small', {}, sub) : null);
  const menu = h('div', {class: 'menu sec-menu', role: 'menu', style: {display: 'none'}},
    total ? item(total, `${total.include.length} из ${plain.length}`) : null,
    total && plain.length ? h('div', {class: 'mh'}, 'Участки') : null,
    plain.map(x => item(x)));
  const btn = h('button', {class: 'sec-btn', id: 'btn-section', 'aria-haspopup': 'menu', 'aria-expanded': 'false'},
    'Производство', cur.kind === 'total' ? h('small', {}, 'все участки') : h('small', {}, cur.title), h('span', {class: 'car'}));
  btn.addEventListener('click', e => {
    e.stopPropagation();
    const open = menu.style.display === 'none';
    menu.style.display = open ? '' : 'none';
    btn.setAttribute('aria-expanded', String(open));
  });
  return h('div', {class: 'sec'}, btn, menu);
}
document.addEventListener('click', () => {
  document.querySelectorAll('.menu').forEach(m => { m.style.display = 'none'; });
});

/* ---------- период для всех показателей ---------- */
async function refreshPeriod() {
  const r = await bridge.call('period_info', S.personal.period);
  S.periodInfo = r.ok ? r : null;
}
function periodPill() {
  const info = S.periodInfo;
  const cur = info ? (info.options.find(o => o.kind === info.kind) || {}).title : 'Период';
  const custom = h('div', {class: 'per-custom', style: {display: 'none'}});
  const menu = h('div', {class: 'menu per-menu', role: 'menu', style: {display: 'none'}});
  const pick = async spec => {
    S.personal.period = spec;
    savePersonalSoon();
    await refreshPeriod();
    S.data = {};
    renderDashboard();
  };
  if (info) {
    info.options.forEach(o => {
      if (o.kind === 'custom') {
        const a = h('input', {type: 'date', class: 'inp sm', value: info.kind === 'custom' ? info.start : info.start, 'aria-label': 'С'});
        const b = h('input', {type: 'date', class: 'inp sm', value: info.end, 'aria-label': 'По'});
        custom.append(h('div', {class: 'hint'}, 'С — по'), h('div', {class: 'inl'}, a, b),
          h('button', {class: 'btn primary', style: {marginTop: '8px', width: '100%'}, onclick: () => {
            if (a.value && b.value) pick({kind: 'custom', from: a.value, to: b.value});
          }}, 'Показать'));
        menu.append(h('button', {role: 'menuitem', class: o.kind === info.kind ? 'cur' : '', onclick: e => {
          e.stopPropagation(); custom.style.display = custom.style.display === 'none' ? '' : 'none';
        }}, o.kind === info.kind ? icon('check') : null, o.title, info.kind === 'custom' ? h('small', {}, info.label) : null), custom);
      } else {
        menu.append(h('button', {role: 'menuitem', class: o.kind === info.kind ? 'cur' : '', onclick: () => pick({kind: o.kind})},
          o.kind === info.kind ? icon('check') : null, o.title, h('small', {}, o.label)));
      }
    });
  }
  const btn = h('button', {class: 'pill period', id: 'btn-period', title: 'Период для всех показателей: программа сама найдёт листы нужной недели или месяца',
    'aria-haspopup': 'menu', onclick: e => {
      e.stopPropagation();
      const open = menu.style.display === 'none';
      document.querySelectorAll('.menu').forEach(m => { m.style.display = 'none'; });
      menu.style.display = open ? '' : 'none';
    }}, icon('cal'), cur, info ? h('small', {}, info.label) : null);
  return h('div', {class: 'per'}, btn, menu);
}

/* ---------- автообновление: как часто перечитывать данные ---------- */
function refreshPill() {
  const cur = S.personal.refresh || 300;
  const label = (REFRESH_CHOICES.find(c => c[0] === cur) || [0, '5 мин'])[1];
  const menu = h('div', {class: 'menu', role: 'menu', style: {display: 'none'}},
    h('div', {class: 'mh'}, 'Обновлять данные'),
    REFRESH_CHOICES.map(([sec, t]) => h('button', {role: 'menuitem', class: sec === cur ? 'cur' : '', onclick: () => {
      S.personal.refresh = sec; savePersonalSoon(); startAutoRefresh(); renderDashboard(); toast(`Автообновление: каждые ${t}`, 'ok');
    }}, sec === cur ? icon('check') : null, 'Каждые ' + t)),
    h('div', {class: 'mh'}, 'Сейчас'),
    h('button', {role: 'menuitem', onclick: () => loadTab(false)}, icon('refresh'), 'Обновить сразу'));
  const btn = h('button', {class: 'pill', id: 'btn-refresh-int', title: 'Как часто обновлять данные. Последнее обновление — справа.', 'aria-haspopup': 'menu', onclick: e => {
    e.stopPropagation();
    const open = menu.style.display === 'none';
    document.querySelectorAll('.menu').forEach(m => { m.style.display = 'none'; });
    menu.style.display = open ? '' : 'none';
  }}, icon('timer'), label, h('small', {class: 'upd', id: 'upd-time'}, S.updatedAt ? S.updatedAt.toLocaleTimeString('ru-RU', {hour: '2-digit', minute: '2-digit', second: '2-digit'}) : ''));
  return h('div', {class: 'ref'}, btn, menu);
}

/* ---------- режим показа: без шапки, на весь экран ---------- */
async function enterKiosk() {
  if (S.edit) { S.edit = false; await flushSave(); }
  closeOverlay();
  S.kiosk = true;
  renderDashboard();
  const r = await bridge.call('set_fullscreen', true);
  if (r.ok && !r.native && document.documentElement.requestFullscreen) { try { await document.documentElement.requestFullscreen(); S.kioskBrowserFs = true; } catch (e) { /* без полного экрана тоже работает */ } }
  startRotate();
}
async function exitKiosk() {
  if (!S.kiosk) return;
  S.kiosk = false;
  stopRotate();
  renderDashboard();
  await bridge.call('set_fullscreen', false);
  if (document.fullscreenElement && document.exitFullscreen) { try { await document.exitFullscreen(); } catch (e) { /* ничего */ } }
}
function startRotate() {
  stopRotate();
  const sec = S.personal.rotate || 0;
  if (!S.kiosk || !sec) return;
  _rotateTimer = setInterval(() => {
    const tabs = tabsOfSection();
    if (tabs.length < 2) return;
    const i = tabs.findIndex(t => t.id === S.tabId);
    S.tabId = tabs[(i + 1) % tabs.length].id;
    renderDashboard();
  }, sec * 1000);
}
function stopRotate() { clearInterval(_rotateTimer); _rotateTimer = null; }
function kioskStep(dir) {
  const tabs = tabsOfSection();
  if (tabs.length < 2) return;
  const i = tabs.findIndex(t => t.id === S.tabId);
  S.tabId = tabs[(i + dir + tabs.length) % tabs.length].id;
  renderDashboard();
}
document.addEventListener('fullscreenchange', () => { if (S.kiosk && !document.fullscreenElement && S.kioskBrowserFs) exitKiosk(); });

function kioskBar() {
  const secs = S.cfg.sections, cur = secs.find(x => x.id === S.sectionId) || secs[0];
  const tabs = tabsOfSection(), t = curTab();
  return h('div', {class: 'kbar'},
    h('div', {class: 'kt'}, cur.kind === 'total' ? 'Производство' : cur.title, tabs.length > 1 && t ? h('small', {}, t.title) : null),
    h('button', {class: 'kx', id: 'btn-kiosk-exit', title: 'Выйти из режима показа (Esc)', 'aria-label': 'Выйти из режима показа', onclick: exitKiosk}, icon('x')));
}

function renderDashboard() {
  closeOverlay();
  const t = curTab();
  S.tabId = t ? t.id : null;
  const secTabs = tabsOfSection();
  const demoUsed = !!t && t.widgets.some(w => (S.cfg.sources.find(s => s.id === w.source) || {}).type === 'demo');

  const tabs = h('div', {class: 'tabs', role: 'tablist'},
    secTabs.map(tb => h('div', {class: 'tab' + (tb.id === S.tabId ? ' on' : ''), role: 'tab', tabindex: 0,
      onclick: () => switchTab(tb.id),
      onkeydown: e => { if (e.key === 'Enter') switchTab(tb.id); }},
      tb.title,
      S.edit && can('manage_tabs') && tb.id === S.tabId ? h('button', {class: 'tab-edit', title: 'Настроить вкладку', 'aria-label': 'Настроить вкладку',
        onclick: e => { e.stopPropagation(); openTabEditor(tb.id); }}, icon('gear')) : null)),
    S.edit && can('manage_tabs') ? h('button', {class: 'tab-add', title: 'Добавить вкладку', 'aria-label': 'Добавить вкладку', onclick: addTab}, icon('plus')) : null);

  const ctl = h('div', {class: 'ctl'},
    demoUsed && !S.edit ? h('div', {class: 'pill tag'}, 'Тестовые данные') : null,
    h('div', {class: 'pill role' + (S.isGod ? ' god' : ''), style: roleStyle(), title: S.account ? 'Учётка: ' + S.account : null}, S.roleTitle),
    S.edit && can('edit_layout') ? h('button', {class: 'pill', title: 'Подтянуть виджеты вверх и убрать пустоты', onclick: alignAll}, icon('up'), 'Выровнять') : null,
    S.edit && can('add_widgets') && t ? h('button', {class: 'pill', onclick: () => openWidgetDrawer(null)}, icon('plus'), 'Виджет') : null,
    canEditAny() ? h('button', {class: 'pill' + (S.edit ? ' on' : ''), id: 'btn-edit', onclick: toggleEdit},
      S.edit ? icon('check') : icon('edit'), S.edit ? 'Готово' : 'Настроить') : null,
    periodPill(),
    refreshPill(),
    h('button', {class: 'pill icon', title: 'Режим показа: на весь экран, без шапки', 'aria-label': 'Режим показа', id: 'btn-kiosk', onclick: enterKiosk}, icon('full')),
    h('button', {class: 'pill icon', title: 'Трансляция на телевизор', 'aria-label': 'Трансляция на телевизор', id: 'btn-cast',
      onclick: () => openCastPanel()}, icon('cast')),
    h('button', {class: 'pill icon', title: 'Обновить данные', 'aria-label': 'Обновить данные', id: 'btn-refresh',
      onclick: () => { loadTab(false); }}, icon('refresh')),
    h('button', {class: 'pill icon', title: 'Настройки', 'aria-label': 'Настройки', id: 'btn-settings',
      onclick: () => openSettings()}, icon('gear')));

  const grid = h('div', {class: 'grid' + (S.edit ? ' editing' : ''), id: 'grid'});
  const visible = t ? t.widgets.filter(w => S.edit || !isHidden(w)) : [];
  if (!visible.length) {
    grid.append(h('div', {class: 'empty'}, t && t.widgets.length
      ? 'Все виджеты этой вкладки скрыты. Верните их в настройках, раздел «Виджеты».'
      : (can('add_widgets') ? 'Вкладка пуста. Нажмите «Настроить», затем «Виджет».' : 'На этой вкладке пока нет виджетов.')));
  }
  visible.forEach(w => grid.append(makeCard(w)));

  mount(h('div', {class: 'main' + (S.isGod ? ' god' : '') + (S.kiosk ? ' kiosk' : '')},
    S.kiosk ? kioskBar() : h('div', {class: 'top'}, h('div', {class: 'top-l'}, brandBlock(), sectionDropdown()), tabs, ctl),
    h('div', {class: 'content'}, grid)));
  if (!S.kiosk) fitTop();
  if (typeof castApplyBadge === 'function') castApplyBadge();   // подсветка «трансляция идёт» переживает перерисовку шапки
  gridMetrics();
  loadTab(true);
}

/* Если верхняя панель не помещается в одну строку — вкладки уходят на вторую */
function fitTop() {
  const top = $('.top');
  if (!top) return;
  top.classList.remove('compact');
  const l = $('.top-l', top).getBoundingClientRect(), tb = $('.tabs', top).getBoundingClientRect(), c = $('.ctl', top).getBoundingClientRect();
  if (top.scrollWidth > top.clientWidth + 1 || tb.left < l.right + 8 || tb.right > c.left - 8) top.classList.add('compact');
}

/* Высота строки сетки считается так, чтобы заданное число строк помещалось в окно.
   Если виджеты уходят ниже — окно просто прокручивается, размеры не «плывут». */
function gridMetrics() {
  const t = curTab(), grid = $('#grid'), content = $('.content');
  if (!t || !grid || !content) return;
  const avail = Math.max(640, content.clientHeight - (S.kiosk ? 28 : 38));
  const rh = Math.max(20, (avail - (t.rows - 1) * GAP) / t.rows);   // не меньше 20 px: иначе окно прокручивается
  const need = Math.max(t.rows, ...t.widgets.map(w => w.y + w.h));
  grid.style.setProperty('--rh', rh + 'px');
  grid.style.setProperty('--n', need);
  grid.style.setProperty('--cols', tabCols(t));
}
window.addEventListener('resize', debounce(() => { if (S.role) { fitTop(); gridMetrics(); } }, 80));

function switchSection(id) {
  if (id === S.sectionId) return;
  S.sectionId = id;
  const first = tabsOfSection()[0];
  S.tabId = first ? first.id : null;
  if (first) { S.personal.tab = first.id; savePersonalSoon(); }
  renderDashboard();
}

function placeCard(card, w) {
  card.style.gridColumn = `${w.x + 1} / span ${w.w}`;
  card.style.gridRow = `${w.y + 1} / span ${w.h}`;
}

function makeCard(w) {
  const card = h('div', {class: `card w-${w.type}` + (S.edit && isHidden(w) ? ' hidden-mine' : ''), 'data-id': w.id},
    h('div', {class: 'wb'}));
  placeCard(card, w);
  card.style.setProperty('--wfs', String(((w.style && w.style.fs) || 100) / 100));
  card.style.setProperty('--wfsn', String(((w.style && w.style.fsn) || 100) / 100));
  if (S.edit) {
    if (can('edit_layout')) {
      const grip = h('div', {class: 'w-grip', title: 'Перетащить', 'aria-label': 'Перетащить виджет'}, icon('grip'));
      const rs = h('div', {class: 'w-resize', title: 'Изменить размер'});
      card.append(grip, rs);
      startDrag(grip, card, w, 'move');
      startDrag(rs, card, w, 'resize');
    }
    if (can('edit_widgets') || can('add_widgets')) {
      card.append(h('button', {class: 'w-cfg', title: 'Настроить виджет', 'aria-label': 'Настроить виджет', onclick: () => openWidgetDrawer(w.id)}, icon('gear')));
    }
  }
  return card;
}

function switchTab(id) {
  if (id === S.tabId) return;
  S.tabId = id;
  S.personal.tab = id;
  savePersonalSoon();
  renderDashboard();
}

async function toggleEdit() {
  S.edit = !S.edit;
  if (!S.edit) await flushSave();
  renderDashboard();
}

/* ---------- раскладка: виджеты раздвигаются, а не мешают друг другу ---------- */
function overlaps(a, b) {
  return a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h;
}
/* Ставит виджет anchorId в нужное место (patch). Тех, кто мешает, сдвигает вниз,
   потом остальные подтягиваются вверх, чтобы не оставалось дыр. Сам anchor остаётся где поставили.
   Без anchorId просто подтягивает всё вверх. Возвращает Map id -> {x,y,w,h}. */
function arrange(items, anchorId, patch) {
  const L = items.map(w => ({id: w.id, x: w.x, y: w.y, w: w.w, h: w.h}));
  const a = anchorId ? L.find(p => p.id === anchorId) : null;
  if (a) Object.assign(a, patch);
  if (a) {
    const stack = [a];
    let guard = 0;
    while (stack.length && guard++ < 20000) {
      const m = stack.pop();
      for (const o of L) {
        if (o === a || o === m) continue;
        if (overlaps(m, o)) { o.y = m.y + m.h; stack.push(o); }
      }
    }
  }
  const placed = a ? [a] : [];
  const rest = L.filter(p => p !== a).sort((p, q) => p.y - q.y || p.x - q.x);
  for (const it of rest) {
    while (it.y > 0 && !placed.some(o => overlaps({...it, y: it.y - 1}, o))) it.y--;
    placed.push(it);
  }
  return new Map(L.map(p => [p.id, p]));
}
function commitLayout(t, L) {
  t.widgets.forEach(w => { const p = L.get(w.id); if (p) { w.x = p.x; w.y = p.y; w.w = p.w; w.h = p.h; } });
}
function applyLayoutToDom(t, keepMetrics) {
  t.widgets.forEach(w => {
    const card = document.querySelector(`.card[data-id="${w.id}"]`);
    if (card) placeCard(card, w);
  });
  if (!keepMetrics) gridMetrics();     // во время перетаскивания размер строк заморожен: иначе окно дёргается
}
function alignAll() {
  const t = curTab();
  if (!t) return;
  commitLayout(t, arrange(t.widgets, null, {}));
  applyLayoutToDom(t);
  saveConfigSoon();
}
/* Первое свободное место (для нового виджета); ниже экрана тоже можно */
function findFree(t, w, h) {
  const blocked = c => t.widgets.some(o => overlaps(c, o));
  const cols = tabCols(t);
  for (let y = 0; y + h <= MAX_Y; y++)
    for (let x = 0; x + w <= cols; x++)
      if (!blocked({x, y, w, h})) return {x, y};
  return {x: 0, y: 0};
}

/* Если виджет бросили ровно на один другой, и тот помещается на освободившееся место — меняем их местами.
   Так плитки одного размера переставляются без каскада сдвигов. */
function withSwap(snap, id, orig, cand, mode, cols = COLS) {
  if (mode !== 'move') return snap;
  const others = snap.filter(p => p.id !== id);
  const hit = others.filter(o => overlaps(cand, o));
  if (hit.length !== 1) return snap;
  const o = hit[0];
  const moved = {x: orig.x, y: orig.y, w: o.w, h: o.h};
  if (moved.x + moved.w > cols) return snap;
  if (overlaps(moved, cand) || others.some(q => q !== o && overlaps(moved, q))) return snap;
  return snap.map(p => p.id === o.id ? {...p, x: moved.x, y: moved.y} : p);
}

function startDrag(handle, card, w, mode) {
  handle.addEventListener('pointerdown', e => {
    if (e.button !== 0) return;
    e.preventDefault();
    handle.setPointerCapture(e.pointerId);
    const grid = $('#grid'), content = $('.content'), t = curTab();
    const gw = grid.clientWidth;
    const rh = parseFloat(getComputedStyle(grid).getPropertyValue('--rh')) || 24;
    const cols = tabCols(t);
    const stepX = (gw - GAP * (cols - 1)) / cols + GAP;
    const stepY = rh + GAP;
    const sx = e.clientX, sy = e.clientY, scroll0 = content.scrollTop;
    const snap = t.widgets.map(x => ({id: x.id, x: x.x, y: x.y, w: x.w, h: x.h}));
    const orig = {x: w.x, y: w.y, w: w.w, h: w.h};
    const meta = WTYPES[w.type], minW = scaleW(t, meta.min_w);
    let last = JSON.stringify(orig), moved = false;
    card.classList.add('dragging');
    const onMove = ev => {
      const edge = content.getBoundingClientRect();
      /* автоскролл: шаг зависит от того, насколько глубоко курсор у края (плавно, без рывков) */
      if (ev.clientY > edge.bottom - 60) content.scrollTop += Math.min(26, 6 + (ev.clientY - (edge.bottom - 60)) / 3);
      else if (ev.clientY < edge.top + 60) content.scrollTop -= Math.min(26, 6 + ((edge.top + 60) - ev.clientY) / 3);
      const dx = Math.round((ev.clientX - sx) / stepX);
      const dy = Math.round((ev.clientY - sy + (content.scrollTop - scroll0)) / stepY);
      const cand = {...orig};
      if (mode === 'move') {
        cand.x = clamp(orig.x + dx, 0, cols - orig.w);
        cand.y = clamp(orig.y + dy, 0, MAX_Y - orig.h);
      } else {
        cand.w = clamp(orig.w + dx, minW, cols - orig.x);
        cand.h = clamp(orig.h + dy, meta.min_h, t.rows);
      }
      const key = JSON.stringify(cand);
      if (key === last) return;
      last = key;
      commitLayout(t, arrange(withSwap(snap, w.id, orig, cand, mode, cols), w.id, cand));
      applyLayoutToDom(t, true);
      moved = true;
    };
    const onUp = () => {
      handle.removeEventListener('pointermove', onMove);
      handle.removeEventListener('pointerup', onUp);
      handle.removeEventListener('pointercancel', onUp);
      card.classList.remove('dragging');
      if (moved) { gridMetrics(); saveConfigSoon(); }   // пересчёт сетки один раз, после отпускания
    };
    handle.addEventListener('pointermove', onMove);
    handle.addEventListener('pointerup', onUp);
    handle.addEventListener('pointercancel', onUp);
  });
}

/* ---------- вкладки ---------- */
function addTab() {
  S.cfg.tabs.push({id: rid('tab'), section: S.sectionId, title: 'Новая вкладка', rows: 24, cols: 12, widgets: []});
  saveConfigSoon();
  S.tabId = S.cfg.tabs[S.cfg.tabs.length - 1].id;
  renderDashboard();
  openTabEditor(S.tabId);
}

/* ---------- автообновление ---------- */
function startAutoRefresh() {
  clearInterval(_refreshTimer);
  const ms = ((S.personal && S.personal.refresh) || 300) * 1000;
  _refreshTimer = setInterval(() => { if (S.role && !S.overlay && (!document.hidden || S.kiosk)) loadTab(true); }, ms);
}
function stopAutoRefresh() { clearInterval(_refreshTimer); _refreshTimer = null; }
