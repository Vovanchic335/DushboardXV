/* ===== Трансляция на ТВ: поиск телевизоров, запуск потока, ссылка для браузера ===== */
let _castPoll = null;
let _castBusy = false;      // идёт поиск или запуск — второй раз не нажимаем
let _castDevs = null;       // последний ответ cast_devices
let _castKey = '';          // состояние потока на прошлом опросе
let _castLive = null;       // {running, device} — для подсветки кнопки в шапке
let _castWatch = null;      // фоновый опрос состояния, пока открыт дашборд

/* Кнопка в шапке показывает, что показ идёт: видно, даже если панель закрыта */
function castApplyBadge() {
  const b = document.getElementById('btn-cast');
  if (!b) return;
  const on = !!(_castLive && _castLive.running);
  b.classList.toggle('on', on);
  b.title = on
    ? 'Идёт показ' + (_castLive.device ? ` на «${_castLive.device}»` : '') + '. Нажмите, чтобы остановить'
    : 'Трансляция на телевизор';
  b.setAttribute('aria-label', b.title);
}

/* Тихий опрос раз в 6 с: не чаще, чтобы не мешать работе с данными */
function castWatchStart() {
  if (_castWatch) return;
  const tick = async () => {
    const r = await bridge.call('cast_status');
    if (!r.ok) return;
    const was = !!(_castLive && _castLive.running);
    _castLive = {running: !!r.running, device: r.device || ''};
    if (was !== _castLive.running || was) castApplyBadge();
  };
  _castWatch = setInterval(tick, 6000);
  tick();
}

/* Копирование в буфер: в pywebview нет гарантированного clipboard API */
function _castCopy(text) {
  if (!text) return;
  const done = () => toast('Скопировано', 'ok');
  const fallback = () => {
    const ta = h('textarea', {style: {position: 'fixed', left: '-9999px', top: '0'}});
    ta.value = text;
    document.body.append(ta);
    ta.select();
    try { document.execCommand('copy'); done(); }
    catch (_) { toast('Скопируйте вручную: ' + text, 'err'); }
    ta.remove();
  };
  if (navigator.clipboard && navigator.clipboard.writeText) {
    navigator.clipboard.writeText(text).then(done, fallback);
  } else fallback();
}

