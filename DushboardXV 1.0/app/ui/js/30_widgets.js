/* ===== Виджеты: каждый тип рисует содержимое своей карточки =====
   render(w, data, ctx) -> массив узлов. w: настройки виджета, data: данные от Python,
   ctx: {cats: [...]|null, setCats(list), repaint()} */
const WIDGETS = {};

const accentOf = (w, fb) => (w.style && w.style.accent) || fb;
const cvar = a => `var(--${a})`;
/* Свой цвет виджета: один цвет или градиент из двух, заданных ползунками RGB */
function wfill(w, fb) {
  const s = w.style || {};
  if (s.c1 && s.c2 && s.grad) return `linear-gradient(${s.angle == null ? 90 : s.angle}deg, ${s.c1}, ${s.c2})`;
  if (s.c1) return s.c1;
  return cvar(accentOf(w, fb));
}
const wplain = (w, fb) => (w.style && w.style.c1) || cvar(accentOf(w, fb));
const head = (w, right) => h('div', {class: 'ch'}, h('div', {class: 'ct'}, w.title), right || null);
const othersOf = a => ACCENTS.filter(x => x !== a);
const FSX = w => (((w.style && w.style.fs) || 100) / 100) * ((((S.personal && S.personal.font) || 100)) / 100);
const RULE_VAR = {ok: 'var(--ok)', bad: 'var(--bad)', peach: 'var(--peach)', blue: 'var(--blue)', mint: 'var(--mint)', lav: 'var(--lav)', text: 'var(--text)'};
const RULE_TEST = {gt: (a, b) => a > b, ge: (a, b) => a >= b, lt: (a, b) => a < b, le: (a, b) => a <= b, eq: (a, b) => a === b, ne: (a, b) => a !== b};
/* «Если больше 90 — зелёный»: первое подошедшее правило красит число */
function ruleColor(rules, v) {
  if (v == null || Number.isNaN(v)) return null;
  for (const r of rules || []) if (RULE_TEST[r.op] && RULE_TEST[r.op](v, +r.value)) return RULE_VAR[r.color] || null;
  return null;
}
const hexNow = k => cssColor(k);
function mixHex(a, b, t) {
  const p = x => [1, 3, 5].map(i => parseInt(x.slice(i, i + 2), 16));
  const A = p(a), B = p(b);
  return '#' + A.map((v, i) => Math.round(v + (B[i] - v) * t).toString(16).padStart(2, '0')).join('');
}
/* Цвет по положению на шкале: красный → персиковый → зелёный (или наоборот, если «чем меньше, тем лучше») */
function scaleColor(f, inv) {
  const c = inv ? [hexNow('ok'), hexNow('peach'), hexNow('bad')] : [hexNow('bad'), hexNow('peach'), hexNow('ok')];
  return f < 0.5 ? mixHex(c[0], c[1], f * 2) : mixHex(c[1], c[2], (f - 0.5) * 2);
}
const gradCss = inv => { const c = inv ? ['ok', 'peach', 'bad'] : ['bad', 'peach', 'ok']; return `linear-gradient(90deg, ${c.map(k => hexNow(k)).join(', ')})`; };
const numOr = (v, d) => (v === null || v === undefined || v === '' || Number.isNaN(+v)) ? d : +v;
const grad = a => cvar(a);   /* стиль «Чертёж»: плоские цвета без градиента */

/* ---- Показатель ---- */
WIDGETS.kpi = {
  render(w, d) {
    const a = accentOf(w, 'blue');
    const col = ruleColor((w.params || {}).rules, d.value);
    return [
      h('div', {class: 'k-l'}, h('i', {style: {background: wfill(w, 'blue')}}), w.title),
      d.caption ? h('div', {class: 'k-c'}, d.caption) : null,
      h('div', {class: 'k-n', style: col ? {color: col} : {}}, fmtNum(d.value), d.unit ? h('small', {}, d.unit) : null),
    ];
  },
};

/* ---- Полосы прогресса ---- */
WIDGETS.progress = {
  render(w, d) {
    const a = accentOf(w, 'blue');
    const cols = [a, ...othersOf(a)];
    const rows = d.rows.map((r, i) => {
      const pct = r.total ? Math.round(r.value / r.total * 100) : 0;
      const c = cols[i % cols.length];
      return h('div', {class: 'pr'},
        h('div', {class: 't'}, h('span', {}, `${r.label} · ${fmtNum(r.value)} из ${fmtNum(r.total)}`), h('b', {}, pct + '%')),
        h('div', {class: 'trk'}, h('div', {class: 'fill', style: {width: clamp(pct, 0, 100) + '%', background: i === 0 ? wfill(w, 'blue') : grad(c)}})));
    });
    return [head(w), ...rows];
  },
};

/* ---- Вертикальные цилиндры выполнения плана: шкала 0–100% и стрелка с процентом (эталон) ---- */
WIDGETS.vbar = {
  render(w, d) {
    const a = accentOf(w, 'blue');
    const items = d.rows.map(r => {
      const pct = r.total ? clamp(Math.round(r.value / r.total * 100), 0, 100) : 0;
      const scale = h('div', {class: 'vb-scale'}, h('span', {}, '100%'), h('span', {}, '0%'));
      const col = h('div', {class: 'vb-col'},
        h('div', {class: 'vb-fill', style: {height: pct + '%', background: wfill(w, 'blue')}}),
        h('div', {class: 'vb-arrow', style: {bottom: pct + '%', left: 'calc(100% + 4px)'}},
          h('span', {class: 'ar'}), h('b', {}, pct + '%')));
      return h('div', {class: 'vb-item'},
        r.label ? h('div', {class: 'vb-cap', title: r.label}, r.label) : null,
        h('div', {class: 'vb-body'}, scale, col),
        h('div', {class: 'vb-foot'}, 'План: ', h('b', {}, fmtNum(r.total)), h('br'), 'Факт: ', h('b', {}, fmtNum(r.value))));
    });
    return [head(w), h('div', {class: 'vb'}, items)];
  },
};

