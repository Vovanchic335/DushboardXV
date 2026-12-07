/* ===== Панели: окно настроек, настройка виджета и вкладки ===== */
function openOverlay(node, opts = {}) {
  closeOverlay();
  const el = h('div', {class: 'overlay' + (opts.side ? ' side' : ''), onmousedown: e => { if (e.target === el) closeOverlay(); }}, node);
  document.body.append(el);
  S.overlay = {el, onClose: opts.onClose};
}
function closeOverlay() {
  const o = S.overlay;
  if (!o) return;
  S.overlay = null;
  o.el.remove();
  if (o.onClose) o.onClose();
}

function field(label, control, hint) {
  return h('div', {class: 'fld'}, h('label', {}, label), control, hint ? h('div', {class: 'hint'}, hint) : null);
}
function selectOf(options, value) {
  const s = h('select', {class: 'inp'}, options.map(([v, t]) => h('option', {value: v}, t)));
  s.value = value;
  return s;
}
const RULE_OP_OPTS = [['gt', 'больше'], ['ge', 'не меньше'], ['lt', 'меньше'], ['le', 'не больше'], ['eq', 'равно'], ['ne', 'не равно']];
const RULE_COLOR_OPTS = [['ok', 'Зелёный'], ['bad', 'Красный'], ['peach', 'Персиковый'], ['blue', 'Синий'], ['mint', 'Мятный'], ['lav', 'Сиреневый'], ['text', 'Обычный']];
const WITH_FSN = ['kpi', 'gauge', 'pbar', 'vbar', 'fpy', 'custom'];
const WITH_RULES = ['kpi', 'gauge', 'pbar', 'fpy'];
const WITH_SCALE = ['gauge', 'pbar'];

/* Ползунок размера шрифта: ступени FONT_STEPS (% от обычного) */
function fontSlider(obj, key, label, hint) {
  const cur = (obj.style = obj.style || {})[key] || 100;
  const idx = Math.max(0, FONT_STEPS.reduce((best, v, i) => Math.abs(v - cur) < Math.abs(FONT_STEPS[best] - cur) ? i : best, 0));
  const out = h('b', {}, FONT_STEPS[idx] + '%');
  const r = h('input', {type: 'range', min: 0, max: FONT_STEPS.length - 1, step: 1, value: idx, 'aria-label': label});
  r.addEventListener('input', () => {
    const v = FONT_STEPS[+r.value];
    out.textContent = v + '%';
    if (v === 100) delete obj.style[key]; else obj.style[key] = v;
  });
  return field(label, h('div', {class: 'fs-row'}, r, out,
    h('button', {type: 'button', class: 'btn', title: 'Вернуть 100%', onclick: () => { r.value = FONT_STEPS.indexOf(100); r.dispatchEvent(new Event('input')); }}, '100%')), hint);
}

/* «Если значение больше 90 — зелёное»: правила цвета числа */
function rulesEditor(list) {
  const box = h('div', {});
  const draw = () => {
    box.replaceChildren(...list.map((r, k) => {
      const op = selectOf(RULE_OP_OPTS, r.op), val = h('input', {class: 'inp', type: 'number', step: 'any', value: r.value, 'aria-label': 'Значение'});
      const col = selectOf(RULE_COLOR_OPTS, r.color);
      op.addEventListener('change', () => { r.op = op.value; });
      val.addEventListener('input', () => { r.value = val.value === '' ? '' : +val.value; });
      col.addEventListener('change', () => { r.color = col.value; });
      return h('div', {class: 'ruler'}, op, val, col, h('button', {type: 'button', class: 'btn danger', title: 'Убрать правило', onclick: () => { list.splice(k, 1); draw(); }}, icon('close')));
    }), list.length < 10 ? h('button', {type: 'button', class: 'btn', onclick: () => { list.push({op: 'ge', value: 90, color: 'ok'}); draw(); }}, icon('plus'), 'Добавить условие') : null);
  };
  draw();
  return box;
}

function errLine() { return h('div', {class: 'pw-err', style: {margin: '4px 0 0', minHeight: '20px'}, role: 'alert'}); }

