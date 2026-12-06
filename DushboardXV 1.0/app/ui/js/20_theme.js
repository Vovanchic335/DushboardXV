/* ===== Тема: тёмная/светлая + палитра ===== */
const PALETTE_KEYS = [
  ['bg', 'Фон окна'], ['panel', 'Карточки'], ['panel2', 'Кнопки и поля'], ['text', 'Текст'], ['muted', 'Второстепенный текст'],
  ['blue', 'Синий'], ['mint', 'Мятный'], ['peach', 'Персиковый'], ['lav', 'Сиреневый'], ['ok', 'Успех (зелёный)'], ['bad', 'Ошибка (красный)'],
];

function themeOf(cfg, personal) {
  const s = (cfg && cfg.theme) || {};
  const p = (personal && personal.theme) || {};
  const image = p.image && p.image.file ? p.image : (s.image || null);       // личная картинка важнее общей
  return {mode: p.mode || s.mode || 'dark', palette: Object.assign({}, s.palette || {}, p.palette || {}), image};
}

function applyTheme(t) {
  const root = document.documentElement;
  root.dataset.mode = t.mode;
  for (const [k] of PALETTE_KEYS) root.style.removeProperty('--' + k);
  for (const [k, v] of Object.entries(t.palette || {})) root.style.setProperty('--' + k, v);
  applyBackground(t.image);
}

/* Фон из картинки. Файл читает Python (окно не читает диск само) и отдаёт data-URL; он запоминается, пока не сменится картинка. */
const _bgCache = {};
let _bgWant = '';
async function applyBackground(img) {
  const layer = document.getElementById('bgimg');
  if (!layer) return;
  const root = document.documentElement;
  if (!img || !img.file) {
    _bgWant = '';
    layer.style.backgroundImage = '';
    root.classList.remove('has-bg');
    return;
  }
  const key = (img.folder || '') + '|' + img.file;
  _bgWant = key;
  root.style.setProperty('--bg-dim', String((img.dim == null ? 35 : img.dim) / 100));
  root.style.setProperty('--bg-blur', (img.blur || 0) + 'px');
  root.style.setProperty('--card-a', (img.card == null ? 100 : img.card) + '%');
  if (!_bgCache[key]) {
    const r = await bridge.call('get_background', img.folder || '', img.file);
    if (!r.ok) { if (_bgWant === key) { layer.style.backgroundImage = ''; root.classList.remove('has-bg'); } return; }
    _bgCache[key] = r.url;
  }
  if (_bgWant !== key) return;                    // за время загрузки выбрали другую картинку
  layer.style.backgroundImage = `url("${_bgCache[key]}")`;
  root.classList.add('has-bg');
}

/* Размер шрифта данных: общий (мой) × свой у каждого виджета */
function applyFont(personal) {
  document.documentElement.style.setProperty('--fg', String(((personal && personal.font) || 100) / 100));
}

/* Текущее значение цвета (в формате #rrggbb) для окошка выбора цвета */
function cssColor(key) {
  const v = getComputedStyle(document.documentElement).getPropertyValue('--' + key).trim();
  return /^#[0-9a-f]{6}$/i.test(v) ? v.toLowerCase() : '#000000';
}