/* ---- FPY: доля брака от всего выпуска (First Pass Yield) ---- */
WIDGETS.fpy = {
  render(w, d) {
    const v = d.value;                                  // % брака
    const ok = v == null ? null : clamp(100 - v, 0, 100);
    const total = d.total, defects = d.defects;
    const R = 40, C = 2 * Math.PI * R;
    const share = ok == null ? 0 : ok / 100;
    const ring = h('div', {class: 'ring'});
    ring.innerHTML = `<svg viewBox="0 0 100 100" role="img" aria-label="${esc(w.title)}">
      <circle cx="50" cy="50" r="${R}" fill="none" stroke-width="10" style="stroke:var(--track)"/>
      <circle cx="50" cy="50" r="${R}" fill="none" stroke-width="10" style="stroke:${cvar('ok')}"
        stroke-dasharray="${(C * share).toFixed(2)} ${(C * (1 - share)).toFixed(2)}" stroke-dashoffset="0"
        transform="rotate(-90 50 50)" stroke-linecap="round"/></svg>`;
    ring.append(h('div', {class: 'pc'}, h('b', {style: {fontSize: 'calc(20px*var(--fsn,1))'}}, v == null ? '—' : fmtNum(v) + '%'),
      h('small', {}, 'брак')));
    const col = ruleColor((w.params || {}).rules, v);
    return [head(w, d.caption ? h('div', {class: 'sub'}, d.caption) : null),
      h('div', {class: 'fpy'},
        ring,
        h('div', {class: 'fpy-side'},
          h('div', {class: 'fpy-big', style: col ? {color: col} : {}}, ok == null ? '—' : fmtNum(ok), h('small', {}, '%')),
          h('div', {class: 'sub'}, 'годных с первого предъявления'),
          defects != null && total ? h('div', {class: 'sub', style: {marginTop: '6px'}}, `брак ${fmtNum(defects)} из ${fmtNum(total)} шт.`) : null))];
  },
};

/* ---- Свой виджет: набор блоков, которые собирает пользователь ---- */
WIDGETS.custom = {
  render(w, d) {
    const p = w.params || {};
    const blocks = Array.isArray(p.blocks) ? p.blocks : [];
    const rows = Array.isArray(d.rows) ? d.rows : [];
    const val = d.value;
    const unit = d.unit || p.unit || '';
    const max = numOr(p.max, 100), min = numOr(p.min, 0);
    if (!blocks.length) return [head(w), h('div', {class: 'sub', style: {padding: '12px 0'}}, 'Откройте настройку виджета и добавьте блоки: текст, число, полосу.')];
    const nodes = blocks.map(b => {
      const k = b.kind || 'text';
      const row = b.idx != null && rows[+b.idx] ? rows[+b.idx] : null;
      /* строка данных бывает двух видов: {value,total} или {values:{категория: число}} */
      const rowVal = row ? (row.value != null ? row.value : (row.values ? Object.values(row.values).reduce((s, x) => s + (+x || 0), 0) : 0)) : null;
      const rowTotal = row && row.total ? row.total : null;
      const v = rowVal != null ? rowVal : val;
      const total = rowTotal != null ? rowTotal : (Array.isArray(d.categories) && d.max ? d.max : max);
      const col = b.color && b.color.startsWith('#') ? b.color : wfill(w, 'blue');
      const label = b.label || (row && row.label) || '';
      if (k === 'text') return h('div', {class: 'cust-blk t'}, b.text || label || w.title);
      if (k === 'value') return h('div', {class: 'cust-blk v'},
        label ? h('div', {class: 'cl'}, label) : null,
        h('div', {class: 'cv', style: {color: col}}, v == null ? '—' : fmtNum(v), (b.unit || unit) ? h('small', {}, b.unit || unit) : null));
      if (k === 'bar') {
        const pct = total ? clamp(v / total * 100, 0, 100) : 0;
        return h('div', {class: 'cust-blk'},
          h('div', {class: 'cl'}, label, ' ', h('b', {style: {color: 'var(--text)'}}, pct.toFixed(0) + '%')),
          h('div', {class: 'cust-bar'}, h('i', {style: {width: pct + '%', background: col}})));
      }
      if (k === 'ring') {
        const pct = total ? clamp(v / total * 100, 0, 100) : clamp((v - min) / ((max - min) || 1) * 100, 0, 100);
        const C = 2 * Math.PI * 34;
        const box = h('div', {class: 'ring', style: {height: '104px', position: 'relative'}});
        box.innerHTML = `<svg viewBox="0 0 100 100"><circle cx="50" cy="50" r="34" fill="none" stroke-width="9" style="stroke:var(--track)"/>
          <circle cx="50" cy="50" r="34" fill="none" stroke-width="9" style="stroke:${col}" stroke-linecap="round"
            stroke-dasharray="${(C * pct / 100).toFixed(1)} ${C.toFixed(1)}" transform="rotate(-90 50 50)"/></svg>`;
        box.append(h('div', {class: 'pc', style: {position: 'absolute', inset: 0, display: 'flex', alignItems: 'center', justifyContent: 'center', fontWeight: 700}}, pct.toFixed(0) + '%'));
        return h('div', {class: 'cust-blk', style: {alignItems: 'center'}}, label ? h('div', {class: 'cl'}, label) : null, box);
      }
      return h('div', {class: 'cust-blk'}, label ? h('div', {class: 'cl'}, label) : null,
        h('div', {style: {fontSize: 'calc(15px*var(--fs,1))'}}, b.text || ''));
    });
    return [head(w, d.caption ? h('div', {class: 'sub'}, d.caption) : null), h('div', {class: 'cust'}, nodes)];
  },
};