/* ===================== Настройка виджета ===================== */
async function openWidgetDrawer(id) {
  const t = curTab();
  const isNew = !id;
  const orig = isNew ? null : t.widgets.find(w => w.id === id);
  if (!isNew && !orig) return;
  const d = isNew
    ? {id: rid('w'), type: 'kpi', title: '', source: S.cfg.sources[0].id, query: {}, params: {}, style: {}, x: 0, y: 0, w: scaleW(t, 3), h: 4}
    : clone(orig);

  const typeSel = selectOf(Object.entries(WTYPES).map(([k, v]) => [k, v.title]), d.type);
  typeSel.disabled = !isNew;
  const title = h('input', {class: 'inp', value: d.title, placeholder: WTYPES[d.type].title, maxlength: 80});
  const srcSel = selectOf(S.cfg.sources.map(s => [s.id, s.name]), d.source);
  const metricSel = h('select', {class: 'inp'});
  const accentBox = h('div', {class: 'fld'});
  const blocksBox = h('div', {});
  const catsBox = h('div', {});
  d.params = d.params || {};
  d.style = d.style || {};
  const rules = clone(d.params.rules || []);
  const scaleBox = h('div', {}), rulesBox = h('div', {}), stackBox = h('div', {}), fontBox = h('div', {});
  const pmin = h('input', {class: 'inp', type: 'number', step: 'any', placeholder: '0', value: d.params.min == null ? '' : d.params.min});
  const pmax = h('input', {class: 'inp', type: 'number', step: 'any', placeholder: '100', value: d.params.max == null ? '' : d.params.max});
  const pinv = h('input', {type: 'checkbox'}); pinv.checked = !!d.params.invert;
  const pstack = h('input', {type: 'checkbox'}); pstack.checked = !!d.params.stacked;
  scaleBox.append(h('div', {class: 'fld'}, h('div', {class: 'lab'}, 'Шкала'),
    h('div', {class: 'g2'}, h('div', {}, h('div', {class: 'hint'}, 'Начало шкалы'), pmin), h('div', {}, h('div', {class: 'hint'}, 'Конец шкалы'), pmax)),
    h('label', {class: 'chk'}, pinv, 'Чем меньше, тем лучше (зелёный слева)'),
    h('div', {class: 'hint'}, 'Для процентов оставьте 0 и 100. Градиент идёт от красного к зелёному.')));
  stackBox.append(h('label', {class: 'chk'}, pstack, 'Складывать категории в один столбец (иначе — рядом)'));
  rulesBox.append(h('div', {class: 'fld'}, h('div', {class: 'lab'}, 'Цвет числа по условию'), rulesEditor(rules),
    h('div', {class: 'hint'}, 'Например: «не меньше 90 → зелёный», «меньше 70 → красный». Применяется первое подошедшее условие.')));
  const cats = h('input', {class: 'inp', placeholder: 'Например: НЗИ, Долг, Запас', value: ((d.params || {}).categories || []).join(', ')});
  const num = v => h('input', {class: 'inp', type: 'number', value: v, min: 0});
  const nx = num(d.x), ny = num(d.y), nw = num(d.w), nh = num(d.h);
  const err = errLine();
  if (!isNew && !can('edit_layout')) [nx, ny, nw, nh].forEach(i => { i.disabled = true; });

  let metricKind = 'metric';
  const metricHint = h('div', {class: 'hint'});
  async function fillMetrics(keepCurrent) {
    const r = await bridge.call('list_metrics', typeSel.value, srcSel.value);
    metricKind = (r.ok && r.kind) || 'metric';
    const m = r.ok ? r.metrics : {};
    const keys = Object.keys(m);
    metricSel.replaceChildren(...(keys.length ? Object.entries(m).map(([k, v]) => h('option', {value: k}, v)) : [h('option', {value: ''}, '— нет подходящих показателей —')]));
    const cur = (d.query || {})[metricKind];
    metricSel.value = keepCurrent && cur in m ? cur : (keys[0] || '');
    metricHint.textContent = metricKind === 'indicator'
      ? (keys.length ? 'Показатели настраиваются в «Настройки → Показатели».' : 'Для этого типа виджета в выбранной таблице пока нет показателей. Создайте его в «Настройки → Показатели».')
      : '';
  }
  function drawAccent() {
    const showIt = ['kpi', 'progress', 'vbar', 'stages', 'bars', 'columns', 'fpy', 'custom'].includes(typeSel.value);
    accentBox.replaceChildren();
    accentBox.style.display = showIt ? '' : 'none';
    if (!showIt) return;
    const cur = (d.style || {}).accent || null;
    accentBox.append(h('div', {class: 'lab'}, 'Цвет'),
      h('div', {class: 'dots'}, ACCENTS.map(a => h('button', {type: 'button', title: ACCENT_NAMES[a], 'aria-label': ACCENT_NAMES[a],
        class: cur === a ? 'on' : '', style: {background: cvar(a), color: cvar(a)},
        onclick: () => { if (cur === a) delete d.style.accent; else d.style.accent = a; drawAccent(); }}))));
    /* точная настройка: ползунки RGB и градиент */
    const rgb = hex => {
      const m = /^#?([0-9a-f]{6})$/i.exec(hex || '');
      const n = m ? parseInt(m[1], 16) : 0x6ecfdc;
      return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
    };
    const hexOf = ([r, g, b]) => '#' + [r, g, b].map(v => clamp(v, 0, 255).toString(16).padStart(2, '0')).join('');
    const preview = h('div', {style: {height: '26px', borderRadius: '4px', boxShadow: '0 0 0 1px var(--line) inset', flex: '1'}});
    const paint = () => {
      const s = d.style;
      preview.style.background = s.c1 && s.c2 && s.grad ? `linear-gradient(${s.angle == null ? 90 : s.angle}deg, ${s.c1}, ${s.c2})` : (s.c1 || cvar(s.accent || 'blue'));
    };
    const slider = (label, key) => {
      const [r0, g0, b0] = rgb(d.style[key] || d.style.c1 || '#6ecfdc');
      const mk = (name, idx, val) => {
        const inp = h('input', {type: 'range', min: 0, max: 255, value: val, style: {flex: '1', accentColor: cvar('blue')}});
        const out = h('b', {style: {minWidth: '30px', textAlign: 'right', fontSize: '12px'}}, val);
        inp.addEventListener('input', () => {
          out.textContent = inp.value;
          const arr = rgb(d.style[key] || d.style.c1 || '#6ecfdc');
          arr[idx] = +inp.value;
          d.style[key] = hexOf(arr);
          if (key === 'c1' && !d.style.c2) { d.style.c2 = d.style.c1; }
          paint();
        });
        return h('div', {style: {display: 'flex', alignItems: 'center', gap: '8px'}}, h('span', {style: {width: '10px', color: 'var(--muted)', fontSize: '11px'}}, name), inp, out);
      };
      return h('div', {class: 'fld', style: {marginBottom: '8px'}},
        h('div', {class: 'lab'}, label), mk('R', 0, r0), mk('G', 1, g0), mk('B', 2, b0));
    };
    const gradOn = h('input', {type: 'checkbox'}); gradOn.checked = !!d.style.grad;
    const angle = h('input', {type: 'range', min: 0, max: 360, value: d.style.angle == null ? 90 : d.style.angle, style: {flex: '1', accentColor: cvar('blue')}});
    const gradBox = h('div', {style: {display: gradOn.checked ? '' : 'none'}});
    gradOn.addEventListener('change', () => {
      d.style.grad = gradOn.checked;
      if (gradOn.checked && !d.style.c2) d.style.c2 = d.style.c1 || '#6ecfdc';
      gradBox.style.display = gradOn.checked ? '' : 'none';
      paint();
    });
    angle.addEventListener('input', () => { d.style.angle = +angle.value; paint(); });
    accentBox.append(
      h('div', {style: {display: 'flex', alignItems: 'center', gap: '10px', margin: '6px 0'}}, preview,
        h('button', {class: 'btn', style: {height: '30px'}, onclick: () => { delete d.style.c1; delete d.style.c2; delete d.style.grad; paint(); drawAccent(); }}, 'Сбросить')),
      slider('Основной цвет (RGB)', 'c1'),
      h('label', {class: 'chk'}, gradOn, 'Градиент из двух цветов'),
      gradBox,
      h('div', {class: 'fld'}, h('div', {class: 'lab'}, 'Угол градиента'), angle));
    const gs = slider('Второй цвет (RGB)', 'c2');
    gradBox.append(gs);
    paint();
  }
  function drawBlocks() {
    blocksBox.replaceChildren();
    blocksBox.style.display = typeSel.value === 'custom' ? '' : 'none';
    if (typeSel.value !== 'custom') return;
    const blocks = d.params.blocks = Array.isArray(d.params.blocks) ? d.params.blocks : [];
    const list = h('div', {});
    const redraw = () => { drawBlocks(); };
    blocks.forEach((b, i) => {
      const kind = selectOf([['text', 'Текст'], ['value', 'Крупное число'], ['bar', 'Полоса'], ['ring', 'Кольцо'], ['row', 'Строка']], b.kind || 'text');
      kind.addEventListener('change', () => { b.kind = kind.value; });
      const label = h('input', {class: 'inp', value: b.label || '', placeholder: 'Подпись', maxlength: 60});
      label.addEventListener('input', () => { b.label = label.value; });
      const extra = h('input', {class: 'inp', value: b.text || '', placeholder: 'Текст (для блока «Текст»)', maxlength: 200});
      extra.addEventListener('input', () => { b.text = extra.value; });
      const idx = h('input', {class: 'inp', type: 'number', min: 0, value: b.idx == null ? '' : b.idx, placeholder: '№', style: {width: '56px'}});
      idx.addEventListener('input', () => { b.idx = idx.value === '' ? null : +idx.value; });
      const color = h('input', {class: 'inp', value: b.color || '', placeholder: '#6ecfdc', style: {width: '96px'}, maxlength: 9});
      color.addEventListener('input', () => { b.color = color.value; });
      list.append(h('div', {class: 'cust-ed'},
        kind, label, h('button', {class: 'btn danger', title: 'Удалить блок', onclick: () => { blocks.splice(i, 1); redraw(); }}, icon('trash'))));
      list.append(h('div', {class: 'cust-ed', style: {marginTop: '-4px'}},
        extra, idx, color));
    });
    blocksBox.append(h('div', {class: 'fld'}, h('div', {class: 'lab'}, 'Блоки виджета'),
      h('div', {class: 'hint', style: {marginBottom: '6px'}}, 'Соберите свой виджет: текст, число из показателя, полоса или кольцо. «№» — номер строки данных (для показателя «подписи и значения»).'),
      list,
      h('button', {class: 'btn', onclick: () => { blocks.push({kind: 'value', label: 'Значение'}); redraw(); }}, icon('plus'), 'Добавить блок')));
  }
  function drawFonts() {
    fontBox.replaceChildren(fontSlider(d, 'fs', 'Размер текста в виджете', 'Подписи, оси, таблицы. 100% — обычный. Общий размер для всех виджетов — в «Настройки → Внешний вид».'),
      WITH_FSN.includes(typeSel.value) ? fontSlider(d, 'fsn', 'Размер крупных цифр', 'Числа в «Показателе», «Спидометре» и «Прогресс-баре».') : null);
  }
  function onType() {
    catsBox.style.display = ['bars', 'columns'].includes(typeSel.value) ? '' : 'none';
    scaleBox.style.display = WITH_SCALE.includes(typeSel.value) ? '' : 'none';
    rulesBox.style.display = WITH_RULES.includes(typeSel.value) ? '' : 'none';
    stackBox.style.display = typeSel.value === 'columns' ? '' : 'none';
    drawFonts();
    drawAccent();
    drawBlocks();
    title.placeholder = WTYPES[typeSel.value].title;
  }
  catsBox.append(field('Какие категории показывать', cats, 'Через запятую. Пусто — показывать все. Пользователь может скрывать их кнопками на самом виджете.'));
  srcSel.addEventListener('change', () => fillMetrics(false));
  typeSel.addEventListener('change', async () => {
    const m = WTYPES[typeSel.value];
    nw.value = scaleW(t, m.w); nh.value = m.h;
    const p = findFree(t, m.w, m.h);
    if (p) { nx.value = p.x; ny.value = p.y; }
    await fillMetrics(false);
    onType();
  });

  await fillMetrics(true);
  onType();
  if (isNew) {
    const p = findFree(t, d.w, d.h);
    if (p) { nx.value = p.x; ny.value = p.y; }
  }

  function save() {
    const type = typeSel.value, meta = WTYPES[type];
    const cols = tabCols(t), minW = scaleW(t, meta.min_w);
    const cand = {x: +nx.value, y: +ny.value, w: +nw.value, h: +nh.value};
    if (![cand.x, cand.y, cand.w, cand.h].every(Number.isInteger)) { err.textContent = 'Положение и размер — целые числа.'; return; }
    if (cand.w < minW || cand.h < meta.min_h) { err.textContent = `Минимальный размер: ${minW} × ${meta.min_h}.`; return; }
    if (cand.x < 0 || cand.x + cand.w > cols) { err.textContent = `По ширине вкладки ${cols} столбцов: «Столбец» + «Ширина» не больше ${cols}.`; return; }
    if (cand.y < 0 || cand.y + cand.h > MAX_Y) { err.textContent = 'Слишком низко: строка + высота не больше ' + MAX_Y + '.'; return; }
    if (metricKind === 'indicator' && !metricSel.value) { err.textContent = 'Выберите показатель. Если списка нет — создайте показатель в «Настройки → Показатели».'; return; }
    if (cand.h > t.rows) { err.textContent = `Высота не больше числа строк вкладки (${t.rows}).`; return; }
    const w = {
      id: d.id, type, title: title.value.trim() || meta.title, source: srcSel.value,
      query: {[metricKind]: metricSel.value}, params: Object.assign({}, d.params || {}), style: d.style || {}, ...cand,
    };
    if (type === 'bars' || type === 'columns') {
      const list = cats.value.split(',').map(x => x.trim()).filter(Boolean);
      if (list.length) w.params.categories = list; else delete w.params.categories;
    } else delete w.params.categories;
    for (const k of ['min', 'max']) {
      const el = k === 'min' ? pmin : pmax;
      if (WITH_SCALE.includes(type) && el.value !== '') w.params[k] = +el.value; else delete w.params[k];
    }
    if (WITH_SCALE.includes(type) && pinv.checked) w.params.invert = true; else delete w.params.invert;
    if (type === 'columns' && pstack.checked) w.params.stacked = true; else delete w.params.stacked;
    const okRules = rules.filter(r => r.value !== '' && r.value != null);
    if (WITH_RULES.includes(type) && okRules.length) w.params.rules = okRules; else delete w.params.rules;
    if (WITH_SCALE.includes(type) && w.params.min != null && w.params.max != null && w.params.min >= w.params.max) { err.textContent = 'Начало шкалы должно быть меньше конца.'; return; }
    if (!WITH_FSN.includes(type)) delete w.style.fsn;
    if (type === 'custom') {
      w.params.blocks = (d.params.blocks || []).filter(b => b && b.kind);
      if (!w.params.blocks.length) delete w.params.blocks;
    } else delete w.params.blocks;
    if (isNew) t.widgets.push(w); else t.widgets[t.widgets.findIndex(x => x.id === d.id)] = w;
    commitLayout(t, arrange(t.widgets, w.id, cand));    // соседей раздвигаем, а не отказываем
    delete S.data[w.id]; delete S.cats[w.id];
    saveConfigSoon();
    closeOverlay();
    renderDashboard();
  }
  let delArmed = false;
  const delBtn = isNew || !can('add_widgets') ? null : h('button', {class: 'btn danger', onclick: () => {
    if (!delArmed) { delArmed = true; delBtn.textContent = 'Точно удалить?'; return; }
    t.widgets = t.widgets.filter(x => x.id !== d.id);
    delete S.data[d.id];
    saveConfigSoon();
    closeOverlay();
    renderDashboard();
  }}, icon('trash'), 'Удалить');

  openOverlay(h('div', {class: 'drawer'},
    h('h3', {}, isNew ? 'Новый виджет' : 'Настройка виджета'),
    field('Тип', typeSel, isNew ? null : 'Тип менять нельзя — удалите виджет и добавьте новый.'),
    field('Название', title),
    field('Источник данных', srcSel),
    field('Показатель', metricSel, null), metricHint,
    accentBox, blocksBox, catsBox, stackBox, scaleBox, rulesBox, fontBox,
    h('div', {class: 'fld'}, h('div', {class: 'lab'}, 'Место и размер (в клетках)'),
      h('div', {class: 'row2'},
        h('div', {}, h('div', {class: 'hint'}, 'Столбец'), nx), h('div', {}, h('div', {class: 'hint'}, 'Строка'), ny),
        h('div', {}, h('div', {class: 'hint'}, 'Ширина'), nw), h('div', {}, h('div', {class: 'hint'}, 'Высота'), nh)),
      h('div', {class: 'hint'}, `В этой вкладке ${tabCols(t)} столбцов и ${t.rows} строк. Проще перетащить виджет мышью: соседние виджеты сами раздвинутся.`)),
    err,
    h('div', {class: 'foot'}, delBtn, h('button', {class: 'btn', onclick: closeOverlay}, 'Отмена'),
      h('button', {class: 'btn primary', onclick: save}, 'Сохранить'))), {side: true});
  title.focus();
}

