/* ===== Окно выбора ячеек мышью: весь лист без лимитов, автопрокрутка, Shift / Ctrl ===== */
const PK = {CW: 96, RH: 24, HW: 52, HH: 28, CHUNK: 200, MINCOLS: 26};

function pkColName(i) {
  let s = '', n = i + 1;
  while (n) { const r = (n - 1) % 26; s = String.fromCharCode(65 + r) + s; n = Math.floor((n - 1) / 26); }
  return s;
}
function pkColIdx(s) { let n = 0; for (const ch of s.toUpperCase()) n = n * 26 + ch.charCodeAt(0) - 64; return n - 1; }

/* «B5, D5:D20, C1:C, 7:7» → список областей {kind, r1,c1,r2,c2}; r2 = null — до конца столбца */
function pkParse(text) {
  const out = [];
  for (const raw of String(text || '').split(/[,;]+/)) {
    const t = raw.replace(/\s+/g, '').replace(/\$/g, '');
    if (!t) continue;
    let m;
    if ((m = /^(\d+):(\d+)$/.exec(t))) {
      const a = +m[1] - 1, b = +m[2] - 1;
      out.push({kind: 'row', r1: Math.min(a, b), r2: Math.max(a, b), c1: 0, c2: 0});
    } else if ((m = /^([A-Za-z]{1,3})(\d+)$/.exec(t))) {
      const c = pkColIdx(m[1]), r = +m[2] - 1;
      out.push({kind: 'cell', r1: r, c1: c, r2: r, c2: c});
    } else if ((m = /^([A-Za-z]{1,3})(\d*):([A-Za-z]{1,3})(\d*)$/.exec(t))) {
      const c1 = pkColIdx(m[1]), c2 = pkColIdx(m[3]);
      out.push({kind: 'cell', r1: m[2] ? +m[2] - 1 : 0, c1: Math.min(c1, c2), r2: m[4] ? +m[4] - 1 : null, c2: Math.max(c1, c2)});
    }
  }
  return out;
}

