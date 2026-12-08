/* ===== Данные: таблицы-источники, правила выбора листа, показатели, просмотр листа ===== */
const RULE_MODES = [['fixed', 'Конкретный лист'], ['template', 'По шаблону названия и дате'], ['latest', 'Самый свежий по дате в названии'],
  ['period', 'Все листы за период'], ['contains', 'Название содержит текст'], ['position', 'По месту среди вкладок']];
const RULE_HINTS = {
  fixed: 'Лист задаётся названием. Пусто — берётся лист из ссылки (по номеру gid).',
  template: 'Название листа строится из сегодняшней даты. Например «{Месяц}» даст «Ноябрь», «{Месяц} {ГГГГ}» — «Ноябрь 2026».',
  latest: 'Программа узнаёт даты в названиях («09.11-13.11», «Ноябрь», «Неделя 46») и берёт самый свежий лист, который уже наступил.',
  period: 'Берутся ВСЕ листы за период (например, все недели текущего месяца), а числа с них складываются или усредняются.',
  contains: 'Берётся лист, в названии которого есть этот текст (регистр не важен).',
  position: 'Лист по месту среди вкладок: «1-й с конца» — самая правая вкладка.',
};
const UNIT_OPTS = [['day', 'день'], ['week', 'неделя'], ['month', 'месяц'], ['year', 'год']];
const PERIOD_AUTO = ['auto', 'как выбрано вверху'];
const IND_TYPES = [['value', 'Одно число'], ['calc', 'Вычисление по формуле'], ['pairs', 'Подписи и значения'], ['series', 'График по ряду'], ['sheets_series', 'План / факт по неделям'], ['table', 'Таблица'],
  ['counts', 'Количество по подписям'], ['planfact', 'План и факт']];
const IND_HINT = {
  value: 'Одна цифра: ячейка или итог по диапазону, можно с условиями и «плавающей» колонкой по дате. Для виджетов «Показатель», «Шкала», «Прогресс».',
  calc: 'Число, посчитанное по формуле из других показателей: проценты, «если», «и», «или». Для «Показателя», «Шкалы», «Прогресса».',
  pairs: 'Столбец подписей и столбец значений. Для «Столбцов», «Полос прогресса», «Этапов» и «Круговой диаграммы».',
  series: 'Подписи оси и один или несколько рядов. Для «Графика-линии».',
  sheets_series: 'Число с каждого листа-недели, факт нарастающим итогом и линия плана. Для «Графика-линии».',
  table: 'Диапазон как таблица, с фильтрами и сортировкой. Для виджета «Таблица».',
  counts: 'Считает, сколько раз встречается каждое значение (статусы, причины) или суммирует числа по подписям (модификации).',
  planfact: 'Две ячейки одного листа: план и факт. Для «Цилиндров», «Эффективности» и процента выполнения.',
};
const AGG_OPTS = [['first', 'Первое число'], ['last', 'Последнее число'], ['sum', 'Сумма'], ['avg', 'Среднее'], ['min', 'Минимум'], ['max', 'Максимум'],
  ['count', 'Количество (заполненных / подходящих под условия)'], ['distinct', 'Сколько разных значений']];
const DYN_BY_OPTS = [['today', 'Сегодняшнюю дату'], ['period_start', 'Начало выбранного периода'], ['period_end', 'Конец выбранного периода'], ['value', 'Заданную дату или текст'], ['last_filled', 'Последнюю заполненную']];
const SHEET_AGG_OPTS = [['sum', 'Сложить'], ['avg', 'Среднее'], ['min', 'Минимум'], ['max', 'Максимум'], ['last', 'Взять последний лист'], ['first', 'Взять первый лист']];
const OP_OPTS = [['eq', 'равно'], ['ne', 'не равно'], ['contains', 'содержит'], ['not_contains', 'не содержит'], ['in', 'одно из (через запятую)'],
  ['gt', 'больше'], ['ge', 'не меньше'], ['lt', 'меньше'], ['le', 'не больше'], ['empty', 'пусто'], ['not_empty', 'не пусто']];
const COLOR_OPTS = [['', 'Авто'], ['blue', 'Синий'], ['mint', 'Мятный'], ['peach', 'Персиковый'], ['lav', 'Сиреневый']];

const defaultRule = () => ({follow: true, mode: 'fixed', name: '', gid: null, template: '{Месяц}', unit: 'month', shift: 0, text: '', from: 'end', n: 1, week_len: 5, year: null});
const sheetsSources = () => S.cfg.sources.filter(s => s.type === 'sheets');
const srcName = id => (S.cfg.sources.find(s => s.id === id) || {}).name || '—';

function numInput(obj, key, min, max, w) {
  const i = h('input', {class: 'inp', type: 'number', value: obj[key] == null ? '' : obj[key], min, max, style: w ? {width: w} : {}});
  i.addEventListener('input', () => { obj[key] = i.value === '' ? null : +i.value; });
  return i;
}
function textInput(obj, key, ph, max = 120) {
  const i = h('input', {class: 'inp', value: obj[key] || '', placeholder: ph || '', maxlength: max});
  i.addEventListener('input', () => { obj[key] = i.value; });
  return i;
}
function checkInput(obj, key, label) {
  const c = h('input', {type: 'checkbox'});
  c.checked = !!obj[key];
  c.addEventListener('change', () => { obj[key] = c.checked; });
  return h('label', {class: 'chk'}, c, label);
}
function selInput(obj, key, opts, after) {
  const s = selectOf(opts, obj[key] == null ? '' : obj[key]);
  s.addEventListener('change', () => { obj[key] = s.value; if (after) after(); });
  return s;
}
const grid2 = (...kids) => h('div', {class: 'g2'}, ...kids);

/* ---------- правило выбора листа ---------- */
function followBox(rule) {
  const c = h('input', {type: 'checkbox'});
  c.checked = rule.follow !== false;
  c.addEventListener('change', () => { rule.follow = c.checked; });
  return c;
}
function ruleEditor(rule) {
  const box = h('div', {class: 'rule'});
  function draw() {
    box.replaceChildren();
    const mode = selectOf(RULE_MODES, rule.mode);
    mode.addEventListener('change', () => { rule.mode = mode.value; draw(); });
    box.append(field('Как выбирать лист', mode, RULE_HINTS[rule.mode]));
    const m = rule.mode;
    box.append(h('label', {class: 'chk follow'}, followBox(rule), 'Следовать выбору периода вверху'));
    if (m === 'fixed') box.append(field('Название листа', textInput(rule, 'name', 'Пусто — лист из ссылки')));
    if (m === 'template') {
      box.append(field('Шаблон названия', textInput(rule, 'template', '{Месяц} {ГГГГ}'),
        'Подстановки: {Месяц} {месяц} {Мес} {ГГГГ} {ГГ} {ММ} {ДД} {Нед}. Для недели: {С:ДД}.{С:ММ}-{По:ДД}.{По:ММ}'),
        grid2(field('Период', selInput(rule, 'unit', UNIT_OPTS)), field('Сдвиг', numInput(rule, 'shift', -120, 120), '0 — текущий, −1 — прошлый')));
    }
    if (m === 'latest') box.append(field('Сдвиг назад', numInput(rule, 'shift', -120, 0), '0 — самый свежий, −1 — предыдущий'));
    if (m === 'period') box.append(grid2(field('Период', selInput(rule, 'unit', [PERIOD_AUTO, ...UNIT_OPTS.slice(1)], draw)), rule.unit === 'auto' ? h('div', {class: 'hint', style: {alignSelf: 'center'}}, 'Берутся листы, попавшие в период, выбранный вверху (неделя, месяц, год или свой).') : field('Сдвиг', numInput(rule, 'shift', -120, 120), '0 — текущий, −1 — прошлый')));
    if (m === 'contains') box.append(grid2(field('Текст в названии', textInput(rule, 'text', 'Например: ЗРУ')),
      field('Если несколько', selInput(rule, 'from', [['end', 'Правый'], ['start', 'Левый']]))));
    if (m === 'position') box.append(grid2(field('Считать', selInput(rule, 'from', [['end', 'С конца'], ['start', 'С начала']])), field('Номер', numInput(rule, 'n', 1, 200))));
  }
  draw();
  return box;
}