/* ===================== Настройка вкладки ===================== */
function openTabEditor(tabId) {
  const idx = S.cfg.tabs.findIndex(t => t.id === tabId);
  if (idx < 0) return;
  const t = S.cfg.tabs[idx];
  const sib = tabsOfSection(), pos = sib.indexOf(t);
  const title = h('input', {class: 'inp', value: t.title, maxlength: 40});
  const rows = h('input', {class: 'inp', type: 'number', value: t.rows, min: 12, max: 120});
  const cols = h('input', {class: 'inp', type: 'number', value: tabCols(t), min: 6, max: 48});
  const rescale = h('input', {type: 'checkbox'}); rescale.checked = true;
  const err = errLine();
  const move = dir => {
    const other = sib[pos + dir];
    if (!other) return;
    const j = S.cfg.tabs.indexOf(other);
    [S.cfg.tabs[idx], S.cfg.tabs[j]] = [S.cfg.tabs[j], S.cfg.tabs[idx]];
    saveConfigSoon(); closeOverlay(); renderDashboard(); openTabEditor(tabId);
  };
  function save() {
    const n = +rows.value, c = +cols.value, oldC = tabCols(t);
    if (!Number.isInteger(n) || n < 12 || n > 120) { err.textContent = 'Число строк — от 12 до 120.'; return; }
    if (!Number.isInteger(c) || c < 6 || c > 48) { err.textContent = 'Число столбцов — от 6 до 48.'; return; }
    const tall = Math.max(0, ...t.widgets.map(w => w.h));
    if (n < tall) { err.textContent = `Есть виджет высотой ${tall} строк. Сначала уменьшите его.`; return; }
    if (c !== oldC) {
      const k = c / oldC;
      for (const w of t.widgets) {
        if (rescale.checked) { w.x = Math.round(w.x * k); w.w = Math.max(1, Math.round(w.w * k)); }
        w.w = Math.min(w.w, c);
        w.x = Math.min(w.x, c - w.w);
      }
      const L = arrange(t.widgets, null, {});            // после пересчёта могли возникнуть наложения — раздвигаем
      commitLayout(t, L);
    }
    t.cols = c;
    t.title = title.value.trim() || 'Вкладка';
    t.rows = n;
    saveConfigSoon(); closeOverlay(); renderDashboard();
  }
  let armed = false;
  const del = sib.length > 1 ? h('button', {class: 'btn danger', onclick: () => {
    if (!armed) { armed = true; del.textContent = 'Точно удалить вкладку?'; return; }
    S.cfg.tabs.splice(idx, 1);
    if (S.tabId === tabId) S.tabId = tabsOfSection()[0].id;
    saveConfigSoon(); closeOverlay(); renderDashboard();
  }}, icon('trash'), 'Удалить') : null;
  openOverlay(h('div', {class: 'drawer'}, h('h3', {}, 'Настройка вкладки'),
    field('Название', title),
    field('Строк на экране', rows, 'Сколько строк сетки помещается в окно без прокрутки. Больше строк — точнее размещение по высоте. Обычно 24 (до 120).'),
    field('Столбцов в сетке', cols, 'Обычно 12. Больше столбцов — точнее размещение по ширине и можно поставить больше показателей в ряд (до 48).'),
    h('label', {class: 'chk'}, rescale, 'Пересчитать виджеты под новое число столбцов (иначе они останутся на тех же клетках)'),
    h('div', {class: 'fld'}, h('div', {class: 'lab'}, 'Порядок'),
      h('div', {style: {display: 'flex', gap: '8px'}},
        h('button', {class: 'btn', disabled: pos === 0, onclick: () => move(-1)}, 'Левее'),
        h('button', {class: 'btn', disabled: pos === sib.length - 1, onclick: () => move(1)}, 'Правее'))),
    err,
    h('div', {class: 'foot'}, del, h('button', {class: 'btn', onclick: closeOverlay}, 'Отмена'),
      h('button', {class: 'btn primary', onclick: save}, 'Сохранить'))), {side: true});
  title.focus(); title.select();
}