/* ---- Горизонтальные полосы: собрано и красный остаток до нормы ---- */
WIDGETS.hbars = {
  render(w, d) {
    const rows = d.rows || [];
    const unit = d.unit ? ' ' + d.unit : '';
    if (!rows.length) return [head(w), h('div', {class: 'sub', style: {padding: '12px 0'}}, 'Нет данных за выбранный период')];
    const sum = rows.reduce((s, r) => s + (r.value || 0), 0);
    const items = rows.map(r => {
      const v = r.value || 0;
      const has = r.total != null && r.total > 0;
      const pct = has ? clamp(v / r.total * 100, 0, 100) : 100;
      return h('div', {class: 'hb', title: has ? `${fmtNum(v)} из ${fmtNum(r.total)}` : fmtNum(v)},
        h('div', {class: 'lb'}, r.label),
        h('div', {class: 'trk'},
          h('div', {class: 'fill', style: {width: pct + '%', background: wfill(w, 'blue')}}),
          has && pct < 100 ? h('div', {class: 'rest', style: {width: (100 - pct) + '%'}}) : null),
        h('div', {class: 'tt'}, fmtNum(v) + unit, has ? h('small', {}, ' / ' + fmtNum(r.total)) : null));
    });
    return [head(w, h('div', {class: 'sub'}, `всего ${fmtNum(sum)}${unit}`)), h('div', {class: 'hbs'}, items)];
  },
};

/* ---- Эффективность: крупное число, процент и мини-гистограмма ---- */
WIDGETS.eff = {
  render(w, d) {
    const rows = Array.isArray(d.rows) ? d.rows : [];
    const sumOf = k => rows.reduce((s, r) => s + (r[k] || 0), 0);
    const hasTotal = d.total != null || (rows.length > 0 && rows.every(r => r.total != null));
    const value = d.value != null ? d.value : sumOf('value');
    const total = d.total != null ? d.total : (hasTotal ? sumOf('total') : null);
    const pct = d.pct != null ? d.pct : (total ? Math.round(value / total * 1000) / 10 : null);
    const unit = d.unit || '';
    const col = ruleColor((w.params || {}).rules, pct);
    const max = Math.max(...rows.map(r => r.value || 0), 1);
    const bars = rows.slice(0, 8).map(r => h('div', {class: 'eff-row', title: `${r.label}: ${fmtNum(r.value)}`},
      h('div', {class: 'lb'}, r.label),
      h('div', {class: 'trk'}, h('div', {class: 'fill', style: {width: clamp((r.value || 0) / max * 100, 0, 100) + '%', background: wfill(w, 'blue')}}))));
    return [head(w),
      h('div', {class: 'eff'},
        h('div', {class: 'eff-main'},
          h('div', {class: 'eff-big', style: col ? {color: col} : {}}, fmtNum(value), unit ? h('small', {}, unit) : null),
          total != null ? h('div', {class: 'eff-sub'}, `из ${fmtNum(total)}${unit ? ' ' + unit : ''}`) : null,
          pct != null ? h('div', {class: 'eff-pct'}, h('b', {style: col ? {color: col} : {}}, fmtNum(pct) + '%'), ' плана') : null),
        bars.length ? h('div', {class: 'eff-mini'}, bars) : null)];
  },
};

/* ---- Этапы сборки ---- */
WIDGETS.stages = {
  render(w, d) {
    const n = d.stages.length;
    const total = d.total != null ? d.total : d.stages.reduce((s, x) => s + x.count, 0);
    const max = Math.max(...d.stages.map(s => s.count), 1) * 1.1;
    const a = accentOf(w, 'blue'), b = a === 'mint' ? 'blue' : 'mint';
    const rows = d.stages.map((s, i) => {
      const p = n > 1 ? Math.round(i / (n - 1) * 100) : 0;
      const color = i === 0 && (w.style || {}).c1 ? wfill(w, 'blue') : `color-mix(in srgb, ${cvar(a)} ${100 - p}%, ${cvar(b)} ${p}%)`;
      return h('div', {class: 'st'},
        h('div', {class: 'd', style: {background: color}}),
        h('div', {class: 'nm', title: s.name}, s.name),
        h('div', {class: 'trk', style: {height: '10px'}}, h('div', {class: 'fill', style: {width: (s.count / max * 100) + '%', background: color}})),
        h('div', {class: 'v'}, fmtNum(s.count)));
    });
    return [head(w, h('div', {class: 'sub'}, `всего ${fmtNum(total)} шт.`)), h('div', {class: 'stages'}, rows)];
  },
};