/* Результат «Проверить» для таблицы */
function sourceReport(r, email) {
  if (!r.ok) {
    const denied = r.code === 'E-DENIED' || r.code === 'E-NOTFOUND';
    return h('div', {class: 'report bad'}, h('b', {}, r.title || 'Не получилось'), h('div', {}, r.error || ''),
      denied && email ? h('div', {class: 'hint'}, `Откройте таблицу → «Настройки доступа» → добавьте ${email} с правом «Читатель».`) : null);
  }
  const chosen = new Set(r.chosen);
  return h('div', {class: 'report ok'},
    h('div', {}, h('b', {}, `Таблица «${r.title}» доступна`), `  ·  листов: ${r.sheets.length}  ·  период: ${r.period || '—'}`),
    r.rule_error ? h('div', {class: 'warn-t'}, r.rule_error) : h('div', {}, 'Правило выбрало: ', r.chosen.map(t => h('span', {class: 'chip-s on'}, t))),
    h('div', {class: 'sheets'}, r.sheets.map(s => h('span', {class: 'chip-s' + (chosen.has(s.title) ? ' on' : '') + (s.hidden ? ' dim' : ''),
      title: s.period ? `Узнал период: ${s.period[0]} — ${s.period[1]}` : 'Дату в названии не узнал'},
      s.title, s.period ? h('small', {}, '📅') : null))),
    h('div', {class: 'hint'}, '📅 — программа узнала дату или период в названии листа. Листы без значка подходят только режимам «Конкретный», «Содержит», «По месту».'));
}

/* ===================== Источники ===================== */
/* Ручная таблица: правится как в Excel — ячейки, строки, столбцы */
function openGridEditor(src, onSaved) {
  let grid = (src.options && Array.isArray(src.options.grid) ? clone(src.options.grid) : []);
  if (!grid.length) grid = [['Показатель', 'Значение'], ['', ''], ['', '']];
  const cols = () => Math.max(1, ...grid.map(r => r.length));
  const body = h('tbody', {});
  const err = errLine();
  const wrap = h('div', {class: 'sheet-wrap'});
  const table = h('table', {class: 'sheet-t'}, h('thead', {}), body);
  wrap.append(table);
  const head = table.querySelector('thead');

  function draw() {
    const n = cols();
    head.replaceChildren(h('tr', {}, h('th', {class: 'rn'}, '#'),
      ...Array.from({length: n}, (_, c) => h('th', {}, String.fromCharCode(65 + (c % 26)) + (c >= 26 ? Math.floor(c / 26) : '')))));
    body.replaceChildren(...grid.map((row, r) => h('tr', {},
      h('th', {class: 'rn'}, r + 1),
      ...Array.from({length: n}, (_, c) => {
        const inp = h('input', {value: row[c] == null ? '' : row[c], 'aria-label': `Строка ${r + 1}, столбец ${c + 1}`});
        inp.addEventListener('input', () => { while (grid[r].length <= c) grid[r].push(''); grid[r][c] = inp.value; });
        inp.addEventListener('keydown', e => {
          if (e.key === 'Enter' && !e.shiftKey) {
            e.preventDefault();
            if (r + 1 >= grid.length) { grid.push([]); draw(); }
            body.querySelector(`tr:nth-child(${r + 2}) td:nth-child(${c + 1}) input`)?.focus();
          }
        });
        return h('td', {}, inp);
      }))));
  }
  draw();
  const box = h('div', {class: 'modal', style: {height: 'min(760px, 92vh)'}},
    h('div', {class: 'pane'},
      h('h3', {}, 'Данные «' + (src.name || 'Ручной ввод') + '»'),
      h('div', {class: 'hint', style: {marginBottom: '10px'}}, 'Пишите как в Excel: первая строка — заголовки. Числа программа распознаёт сама, проценты можно писать как «12,5%».'),
      h('div', {class: 'sheet-ed'}, wrap,
        h('div', {class: 'btns'},
          h('button', {class: 'btn', onclick: () => { grid.push(new Array(cols()).fill('')); draw(); }}, icon('plus'), 'Строка'),
          h('button', {class: 'btn', onclick: () => { grid.forEach(r => r.push('')); draw(); }}, icon('plus'), 'Столбец'),
          h('button', {class: 'btn danger', onclick: () => { if (grid.length > 1) { grid.pop(); draw(); } }}, icon('trash'), 'Удалить строку'))),
      err,
      footer(h('button', {class: 'btn', onclick: closeOverlay}, 'Отмена'),
        h('button', {class: 'btn primary', onclick: async () => {
          const next = clone(S.cfg);
          const tgt = next.sources.find(x => x.id === src.id);
          if (!tgt) { err.textContent = 'Источник не найден'; return; }
          tgt.options = {...(tgt.options || {}), grid: grid.map(r => r.map(c => String(c == null ? '' : c)))};
          const r = await bridge.call('save_shared_config', next);
          if (!r.ok) { err.textContent = r.error || 'Не удалось сохранить'; return; }
          S.cfg = r.config;
          src.options = {...(src.options || {}), grid};
          closeOverlay();
          toast('Данные сохранены', 'ok');
          if (onSaved) onSaved();
          S.data = {}; renderDashboard();
        }}, 'Сохранить'))));
  openOverlay(box);
}