/* ===================== Окно настроек ===================== */
const SECTION_PERMS = ['create_sections', 'rename_sections', 'delete_sections', 'edit_total'];
function openSettings(section) {
  const sections = [['look', 'Внешний вид'], ['widgets', 'Виджеты']];
  if (can('edit_sources')) sections.push(['sources', 'Источники данных']);
  if (can('edit_indicators')) sections.push(['indicators', 'Показатели']);
  if (SECTION_PERMS.some(can)) sections.push(['sections', 'Участки']);
  if (can('manage_accounts') || can('manage_roles')) sections.push(['access', 'Доступ']);
  sections.push(['about', 'О программе']);
  let cur = section || 'look';
  let viewChanged = false;
  const pane = h('div', {class: 'pane'});
  const nav = h('nav', {});
  const builders = {look: paneLook, widgets: paneWidgets, sources: paneSources, indicators: paneIndicators, sections: paneSections, access: paneAccess, about: paneAbout};
  const ctx = {markView: () => { viewChanged = true; }, close: closeOverlay};

  function show(k) {
    cur = k;
    applyTheme(themeOf(S.cfg, S.personal));     // отменяем несохранённый предпросмотр
    nav.replaceChildren(...sections.map(([id, t]) => h('button', {class: id === cur ? 'on' : '', onclick: () => show(id)}, t)));
    pane.replaceChildren();
    builders[k](pane, ctx);
  }
  const modal = h('div', {class: 'modal', role: 'dialog', 'aria-label': 'Настройки'}, nav, pane);
  makeResizable(modal);
  openOverlay(modal, {
    onClose: () => {
      applyTheme(themeOf(S.cfg, S.personal));
      if (S.role && viewChanged) renderDashboard();
    },
  });
  show(cur);
}

/* Окно настроек можно растягивать за правый/нижний край и угол; размер запоминается на этом компьютере */
function makeResizable(el) {
  const KEY = 'dxv.modal.size';
  const limit = () => ({maxW: innerWidth - 24, maxH: innerHeight - 24});
  try {
    const sz = JSON.parse(localStorage.getItem(KEY) || 'null');
    if (sz && sz.w > 300 && sz.h > 300) { const {maxW, maxH} = limit(); el.style.width = Math.min(sz.w, maxW) + 'px'; el.style.height = Math.min(sz.h, maxH) + 'px'; }
  } catch (e) { /* без запоминания тоже работает */ }
  const grip = (cls, dx, dy, cursor) => {
    const g = h('div', {class: 'rz ' + cls, title: 'Потяните, чтобы изменить размер окна. Двойной щелчок — вернуть как было.', style: {cursor}});
    g.addEventListener('pointerdown', e => {
      e.preventDefault();
      g.setPointerCapture(e.pointerId);
      const x0 = e.clientX, y0 = e.clientY, w0 = el.offsetWidth, h0 = el.offsetHeight;
      const move = ev => {
        const {maxW, maxH} = limit();        // окно по центру, поэтому края расходятся в обе стороны
        if (dx) el.style.width = clamp(w0 + 2 * (ev.clientX - x0), 640, maxW) + 'px';
        if (dy) el.style.height = clamp(h0 + 2 * (ev.clientY - y0), 420, maxH) + 'px';
      };
      const up = () => {
        g.removeEventListener('pointermove', move); g.removeEventListener('pointerup', up);
        try { localStorage.setItem(KEY, JSON.stringify({w: el.offsetWidth, h: el.offsetHeight})); } catch (err) { /* ничего */ }
      };
      g.addEventListener('pointermove', move); g.addEventListener('pointerup', up);
    });
    g.addEventListener('dblclick', () => {
      el.style.width = el.style.height = '';
      try { localStorage.removeItem(KEY); } catch (err) { /* ничего */ }
    });
    return g;
  };
  el.append(grip('e', 1, 0, 'ew-resize'), grip('s', 0, 1, 'ns-resize'), grip('se', 1, 1, 'nwse-resize'));
}

function footer(...btns) { return h('div', {class: 'foot'}, ...btns); }

/* ---- Внешний вид ---- */
const GLOBAL_FONTS = [70, 80, 90, 100, 110, 120, 130, 140, 160];
const ROTATE_OPTS = [[0, 'Не листать'], [15, 'Каждые 15 сек'], [30, 'Каждые 30 сек'], [60, 'Каждую минуту'], [120, 'Каждые 2 минуты']];