function openCastPanel() {
  if (S.overlay && S.overlay.el.querySelector('.cast-pane')) { closeOverlay(); return; }
  _castKey = '';

  let st = {ok: true, running: false};
  const live = h('div', {class: 'cast-live', style: {display: 'none'}});
  const warn = h('div', {class: 'cast-warns'});
  const list = h('div', {class: 'cast-list'});
  const link = h('div', {class: 'cast-link'});
  const mira = h('div', {class: 'cast-sec'});
  const scanBtn = h('button', {class: 'btn', onclick: () => scan()}, 'Найти телевизоры');
  const stopBtn = h('button', {class: 'btn danger', onclick: () => stop(), style: {display: 'none'}}, 'Остановить показ');

  const pane = h('div', {class: 'pane cast-pane'},
    h('div', {class: 'cast-head'}, icon('cast'), h('h2', {}, 'Трансляция на телевизор'),
      h('button', {class: 'pill icon', title: 'Закрыть', 'aria-label': 'Закрыть', onclick: () => closeOverlay()}, icon('x'))),
    h('div', {class: 'hint'}, 'Показывается только окно программы, остальные окна и рабочий стол на телевизор не попадают. Компьютер и телевизор должны быть в одной сети — интернет для показа не нужен.'),
    live, warn,
    h('div', {class: 'cast-sec'},
      h('div', {class: 'cast-sec-head'}, h('b', {}, 'Телевизоры в сети'), scanBtn), list),
    h('div', {class: 'cast-sec'},
      h('div', {class: 'cast-sec-head'}, h('b', {}, 'Через браузер на телевизоре')), link),
    mira,
    h('div', {class: 'foot'}, stopBtn,
      h('button', {class: 'btn', onclick: () => closeOverlay()}, 'Закрыть')));

  /* ----- отрисовка ----- */
  function renderLive() {
    const on = !!st.running;
    stopBtn.style.display = on ? '' : 'none';
    live.style.display = on ? '' : 'none';
    if (!on) { live.replaceChildren(); return; }
    const where = st.device ? `на «${st.device}»` : 'на телевизоре';
    const sub = [st.ip && st.port ? `${st.ip}:${st.port}` : '', st.audio ? 'со звуком' : 'без звука']
      .filter(Boolean).join(' · ');
    live.replaceChildren(
      h('div', {class: 'cast-live-ic'}, icon('tv')),
      h('div', {class: 'cast-live-txt'}, h('b', {}, 'Показ идёт ' + where),
        h('span', {}, sub),
        h('span', {class: 'cast-live-note'}, 'Окно программы не сворачивайте и не перекрывайте — на телевизор идёт именно оно.')),
      h('span', {class: 'cast-dot'}));
  }

  function renderLink() {
    if (!st.running || !st.url) {
      link.replaceChildren(
        h('div', {class: 'hint'}, 'Если на телевизоре есть браузер (Chrome, TV Bro, «Интернет» на Samsung/LG), откройте в нём страницу показа и нажмите на ТВ одну кнопку.'),
        h('button', {class: 'btn', onclick: () => startLink()}, 'Запустить поток и получить ссылку'));
      return;
    }
    link.replaceChildren(
      h('div', {class: 'cast-urlrow'},
        h('input', {class: 'inp', readonly: true, value: st.url, 'aria-label': 'Адрес страницы показа'}),
        h('button', {class: 'btn', title: 'Скопировать ссылку', 'aria-label': 'Скопировать ссылку',
          onclick: () => _castCopy(st.url)}, icon('copy'))),
      h('div', {class: 'hint'}, 'Введите этот адрес в браузере телевизора — страница откроется сразу с кнопкой «Показать экран».'));
  }

  function warnBox(text, cmd) {
    return h('div', {class: 'cast-warn'}, icon('warn'),
      h('div', {class: 'cast-warn-txt'}, text),
      cmd ? h('button', {class: 'btn', style: {flex: 'none'}, title: 'Скопировать команду',
        'aria-label': 'Скопировать команду', onclick: () => _castCopy(cmd)}, icon('copy')) : null);
  }

  function renderWarns() {
    const out = [];
    if (st.ffmpeg === false) {
      out.push(warnBox('Не найден ffmpeg — без него поток не собрать. Установите его и перезапустите программу.',
        'winget install --id Gyan.FFmpeg -e'));
    }
    if (_castDevs && _castDevs.wifi === false) {
      out.push(warnBox('Wi-Fi адаптер не найден. Если телевизор в Wi-Fi, а компьютер по кабелю — они должны быть в одной подсети роутера.'));
    }
    if (st.hls_js === false) {
      out.push(warnBox('Встроенной копии hls.js нет: телевизору понадобится интернет, чтобы плеер подгрузил библиотеку.'));
    }
    if (st.running && st.audio_possible === false) {
      out.push(warnBox('Звук в поток не передаётся: в этой сборке ffmpeg нет захвата звука Windows (WASAPI).'));
    }
    if (!st.running && st.window === false) {
      out.push(warnBox('Окно программы не найдено — транслируется только оно. Разверните окно и попробуйте снова.'));
    }
    warn.replaceChildren(...out);
  }

  function castRow(c) {
    const on = st.running && st.device === c.name;
    const b = h('button', {class: 'btn' + (on ? '' : ' primary'), onclick: () => play(c)},
      on ? 'Идёт показ' : 'Показать');
    return h('div', {class: 'cast-dev' + (on ? ' on' : '')}, icon('tv'),
      h('div', {class: 'cast-dev-txt'}, h('b', {}, c.name),
        h('span', {}, [c.model, c.host].filter(Boolean).join(' · '))), b);
  }

  function renderDevices() {
    if (!_castDevs) {
      list.replaceChildren(h('div', {class: 'cast-empty'},
        'Нажмите «Найти телевизоры» — поиск занимает до 7 секунд.'));
      return;
    }
    const rows = (_castDevs.chromecast || []).map(castRow);
    if (!rows.length) {
      rows.push(h('div', {class: 'cast-empty'},
        'Chromecast / Android TV не найдены. Включите телевизор, проверьте, что он в той же сети, и нажмите «Найти снова».'));
    }
    list.replaceChildren(...rows);
  }

  function renderMira() {
    const d = _castDevs;
    if (!d) {                     // ещё не проверяли: не пугаем «недоступно» раньше времени
      mira.replaceChildren(
        h('div', {class: 'cast-sec-head'}, h('b', {}, 'Зеркало экрана (Miracast)'),
          h('button', {class: 'btn', disabled: true}, 'Открыть панель Windows')),
        h('div', {class: 'hint'}, 'Проверяю Wi-Fi Direct на этом компьютере…'));
      return;
    }
    const supported = !!d.miracast_supported;
    const chips = (d.miracast || []).map(x => h('span', {class: 'chip-s on'}, x.name));
    mira.replaceChildren(
      h('div', {class: 'cast-sec-head'}, h('b', {}, 'Зеркало экрана (Miracast)'),
        h('button', {class: 'btn', disabled: !supported, onclick: () => openMira()}, 'Открыть панель Windows')),
      h('div', {class: 'hint'}, supported
        ? 'Windows умеет зеркалить экран сам (Win+K). Программа откроет системную панель «Подключить» — выберите в ней телевизор.'
        : 'Windows не видит Wi-Fi Direct на этом компьютере, поэтому зеркалирование недоступно. Используйте Chromecast или браузер на телевизоре.'),
      chips.length ? h('div', {class: 'cast-chips'}, chips) : null);
  }

  /* ----- действия ----- */
  async function refresh() {
    if (!pane.isConnected) return;
    const r = await bridge.call('cast_status');
    if (!r.ok || !pane.isConnected) return;
    // опрос идёт каждые 2.5 с: перерисовываем только при изменении, иначе клик не успевает попасть в кнопку
    const key = [r.running, r.device, r.url, r.audio, r.ip, r.port, r.ffmpeg, r.hls_js,
      r.audio_possible, r.window].join('|');
    _castLive = {running: !!r.running, device: r.device || ''};
    castApplyBadge();
    if (key === _castKey) return;
    _castKey = key;
    st = r;
    renderLive(); renderLink(); renderWarns();
    if (_castDevs) renderDevices();
  }

  async function scan() {
    if (_castBusy) return;
    _castBusy = true;
    scanBtn.disabled = true;
    scanBtn.textContent = 'Ищу…';
    list.replaceChildren(h('div', {class: 'cast-empty'}, 'Сканирую сеть — до 7 секунд…'));
    const r = await bridge.call('cast_devices');
    _castBusy = false;
    if (!pane.isConnected) return;
    scanBtn.disabled = false;
    scanBtn.textContent = 'Найти снова';
    if (!r.ok) {
      list.replaceChildren(h('div', {class: 'cast-empty'}, r.error || 'Поиск не удался'));
      return;
    }
    _castDevs = r;
    renderDevices(); renderMira(); renderWarns();
    const n = (r.chromecast || []).length;
    if (!n) toast('Телевизоры не найдены. Включён ли ТВ и та же ли это сеть?');
  }

  async function play(c) {
    if (_castBusy) return;
    _castBusy = true;
    list.classList.add('busy');
    toast(`Запускаю поток на «${c.name}»…`);
    const r = await bridge.call('cast_start', c.id, 'chromecast', false);
    _castBusy = false;
    list.classList.remove('busy');
    if (!pane.isConnected) return;
    if (!r.ok) { toast(r.error || 'Телевизор не принял поток', 'err'); await refresh(); return; }
    toast(`Показ на «${r.device || c.name}»`, 'ok');
    _castKey = '';                // заставляем перерисовать статус, даже если поля совпали
    await refresh();
  }

  async function startLink() {
    if (_castBusy) return;
    _castBusy = true;
    link.classList.add('busy');
    const r = await bridge.call('cast_start', '', 'link', false);
    _castBusy = false;
    link.classList.remove('busy');
    if (!pane.isConnected) return;
    if (!r.ok) { toast(r.error || 'Не удалось запустить поток', 'err'); await refresh(); return; }
    _castKey = '';
    await refresh();
    if (st.url) _castCopy(st.url);
  }

  async function stop() {
    await bridge.call('cast_stop');
    if (!pane.isConnected) return;
    toast('Показ остановлен');
    await refresh();
  }

  async function openMira() {
    const r = await bridge.call('cast_start', '', 'miracast');
    if (!r.ok) { toast(r.error || 'Не удалось открыть панель «Подключить»', 'err'); return; }
    toast('Выберите телевизор в панели «Подключить»');
  }

  /* ----- открытие ----- */
  const modal = h('div', {class: 'modal cast-modal', role: 'dialog', 'aria-label': 'Трансляция на телевизор'}, pane);
  openOverlay(modal, {onClose: () => {
    if (_castPoll) { clearInterval(_castPoll); _castPoll = null; }
  }});
  renderDevices(); renderMira(); refresh();
  setTimeout(() => { if (pane.isConnected) scan(); }, 150);   // сразу ищем: главное действие — выбор ТВ
  _castPoll = setInterval(refresh, 2500);
}