function openSheetPicker(source, sheetName, onPick, opts = {}) {
  const single = !!(opts.single || opts.cell);
  const layer = h('div', {class: 'picker', onmousedown: e => { if (e.target === layer) close(); }});
  const box = h('div', {class: 'pk-box'});
  layer.append(box);
  document.body.append(layer);
  const onKey = e => {
    if (e.key === 'Escape') { e.stopPropagation(); close(); }
    else if (e.key === 'Enter' && onPick && document.activeElement === document.body && !ok.disabled) { e.stopPropagation(); accept(); }
  };
  document.addEventListener('keydown', onKey, true);
  function close() {
    document.removeEventListener('keydown', onKey, true);
    window.removeEventListener('mouseup', onUp, true);
    window.removeEventListener('mousemove', onMove, true);
    cancelAnimationFrame(raf);
    layer.remove();
  }

  /* ----- состояние ----- */
  let sheet = sheetName || null, sheetsList = [], rowsTotal = 0, colsTotal = 0;
  const chunks = new Map();            // номер порции → массив строк
  const pending = new Set();
  let ranges = [], anchor = null, tillEnd = false;
  let drag = null, lastPt = null, raf = 0;
  let hl = (opts.highlight || []).filter(x => x && x.rect);
  let loadErr = '';

  const nCols = () => Math.max(colsTotal + 2, PK.MINCOLS);
  const nRows = () => Math.max(rowsTotal + 20, 60);

  /* ----- разметка ----- */
  const info = h('div', {class: 'hint'});
  const cellv = h('div', {class: 'pk-cellv'}, 'Наведите на ячейку — здесь будет её содержимое');
  const colh = h('div', {class: 'pk-colh'}), rowh = h('div', {class: 'pk-rowh'});
  const view = h('div', {class: 'pk-view'}), spacer = h('div', {class: 'pk-spacer'}, view);
  const scroll = h('div', {class: 'pk-scroll', tabindex: 0}, spacer);
  const wrap = h('div', {class: 'pk-wrap'}, h('div', {class: 'pk-corner'}), colh, rowh, scroll);
  const chips = h('div', {class: 'pk-chips'});
  const sheetSel = h('select', {class: 'inp', style: {maxWidth: '260px'}, 'aria-label': 'Лист'});
  const jump = h('input', {class: 'inp', placeholder: 'Перейти: AB120', style: {width: '130px'}, 'aria-label': 'Перейти к ячейке', spellcheck: 'false'});
  const endChk = h('input', {type: 'checkbox'});
  const ok = h('button', {class: 'btn primary', disabled: true, onclick: () => accept()}, onPick ? 'Выбрать' : 'Готово');

  function accept() { const t = rangeText(); if (onPick && t) onPick(t); close(); }

  /* ----- данные ----- */
  async function ensure(ci) {
    if (chunks.has(ci) || pending.has(ci)) return;
    pending.add(ci);
    const want = sheet;
    const r = await bridge.call('peek_sheet', source, sheet, ci * PK.CHUNK, PK.CHUNK, S.personal.period);
    pending.delete(ci);
    if (!layer.isConnected) return;
    if (r.ok && sheetsList.length && want && r.sheet !== want) return;     // ответ про лист, который уже закрыли
    if (!r.ok) { loadErr = r.error || 'Не удалось прочитать лист'; info.textContent = loadErr; return; }
    if (sheet !== r.sheet || !sheetsList.length) {
      sheet = r.sheet; sheetsList = r.sheets;
      sheetSel.replaceChildren(...r.sheets.map(n => h('option', {value: n}, n)));
      sheetSel.value = sheet;
    }
    rowsTotal = r.rows_total; colsTotal = r.cols_total;
    chunks.set(ci, r.grid);
    info.textContent = `Лист «${sheet}»: строк ${rowsTotal}, столбцов ${colsTotal}. Тяните мышью; Shift — расширить, Ctrl — добавить ещё область.`;
    layout();
    paint();
  }
  const cellText = (r, c) => { const ch = chunks.get(Math.floor(r / PK.CHUNK)); const row = ch && ch[r % PK.CHUNK]; return row && row[c] != null ? row[c] : ''; };

  /* ----- выделение ----- */
  const norm = a => {
    const r2 = a.r2 == null ? Infinity : a.r2;
    return {r1: Math.min(a.r1, r2), r2: Math.max(a.r1, r2), c1: Math.min(a.c1, a.c2), c2: Math.max(a.c1, a.c2)};
  };
  const inRange = (a, r, c) => {
    if (a.kind === 'col') return c >= Math.min(a.c1, a.c2) && c <= Math.max(a.c1, a.c2);
    if (a.kind === 'row') return r >= Math.min(a.r1, a.r2) && r <= Math.max(a.r1, a.r2);
    const n = norm(a);
    return r >= n.r1 && r <= n.r2 && c >= n.c1 && c <= n.c2;
  };
  function textOf(a) {
    if (a.kind === 'row') { const r1 = Math.min(a.r1, a.r2) + 1, r2 = Math.max(a.r1, a.r2) + 1; return `${r1}:${r2}`; }
    if (a.kind === 'col') { const c1 = pkColName(Math.min(a.c1, a.c2)), c2 = pkColName(Math.max(a.c1, a.c2)); return `${c1}1:${c2}`; }
    const n = norm(a), cA = pkColName(n.c1), cB = pkColName(n.c2);
    if (a.r2 == null) return `${cA}${n.r1 + 1}:${cB}`;
    if (n.r1 === n.r2 && n.c1 === n.c2) return `${cA}${n.r1 + 1}`;
    if (tillEnd && n.c1 === n.c2 && !opts.cell) return `${cA}${n.r1 + 1}:${cB}`;
    return `${cA}${n.r1 + 1}:${cB}${n.r2 + 1}`;
  }
  function rangeText() { return ranges.map(textOf).join(', '); }
  function refresh() {
    chips.replaceChildren(...ranges.map((a, k) => h('span', {class: 'chip-s on'}, textOf(a),
      h('button', {type: 'button', title: 'Убрать область', 'aria-label': 'Убрать область', onclick: () => { ranges.splice(k, 1); anchor = null; refresh(); paint(); }}, '×'))),
      ranges.length ? '' : h('span', {class: 'pk-tip'}, single ? 'Выделите ячейку мышью' : 'Выделите ячейки, столбец (за букву) или строку (за номер)'));
    ok.disabled = onPick ? !ranges.length : false;
    paintHeads();
  }

  /* ----- отрисовка ----- */
  function layout() {
    spacer.style.width = nCols() * PK.CW + 'px';
    spacer.style.height = nRows() * PK.RH + 'px';
  }
  function visible() {
    const sx = scroll.scrollLeft, sy = scroll.scrollTop, w = scroll.clientWidth, hgt = scroll.clientHeight;
    return {c0: Math.max(0, Math.floor(sx / PK.CW) - 1), c1: Math.min(nCols() - 1, Math.ceil((sx + w) / PK.CW) + 1),
      r0: Math.max(0, Math.floor(sy / PK.RH) - 2), r1: Math.min(nRows() - 1, Math.ceil((sy + hgt) / PK.RH) + 2)};
  }
  const hlAt = (r, c) => hl.some(x => (!x.sheet || x.sheet === sheet) && c >= x.rect[0] && r >= x.rect[1] && c <= x.rect[2] && r <= x.rect[3]);
  function paint() {
    const v = visible();
    for (let ci = Math.floor(v.r0 / PK.CHUNK); ci <= Math.floor(v.r1 / PK.CHUNK); ci++) if (ci * PK.CHUNK < Math.max(rowsTotal, 1) || !chunks.size) ensure(ci);
    const frag = document.createDocumentFragment();
    for (let r = v.r0; r <= v.r1; r++) {
      for (let c = v.c0; c <= v.c1; c++) {
        const sel = ranges.some(a => inRange(a, r, c));
        const cl = 'pk-c' + (sel ? ' sel' : '') + (hlAt(r, c) ? ' hl' : '');
        const el = h('div', {class: cl, style: {left: c * PK.CW + 'px', top: r * PK.RH + 'px', width: PK.CW + 'px'}}, cellText(r, c));
        frag.append(el);
      }
    }
    view.replaceChildren(frag);
    // шапки следуют за прокруткой
    colh.replaceChildren(...Array.from({length: v.c1 - v.c0 + 1}, (_, i) => headEl('c', v.c0 + i, -scroll.scrollLeft)));
    rowh.replaceChildren(...Array.from({length: v.r1 - v.r0 + 1}, (_, i) => headEl('r', v.r0 + i, -scroll.scrollTop)));
  }
  function headEl(kind, i, off) {
    const on = ranges.some(a => kind === 'c'
      ? a.kind === 'col' && i >= Math.min(a.c1, a.c2) && i <= Math.max(a.c1, a.c2)
      : a.kind === 'row' && i >= Math.min(a.r1, a.r2) && i <= Math.max(a.r1, a.r2));
    if (kind === 'c') return h('div', {class: 'pk-ch' + (on ? ' on' : ''), 'data-hc': i, title: 'Выделить столбец целиком',
      style: {left: i * PK.CW + off + 'px', width: PK.CW + 'px', top: '0', height: PK.HH + 'px'}}, pkColName(i));
    return h('div', {class: 'pk-rh' + (on ? ' on' : ''), 'data-hr': i, title: 'Выделить строку целиком',
      style: {top: i * PK.RH + off + 'px', height: PK.RH + 'px', left: '0', width: PK.HW + 'px'}}, i + 1);
  }
  const paintHeads = () => paint();
  let paintQ = 0;
  const schedulePaint = () => { if (!paintQ) paintQ = requestAnimationFrame(() => { paintQ = 0; paint(); }); };
  scroll.addEventListener('scroll', schedulePaint);

  /* ----- мышь ----- */
  function pointCell(e, mode) {
    const rc = scroll.getBoundingClientRect();
    const x = clamp(e.clientX - rc.left, 0, rc.width) + scroll.scrollLeft, y = clamp(e.clientY - rc.top, 0, rc.height) + scroll.scrollTop;
    return {c: clamp(Math.floor(x / PK.CW), 0, nCols() - 1), r: clamp(Math.floor(y / PK.RH), 0, nRows() - 1)};
  }
  function applyDrag(pt) {
    const a = drag.rangeRef;
    if (drag.mode === 'cell') { a.r2 = pt.r; a.c2 = pt.c; }
    else if (drag.mode === 'col') a.c2 = pt.c;
    else a.r2 = pt.r;
  }
  function startDrag(mode, pt, e) {
    const ext = e.shiftKey && anchor && !single;
    let a;
    if (ext && anchor.kind === mode) {            // Shift: расширить от якоря
      a = ranges[ranges.length - 1] || {...anchor};
      a.kind = mode;
      if (mode === 'cell') { a.r1 = anchor.r1; a.c1 = anchor.c1; a.r2 = pt.r; a.c2 = pt.c; }
      else if (mode === 'col') { a.c1 = anchor.c1; a.c2 = pt.c; }
      else { a.r1 = anchor.r1; a.r2 = pt.r; }
      if (!ranges.includes(a)) ranges.push(a);
    } else {
      a = mode === 'cell' ? {kind: 'cell', r1: pt.r, c1: pt.c, r2: pt.r, c2: pt.c}
        : mode === 'col' ? {kind: 'col', r1: 0, r2: 0, c1: pt.c, c2: pt.c} : {kind: 'row', r1: pt.r, r2: pt.r, c1: 0, c2: 0};
      if ((e.ctrlKey || e.metaKey) && !single) { if (ranges.length >= 20) { toast('Не больше 20 областей', 'err'); return; } ranges.push(a); }
      else ranges = [a];
      anchor = {kind: mode, r1: pt.r, c1: pt.c};
    }
    drag = {mode, rangeRef: a};
    lastPt = {x: e.clientX, y: e.clientY};
    refresh();
    loop();
  }
  scroll.addEventListener('mousedown', e => {
    if (e.button !== 0) return;
    e.preventDefault(); scroll.focus({preventScroll: true});
    const rc = scroll.getBoundingClientRect();
    if (e.clientX > rc.left + scroll.clientWidth || e.clientY > rc.top + scroll.clientHeight) return;     // полосы прокрутки
    startDrag('cell', pointCell(e), e);
  });
  colh.addEventListener('mousedown', e => {
    if (e.button !== 0 || single) return;
    const el = e.target.closest('[data-hc]');
    if (!el) return;
    e.preventDefault();
    startDrag('col', {c: +el.dataset.hc, r: 0}, e);
  });
  rowh.addEventListener('mousedown', e => {
    if (e.button !== 0 || single) return;
    const el = e.target.closest('[data-hr]');
    if (!el) return;
    e.preventDefault();
    startDrag('row', {r: +el.dataset.hr, c: 0}, e);
  });
  function onMove(e) {
    lastPt = {x: e.clientX, y: e.clientY};
    if (!drag && e.target.closest && e.target.closest('.pk-scroll')) {
      const p = pointCell(e);
      cellv.textContent = `${pkColName(p.c)}${p.r + 1}:  ${cellText(p.r, p.c) || '(пусто)'}`;
    }
  }
  function onUp() {
    if (!drag) return;
    drag = null; cancelAnimationFrame(raf);
    refresh();
  }
  window.addEventListener('mousemove', onMove, true);
  window.addEventListener('mouseup', onUp, true);

  /* автопрокрутка, пока кнопка зажата у края окна (или за его пределами) */
  function loop() {
    cancelAnimationFrame(raf);
    const step = () => {
      if (!drag || !lastPt) return;
      const rc = scroll.getBoundingClientRect();
      const ex = rc.left + scroll.clientWidth, ey = rc.top + scroll.clientHeight, ZONE = 44;
      const speed = d => Math.min(60, 4 + Math.pow(Math.min(d, 200) / 6, 1.35));
      let dx = 0, dy = 0;
      if (drag.mode !== 'row') { if (lastPt.x > ex - ZONE) dx = speed(lastPt.x - (ex - ZONE)); else if (lastPt.x < rc.left + ZONE) dx = -speed(rc.left + ZONE - lastPt.x); }
      if (drag.mode !== 'col') { if (lastPt.y > ey - ZONE) dy = speed(lastPt.y - (ey - ZONE)); else if (lastPt.y < rc.top + ZONE) dy = -speed(rc.top + ZONE - lastPt.y); }
      if (dx || dy) { scroll.scrollLeft += dx; scroll.scrollTop += dy; }
      applyDrag(pointCell({clientX: lastPt.x, clientY: lastPt.y}));
      refresh();
      raf = requestAnimationFrame(step);
    };
    raf = requestAnimationFrame(step);
  }

  /* ----- прочее ----- */
  endChk.addEventListener('change', () => { tillEnd = endChk.checked; refresh(); });
  sheetSel.addEventListener('change', () => { sheet = sheetSel.value; chunks.clear(); pending.clear(); ranges = []; hl = []; rowsTotal = colsTotal = 0; scroll.scrollTo(0, 0); layout(); refresh(); });
  jump.addEventListener('keydown', e => {
    if (e.key !== 'Enter') return;
    e.stopPropagation();
    const m = /^\s*\$?([A-Za-z]{1,3})\$?(\d+)\s*$/.exec(jump.value);
    if (!m) { toast('Адрес вида AB120', 'err'); return; }
    const c = pkColIdx(m[1]), r = +m[2] - 1;
    scroll.scrollTo(Math.max(0, c * PK.CW - 120), Math.max(0, r * PK.RH - 80));
    ranges = [{kind: 'cell', r1: r, c1: c, r2: r, c2: c}]; anchor = {kind: 'cell', r1: r, c1: c};
    refresh();
  });

  box.append(
    h('div', {class: 'pk-head'}, h('h3', {}, onPick ? (opts.title || 'Выберите ячейки на листе') : 'Просмотр листа'), sheetSel, jump,
      h('button', {class: 'btn', title: 'Закрыть', 'aria-label': 'Закрыть', onclick: close}, icon('close'))),
    info, wrap, cellv,
    h('div', {class: 'pk-foot'}, chips, onPick && !single ? h('label', {class: 'chk'}, endChk, 'До конца столбца') : null,
      h('button', {class: 'btn', onclick: close}, 'Отмена'), onPick ? ok : null));

  if (opts.initial) {
    ranges = pkParse(opts.initial).slice(0, single ? 1 : 20);
    if (ranges.length) {
      const a = ranges[0];
      anchor = {kind: a.kind, r1: a.r1, c1: a.c1};
      tillEnd = !single && ranges.some(x => x.kind === 'cell' && x.r2 == null);
      endChk.checked = tillEnd;
    }
  }
  layout(); refresh();
  ensure(0).then(() => {
    if (ranges.length) {
      const a = norm(ranges[0]);
      scroll.scrollTo(Math.max(0, a.c1 * PK.CW - 120), Math.max(0, a.r1 * PK.RH - 80));
      schedulePaint();
    } else if (hl.length) {
      const x = hl.find(z => !z.sheet || z.sheet === sheet);
      if (x) { scroll.scrollTo(Math.max(0, x.rect[0] * PK.CW - 120), Math.max(0, x.rect[1] * PK.RH - 80)); schedulePaint(); }
    }
  });
  return {close, setHighlight: list => { hl = (list || []).filter(x => x && x.rect); paint(); }};
}