function paneLook(pane, ctx) {
  let shared = false;                 // кому применить: только мне / всем
  let modeTouched = false;
  const draft = {};
  const touched = new Set();
  const mine = {font: S.personal.font || 100, rotate: S.personal.rotate || 0};
  let files = null, folderInfo = null;

  function init() {
    const src = shared ? S.cfg.theme : S.personal.theme;
    draft.mode = src.mode || themeOf(S.cfg, S.personal).mode;
    draft.palette = clone(src.palette || {});
    draft.image = clone(src.image || {file: '', folder: '', dim: 35, blur: 0, card: 100});
    modeTouched = false; touched.clear(); files = null;
  }
  const preview = () => shared
    ? {mode: draft.mode, palette: draft.palette, image: draft.image}
    : {mode: draft.mode, palette: Object.assign({}, S.cfg.theme.palette || {}, draft.palette), image: draft.image.file ? draft.image : (S.cfg.theme.image || null)};

  async function loadFiles() {
    const r = await bridge.call('list_backgrounds', draft.image.folder || '');
    files = r.ok ? r.files : [];
    folderInfo = r;
    build();
  }

  function build() {
    pane.replaceChildren();
    const inputs = {};
    const seg = (opts, val, on) => h('div', {class: 'seg'}, opts.map(([v, t]) =>
      h('button', {class: v === val ? 'on' : '', onclick: () => on(v)}, t)));

    const sync = () => { for (const [k, el] of Object.entries(inputs)) el.value = cssColor(k); };
    const apply = () => { applyTheme(preview()); sync(); };

    pane.append(h('h3', {}, 'Внешний вид'));
    if (can('edit_appearance')) {
      pane.append(field('Кому применить', seg([[false, 'Только мне'], [true, 'Всем пользователям']], shared,
        v => { shared = v; init(); applyTheme(preview()); build(); }),
        shared ? 'Станет оформлением по умолчанию. Личные настройки у себя вы сбросите.' : null));
    }
    pane.append(field('Режим', seg([['dark', 'Тёмная'], ['light', 'Светлая']], draft.mode,
      v => { draft.mode = v; modeTouched = true; draft.palette = Object.fromEntries(Object.entries(draft.palette).filter(([k]) => touched.has(k))); apply(); build(); })));

    const pal = h('div', {class: 'pal'}, PALETTE_KEYS.map(([k, name]) => {
      const inp = h('input', {type: 'color', value: cssColor(k), 'aria-label': name});
      inp.addEventListener('input', () => { draft.palette[k] = inp.value; touched.add(k); applyTheme(preview()); });
      inputs[k] = inp;
      return h('label', {}, name, inp);
    }));
    pane.append(h('div', {class: 'lab', style: {fontSize: '12.5px', color: 'var(--muted)', fontWeight: 500, marginBottom: '8px'}}, 'Цвета'), pal);

    /* ----- фон из картинки ----- */
    const im = draft.image;
    const folder = h('input', {class: 'inp', value: im.folder || '', placeholder: 'Пусто — папка «backgrounds» рядом с программой', spellcheck: 'false'});
    folder.addEventListener('change', () => { im.folder = folder.value.trim(); im.file = ''; applyTheme(preview()); loadFiles(); });
    const fileSel = h('select', {class: 'inp', 'aria-label': 'Картинка'},
      h('option', {value: ''}, '— без картинки —'), (files || []).map(f => h('option', {value: f}, f)));
    fileSel.value = (files || []).includes(im.file) ? im.file : '';
    fileSel.addEventListener('change', () => { im.file = fileSel.value; applyTheme(preview()); build(); });
    const slider = (key, label, min, max, unit) => {
      const out = h('b', {}, (im[key] == null ? 0 : im[key]) + unit);
      const r = h('input', {type: 'range', min, max, step: 1, value: im[key] == null ? 0 : im[key], 'aria-label': label});
      r.addEventListener('input', () => { im[key] = +r.value; out.textContent = r.value + unit; applyTheme(preview()); });
      return field(label, h('div', {class: 'fs-row'}, r, out));
    };
    const thumb = h('div', {class: 'bgprev'}, im.file ? '' : 'Картинка не выбрана');
    const key = (im.folder || '') + '|' + im.file;
    if (im.file && _bgCache[key]) thumb.style.backgroundImage = `url("${_bgCache[key]}")`;
    else if (im.file) bridge.call('get_background', im.folder || '', im.file).then(r => {
      if (r.ok) { _bgCache[key] = r.url; thumb.style.backgroundImage = `url("${r.url}")`; thumb.textContent = ''; }
      else thumb.textContent = r.error || 'Не удалось прочитать картинку';
    });
    pane.append(h('div', {class: 'lab', style: {fontSize: '12.5px', color: 'var(--muted)', fontWeight: 500, margin: '8px 0'}}, 'Фон программы'),
      thumb,
      field('Папка с картинками', h('div', {class: 'inl'}, folder,
        h('button', {class: 'btn', type: 'button', onclick: async () => {
          const r = await bridge.call('pick_folder');
          if (!r.ok) { toast(r.error || 'Не удалось открыть выбор папки', 'err'); return; }
          if (r.folder) { im.folder = r.folder; im.file = ''; applyTheme(preview()); loadFiles(); }
        }}, icon('folder'), 'Выбрать…'),
        h('button', {class: 'btn', type: 'button', title: 'Открыть папку «backgrounds» рядом с программой: положите туда картинки', onclick: async () => {
          const r = await bridge.call('open_backgrounds_folder');
          toast(r.ok ? (r.note || 'Папка открыта: положите туда картинки и нажмите «Обновить»') : (r.error || 'Не удалось открыть'), r.ok ? 'ok' : 'err');
        }}, 'Открыть папку программы')),
        folderInfo && !folderInfo.ok ? folderInfo.error : `Поддерживаются PNG, JPG, WEBP, GIF, BMP до 10 МБ. Сейчас смотрю в: ${folderInfo ? folderInfo.folder : '…'}`),
      field('Картинка', h('div', {class: 'inl'}, fileSel, h('button', {class: 'btn', type: 'button', onclick: loadFiles}, icon('refresh'), 'Обновить список'))),
      im.file ? h('div', {}, slider('dim', 'Затемнение фона (чтобы читались карточки)', 0, 90, '%'), slider('blur', 'Размытие', 0, 24, ' px'),
        slider('card', 'Непрозрачность карточек', 40, 100, '%')) : '');

    /* ----- мои настройки показа (только у меня) ----- */
    const fi = Math.max(0, GLOBAL_FONTS.reduce((b, v, i) => Math.abs(v - mine.font) < Math.abs(GLOBAL_FONTS[b] - mine.font) ? i : b, 0));
    const fOut = h('b', {}, GLOBAL_FONTS[fi] + '%');
    const fR = h('input', {type: 'range', min: 0, max: GLOBAL_FONTS.length - 1, step: 1, value: fi, 'aria-label': 'Размер шрифта данных'});
    fR.addEventListener('input', () => { mine.font = GLOBAL_FONTS[+fR.value]; fOut.textContent = mine.font + '%'; applyFont({font: mine.font}); });
    const rot = selectOf(ROTATE_OPTS, mine.rotate);
    rot.addEventListener('change', () => { mine.rotate = +rot.value; });
    pane.append(h('div', {class: 'lab', style: {fontSize: '12.5px', color: 'var(--muted)', fontWeight: 500, margin: '12px 0 8px'}}, 'Мои настройки показа (только у меня)'),
      field('Размер шрифта в данных', h('div', {class: 'fs-row'}, fR, fOut),
        'Увеличивает подписи и цифры во всех виджетах, например для большого экрана. Отдельно размер можно задать в настройке каждого виджета.'),
      field('Режим показа: листать вкладки', rot, 'Работает только в режиме показа (кнопка «развернуть» в шапке): вкладки участка сменяют друг друга сами.'));
    apply();

    const msg = h('span', {class: 'hint', style: {alignSelf: 'center', marginRight: 'auto'}});
    pane.append(footer(msg,
      h('button', {class: 'btn', onclick: () => { draft.palette = {}; touched.clear(); apply(); }}, 'Сбросить цвета'),
      h('button', {class: 'btn primary', onclick: async () => {
        const img = {file: draft.image.file, folder: draft.image.folder, dim: draft.image.dim, blur: draft.image.blur, card: draft.image.card};
        if (shared) {
          S.cfg.theme = {mode: draft.mode, palette: clone(draft.palette), image: img};
          S.personal.theme = {mode: null, palette: {}, image: S.personal.theme.image};
          const r = await bridge.call('save_shared_config', S.cfg);
          if (!r.ok) { toast(r.error || 'Не удалось сохранить', 'err'); return; }
          S.cfg.revision = r.config.revision;
        } else {
          S.personal.theme = {mode: modeTouched ? draft.mode : S.personal.theme.mode, palette: clone(draft.palette), image: img};
        }
        S.personal.font = mine.font; S.personal.rotate = mine.rotate;
        const r2 = await bridge.call('save_personal', S.personal);
        if (!r2.ok) { toast(r2.error || 'Не удалось сохранить', 'err'); return; }
        S.personal = r2.personal;
        applyTheme(themeOf(S.cfg, S.personal));
        applyFont(S.personal);
        ctx.markView();
        toast('Оформление сохранено', 'ok');
      }}, 'Сохранить')));
  }
  init();
  build();
  loadFiles();
}