function paneSources(pane, ctx) {
  const draft = clone(S.cfg.sources);
  const err = errLine();
  const list = h('div', {});
  let email = null;
  const canEdit = can('edit_sources');

  async function getEmail() {
    if (email === null) { const r = await bridge.call('service_email'); email = r.ok ? r.email : ''; }
    return email;
  }
  function draw() {
    list.replaceChildren(...draft.map(s => {
      if (s.type === 'demo') {
        return h('div', {class: 'sec-card'}, h('div', {class: 'sec-head'}, h('span', {class: 'badge soft'}, 'Встроенный'),
          h('div', {class: 'grow'}, 'Тестовые данные — для макета и обучения. Таблица не нужна.')));
      }
      if (s.type === 'manual') {
        const name = textInput(s, 'name', 'Название', 80);
        name.disabled = !canEdit;
        const rows = ((s.options || {}).grid || []).length;
        const del = h('button', {class: 'btn danger', title: 'Удалить источник', 'aria-label': 'Удалить источник', onclick: () => {
          if (S.cfg.indicators.some(i => i.source === s.id) || S.cfg.tabs.some(t => t.widgets.some(w => w.source === s.id))) {
            err.textContent = `Источник «${s.name}» используют показатели или виджеты. Сначала переключите их.`; return;
          }
          if (!del.dataset.armed) { del.dataset.armed = '1'; del.replaceChildren(icon('trash'), 'Точно удалить?'); return; }
          draft.splice(draft.indexOf(s), 1); err.textContent = ''; draw();
        }}, icon('trash'));
        return h('div', {class: 'sec-card'},
          h('div', {class: 'sec-head'}, h('span', {class: 'badge'}, 'Ручной ввод'), name, canEdit ? del : null),
          h('div', {class: 'grow', style: {marginBottom: '8px'}}, rows ? `Заполнено строк: ${rows}` : 'Таблица пуста'),
          h('div', {class: 'btns'}, h('button', {class: 'btn', onclick: () => openGridEditor(s, () => draw())}, icon('edit'), 'Открыть таблицу')));
      }
      const report = h('div', {});
      const url = textInput(s, 'url', 'Ссылка на Google-таблицу (скопируйте из браузера)', 500);
      url.disabled = !canEdit;
      const name = textInput(s, 'name', 'Название', 80);
      name.disabled = !canEdit;
      s.rule = s.rule || defaultRule();
      const rule = ruleEditor(s.rule);
      if (!canEdit) rule.querySelectorAll('input,select').forEach(x => { x.disabled = true; });
      const check = h('button', {class: 'btn', onclick: async () => {
        check.disabled = true; report.replaceChildren(h('div', {class: 'hint'}, 'Проверяю…'));
        const r = await bridge.call('test_source', s, S.personal.period);
        check.disabled = false;
        report.replaceChildren(sourceReport(r, r.ok ? '' : await getEmail()));
      }}, icon('refresh'), 'Проверить');
      const view = h('button', {class: 'btn', onclick: () => openSheetPicker(s, null, null)}, 'Посмотреть лист');
      const del = h('button', {class: 'btn danger', title: 'Удалить источник', 'aria-label': 'Удалить источник', onclick: () => {
        if (S.cfg.indicators.some(i => i.source === s.id) || S.cfg.tabs.some(t => t.widgets.some(w => w.source === s.id))) {
          err.textContent = `Источник «${s.name}» используют показатели или виджеты. Сначала переключите их на другой источник.`; return;
        }
        if (!del.dataset.armed) { del.dataset.armed = '1'; del.replaceChildren(icon('trash'), 'Точно удалить?'); return; }
        draft.splice(draft.indexOf(s), 1); err.textContent = ''; draw();
      }}, icon('trash'));
      return h('div', {class: 'sec-card'},
        h('div', {class: 'sec-head'}, h('span', {class: 'badge'}, 'Таблица'), name, canEdit ? del : null),
        field('Ссылка', url, 'Сервисной учётке нужен доступ к таблице (достаточно «Читатель»).'),
        h('div', {class: 'sub-h'}, 'Какой лист брать'),
        rule,
        h('div', {class: 'btns'}, check, view), report);
    }));
  }
  draw();

  pane.append(h('h3', {}, 'Источники данных'),
    h('div', {class: 'hint', style: {marginBottom: '12px'}}, 'Откуда программа берёт цифры. Таблицу можно подключить без изменения программы: вставьте ссылку и выберите правило листа.'),
    list,
    canEdit ? h('div', {class: 'btns'},
      h('button', {class: 'btn', onclick: () => { draft.push({id: rid('src'), name: 'Новая таблица', type: 'sheets', url: '', rule: defaultRule(), options: {}}); draw(); }},
        icon('plus'), 'Добавить таблицу'),
      h('button', {class: 'btn', onclick: () => { draft.push({id: rid('src'), name: 'Ручные данные', type: 'manual', url: '', rule: defaultRule(), options: {grid: [['Показатель', 'Значение'], ['', '']]}}); draw(); }},
        icon('edit'), 'Ручной ввод')) : null,
    err,
    canEdit ? footer(h('button', {class: 'btn primary', onclick: async () => {
      if (draft.some(s => !String(s.name).trim())) { err.textContent = 'У каждого источника должно быть название.'; return; }
      if (draft.some(s => s.type === 'sheets' && !String(s.url).trim())) { err.textContent = 'У каждой таблицы нужна ссылка.'; return; }
      const next = clone(S.cfg); next.sources = draft.map(s => ({...s, name: String(s.name).trim(), url: String(s.url || '').trim()}));      const r = await bridge.call('save_shared_config', next);
      if (!r.ok) { err.textContent = r.error || 'Не удалось сохранить'; return; }
      S.cfg = r.config; err.textContent = ''; ctx.markView(); toast('Источники сохранены', 'ok');
    }}, 'Сохранить')) : null);
}

/* ===================== Показатели ===================== */
const defDyn = () => ({on: false, axis: 'col', header: '', by: 'today', value: '', shift: 0, offset: 0, span: 1, if_missing: 'previous'});
const defPlan = () => ({on: true, mode: 'cell', range: '', value: null, indicator: '', name: 'План'});

function defaultInd(type, source) {
  const base = {id: rid('ind'), name: 'Новый показатель', source, type, section: '', rule: null, unit: '', caption: '', sheets_agg: 'sum'};
  if (type === 'value') return {...base, range: '', agg: 'first', where: [], where_mode: 'all', dyn: defDyn(), digits: -1};
  if (type === 'calc') return {...base, source: '', formula: '', vars: [], digits: -1};
  if (type === 'pairs') return {...base, labels: '', values: '', totals: '', value_name: '', extra: [], exclude: [], skip_zero: false, sort: 'none', top: 0, max: null, dyn: defDyn()};
  if (type === 'counts') return {...base, values: '', labels: '', value_name: 'Количество', exclude: [], sort: 'desc', top: 0, max: null, dyn: defDyn()};
  if (type === 'planfact') return {...base, label: 'План', plan: '', fact: '', plan_agg: 'first', fact_agg: 'first', digits: -1};
  if (type === 'series') return {...base, labels: '', series: [{name: 'Ряд 1', range: '', color: '', dashed: false, area: false}]};
  if (type === 'sheets_series') return {...base, range: '', agg: 'first', where: [], where_mode: 'all', dyn: defDyn(), digits: -1, cumulative: true,
    label_mode: 'dates', group: 'week', fill_weeks: true, fact_name: 'Факт', plan: defPlan()};
  return {...base, range: '', header: true, columns: '', filters: [], sort: {col: '', dir: 'asc'}, viewer_filters: '', limit: 500};
}

/* Готовые «рецепты»: человек выбирает, что хочет получить, а не тип */
const RECIPES = [
  {t: 'Одно число из ячейки', d: 'Например, «Выпущено за неделю» лежит в C5.', make: s => defaultInd('value', s)},
  {t: 'Сумма или среднее по диапазону', d: 'Сложить столбец, найти среднее, минимум, максимум.', make: s => ({...defaultInd('value', s), name: 'Сумма по диапазону', agg: 'sum'})},
  {t: 'Посчитать по условию', d: 'Сколько ячеек равны «Отпуск», больше 8, не пустые… Условий может быть несколько («и» / «или»).',
    make: s => ({...defaultInd('value', s), name: 'Сколько по условию', agg: 'count', where: [{col: '', op: 'eq', value: ''}]})},
  {t: 'Значение на сегодня (даты в шапке)', d: 'Даты идут по горизонтали: программа сама найдёт колонку сегодняшнего дня.',
    make: s => ({...defaultInd('value', s), name: 'Значение на сегодня', dyn: {...defDyn(), on: true}})},
  {t: 'Сколько сотрудников «в работе» сегодня', d: 'Статусы под датами: считаем ячейки со статусом в колонке сегодняшней даты.',
    make: s => ({...defaultInd('value', s), name: 'В работе сегодня', agg: 'count', where: [{col: '', op: 'eq', value: 'в работе'}], dyn: {...defDyn(), on: true}})},
  {t: 'Вычислить по формуле', d: '«Если», «и», «или», проценты, разность — как в Экселе, по другим показателям.',
    make: () => ({...defaultInd('calc', ''), name: 'Выполнение плана, %', unit: '%', digits: 1, formula: 'если(план > 0; факт / план * 100; 0)',
      vars: [{name: 'факт', indicator: ''}, {name: 'план', indicator: ''}]})},
  {t: 'План и факт по неделям (линия)', d: 'С каждого листа-недели берётся число; факт копится нарастающим итогом, план — ровная линия.',
    make: s => ({...defaultInd('sheets_series', s), name: 'Прогресс плана месяца', agg: 'sum'})},
  {t: 'Подписи и значения', d: 'Столбец названий и столбец чисел: для столбцов, полос прогресса, этапов, круга.', make: s => defaultInd('pairs', s)},
  {t: 'План и факт (цилиндры)', d: 'Две ячейки: план и факт. Процент выполнения, полосы и «Эффективность».',
    make: s => ({...defaultInd('planfact', s), name: 'Прогресс месяца', unit: 'шт.'})},
  {t: 'Сколько по подписям', d: 'Считает вхождения статусов или суммирует количество по модификациям.',
    make: s => ({...defaultInd('counts', s), name: 'Количество по подписям'})},
  {t: 'График по ряду', d: 'Одна или несколько строк чисел на одной оси подписей.', make: s => defaultInd('series', s)},
  {t: 'Таблица', d: 'Кусок листа как таблица с фильтрами, сортировкой и поиском.', make: s => defaultInd('table', s)},
];