/* ---- График-линия ---- */
let _gid = 0;
function niceScale(max) {
  const raw = max / 4;
  const mag = Math.pow(10, Math.floor(Math.log10(raw)));
  const norm = raw / mag;
  const step = (norm <= 1 ? 1 : norm <= 2 ? 2 : norm <= 2.5 ? 2.5 : norm <= 5 ? 5 : 10) * mag;
  return {step, max: Math.ceil(max / step - 1e-9) * step};
}

/* Плавная кривая через точки (Catmull-Rom → кубические Безье) */
function smoothPath(pts) {
  if (pts.length < 3) return pts.map((p, i) => (i ? 'L' : 'M') + p[0].toFixed(1) + ',' + p[1].toFixed(1)).join(' ');
  let d = `M${pts[0][0].toFixed(1)},${pts[0][1].toFixed(1)}`;
  for (let i = 0; i < pts.length - 1; i++) {
    const p0 = pts[Math.max(0, i - 1)], p1 = pts[i], p2 = pts[i + 1], p3 = pts[Math.min(pts.length - 1, i + 2)];
    const c1x = p1[0] + (p2[0] - p0[0]) / 6, c1y = p1[1] + (p2[1] - p0[1]) / 6;
    const c2x = p2[0] - (p3[0] - p1[0]) / 6, c2y = p2[1] - (p3[1] - p1[1]) / 6;
    d += ` C${c1x.toFixed(1)},${c1y.toFixed(1)} ${c2x.toFixed(1)},${c2y.toFixed(1)} ${p2[0].toFixed(1)},${p2[1].toFixed(1)}`;
  }
  return d;
}

function drawLine(box, d, fv = 1) {
  const W = box.clientWidth, H = box.clientHeight;
  if (W < 80 || H < 60) return;
  const yTitle = d.unit ? d.unit + (d.unit.includes(',') || d.unit.length < 4 ? '' : '') : '';
  const L = Math.round((yTitle ? 58 : 44) * fv), R = 16, T = 12, B = Math.round(30 * fv), pw = W - L - R, ph = H - T - B, n = d.labels.length;
  const all = d.series.flatMap(s => s.values.filter(v => v != null));
  const {step, max: ym} = niceScale(Math.max(...all, 1));
  const X = i => L + (i + 0.5) * pw / n, Y = v => T + ph * (1 - v / ym);
  const gid = 'g' + (++_gid);
  let s = `<svg width="${W}" height="${H}" viewBox="0 0 ${W} ${H}" style="font-family:inherit;font-size:${(12 * fv).toFixed(1)}px">`;
  s += '<defs>' + d.series.map((sr, k) => sr.area
    ? `<linearGradient id="${gid}_${k}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" style="stop-color:${cvar(sr.color || 'mint')};stop-opacity:.28"/><stop offset="1" style="stop-color:${cvar(sr.color || 'mint')};stop-opacity:0"/></linearGradient>` : '').join('') + '</defs>';
  for (let v = 0; v <= ym + 1e-9; v += step) {
    s += `<line x1="${L}" x2="${W - R}" y1="${Y(v).toFixed(1)}" y2="${Y(v).toFixed(1)}" style="stroke:var(--line)" stroke-width="${v === 0 ? 1.4 : 1}" ${v === 0 ? '' : 'stroke-dasharray="2 5"'}/>`;
    s += `<text x="${L - 10}" y="${(Y(v) + 4).toFixed(1)}" text-anchor="end" style="fill:var(--faint)">${fmtNum(v)}</text>`;
  }
  s += `<line x1="${L}" x2="${L}" y1="${T}" y2="${Y(0).toFixed(1)}" style="stroke:var(--line);stroke-width:1.4"/>`;
  if (yTitle) s += `<text x="${14 * fv}" y="${(T + ph / 2).toFixed(1)}" text-anchor="middle" transform="rotate(-90 ${14 * fv} ${(T + ph / 2).toFixed(1)})" style="fill:var(--muted);font-size:${(12.5 * fv).toFixed(1)}px">${esc(yTitle)}</text>`;
  const skip = Math.max(1, Math.ceil((d.labels.some(x => String(x).length > 7) ? 100 : 64) * fv * n / pw));
  d.labels.forEach((lb, i) => {
    if (i % skip === 0) s += `<text x="${X(i).toFixed(1)}" y="${H - 6 * fv}" text-anchor="middle" style="fill:var(--muted)">${esc(lb)}</text>`;
  });
  s += `<line id="${gid}_v" y1="${T}" y2="${Y(0).toFixed(1)}" style="stroke:var(--line);stroke-width:1.5;stroke-dasharray:3 4" visibility="hidden"/>`;
  d.series.forEach((sr, k) => {
    const col = cvar(sr.color || (k ? 'mint' : 'blue'));
    const segs = [];
    let cur = [];
    sr.values.forEach((v, i) => { if (v == null) { if (cur.length) segs.push(cur); cur = []; } else cur.push([i, v]); });
    if (cur.length) segs.push(cur);
    segs.forEach(seg => {
      const xy = seg.map(([i, v]) => [X(i), Y(v)]);
      const path = smoothPath(xy);
      if (sr.area && seg.length > 1) {
        s += `<path d="${path} L${xy[xy.length - 1][0].toFixed(1)},${Y(0).toFixed(1)} L${xy[0][0].toFixed(1)},${Y(0).toFixed(1)} Z" fill="url(#${gid}_${k})"/>`;
      }
      s += `<path d="${path}" fill="none" style="stroke:${col}" stroke-width="${sr.dashed ? 2 : 3.2}" ${sr.dashed ? 'stroke-dasharray="7 8"' : ''} stroke-linecap="round" stroke-linejoin="round"/>`;
      /* точки только на концах линии, как в эталоне */
      [0, seg.length - 1].forEach(j => {
        const [i, v] = seg[j];
        const gold = sr.dashed && j === seg.length - 1;
        s += `<circle cx="${X(i).toFixed(1)}" cy="${Y(v).toFixed(1)}" r="${sr.dashed ? 3.6 : 4.6}" style="fill:${gold ? 'var(--gold)' : col}"/>`;
      });
    });
  });
  s += '</svg>';
  box.innerHTML = s;
  const tip = h('div', {class: 'tip', style: {display: 'none'}});
  box.append(tip);
  const vline = box.querySelector(`#${gid}_v`);
  const unit = d.unit ? ' ' + d.unit : '';
  box.onmousemove = e => {
    const x = e.clientX - box.getBoundingClientRect().left;
    const i = clamp(Math.round((x - L) / (pw / n) - 0.5), 0, n - 1);
    vline.setAttribute('x1', X(i)); vline.setAttribute('x2', X(i)); vline.setAttribute('visibility', 'visible');
    tip.replaceChildren(h('div', {class: 'th'}, d.labels[i]),
      ...d.series.filter(sr => sr.values[i] != null).map((sr, k) =>
        h('div', {}, h('i', {style: {background: cvar(sr.color || (k ? 'mint' : 'blue'))}}), `${sr.name.split(',')[0]} `, h('b', {}, fmtNum(sr.values[i]) + unit))));
    tip.style.display = 'block';
    const tw = tip.offsetWidth;
    tip.style.left = (X(i) + 16 + tw > W ? X(i) - tw - 16 : X(i) + 16) + 'px';
    tip.style.top = (T + 14) + 'px';
  };
  box.onmouseleave = () => { tip.style.display = 'none'; vline.setAttribute('visibility', 'hidden'); };
}