/* ---- Какие виджеты показывать мне ---- */
function paneWidgets(pane, ctx) {
  pane.append(h('h3', {}, 'Виджеты'),
    h('div', {class: 'hint', style: {marginBottom: '12px'}}, 'Уберите галочку, чтобы скрыть виджет только у себя. Остальных это не затронет.'));
  S.cfg.tabs.forEach(t => {
    const sec = S.cfg.sections.length > 1 ? (S.cfg.sections.find(x => x.id === t.section) || {}).title + ' / ' : '';
    pane.append(h('div', {class: 'lab', style: {fontSize: '12.5px', color: 'var(--muted)', fontWeight: 500, margin: '10px 0 2px'}}, sec + t.title));
    if (!t.widgets.length) pane.append(h('div', {class: 'hint'}, 'Пусто'));
    t.widgets.forEach(w => {
      const cb = h('input', {type: 'checkbox'});
      cb.checked = !isHidden(w);
      cb.addEventListener('change', () => {
        const set = new Set(S.personal.hidden || []);
        if (cb.checked) set.delete(w.id); else set.add(w.id);
        S.personal.hidden = [...set];
        savePersonalSoon(); ctx.markView();
      });
      pane.append(h('label', {class: 'chk'}, cb, w.title));
    });
  });
}

/* ---- Участки и состав «Производства» ---- */
function paneSections(pane, ctx) {
  const draft = clone(S.cfg.sections);
  const gone = [];                                 // участки, удалённые в этом окне
  const err = errLine();
  const list = h('div', {});
  const isFresh = x => !S.cfg.sections.some(o => o.id === x.id);     // создан в этом окне и ещё не сохранён
  const plain = () => draft.filter(x => x.kind !== 'total');
  const total = () => draft.find(x => x.kind === 'total');

  function draw() {
    list.replaceChildren();
    const t = total();
    if (t) {
      const name = h('input', {class: 'inp', value: t.title, maxlength: 40, 'aria-label': 'Название суммарного раздела', disabled: !can('rename_sections')});
      name.addEventListener('input', () => { t.title = name.value; });
      list.append(h('div', {class: 'sec-card total'},
        h('div', {class: 'sec-head'}, h('span', {class: 'badge'}, 'Сумма'), name),
        h('div', {class: 'hint'}, 'Показатели этого раздела считаются по всем отмеченным участкам вместе.'),
        h('div', {class: 'incl'}, plain().map(x => {
          const cb = h('input', {type: 'checkbox'});
          cb.checked = t.include.includes(x.id);
          cb.disabled = !can('edit_total');
          cb.addEventListener('change', () => {
            t.include = plain().map(p => p.id).filter(id => (id === x.id ? cb.checked : t.include.includes(id)));
          });
          return h('label', {class: 'chk'}, cb, h('span', {'data-sec': x.id}, x.title));
        }))));
    }
    plain().forEach(x => {
      const name = h('input', {class: 'inp', value: x.title, maxlength: 40, 'aria-label': 'Название участка', disabled: !(can('rename_sections') || isFresh(x))});
      name.addEventListener('input', () => {
        x.title = name.value;
        const lb = list.querySelector(`[data-sec="${x.id}"]`); if (lb) lb.textContent = x.title;
      });
      const del = h('button', {class: 'btn danger', title: 'Удалить участок', 'aria-label': 'Удалить участок', onclick: () => {
        if (plain().length < 2) { err.textContent = 'Должен остаться хотя бы один участок.'; return; }
        if (!del.dataset.armed) { del.dataset.armed = '1'; del.replaceChildren(icon('trash'), 'Точно? Вкладки участка тоже удалятся'); return; }
        draft.splice(draft.indexOf(x), 1);
        if (t) t.include = t.include.filter(id => id !== x.id);
        gone.push(x.id); err.textContent = ''; draw();
      }}, icon('trash'));
      list.append(h('div', {class: 'sec-card'}, h('div', {class: 'sec-head'}, h('span', {class: 'badge soft'}, 'Участок'), name, can('delete_sections') || isFresh(x) ? del : null)));
    });
  }
  draw();

  pane.append(h('h3', {}, 'Участки'),
    h('div', {class: 'hint', style: {marginBottom: '14px'}},
      'Участки — отдельные части производства. Раздел «Производство» складывает выбранные участки. Пока участок один, но всё готово к росту.'),
    list,
    can('create_sections') ? h('div', {}, h('button', {class: 'btn', onclick: () => {
      draft.push({id: rid('sec'), title: 'Новый участок', kind: 'section', include: []});
      const t = total(); if (t && can('edit_total')) t.include.push(draft[draft.length - 1].id);
      draw();
    }}, icon('plus'), 'Добавить участок')) : null,
    err,
    footer(h('button', {class: 'btn primary', onclick: async () => {
      if (draft.some(x => !x.title.trim())) { err.textContent = 'У каждого раздела должно быть название.'; return; }
      const titles = draft.map(x => x.title.trim().toLowerCase());
      if (new Set(titles).size !== titles.length) { err.textContent = 'Названия не должны повторяться.'; return; }
      const next = clone(S.cfg);
      next.sections = draft.map(x => ({...x, title: x.title.trim()}));
      next.tabs = next.tabs.filter(t => !gone.includes(t.section));
      draft.forEach(x => {                         // у нового участка сразу есть пустая вкладка
        if (!next.tabs.some(t => t.section === x.id)) next.tabs.push({id: rid('tab'), section: x.id, title: x.kind === 'total' ? 'Сводка' : 'Главная', rows: 24, widgets: []});
      });
      const r = await bridge.call('save_shared_config', next);
      if (!r.ok) { err.textContent = r.error || 'Не удалось сохранить'; return; }
      S.cfg = r.config; err.textContent = '';
      if (!S.cfg.sections.some(x => x.id === S.sectionId)) { S.sectionId = S.cfg.sections[0].id; S.tabId = null; }
      gone.length = 0;
      ctx.markView(); toast('Участки сохранены', 'ok');
    }}, 'Сохранить')));
}

/* ---- Доступ: учётки и роли (как в Дискорде) ---- */
const ROLE_COLORS = ['#7aa6ff', '#6fd3b0', '#f2a88a', '#b79cf5', '#f27a85', '#e9d36a', '#5ec8e5', '#9aa4bd'];