const rectText = u => {
  const [c1, r1, c2, r2] = u.rect, big = x => x >= 100000;
  const a = pkColName(c1) + (r1 + 1);
  return (u.sheet ? u.sheet + ': ' : '') + (c1 === c2 && r1 === r2 ? a : a + ':' + (big(c2) ? '' : pkColName(c2)) + (big(r2) ? '' : r2 + 1));
};
const numOnly = ind => ind.type === 'value' || ind.type === 'calc';
let LIVE_AUTO = true;

/* Человеческое описание того, что получится */
function explainInd(ind) {
  const b = t => h('b', {}, t), out = [];
  const cond = x => (x.col ? `в столбце ${x.col.toUpperCase()} ` : 'ячейка ') + (OP_OPTS.find(o => o[0] === x.op) || ['', x.op])[1].replace(' (через запятую)', '') +
    (x.op === 'empty' || x.op === 'not_empty' ? '' : ` «${x.value}»`);
  const where = () => (ind.where || []).length ? [' Учитываются только ячейки, где ', b(ind.where.map(cond).join(ind.where_mode === 'any' ? ' ИЛИ ' : ' И ')), '.'] : [];
  const dyn = () => {
    const d = ind.dyn;
    if (!d || !d.on) return [];
    const by = {today: 'сегодняшнюю дату', period_start: 'дату начала периода', period_end: 'дату конца периода', value: `«${d.value}»`, last_filled: 'последнюю заполненную дату'}[d.by];
    const sh = d.shift ? `, со сдвигом ${d.shift > 0 ? '+' : ''}${d.shift} дн.` : '';
    return [' ', d.axis === 'row' ? 'Строку' : 'Колонку', ' выбираем сами: в ', b(d.header || '…'), ' ищем ', b(by), sh, d.if_missing === 'previous' ? ' (нет такой даты — берём ближайшую прошедшую).' : '.'];
  };
  if (ind.type === 'value') {
    const what = {first: 'первое число', last: 'последнее число', sum: 'сумму', avg: 'среднее', min: 'минимум', max: 'максимум',
      count: (ind.where || []).length ? 'количество подходящих ячеек' : 'количество заполненных ячеек', distinct: 'количество разных значений'}[ind.agg] || 'значение';
    out.push('Из ', b(ind.range || '…'), ' берём ', what, '.', ...where(), ...dyn());
  } else if (ind.type === 'sheets_series') {
    out.push('С каждого листа за период берём ', b(ind.range || '…'), ' (', (AGG_OPTS.find(a => a[0] === ind.agg) || ['', ''])[1].toLowerCase(), ').', ...where(), ...dyn(),
      ' Линия факта', ind.cumulative ? ' растёт нарастающим итогом' : ' по неделям', ind.plan && ind.plan.on ? ', рядом линия плана.' : '.');
  } else if (ind.type === 'calc') {
    out.push('Считаем ', b(ind.formula || '…'));
    if ((ind.vars || []).length) out.push(', где ', ind.vars.map(v => `${v.name} = «${(S.cfg.indicators.find(i => i.id === v.indicator) || {name: '—'}).name}»`).join('; '));
    out.push('.');
  } else if (ind.type === 'pairs') {
    out.push('Подписи — ', b(ind.labels || '…'), ', значения — ', b(ind.values || '…'), '.', ...dyn());
  } else if (ind.type === 'counts') {
    out.push('Считаем по ', b(ind.values || '…'), ind.labels ? [' с подписями из ', b(ind.labels)] : [], ': числа суммируются, текст — считается по вхождениям.', ...dyn());
  } else if (ind.type === 'planfact') {
    out.push('План — ', b(ind.plan || '…'), ', факт — ', b(ind.fact || '…'), '.');
  } else if (ind.type === 'series') {
    out.push('Ось — ', b(ind.labels || '…'), '; ряды: ', ind.series.map(s => `${s.name} (${s.range || '…'})`).join(', '), '.');
  } else {
    out.push('Таблица из ', b(ind.range || '…'), (ind.filters || []).length ? `, отфильтровано условий: ${ind.filters.length}.` : '.');
  }
  return out;
}