WIDGETS.line = {
  render(w, d) {
    const legend = h('div', {class: 'leg'}, d.series.map((s, k) => h('span', {},
      h('i', {style: s.dashed ? {width: '16px', borderTop: `2px dashed ${cvar(s.color || 'blue')}`} : {width: '16px', height: '3px', borderRadius: '2px', background: cvar(s.color || (k ? 'mint' : 'blue'))}}),
      s.name)));
    const box = h('div', {class: 'chartbox'});
    new ResizeObserver(() => drawLine(box, d, FSX(w))).observe(box);
    return [head(w, d.series.length > 1 ? legend : null), box];
  },
};

/* ---- Столбцы по категориям (составные) ---- */
WIDGETS.bars = {
  render(w, d, ctx) {
    const all = d.categories;
    const wanted = ctx.cats || (w.params && w.params.categories) || all;
    const active = all.filter(c => wanted.includes(c));
    const colorOf = i => all.length === 1 ? wfill(w, CAT_COLORS[0]) : cvar(CAT_COLORS[i % CAT_COLORS.length]);
    const chips = all.length > 1 ? h('div', {class: 'chips'}, all.map((c, i) => {
      const on = active.includes(c);
      return h('button', {class: 'chip' + (on ? '' : ' off'), title: on ? 'Скрыть' : 'Показать', onclick: () => {
        const next = on ? active.filter(x => x !== c) : all.filter(x => active.includes(x) || x === c);
        ctx.setCats(next);
      }}, h('i', {style: {background: colorOf(i)}}), c);
    })) : null;
    const totals = d.rows.map(r => active.reduce((s, c) => s + (r.values[c] || 0), 0));
    const max = d.max || Math.max(...totals, 1) * 1.2;
    const unit = d.unit || '';
    const rows = d.rows.map((r, k) => {
      const segs = all.map((c, i) => active.includes(c) && (r.values[c] || 0) > 0
        ? h('div', {style: {width: (r.values[c] / totals[k] * 100) + '%', background: colorOf(i)}}) : null);
      return h('div', {class: 'row'}, h('div', {class: 'lb', title: r.label}, r.label),
        h('div', {class: 'tk'}, h('div', {class: 'in', style: {width: Math.min(100, totals[k] / max * 100) + '%'}}, segs)),
        h('div', {class: 'tt'}, fmtNum(totals[k]) + unit));
    });
    return [head(w, chips), h('div', {class: 'rows'}, rows)];
  },
};

