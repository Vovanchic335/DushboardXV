'use strict';
/* ===== Утилиты ===== */
const COLS = 12;
const ACCENTS = ['blue', 'bad', 'gold', 'lav', 'mint', 'peach'];
const ACCENT_NAMES = {blue: 'Голубой', bad: 'Красный', gold: 'Золотой', lav: 'Сиреневый', mint: 'Мятный', peach: 'Персиковый'};
const FONT_STEPS = [70, 80, 90, 100, 115, 130, 150, 175, 200, 240];
const CAT_COLORS = ['blue', 'bad', 'peach', 'lav', 'mint'];
const PIE_COLORS = ['blue', 'peach', 'lav', 'mint', 'gold', 'bad'];

const $ = (sel, root = document) => root.querySelector(sel);

/* append / replaceChildren по умолчанию превращают null и false в текст «null» — здесь они просто пропускаются, как в h() */
for (const name of ['append', 'prepend', 'replaceChildren']) {
  const orig = Element.prototype[name];
  Element.prototype[name] = function (...kids) { return orig.apply(this, kids.flat(Infinity).filter(k => k != null && k !== false)); };
}

function h(tag, attrs, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v == null || v === false) continue;
    if (k === 'class') el.className = v;
    else if (k === 'style' && typeof v === 'object') {
      for (const [sk, sv] of Object.entries(v)) {
        if (sk.startsWith('--')) el.style.setProperty(sk, sv); else el.style[sk] = sv;
      }
    } else if (k === 'html') el.innerHTML = v;
    else if (k.startsWith('on') && typeof v === 'function') el.addEventListener(k.slice(2), v);
    else if (v === true) el.setAttribute(k, '');
    else el.setAttribute(k, v);
  }
  for (const kid of kids.flat(Infinity)) {
    if (kid == null || kid === false) continue;
    el.append(kid.nodeType ? kid : document.createTextNode(String(kid)));
  }
  return el;
}

const ICONS = {
  gear: '<circle cx="12" cy="12" r="3.2"/><circle cx="12" cy="12" r="8" stroke-width="3.2" stroke-dasharray="3.1 3.1"/>',
  edit: '<path d="M4 20h4L19 9l-4-4L4 16v4z"/><path d="M13.5 6.5l4 4"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  close: '<path d="M6 6l12 12M18 6L6 18"/>',
  grip: '<path d="M12 3v18M3 12h18M12 3l-3 3M12 3l3 3M12 21l-3-3M12 21l3-3M3 12l3-3M3 12l3 3M21 12l-3-3M21 12l-3 3"/>',
  refresh: '<path d="M20 12a8 8 0 1 1-2.3-5.7"/><path d="M20 4v5h-5"/>',
  trash: '<path d="M5 7h14M10 7V4h4v3M7 7l1 13h8l1-13"/>',
  check: '<path d="M5 12.5l4.5 4.5L19 7.5"/>',
  eye: '<path d="M2 12s3.6-6.5 10-6.5S22 12 22 12s-3.6 6.5-10 6.5S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
  eyeoff: '<path d="M2 12s3.6-6.5 10-6.5S22 12 22 12s-3.6 6.5-10 6.5S2 12 2 12z"/><circle cx="12" cy="12" r="3"/><path d="M4 4l16 16"/>',
  cal: '<rect x="3.5" y="5" width="17" height="15" rx="3"/><path d="M3.5 10h17M8 3v4M16 3v4"/>',
  up: '<path d="M12 19V5M5 12l7-7 7 7"/>',
  x: '<path d="M6 6l12 12M18 6L6 18"/>',
  warn: '<path d="M12 6v8"/><circle cx="12" cy="18.2" r=".6"/>',
  full: '<path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5"/>',
  timer: '<circle cx="12" cy="13" r="7.5"/><path d="M12 9v4l2.5 2M9.5 3h5"/>',
  image: '<rect x="3.5" y="5" width="17" height="14" rx="3"/><circle cx="9" cy="10.5" r="1.6"/><path d="M4 17l5-4.5 3.5 3 3-2.5 4.5 4"/>',
  fn: '<path d="M9 5H7.5A2.5 2.5 0 0 0 5 7.5V9M5 9H3.5M5 9v5.5A2.5 2.5 0 0 1 2.5 17M15 11l5 6M20 11l-5 6"/>',
  folder: '<path d="M3.5 7.5A2 2 0 0 1 5.5 5.5H10l2 2.5h6.5a2 2 0 0 1 2 2v7a2 2 0 0 1-2 2h-13a2 2 0 0 1-2-2z"/>',
  cast: '<rect x="3" y="4" width="18" height="12.5" rx="2"/><path d="M8 21a5.5 5.5 0 0 1 5.5-5.5M8.5 21a1.75 1.75 0 0 1 3.5 0"/>',
  tv: '<rect x="2.5" y="4" width="19" height="13" rx="2"/><path d="M8 21h8M12 17v4"/>',
  copy: '<rect x="9" y="9" width="11" height="11" rx="2"/><path d="M15 5.5A2.5 2.5 0 0 0 12.5 3H6a2 2 0 0 0-2 2v6.5A2.5 2.5 0 0 0 6.5 14"/>',
};
function icon(name, cls = 'ic') {
  return h('span', {html: `<svg class="${cls}" viewBox="0 0 24 24" aria-hidden="true">${ICONS[name]}</svg>`, style: {display: 'inline-flex'}});
}
function shield() {
  return h('span', {html: '<svg viewBox="0 0 512 512" aria-hidden="true"><use href="#sh"/></svg>', style: {display: 'inline-flex'}});
}

const nf = new Intl.NumberFormat('ru-RU', {maximumFractionDigits: 1});
const fmtNum = v => (v == null || Number.isNaN(v)) ? '—' : nf.format(v);
const esc = s => String(s).replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));
const clone = o => JSON.parse(JSON.stringify(o));
const rid = p => p + '_' + Math.random().toString(36).slice(2, 10);
function debounce(fn, ms) {
  let t;
  return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); };
}

function toast(msg, kind = '') {
  const el = h('div', {class: 'toast ' + kind}, msg);
  $('#toasts').append(el);
  setTimeout(() => el.remove(), kind === 'err' ? 5000 : 2600);
}

function mount(node) { $('#app').replaceChildren(node); }