function paneIndicators(pane, ctx) {
  const draft = clone(S.cfg.indicators);
  for (const i of draft) { if (i.dyn === null) i.dyn = defDyn(); if (!i.where && (i.type === 'value' || i.type === 'sheets_series')) i.where = []; }
  const canEdit = can('edit_indicators');
  let selId = (draft[0] || {}).id || null, adding = !draft.length;
  const err = errLine();
  const wrap = h('div', {class: 'split'});
  const usedBy = id => S.cfg.tabs.flatMap(t => t.widgets.filter(w => (w.query || {}).indicator === id));
  const usedByInd = id => draft.filter(i => i.id !== id && ((i.vars || []).some(v => v.indicator === id) || (i.plan && i.plan.indicator === id)));
  const numericInds = self => draft.filter(i => numOnly(i) && i.id !== self.id);
  const startNew = r => {
    const src = sheetsSources()[0];
    if (!src && r.make('x').type !== 'calc') { toast('Сначала подключите таблицу в разделе «Источники данных»', 'err'); return; }
    const n = r.make(src ? src.id : '');
    draft.push(n); selId = n.id; adding = false; draw();
  };

  function gallery() {
    return h('div', {},
      h('div', {class: 'etitle'}, 'Что хотите получить?', h('small', {}, 'Выберите, на что это похоже. Дальше программа проведёт по шагам, а всё можно поменять.')),
      h('div', {class: 'recipes'}, RECIPES.map(r => h('button', {class: 'rc', type: 'button', onclick: () => startNew(r)}, h('b', {}, r.t), h('small', {}, r.d)))),
      draft.length ? h('button', {class: 'btn', onclick: () => { adding = false; draw(); }}, 'Назад к списку') : null);
  }

  function draw() {
    const side = h('div', {class: 'side'},
      h('div', {class: 'hint', style: {marginBottom: '8px'}}, 'Показатель — «откуда взять цифры»: адреса в таблице, условия и как считать.'),
      h('div', {class: 'lst'}, draft.length ? draft.map(i => h('div', {class: 'li' + (i.id === selId && !adding ? ' on' : ''), tabindex: 0, role: 'button',
        onclick: () => { selId = i.id; adding = false; draw(); }, onkeydown: e => { if (e.key === 'Enter') { selId = i.id; adding = false; draw(); } }},
        h('span', {class: 'nm'}, i.name), h('small', {}, (IND_TYPES.find(t => t[0] === i.type) || [])[1]))) : h('div', {class: 'hint'}, 'Показателей пока нет.')),
      canEdit ? h('button', {class: 'btn', onclick: () => { adding = true; draw(); }}, icon('plus'), 'Новый показатель') : null);
    const cur = draft.find(i => i.id === selId);
    wrap.replaceChildren(side, h('div', {class: 'edit'}, adding && canEdit ? gallery() : cur ? indEditor(cur) : h('div', {class: 'hint'}, 'Выберите показатель слева или создайте новый.')));
  }

  function indEditor(ind) {
    const ro = !canEdit;
    const src = () => S.cfg.sources.find(s => s.id === ind.source);
    const srcFull = () => { const s = src(); return s ? (ind.rule ? {...s, rule: ind.rule} : s) : null; };
    const root = h('div', {});
    const explain = h('div', {class: 'explain'});
    const upd = () => explain.replaceChildren(...explainInd(ind));
    let lastUsed = [];
    const dis = el => { if (ro) el.querySelectorAll('input,select,textarea,button').forEach(x => { if (!x.classList.contains('keep')) x.disabled = true; }); return el; };
    const numSel = (obj, key, opts) => { const s = selectOf(opts, obj[key]); s.addEventListener('change', () => { obj[key] = +s.value; }); return s; };

    /* поле с адресом + «Выбрать на листе» */
    function addr(label, obj, key, hint, o = {}) {
      const input = h('input', {class: 'inp', value: obj[key] || '', placeholder: o.ph || 'Например: D5:D20', maxlength: 200, spellcheck: 'false'});
      input.addEventListener('input', () => { obj[key] = input.value; });
      const pick = h('button', {class: 'btn', type: 'button', title: 'Выделить мышью на листе', onclick: () => {
        const s = o.source ? o.source() : srcFull();
        if (!s) { toast('Сначала выберите таблицу', 'err'); return; }
        openSheetPicker(s, (lastUsed[0] || {}).sheet || null, r => { obj[key] = r; input.value = r; input.dispatchEvent(new Event('input', {bubbles: true})); },
          {cell: o.cell, single: o.single, initial: input.value, highlight: lastUsed, title: o.title || label});
      }}, 'Выбрать на листе');
      return field(label, h('div', {class: 'inl'}, input, pick), hint);
    }

    const steps = [];
    const step = (title, hint, ...kids) => steps.push(h('div', {class: 'step'}, h('div', {class: 'sh'}, h('i', {}, String(steps.length + 1)), title, hint ? h('small', {}, hint) : null), ...kids.filter(Boolean)));

    /* условия «если / или» */
    function whereBlock() {
      ind.where = ind.where || [];
      const box = h('div', {class: 'cond'});
      const dr = () => box.replaceChildren(
        h('div', {class: 'lab', style: {fontWeight: 600, marginBottom: '6px'}}, 'Условия (необязательно)'),
        ind.where.length > 1 ? h('div', {class: 'mode-sw'}, 'Ячейка подходит, если выполнены', selInput(ind, 'where_mode', [['all', 'ВСЕ условия («и»)'], ['any', 'ЛЮБОЕ из условий («или»)']])) : null,
        ...ind.where.map((x, k) => h('div', {class: 'rowc'}, textInput(x, 'col', 'Сама ячейка', 3),
          selInput(x, 'op', OP_OPTS, dr),
          x.op === 'empty' || x.op === 'not_empty' ? h('span', {}) : textInput(x, 'value', x.op === 'in' ? 'Отпуск, Больничный' : 'Значение', 200),
          ro ? null : h('button', {class: 'btn danger', type: 'button', 'aria-label': 'Убрать условие', onclick: () => { ind.where.splice(k, 1); dr(); upd(); }}, icon('close')))),
        ro ? null : h('button', {class: 'btn', type: 'button', onclick: () => { if (ind.where.length >= 8) return; ind.where.push({col: '', op: 'eq', value: ''}); dr(); }}, icon('plus'), 'Добавить условие'),
        h('div', {class: 'hint', style: {marginTop: '6px'}}, 'Первое поле: пусто — проверяется сама ячейка диапазона; буква (например C) — проверяется ячейка из этого столбца в той же строке. ' +
          'Пример: считать строки, где в столбце C стоит «в работе».'));
      dr();
      return dis(box);
    }

    /* «плавающий» диапазон по дате */
    function dynBlock(what) {
      ind.dyn = ind.dyn || defDyn();
      const d = ind.dyn, box = h('div', {class: 'dyn'});
      const dr = () => {
        box.className = 'dyn' + (d.on ? '' : ' off');
        const on = h('input', {type: 'checkbox'}); on.checked = !!d.on;
        on.addEventListener('change', () => { d.on = on.checked; dr(); upd(); });
        box.replaceChildren(h('label', {class: 'chk'}, on, `Выбирать ${what} по дате (даты в таблице меняются)`));
        if (!d.on) return;
        box.append(
          field('Где лежат даты', selInput(d, 'axis', [['col', 'В строке — по горизонтали (колонка выбирается по дате)'], ['row', 'В столбце — по вертикали (строка выбирается по дате)']], dr)),
          addr('Диапазон с датами', d, 'header', d.axis === 'row' ? 'Столбец с датами, например A5:A400.' : 'Строка с датами, например B2:AZ2. Адрес можно выделить мышью.',
            {ph: d.axis === 'row' ? 'A5:A400' : 'B2:AZ2', title: 'Выделите строку или столбец с датами'}),
          grid2(field('Какую дату искать', selInput(d, 'by', DYN_BY_OPTS, dr)),
            d.by === 'value' ? field('Дата или текст', textInput(d, 'value', '25.11.2026 или «Итого»', 40)) : field('Сдвиг, дней', numInput(d, 'shift', -400, 400), '−1 = вчера, +1 = завтра')),
          grid2(field('Сдвиг ячеек', numInput(d, 'offset', -50, 50), 'Если нужная ячейка правее / ниже даты. Обычно 0'),
            field('Сколько занимает дата', numSel(d, 'span', [[1, 'Одна колонка / строка'], [0, 'До следующей даты (объединённые ячейки)'], [2, '2'], [3, '3'], [7, '7']]))),
          field('Если такой даты нет', selInput(d, 'if_missing', [['previous', 'Взять ближайшую прошедшую'], ['error', 'Показать ошибку']])),
          h('div', {class: 'hint'}, 'Выберите ячейки для любого одного дня — программа сдвинет их на колонку (строку) нужной даты.'));
        dis(box);
      };
      dr();
      return box;
    }

    /* ------ шаг «что показываем» ------ */
    const name = textInput(ind, 'name', 'Например: Выполнение плана недели', 80);
    name.addEventListener('input', () => { const li = wrap.querySelector('.li.on .nm'); if (li) li.textContent = ind.name; });
    const typeSel = selectOf(IND_TYPES, ind.type);
    typeSel.addEventListener('change', () => {
      const keep = {id: ind.id, name: ind.name, source: ind.source || (sheetsSources()[0] || {}).id || '', rule: ind.rule, unit: ind.unit};
      if (typeSel.value === 'calc') keep.source = '';
      for (const k of Object.keys(ind)) delete ind[k];
      Object.assign(ind, defaultInd(typeSel.value, keep.source), keep, {type: typeSel.value});
      draw();
    });
    const units = ['value', 'calc', 'pairs', 'series', 'sheets_series', 'counts', 'planfact'].includes(ind.type);
    step('Что показываем', IND_HINT[ind.type], field('Название', name),
      grid2(field('Тип', typeSel), units ? field('Единица', textInput(ind, 'unit', 'шт., %, ч', 20)) : null),
      numOnly(ind) ? field('Подпись в углу', textInput(ind, 'caption', 'Пусто — название листа', 60)) : null);

    /* ------ шаг «откуда» ------ */
    if (ind.type !== 'calc') {
      const srcSel = selectOf(sheetsSources().map(s => [s.id, s.name]), ind.source);
      srcSel.addEventListener('change', () => { ind.source = srcSel.value; });
      const ownRule = h('input', {type: 'checkbox', class: 'keep'});
      ownRule.checked = !!ind.rule;
      const ruleBox = h('div', {});
      const drawRule = () => { ruleBox.replaceChildren(ind.rule ? dis(ruleEditor(ind.rule)) : ''); };
      ownRule.addEventListener('change', () => { ind.rule = ownRule.checked ? (clone((src() || {}).rule) || defaultRule()) : null; drawRule(); });
      drawRule();
      if (ro) ownRule.disabled = true;
      step('Откуда берём', 'Таблица и лист', field('Таблица', srcSel),
        h('label', {class: 'chk'}, ownRule, 'Свой лист для этого показателя (не как у таблицы)'), ruleBox,
        ind.type === 'sheets_series' ? h('div', {class: 'hint'}, 'Для линии по неделям листы берутся все за выбранный период (как «Все листы за период»), если не задано иное.') : null,
        ind.type === 'value' ? field('Если листов несколько', selInput(ind, 'sheets_agg', SHEET_AGG_OPTS), 'Работает, когда правило выбирает все листы за период.') : null);
    }

    /* ------ типы ------ */
    const digitsField = () => field('Знаков после запятой', numSel(ind, 'digits', [[-1, 'Как есть'], [0, '0'], [1, '1'], [2, '2'], [3, '3']]));
    if (ind.type === 'value') {
      step('Какие ячейки', 'Один адрес или несколько через запятую: B5, D5:D20, 7:7',
        addr('Ячейка или диапазон', ind, 'range', 'Можно целую строку «5:5» или столбец «C5:C» (до конца).', {ph: 'Например: C5'}),
        grid2(field('Как считать диапазон', selInput(ind, 'agg', AGG_OPTS)), digitsField()));
      step('Условия и динамика', 'Необязательно', whereBlock(), dynBlock('колонку / строку'));
    }
    if (ind.type === 'sheets_series') {
      step('Что брать с каждого листа', 'С листа каждой недели берётся одно число',
        addr('Ячейка или диапазон', ind, 'range', 'Например, итог «Сдано на склад» — одна и та же ячейка на всех листах-неделях.', {ph: 'Например: C5'}),
        grid2(field('Как считать диапазон', selInput(ind, 'agg', AGG_OPTS)), digitsField()), whereBlock(), dynBlock('колонку / строку'));
      const pl = ind.plan = ind.plan || defPlan();
      const planBox = h('div', {});
      const drPlan = () => {
        planBox.replaceChildren();
        if (!pl.on) return;
        const indSel = selectOf([['', '— выберите —'], ...numericInds(ind).map(i => [i.id, i.name])], pl.indicator);
        indSel.addEventListener('change', () => { pl.indicator = indSel.value; });
        planBox.append(field('Откуда план', selInput(pl, 'mode', [['cell', 'Ячейка на листе недели'], ['value', 'Фиксированное число'], ['indicator', 'Другой показатель']], drPlan)),
          pl.mode === 'cell' ? addr('Ячейка плана', pl, 'range', 'План читается с самого свежего листа.', {ph: 'Например: C3', cell: true}) : null,
          pl.mode === 'value' ? field('План, число', numInput(pl, 'value', 0, 100000000)) : null,
          pl.mode === 'indicator' ? field('Показатель плана', indSel) : null,
          field('Название линии', textInput(pl, 'name', 'План', 40)));
        dis(planBox);
      };
      const planOn = h('input', {type: 'checkbox'}); planOn.checked = !!pl.on;
      planOn.addEventListener('change', () => { pl.on = planOn.checked; drPlan(); upd(); });
      drPlan();
      step('Нарастание, подписи и план', null,
        checkInput(ind, 'cumulative', 'Складывать нарастающим итогом (факт по неделям копится)'),
        grid2(field('Подписи по оси X', selInput(ind, 'label_mode', [['dates', 'Даты недели: 10.11 – 14.11'], ['number', 'Номер недели'], ['title', 'Название листа']])),
          field('Название линии факта', textInput(ind, 'fact_name', 'Факт', 40))),
        field('Группировка точек', selInput(ind, 'group', [['week', 'По неделям'], ['month', 'По месяцам (удобно за год)']])),
        h('div', {class: 'hint'}, 'Чтобы увидеть плавный график за год, выберите сверху период «Этот год» и группировку «По месяцам».'),
        checkInput(ind, 'fill_weeks', 'Показывать недели без листа (пустыми) до конца периода'),
        h('label', {class: 'chk'}, planOn, 'Нарисовать линию плана'), planBox);
    }
    if (ind.type === 'calc') {
      const vars = h('div', {}), fx = h('textarea', {class: 'inp', rows: 3, spellcheck: 'false', placeholder: 'если(план > 0; факт / план * 100; 0)'});
      fx.value = ind.formula || '';
      fx.addEventListener('input', () => { ind.formula = fx.value; });
      const chips = h('div', {class: 'fchips'});
      const ins = t => { fx.setRangeText(t, fx.selectionStart, fx.selectionEnd, 'end'); fx.focus(); ind.formula = fx.value; fx.dispatchEvent(new Event('input', {bubbles: true})); };
      const dv = () => {
        vars.replaceChildren(...ind.vars.map((v, k) => {
          const sel = selectOf([['', '— показатель —'], ...numericInds(ind).map(i => [i.id, i.name])], v.indicator);
          sel.addEventListener('change', () => { v.indicator = sel.value; });
          return h('div', {class: 'rowx v'}, textInput(v, 'name', 'имя: факт', 30), sel,
            ro ? null : h('button', {class: 'btn danger', type: 'button', 'aria-label': 'Убрать', onclick: () => { ind.vars.splice(k, 1); dv(); dc(); upd(); }}, icon('close')));
        }));
        dis(vars);
      };
      const dc = () => chips.replaceChildren(
        ...ind.vars.filter(v => v.name).map(v => h('button', {class: 'fchip', type: 'button', onclick: () => ins(v.name)}, v.name)),
        ...['день', 'месяц', 'год', 'неделя', 'дней_в_месяце'].map(n => h('button', {class: 'fchip', type: 'button', title: 'Встроенная переменная', onclick: () => ins(n)}, n)),
        ...[['если(', 'если(условие; да; нет)'], ['и(', 'и(a; b)'], ['или(', 'или(a; b)'], ['не(', 'не(x)'], ['окр(', 'окр(x; знаков)'], ['мин(', 'мин(a; b)'], ['макс(', 'макс(a; b)'],
          ['сумма(', 'сумма(a; b)'], ['среднее(', 'среднее(a; b)'], ['модуль(', 'модуль(x)'], ['корень(', 'корень(x)']].map(([t, tip]) => h('button', {class: 'fchip fn', type: 'button', title: tip, onclick: () => ins(t)}, t.slice(0, -1) + '()')));
      dv(); dc();
      step('Из чего считаем', 'Каждой переменной — свой числовой показатель', vars,
        ro ? null : h('button', {class: 'btn', type: 'button', onclick: () => {
          if (ind.vars.length >= 12) return;
          ind.vars.push({name: ['факт', 'план', 'x', 'y', 'z'][ind.vars.length] || 'v' + (ind.vars.length + 1), indicator: ''}); dv(); dc(); upd();
        }}, icon('plus'), 'Добавить переменную'),
        numericInds(ind).length ? null : h('div', {class: 'hint'}, 'Сначала создайте показатели-числа («Одно число»), на которые будет ссылаться формула.'));
      step('Формула', 'Как в Экселе: + − * / ^ %, сравнения > < >= <= = <>, «и», «или», «если»',
        field('Формула', fx, 'Аргументы — через «;». Нажмите на имя или функцию ниже, чтобы вставить. Результат «истина/ложь» превращается в 1/0.'), chips,
        h('div', {class: 'hint'}, 'Примеры:  факт / план * 100   ·   если(план > 0; окр(факт / план * 100; 1); 0)   ·   если(или(факт > 100; день > 25); 1; 0)'),
        digitsField());
    }
    if (ind.type === 'pairs') {
      const extra = h('div', {});
      const dx = () => { extra.replaceChildren(...ind.extra.map((e, k) => h('div', {class: 'rowx'}, textInput(e, 'name', 'Название', 40), textInput(e, 'range', 'E5:E30', 200),
        ro ? null : h('button', {class: 'btn danger', type: 'button', onclick: () => { ind.extra.splice(k, 1); dx(); }}, icon('close'))))); dis(extra); };
      dx();
      const excl = h('input', {class: 'inp', value: ind.exclude.join(', '), placeholder: 'Итого, Среднее'});
      excl.addEventListener('input', () => { ind.exclude = excl.value.split(',').map(x => x.trim()).filter(Boolean); });
      step('Какие ячейки', 'Столбец подписей и столбец чисел',
        addr('Подписи', ind, 'labels', 'Столбец с названиями строк: A5:A30. «A5:A» — до конца столбца.'),
        addr('Значения', ind, 'values', 'Столбец с числами: D5:D30. «83,5%» и «1 234,5» читаются как числа.'),
        grid2(field('Название значения', textInput(ind, 'value_name', 'Например: Явка'), 'Видно в подсказках'), field('Единица', textInput(ind, 'unit', '%, шт., ч', 20))),
        addr('Итоги (для полос прогресса)', ind, 'totals', 'Необязательно: столбец «из скольки». Иначе полоса считается от «Полной длины».'),
        h('div', {class: 'fld'}, h('div', {class: 'lab'}, 'Дополнительные значения (для составных столбцов)'), extra,
          ro ? null : h('button', {class: 'btn', type: 'button', onclick: () => { ind.extra.push({name: 'Ряд', range: ''}); dx(); }}, icon('plus'), 'Добавить ряд')),
        field('Не показывать подписи', excl, 'Через запятую, например «Итого».'),
        grid2(field('Сортировка', selInput(ind, 'sort', [['none', 'Как в таблице'], ['desc', 'Большие сверху'], ['asc', 'Малые сверху']])), field('Только первые', numInput(ind, 'top', 0, 200), '0 — все')),
        grid2(field('Полная длина полосы', numInput(ind, 'max', 0, 1000000), 'Пусто — по самому большому. Для процентов — 100'), checkInput(ind, 'skip_zero', 'Скрывать строки с нулями')));
      step('Динамика по дате', 'Необязательно', dynBlock('колонку / строку'));
    }
    if (ind.type === 'counts') {
      const excl = h('input', {class: 'inp', value: (ind.exclude || []).join(', '), placeholder: 'Итого, Пусто'});
      excl.addEventListener('input', () => { ind.exclude = excl.value.split(',').map(x => x.trim()).filter(Boolean); });
      step('Что считаем', 'Числа складываются, текст считается по вхождениям',
        addr('Значения', ind, 'values', 'Столбец чисел (сложить) или текста (посчитать вхождения): N6:N42.'),
        addr('Подписи', ind, 'labels', 'Необязательно: столбец названий для каждой строки, например C6:C42.'),
        grid2(field('Название значения', textInput(ind, 'value_name', 'Например: Собрано'), field('Единица', textInput(ind, 'unit', 'шт.', 20)))),
        field('Не показывать подписи', excl, 'Через запятую.'),
        grid2(field('Сортировка', selInput(ind, 'sort', [['none', 'Как в таблице'], ['desc', 'Большие сверху'], ['asc', 'Малые сверху']])), field('Только первые', numInput(ind, 'top', 0, 200), '0 — все')),
        field('Полная длина полосы', numInput(ind, 'max', 0, 1000000), 'Пусто — по самому большому числу.'));
      step('Динамика по дате', 'Необязательно', dynBlock('колонку / строку'));
    }
    if (ind.type === 'planfact') {
      step('План и факт', 'Две ячейки одного листа',
        addr('План', ind, 'plan', 'Например, план месяца: данные!I2', {ph: 'Например: I2', single: true}),
        addr('Факт', ind, 'fact', 'Например, факт месяца: данные!J2', {ph: 'Например: J2', single: true}),
        grid2(field('Как считать план', selInput(ind, 'plan_agg', AGG_OPTS)), field('Как считать факт', selInput(ind, 'fact_agg', AGG_OPTS))),
        grid2(field('Подпись', textInput(ind, 'label', 'План', 40)), digitsField()));
    }
    if (ind.type === 'series') {
      const rows = h('div', {});
      const dr = () => { rows.replaceChildren(...ind.series.map((s, k) => h('div', {class: 'sec-card tight'},
        grid2(field('Название ряда', textInput(s, 'name', 'Факт', 40)), field('Цвет', selInput(s, 'color', COLOR_OPTS))),
        addr('Значения', s, 'range', null),
        h('div', {class: 'inl'}, checkInput(s, 'dashed', 'Пунктиром'), checkInput(s, 'area', 'С заливкой'),
          ro ? null : h('button', {class: 'btn danger', type: 'button', onclick: () => { ind.series.splice(k, 1); dr(); upd(); }}, icon('trash')))))); dis(rows); };
      dr();
      step('Какие ячейки', 'Подписи оси и ряды чисел', addr('Подписи оси', ind, 'labels', 'Например, названия недель: B1:M1'), rows,
        ro ? null : h('button', {class: 'btn', type: 'button', onclick: () => { ind.series.push({name: 'Ряд ' + (ind.series.length + 1), range: '', color: '', dashed: false, area: false}); dr(); }}, icon('plus'), 'Добавить ряд'));
    }
    if (ind.type === 'table') {
      const flt = h('div', {});
      const df = () => { flt.replaceChildren(...ind.filters.map((x, k) => h('div', {class: 'rowx f'}, textInput(x, 'col', 'Кол.', 4), selInput(x, 'op', OP_OPTS, df),
        (x.op === 'empty' || x.op === 'not_empty') ? h('span', {}) : textInput(x, 'value', 'Значение', 200),
        ro ? null : h('button', {class: 'btn danger', type: 'button', onclick: () => { ind.filters.splice(k, 1); df(); upd(); }}, icon('close'))))); dis(flt); };
      df();
      ind.sort = ind.sort || {col: '', dir: 'asc'};
      step('Какие ячейки', 'Диапазон таблицы вместе с шапкой',
        addr('Диапазон таблицы', ind, 'range', 'Вместе с шапкой: A1:H200. «A1:H» — до конца таблицы, пустые строки пропускаются.', {ph: 'A1:H200', single: true}),
        grid2(checkInput(ind, 'header', 'Первая строка — шапка'), field('Не больше строк', numInput(ind, 'limit', 1, 1000))),
        field('Какие колонки показывать', textInput(ind, 'columns', 'Пусто — все. Например: A,C-E', 80), 'Буквы колонок таблицы, как на листе.'));
      step('Фильтры и сортировка', 'Необязательно',
        h('div', {class: 'fld'}, h('div', {class: 'lab'}, 'Фильтры (строка попадает в таблицу, если подходит под ВСЕ)'), flt,
          ro ? null : h('button', {class: 'btn', type: 'button', onclick: () => { ind.filters.push({col: '', op: 'eq', value: ''}); df(); }}, icon('plus'), 'Добавить фильтр')),
        grid2(field('Сортировать по колонке', textInput(ind.sort, 'col', 'Например: C', 4)), field('Порядок', selInput(ind.sort, 'dir', [['asc', 'По возрастанию'], ['desc', 'По убыванию']]))),
        field('Фильтры для зрителей', textInput(ind, 'viewer_filters', 'Например: B,D', 40), 'Эти колонки получат выпадающий фильтр на виджете. Поиск есть всегда.'));
    }

    /* ------ живой предпросмотр ------ */
    const liveBody = h('div', {});
    const auto = h('input', {type: 'checkbox', class: 'keep'}); auto.checked = LIVE_AUTO;
    auto.addEventListener('change', () => { LIVE_AUTO = auto.checked; });
    const showBtn = h('button', {class: 'btn keep', type: 'button', disabled: true, title: 'Открыть лист и подсветить прочитанные ячейки', onclick: () => {
      let s = srcFull();
      if (!s && ind.type === 'calc') {
        const t = draft.find(i => i.id === ((ind.vars || [])[0] || {}).indicator);
        const ss = t && S.cfg.sources.find(x => x.id === t.source);
        s = ss ? (t.rule ? {...ss, rule: t.rule} : ss) : null;
      }
      if (!s) { toast('Нет таблицы для просмотра', 'err'); return; }
      openSheetPicker(s, (lastUsed[0] || {}).sheet || null, null, {highlight: lastUsed});
    }}, 'Показать на листе');
    const runBtn = h('button', {class: 'btn keep', type: 'button', onclick: () => run()}, icon('refresh'), 'Проверить');
    let seq = 0, timer = 0;
    async function run() {
      const n = ++seq;
      liveBody.replaceChildren(h('div', {class: 'hint'}, 'Считаю…'));
      const r = await bridge.call('test_indicator', ind, ind.type === 'calc' ? null : (srcFull() || null), S.personal.period, draft);
      if (n !== seq || !root.isConnected) return;
      lastUsed = r.ok ? (r.used || []) : [];
      showBtn.disabled = !lastUsed.length;
      liveBody.replaceChildren(previewOf(r));
    }
    const later = () => { upd(); if (!auto.checked) return; clearTimeout(timer); timer = setTimeout(run, 1000); };
    const del = h('button', {class: 'btn danger keep', type: 'button', onclick: () => {
      const u = usedBy(ind.id), u2 = usedByInd(ind.id);
      if (u.length) { err.textContent = `Показатель используют виджеты: ${u.slice(0, 3).map(w => '«' + w.title + '»').join(', ')}. Сначала переключите их.`; return; }
      if (u2.length) { err.textContent = `На него ссылаются другие показатели: ${u2.slice(0, 3).map(i => '«' + i.name + '»').join(', ')}.`; return; }
      if (!del.dataset.armed) { del.dataset.armed = '1'; del.replaceChildren(icon('trash'), 'Точно удалить?'); return; }
      draft.splice(draft.indexOf(ind), 1); selId = (draft[0] || {}).id || null; adding = !draft.length; err.textContent = ''; draw();
    }}, icon('trash'), 'Удалить');
    const dup = h('button', {class: 'btn keep', type: 'button', onclick: () => {
      const c = clone(ind); c.id = rid('ind'); c.name = ind.name + ' (копия)'; draft.push(c); selId = c.id; draw();
    }}, 'Дублировать');
    const live = h('div', {class: 'live'},
      h('div', {class: 'live-h'}, h('b', {}, 'Что получится сейчас'), h('label', {class: 'chk'}, auto, 'Сразу пересчитывать'), showBtn, runBtn),
      liveBody);

    upd();
    root.append(explain, ...steps, h('div', {class: 'btns'}, canEdit ? del : null, canEdit ? dup : null), live);
    dis(root);
    root.addEventListener('input', later);
    root.addEventListener('change', later);
    return root;
  }

  draw();
  pane.append(h('h3', {}, 'Показатели'), wrap, err,
    canEdit ? footer(h('button', {class: 'btn primary', onclick: async () => {
      const next = clone(S.cfg); next.indicators = draft;
      const r = await bridge.call('save_shared_config', next);
      if (!r.ok) { err.textContent = r.error || 'Не удалось сохранить'; return; }
      S.cfg = r.config; err.textContent = ''; ctx.markView(); toast('Показатели сохранены', 'ok');
    }}, 'Сохранить')) : null);
}