/* ---- Круговая диаграмма (кольцо) ---- */
const pieColor = i => i < PIE_COLORS.length ? cvar(PIE_COLORS[i]) : `color-mix(in srgb, ${cvar(PIE_COLORS[i % PIE_COLORS.length])} ${i < 2 * PIE_COLORS.length ? 55 : 30}%, var(--text))`;
WIDGETS.pie = {
  render(w, d) {
    const sl = (d.slices || []).filter(x => x.value > 0);
    const total = sl.reduce((a, x) => a + x.value, 0);
    if (!total) return [head(w), h('div', {class: 'sub', style: {padding: '20px 0'}}, 'Нет данных за выбранный период')];
    const unit = d.unit ? ' ' + d.unit : '';
    const pct = v => (v / total * 100).toFixed(v / total < 0.1 ? 1 : 0).replace('.', ',') + '%';
    const R = 40, C = 2 * Math.PI * R, GAP = sl.length > 1 ? 0.8 : 0;
    let at = 0;
    const arcs = sl.map((x, i) => {
      const len = Math.max(0.01, x.value / total * C - GAP), off = -at;
      at += x.value / total * C;
      return `<circle class="sl" data-i="${i}" cx="50" cy="50" r="${R}" fill="none" stroke-width="15" style="stroke:${pieColor(i)}"
        stroke-dasharray="${len.toFixed(2)} ${(C - len).toFixed(2)}" stroke-dashoffset="${off.toFixed(2)}" transform="rotate(-90 50 50)"/>`;
    }).join('');
    const ring = h('div', {class: 'ring'});
    ring.innerHTML = `<svg viewBox="0 0 100 100" role="img" aria-label="${esc(w.title)}">${arcs}</svg>`;
    const cb = h('b', {}, fmtNum(total)), cs = h('small', {}, d.unit || 'всего');
    const center = h('div', {class: 'pc'}, cb, cs);
    ring.append(center);
    const rows = sl.map((x, i) => h('div', {class: 'pl', 'data-i': i, title: x.label},
      h('i', {style: {background: pieColor(i)}}), h('span', {class: 'nm'}, x.label), h('b', {}, fmtNum(x.value) + unit), h('small', {}, pct(x.value))));
    const legend = h('div', {class: 'plist'}, rows);
    const show = i => {
      ring.querySelectorAll('.sl').forEach(c => c.classList.toggle('dim', i !== null && +c.dataset.i !== i));
      rows.forEach((r, k) => r.classList.toggle('dim', i !== null && k !== i));
      if (i === null) { cb.textContent = fmtNum(total); cs.textContent = d.unit || 'всего'; }
      else { cb.textContent = pct(sl[i].value); cs.textContent = sl[i].label; }
    };
    [...ring.querySelectorAll('.sl'), ...rows].forEach(el => {
      el.addEventListener('mouseenter', () => show(+el.dataset.i));
      el.addEventListener('mouseleave', () => show(null));
    });
    return [head(w), h('div', {class: 'pie'}, ring, legend)];
  },
};

/* ---- Таблица: поиск и фильтры прямо на виджете (колонки для фильтров задаёт админ в показателе) ---- */
WIDGETS.table = {
  render(w, d, ctx) {
    const st = ctx.cats && !Array.isArray(ctx.cats) ? ctx.cats : {q: '', f: {}};
    ctx.keep(st);
    const filters = d.filters || [];
    const tbody = h('tbody', {});
    const count = h('div', {class: 'sub'});
    function fill() {
      const q = st.q.trim().toLowerCase();
      const rows = d.rows.filter(r => Object.entries(st.f).every(([c, v]) => !v || String(r[+c]).trim() === v)
        && (!q || r.some(x => String(x).toLowerCase().includes(q))));
      tbody.replaceChildren(...(rows.length ? rows.map(r => h('tr', {}, r.map(c => h('td', {title: c}, c))))
        : [h('tr', {}, h('td', {colspan: d.columns.length, class: 'none'}, 'Ничего не найдено'))]));
      count.textContent = rows.length === d.rows.length ? `${d.rows.length} строк` : `${rows.length} из ${d.rows.length}`;
    }
    const search = h('input', {class: 'inp sm', type: 'search', placeholder: 'Поиск', value: st.q, 'aria-label': 'Поиск по таблице'});
    search.addEventListener('input', () => { st.q = search.value; fill(); });
    const sels = filters.map(f => {
      const sel = h('select', {class: 'inp sm', 'aria-label': 'Фильтр: ' + f.name},
        h('option', {value: ''}, 'Все: ' + f.name), f.values.map(v => h('option', {value: v}, v)));
      sel.value = st.f[f.col] || '';
      sel.addEventListener('change', () => { st.f[f.col] = sel.value; fill(); });
      return sel;
    });
    fill();
    return [head(w, count), h('div', {class: 'tbar'}, search, sels),
      h('div', {class: 'tbl-wrap'}, h('table', {class: 'tbl'},
        h('thead', {}, h('tr', {}, d.columns.map(c => h('th', {}, c)))), tbody))];
  },
};