function paneAccess(pane, ctx) {
  let view = null, mode = null, sel = null, busy = false;   // sel: {kind:'role'|'account', name|null}
  const body = h('div', {class: 'acc'});

  async function load() {
    const r = await bridge.call('get_access_admin');
    if (!r.ok) { pane.replaceChildren(h('h3', {}, 'Доступ'), h('div', {class: 'hint'}, r.error || 'Не удалось получить данные')); return; }
    take(r);
    mode = mode || (r.can_accounts ? 'accounts' : 'roles');
    draw();
  }
  function take(r) {                       // свежий ответ: запоминаем и обновляем свои права
    const before = JSON.stringify([S.perms, S.roleColor, S.roleTitle]);
    view = r;
    applyIdentity({role: r.role, role_title: r.role_title, role_color: r.role_color, account: r.account, is_god: r.is_god, perms: r.perms});
    if (JSON.stringify([S.perms, S.roleColor, S.roleTitle]) !== before) ctx.markView();
  }
  async function act(name, ...args) {
    if (busy) return null;
    busy = true;
    const r = await bridge.call(name, ...args);
    busy = false;
    if (r.ok) take(r);
    return r;
  }

  function draw() {
    pane.replaceChildren();
    pane.append(h('h3', {}, 'Доступ'));
    if (view.can_accounts && view.can_roles) {
      pane.append(h('div', {style: {marginBottom: '14px'}}, h('div', {class: 'seg'}, [['accounts', 'Учётки'], ['roles', 'Роли']].map(([k, t]) =>
        h('button', {class: k === mode ? 'on' : '', onclick: () => { mode = k; sel = null; draw(); }}, t)))));
    }
    if (!view.roles_supported) {
      pane.append(h('div', {class: 'note-box'}, 'В таблице доступа нет колонки «Роли». Добавьте в шапку заголовок «Роли» справа от «Пароли Админов» — тогда роли станут настраиваемыми. Сейчас действуют роли по умолчанию.'));
    }
    (view.warnings || []).forEach(w => pane.append(h('div', {class: 'note-box warn'}, w)));
    body.replaceChildren(mode === 'roles' ? rolesView() : accountsView());
    pane.append(body);
  }

  /* ---------- роли ---------- */
  function rolesView() {
    const roles = view.roles;
    const cur = sel && sel.kind === 'role' ? (sel.name === null ? 'new' : roles.find(r => r.name === sel.name)) : null;
    const items = roles.map(r => h('div', {class: 'li' + (cur && cur !== 'new' && cur.name === r.name ? ' on' : ''), tabindex: 0, role: 'button',
      onclick: () => { sel = {kind: 'role', name: r.name}; draw(); },
      onkeydown: e => { if (e.key === 'Enter') { sel = {kind: 'role', name: r.name}; draw(); } }},
      h('i', {class: 'dot' + (r.god ? ' god' : ''), style: {background: r.color}}),
      h('span', {class: 'nm' + (r.god ? ' gold' : '')}, r.name),
      h('small', {}, r.god ? 'всё можно' : (r.accounts ? `${r.accounts} уч.` : '')),
      r.movable ? h('span', {class: 'mv'},
        h('button', {title: 'Выше', 'aria-label': 'Выше', onclick: e => { e.stopPropagation(); move(r.name, -1); }}, icon('up')),
        h('button', {title: 'Ниже', 'aria-label': 'Ниже', class: 'dn', onclick: e => { e.stopPropagation(); move(r.name, 1); }}, icon('up'))) : null));
    const add = view.can_roles && view.roles_supported
      ? h('button', {class: 'btn', onclick: () => { sel = {kind: 'role', name: null}; draw(); }}, icon('plus'), 'Новая роль') : null;
    return h('div', {class: 'split'},
      h('div', {class: 'side'}, h('div', {class: 'hint', style: {marginBottom: '8px'}}, 'Чем выше роль, тем она старше.'), h('div', {class: 'lst'}, items), add),
      h('div', {class: 'edit'}, cur ? roleEditor(cur === 'new' ? null : cur) : h('div', {class: 'hint'}, 'Выберите роль слева, чтобы посмотреть или изменить права.')));
  }
  async function move(name, delta) {
    const r = await act('move_role', name, delta);
    if (r && !r.ok) toast(r.error || 'Не удалось переместить', 'err'); else draw();
  }

  function roleEditor(role) {            // role === null → новая
    const isNew = !role;
    const ro = !isNew && !role.editable;
    const d = isNew ? {name: 'Новая роль', color: ROLE_COLORS[(view.roles.length) % ROLE_COLORS.length], perms: []} : {...role, perms: [...role.perms]};
    const name = h('input', {class: 'inp', value: d.name, maxlength: 30, disabled: ro || (!isNew && role.builtin), 'aria-label': 'Название роли'});
    const err = errLine();
    const sw = h('div', {class: 'swatches'});
    const drawSw = () => sw.replaceChildren(...ROLE_COLORS.map(c => h('button', {type: 'button', title: c, 'aria-label': 'Цвет ' + c,
      class: d.color === c ? 'on' : '', disabled: ro, style: {background: c, color: c}, onclick: () => { d.color = c; drawSw(); }})));
    drawSw();
    const groups = {};
    view.catalog.forEach(c => (groups[c.group] = groups[c.group] || []).push(c));
    const permBox = h('div', {class: 'perms'}, Object.entries(groups).map(([g, items]) => h('div', {class: 'pg'},
      h('div', {class: 'pgt'}, g),
      items.map(c => {
        const cb = h('input', {type: 'checkbox'});
        cb.checked = d.perms.includes(c.key);
        const mine = view.my_perms.includes(c.key);
        cb.disabled = ro || !mine;
        cb.addEventListener('change', () => { d.perms = d.perms.filter(x => x !== c.key); if (cb.checked) d.perms.push(c.key); });
        return h('label', {class: 'perm' + (cb.disabled ? ' off' : ''), title: !ro && !mine ? 'Этого права нет у вас — выдать или забрать его нельзя' : ''},
          h('span', {class: 'pt'}, h('b', {}, c.label), h('small', {}, c.hint)),
          h('span', {class: 'sw'}, cb, h('i', {})));
      }))));
    const foot = h('div', {class: 'foot', style: {marginTop: '12px', paddingTop: 0}});
    if (!ro) {
      foot.append(h('button', {class: 'btn primary', onclick: async () => {
        const r = await act('save_role', isNew ? null : role.name, name.value, d.color, d.perms);
        if (!r.ok) { err.textContent = r.error || 'Не удалось сохранить'; return; }
        sel = {kind: 'role', name: R_clean(name.value, isNew ? null : role)}; toast('Роль сохранена', 'ok'); draw();
      }}, 'Сохранить'));
      if (!isNew && !role.builtin) {
        const del = h('button', {class: 'btn danger', onclick: async () => {
          if (!del.dataset.armed) { del.dataset.armed = '1'; del.replaceChildren(icon('trash'), 'Точно удалить?'); return; }
          const r = await act('delete_role', role.name);
          if (!r.ok) { err.textContent = r.error || 'Не удалось удалить'; del.dataset.armed = ''; del.replaceChildren(icon('trash'), 'Удалить'); return; }
          sel = null; toast('Роль удалена', 'ok'); draw();
        }}, icon('trash'), 'Удалить');
        foot.append(del);
      }
    }
    return h('div', {},
      h('div', {class: 'etitle'}, isNew ? 'Новая роль' : d.name, ro ? h('small', {}, role.god ? 'Высшая роль, её нельзя менять' : 'Роль не ниже вашей — только просмотр') : null),
      field('Название', name, !isNew && role.builtin ? 'Базовая роль: название менять нельзя.' : null),
      h('div', {class: 'fld'}, h('div', {class: 'lab'}, 'Цвет'), sw),
      h('div', {class: 'lab', style: {fontSize: '12.5px', color: 'var(--muted)', fontWeight: 500, marginBottom: '6px'}}, 'Права'),
      h('div', {class: 'hint', style: {marginBottom: '8px'}}, 'Просмотр дашборда и личные настройки есть у любой роли.'),
      permBox, isNew ? null : seeBlock(role), err, foot);
  }

  /* «Кто видит эту роль»: нижние роли не видят верхние, пока верхняя им это не разрешила */
  function seeBlock(role) {
    if (!role.see_editable || !role.audience.length) return null;
    let mode = role.see === 'all' ? 'all' : (role.see || []).length ? 'pick' : 'none';
    const picked = new Set(role.see === 'all' ? [] : role.see || []);
    const box = h('div', {class: 'seebox'});
    const msg = errLine();
    const draw = () => {
      const opt = (k, t) => h('label', {class: 'chk'}, h('input', {type: 'radio', name: 'see', checked: mode === k, onchange: () => { mode = k; draw(); }}), t);
      box.replaceChildren(
        h('div', {class: 'lab', style: {fontSize: '12.5px', color: 'var(--muted)', fontWeight: 500, margin: '16px 0 4px'}}, 'Кто видит эту роль'),
        h('div', {class: 'hint', style: {marginBottom: '8px'}}, 'Роли выше видят её всегда. Нижним она и её учётки не видны, пока вы не разрешите.'),
        opt('none', 'Никто из нижних ролей'), opt('all', 'Все нижние роли'), opt('pick', 'Только выбранные роли'),
        mode === 'pick' ? h('div', {class: 'incl', style: {margin: '4px 0 0 26px'}}, role.audience.map(n => {
          const cb = h('input', {type: 'checkbox', checked: picked.has(n), onchange: () => { cb.checked ? picked.add(n) : picked.delete(n); }});
          return h('label', {class: 'chk'}, cb, n);
        })) : null,
        h('div', {style: {marginTop: '10px'}}, h('button', {class: 'btn', onclick: async () => {
          const r = await act('set_role_see', role.name, mode === 'all' ? 'all' : mode === 'pick' ? [...picked] : []);
          if (!r.ok) { msg.textContent = r.error || 'Не удалось сохранить'; return; }
          toast('Видимость сохранена', 'ok'); draw();
        }}, 'Применить видимость')), msg);
    };
    draw();
    return box;
  }
  const R_clean = (n, role) => (role && role.builtin) ? role.name : n.replace(/\s+/g, ' ').trim();

  /* ---------- учётки ---------- */
  function accountsView() {
    const accs = view.accounts;
    const cur = sel && sel.kind === 'account' ? (sel.name === null ? 'new' : accs.find(a => a.name === sel.name)) : null;
    const items = accs.map(a => h('div', {class: 'li' + (cur && cur !== 'new' && cur.name === a.name ? ' on' : ''), tabindex: 0, role: 'button',
      onclick: () => { sel = {kind: 'account', name: a.name}; draw(); },
      onkeydown: e => { if (e.key === 'Enter') { sel = {kind: 'account', name: a.name}; draw(); } }},
      h('i', {class: 'dot', style: {background: a.color}}), h('span', {class: 'nm'}, a.name), h('small', {style: {color: a.color}}, a.role)));
    const add = h('button', {class: 'btn', onclick: () => { sel = {kind: 'account', name: null}; draw(); }}, icon('plus'), 'Новая учётка');
    return h('div', {class: 'split'},
      h('div', {class: 'side'},
        h('div', {class: 'hint', style: {marginBottom: '8px'}}, 'Вход идёт только по паролю, поэтому пароли у всех разные.'),
        h('div', {class: 'lst'}, items.length ? items : h('div', {class: 'hint'}, 'Учёток пока нет.')), add),
      h('div', {class: 'edit'}, cur ? accountEditor(cur === 'new' ? null : cur) : h('div', {class: 'hint'}, 'Выберите учётку слева или создайте новую.')));
  }

  function accountEditor(acc) {
    const isNew = !acc;
    const ro = !isNew && !acc.editable;
    const assignable = view.roles.filter(r => !r.god && r.rank < view.my_rank);
    const name = h('input', {class: 'inp', value: isNew ? '' : acc.name, maxlength: 30, placeholder: 'Например: Иванов', disabled: ro, 'aria-label': 'Имя'});
    const pw = h('input', {class: 'inp', type: 'password', autocomplete: 'off', spellcheck: 'false', disabled: ro,
      value: isNew || ro ? '' : (acc.password || ''), placeholder: isNew ? `Минимум ${view.min_password} символа` : 'Скрыт', 'aria-label': 'Пароль'});
    const eye = h('button', {class: 'btn', type: 'button', title: 'Показать пароль', 'aria-label': 'Показать пароль', disabled: ro, onclick: () => {
      pw.type = pw.type === 'password' ? 'text' : 'password';
    }}, icon('eye'));
    const roleSel = selectOf(assignable.map(r => [r.name, r.name]), isNew ? (assignable.slice(-1)[0] || {}).name : acc.role);
    roleSel.disabled = ro || !assignable.length;
    const err = errLine();
    const foot = h('div', {class: 'foot', style: {marginTop: '12px', paddingTop: 0}});
    if (!ro) {
      foot.append(h('button', {class: 'btn primary', onclick: async () => {
        const r = await act('save_account', isNew ? null : acc.name, name.value, pw.value, roleSel.value);
        if (!r.ok) { err.textContent = r.error || 'Не удалось сохранить'; return; }
        sel = {kind: 'account', name: name.value.replace(/\s+/g, ' ').trim()}; toast('Учётка сохранена', 'ok'); draw();
      }}, 'Сохранить'));
      if (!isNew) {
        const del = h('button', {class: 'btn danger', onclick: async () => {
          if (!del.dataset.armed) { del.dataset.armed = '1'; del.replaceChildren(icon('trash'), 'Точно удалить?'); return; }
          const r = await act('delete_account', acc.name);
          if (!r.ok) { err.textContent = r.error || 'Не удалось удалить'; return; }
          sel = null; toast('Учётка удалена', 'ok'); draw();
        }}, icon('trash'), 'Удалить');
        foot.append(del);
      }
    }
    const why = ro ? (view.account && acc.name.toLowerCase() === view.account.toLowerCase() ? 'Это ваша учётка: менять её может только роль выше.' : 'Роль не ниже вашей — только просмотр.') : null;
    return h('div', {},
      h('div', {class: 'etitle'}, isNew ? 'Новая учётка' : acc.name, why ? h('small', {}, why) : null),
      field('Имя', name),
      field('Пароль', h('div', {style: {display: 'flex', gap: '8px'}}, pw, eye), isNew ? null : 'Оставьте пустым, чтобы не менять. Он записывается в таблицу доступа как есть.'),
      field('Роль', roleSel, assignable.length ? 'Можно назначить только роли ниже вашей.' : 'Нет ролей ниже вашей.'),
      err, foot);
  }

  pane.append(h('h3', {}, 'Доступ'), h('div', {class: 'hint'}, 'Загрузка...'));
  load();
}