/* Результат «Проверить» у показателя */
function previewOf(r) {
  if (!r.ok) return h('div', {class: 'report bad'}, h('b', {}, 'Пока не получается'), h('div', {}, r.error || ''));
  const d = r.data, warn = (r.warnings || []).map(w => h('div', {class: 'warn-t'}, w));
  let body;
  if (r.type === 'value' || r.type === 'calc') body = h('div', {class: 'pv-num'}, d.value == null ? '—' : fmtNum(d.value), d.unit ? h('small', {}, d.unit) : null);
  else if (r.type === 'planfact') {
    const pct = d.plan ? Math.round(d.fact / d.plan * 1000) / 10 : null;
    body = h('div', {class: 'pv-num'}, d.fact == null ? '—' : fmtNum(d.fact), d.unit ? h('small', {}, d.unit) : null,
      h('div', {class: 'hint'}, `план: ${d.plan == null ? '—' : fmtNum(d.plan)}${d.unit ? ' ' + d.unit : ''}${pct == null ? '' : ` · ${pct}%`}`));
  }
  else if (r.type === 'pairs' || r.type === 'counts') {
    const tot = d.rows.some(x => x.total != null);
    body = h('div', {class: 'tbl-wrap pvw'}, h('table', {class: 'tbl pv'}, h('thead', {}, h('tr', {}, h('th', {}, 'Подпись'), d.categories.map(c => h('th', {}, c)), tot ? h('th', {}, 'Итог') : null)),
      h('tbody', {}, d.rows.slice(0, 40).map(x => h('tr', {}, h('td', {}, x.label), x.vals.map(v => h('td', {}, fmtNum(v))), tot ? h('td', {}, fmtNum(x.total)) : null)))));
  } else if (r.type === 'series') {
    body = h('div', {class: 'tbl-wrap pvw'}, h('table', {class: 'tbl pv'}, h('thead', {}, h('tr', {}, h('th', {}, ''), d.series.map(s => h('th', {}, s.name)))),
      h('tbody', {}, d.labels.slice(0, 60).map((lb, i) => h('tr', {}, h('td', {}, lb), d.series.map(s => h('td', {}, s.values[i] == null ? '—' : fmtNum(s.values[i]))))))));
  } else {
    body = h('div', {}, h('div', {class: 'hint'}, `Строк: ${d.total}`), h('div', {class: 'tbl-wrap pvw'}, h('table', {class: 'tbl pv'},
      h('thead', {}, h('tr', {}, d.columns.map(c => h('th', {}, c)))), h('tbody', {}, d.rows.slice(0, 30).map(x => h('tr', {}, x.map(c => h('td', {}, c))))))));
  }
  const used = (r.used || []).slice(0, 6).map(rectText);
  const ref = r.ref ? r.ref.split('-').reverse().join('.') : '';
  return h('div', {class: 'report ok'},
    h('div', {}, h('b', {}, 'Прочитано'), ref ? `  ·  на дату ${ref}` : '', r.sheets && r.sheets.length ? '  ·  лист: ' : '', ...(r.sheets || []).map(t => h('span', {class: 'chip-s on'}, t))),
    body, used.length ? h('div', {class: 'hint'}, 'Взято из: ' + used.join('; ')) : null, ...warn);
}