/* ---- Столбчатая диаграмма (вертикальные столбцы) ---- */
function drawColumns(box, d, o) {
  const W = box.clientWidth, H = box.clientHeight, fv = o.fv;
  if (W < 120 || H < 80) return;
  const rows = d.rows, n = rows.length, act = o.active;
  if (!n || !act.length) { box.innerHTML = ''; return; }
  const L = Math.round(44 * fv), R = 10, T = Math.round(22 * fv), B = Math.round(34 * fv), pw = W - L - R, ph = H - T - B;
  const totals = rows.map(r => act.reduce((s, c) => s + (r.values[c] || 0), 0));
  const top = o.stacked ? Math.max(...totals, 1) : Math.max(...rows.flatMap(r => act.map(c => r.values[c] || 0)), 1);
  const {step, max: ym} = d.max ? {step: d.max / 4, max: d.max} : niceScale(top);
  const gw = pw / n, k = o.stacked ? 1 : act.length;
  const bw = Math.max(3, Math.min(54, gw * 0.72 / k)), Y = v => T + ph * (1 - Math.min(v, ym) / ym);
  let s = `<svg width="${W}" height="${H}" viewBox="0 0 ${W} ${H}" style="font-family:inherit;font-size:${(12 * fv).toFixed(1)}px">`;
  for (let v = 0; v <= ym + 1e-9; v += step) {
    s += `<line x1="${L}" x2="${W - R}" y1="${Y(v).toFixed(1)}" y2="${Y(v).toFixed(1)}" style="stroke:var(--line)" stroke-width="${v === 0 ? 1.4 : 1}" ${v === 0 ? '' : 'stroke-dasharray="2 5"'}/>`;
    s += `<text x="${L - 8}" y="${(Y(v) + 4).toFixed(1)}" text-anchor="end" style="fill:var(--faint)">${fmtNum(v)}</text>`;
  }
  s += `<line x1="${L}" x2="${L}" y1="${T}" y2="${Y(0).toFixed(1)}" style="stroke:var(--line);stroke-width:1.4"/>`;
  const maxCh = Math.max(3, Math.floor(gw / (6.4 * fv)));
  rows.forEach((r, i) => {
    const gx = L + i * gw + gw / 2;
    const lb = String(r.label), short = lb.length > maxCh ? lb.slice(0, Math.max(1, maxCh - 1)) + '…' : lb;
    if (gw > 26 * fv || i % Math.ceil(26 * fv / gw) === 0) s += `<text x="${gx.toFixed(1)}" y="${H - 10 * fv}" text-anchor="middle" style="fill:var(--muted)">${esc(short)}</text>`;
    if (o.stacked) {
      let acc = 0;
      act.forEach(c => {
        const v = r.values[c] || 0;
        if (v <= 0) return;
        const y1 = Y(acc + v), y0 = Y(acc);
        s += `<rect class="col" data-i="${i}" x="${(gx - bw / 2).toFixed(1)}" y="${y1.toFixed(1)}" width="${bw.toFixed(1)}" height="${Math.max(1, y0 - y1).toFixed(1)}" rx="1.5" style="fill:${o.colorOf(c)}"/>`;
        acc += v;
      });
      if (bw >= 20 * fv && totals[i] > 0) s += `<text x="${gx.toFixed(1)}" y="${(Y(totals[i]) - 6).toFixed(1)}" text-anchor="middle" style="fill:var(--text);font-weight:600">${fmtNum(totals[i])}</text>`;
    } else {
      act.forEach((c, j) => {
        const v = r.values[c] || 0, x = gx - (bw * k) / 2 + j * bw;
        const y1 = Y(v);
        s += `<rect class="col" data-i="${i}" x="${(x + 1).toFixed(1)}" y="${y1.toFixed(1)}" width="${Math.max(2, bw - 2).toFixed(1)}" height="${Math.max(v > 0 ? 1 : 0, Y(0) - y1).toFixed(1)}" rx="1.5" style="fill:${o.colorOf(c)}"/>`;
        if (bw >= 22 * fv && v > 0) s += `<text x="${(x + bw / 2).toFixed(1)}" y="${(y1 - 6).toFixed(1)}" text-anchor="middle" style="fill:var(--text);font-weight:600">${fmtNum(v)}</text>`;
      });
    }
  });
  /* пунктир среднего уровня — как линия порога на эталоне */
  const avg = totals.reduce((a, b) => a + b, 0) / n;
  if (avg > 0 && n > 1) {
    s += `<line x1="${L}" x2="${W - R}" y1="${Y(Math.min(avg, ym)).toFixed(1)}" y2="${Y(Math.min(avg, ym)).toFixed(1)}" style="stroke:var(--muted)" stroke-width="1.3" stroke-dasharray="6 5"/>`;
    s += `<text x="${W - R}" y="${(Y(Math.min(avg, ym)) - 5).toFixed(1)}" text-anchor="end" style="fill:var(--muted);font-size:${(10.5 * fv).toFixed(1)}px">среднее ${fmtNum(Math.round(avg))}</text>`;
  }
  s += '</svg>';
  box.innerHTML = s;
  const tip = h('div', {class: 'tip', style: {display: 'none'}});
  box.append(tip);
  const unit = d.unit ? ' ' + d.unit : '';
  box.onmousemove = e => {
    const x = e.clientX - box.getBoundingClientRect().left;
    const i = Math.floor((x - L) / gw);
    if (i < 0 || i >= n) { tip.style.display = 'none'; return; }
    box.querySelectorAll('.col').forEach(c => c.classList.toggle('dim', +c.dataset.i !== i));
    tip.replaceChildren(h('div', {class: 'th'}, rows[i].label),
      ...act.map(c => h('div', {}, h('i', {style: {background: o.colorOf(c)}}), `${c} `, h('b', {}, fmtNum(rows[i].values[c] || 0) + unit))));
    tip.style.display = 'block';
    const tw = tip.offsetWidth, cx = L + i * gw + gw / 2;
    tip.style.left = (cx + 18 + tw > W ? cx - tw - 18 : cx + 18) + 'px';
    tip.style.top = (T + 4) + 'px';
  };
  box.onmouseleave = () => { tip.style.display = 'none'; box.querySelectorAll('.col.dim').forEach(c => c.classList.remove('dim')); };
}

WIDGETS.columns = {
  render(w, d, ctx) {
    const all = d.categories;
    const wanted = ctx.cats || (w.params && w.params.categories) || all;
    const active = all.filter(c => wanted.includes(c));
    const colorOf = c => all.length === 1 ? wfill(w, CAT_COLORS[0]) : cvar(CAT_COLORS[all.indexOf(c) % CAT_COLORS.length]);
    const chips = all.length > 1 ? h('div', {class: 'chips'}, all.map(c => {
      const on = active.includes(c);
      return h('button', {class: 'chip' + (on ? '' : ' off'), title: on ? 'Скрыть' : 'Показать', onclick: () => {
        ctx.setCats(on ? active.filter(x => x !== c) : all.filter(x => active.includes(x) || x === c));
      }}, h('i', {style: {background: colorOf(c)}}), c);
    })) : null;
    const box = h('div', {class: 'chartbox'});
    const o = {active, colorOf, stacked: !!(w.params && w.params.stacked), fv: FSX(w)};
    new ResizeObserver(() => drawColumns(box, d, o)).observe(box);
    return [head(w, chips), box];
  },
};