/* ---- О программе ---- */
function paneAbout(pane) {
  const vcls = S.versionOk === true ? 'ok-t' : S.versionOk === false ? 'bad-t' : '';
  pane.append(h('h3', {}, 'О программе'),
    h('div', {class: 'kv'},
      h('span', {}, 'Программа'), h('span', {}, 'DushboardXV'),
      h('span', {}, 'Версия'), h('span', {class: vcls}, versionText()),
      h('span', {}, 'Учётная запись'), h('span', {class: S.isGod ? 'gold' : ''}, S.account || S.roleTitle),
      h('span', {}, 'Роль'), h('span', {class: S.isGod ? 'gold' : '', style: S.isGod || !S.roleColor ? {} : {color: S.roleColor}}, S.roleTitle),
      h('span', {}, 'Разработчик'), h('span', {}, 'Хлебусенко Владимир Александрович')),
    h('div', {}, h('button', {class: 'btn', id: 'btn-logout', onclick: logout}, 'Сменить учётную запись')));
}

async function logout() {
  await flushSave();
  await bridge.call('logout');
  stopAutoRefresh();
  stopRotate(); S.kiosk = false;
  Object.assign(S, {role: null, roleTitle: '', roleColor: '', account: '', isGod: false, perms: [], cfg: null, personal: null, tabId: null, sectionId: null, edit: false, data: {}, cats: {}});
  closeOverlay();
  applyTheme({mode: 'dark', palette: {}, image: null});
  document.documentElement.style.setProperty('--fg', '1');
  await bridge.call('window_mode', 'login');
  screenLogin();
}