/* ---- Спидометр: полукруглая шкала с градиентом красный → зелёный и стрелкой ---- */
WIDGETS.gauge = {
  render(w, d) {
    const p = w.params || {};
    const lo = numOr(p.min, 0), hi = numOr(p.max, 100), inv = !!p.invert;
    const span = hi - lo || 1;
    const v = d.value;
    const f = v == null ? 0 : clamp((v - lo) / span, 0, 1);
    const cx = 100, cy = 100, R = 80, SW = 20, N = 60;
    const pt = (fr, r = R) => [cx - r * Math.cos(Math.PI * fr), cy - r * Math.sin(Math.PI * fr)];
    let arcs = '';
    for (let i = 0; i < N; i++) {
      const a = i / N, b = (i + 1.35) / N > 1 ? 1 : (i + 1.35) / N;       // небольшое перекрытие, чтобы между кусочками не было щелей
      const [x1, y1] = pt(a), [x2, y2] = pt(b);
      arcs += `<path d="M${x1.toFixed(2)} ${y1.toFixed(2)} A${R} ${R} 0 0 1 ${x2.toFixed(2)} ${y2.toFixed(2)}" stroke="${scaleColor((a + b) / 2, inv)}" stroke-width="${SW}" fill="none"/>`;
    }
    let ticks = '';
    for (let i = 0; i <= 4; i++) {
      const [x1, y1] = pt(i / 4, R + SW / 2 + 2), [x2, y2] = pt(i / 4, R + SW / 2 + 7);
      ticks += `<line x1="${x1.toFixed(1)}" y1="${y1.toFixed(1)}" x2="${x2.toFixed(1)}" y2="${y2.toFixed(1)}" style="stroke:var(--faint)" stroke-width="1.5"/>`;
    }
    const svg = h('div', {class: 'g-svg'});
    svg.innerHTML = `<svg viewBox="0 -8 200 134" preserveAspectRatio="xMidYMid meet" role="img" aria-label="${esc(w.title)}">
      ${arcs}${ticks}
      <text x="${cx - R}" y="${cy + 17}" text-anchor="middle" style="fill:var(--muted);font-size:9px">${fmtNum(lo)}</text>
      <text x="${cx + R}" y="${cy + 17}" text-anchor="middle" style="fill:var(--muted);font-size:9px">${fmtNum(hi)}</text>
      <g class="needle" style="transform-origin:${cx}px ${cy}px;transform:rotate(-90deg)"><path d="M${cx - 4} ${cy} L${cx} ${cy - R - 6} L${cx + 4} ${cy} Z" style="fill:var(--text)"/></g>
      <circle cx="${cx}" cy="${cy}" r="8" style="fill:var(--text)"/><circle cx="${cx}" cy="${cy}" r="3.2" style="fill:var(--panel)"/></svg>`;
    const needle = svg.querySelector('.needle');
    requestAnimationFrame(() => requestAnimationFrame(() => { if (needle) needle.style.transform = `rotate(${-90 + 180 * f}deg)`; }));
    const col = ruleColor(p.rules, v);
    return [head(w, d.caption ? h('div', {class: 'sub'}, d.caption) : null), h('div', {class: 'gauge'}, svg,
      h('div', {class: 'g-val', style: col ? {color: col} : {}}, v == null ? '—' : fmtNum(v), v != null && d.unit ? h('small', {}, d.unit) : null))];
  },
};

/* ---- Прогресс-бар: градиентная полоса, процент внутри шкалы ---- */
WIDGETS.pbar = {
  render(w, d) {
    const p = w.params || {};
    const lo = numOr(p.min, 0), hi = numOr(p.max, 100), inv = !!p.invert;
    const v = d.value;
    const f = v == null ? 0 : clamp((v - lo) / ((hi - lo) || 1), 0, 1);
    const pct = f * 100;
    const txt = v == null ? '—' : fmtNum(v) + (d.unit || '');
    const inside = pct >= 14;
    const lab = h('div', {class: 'pb-val' + (inside ? '' : ' out'), style: inside ? {right: (100 - pct) + '%'} : {left: pct + '%'}}, txt);
    const track = h('div', {class: 'pb-track', style: {backgroundImage: gradCss(inv)}},
      h('div', {class: 'pb-mask', style: {left: pct + '%'}}), lab);
    const col = ruleColor(p.rules, v);
    if (col) lab.style.color = col;
    return [head(w, d.caption ? h('div', {class: 'sub'}, d.caption) : null), h('div', {class: 'pb'}, track,
      h('div', {class: 'pb-scale'}, h('span', {}, fmtNum(lo)), h('span', {}, fmtNum(hi))))];
  },
};

/* ---- Состояния ---- */
function loadingBox(w) {
  return [h('div', {class: 'w-load'}, h('div', {class: 'spinner sm'}), w.title)];
}
function errorBox(w, r, retry) {
  const notReady = r && r.not_ready;
  return [head(w), h('div', {class: 'w-err'},
    h('b', {}, notReady ? 'Источник пока не подключён' : 'Не удалось получить данные'),
    h('div', {class: 'sub'}, (r && r.error) || ''),
    h('button', {class: 'btn', onclick: retry}, 'Повторить'))];
}
