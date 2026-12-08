/* ===== Окна запуска: проверка, вход, пароль, сообщения ===== */
const S = {
  appVersion: '', versionOk: null, versionNewer: false, boot: null, sectionId: null,
  role: null, roleTitle: '', roleColor: '', account: '', isGod: false, perms: [],
  cfg: null, personal: null, tabId: null, edit: false,
  data: {}, cats: {}, overlay: null, kiosk: false, updatedAt: null,
};
const can = p => S.perms.includes(p);
/* Кто вошёл: ответ Python (get_dashboard и ответы окна «Доступ») → состояние интерфейса */
function applyIdentity(r) {
  S.role = r.role; S.roleTitle = r.role_title; S.roleColor = r.role_color || '';
  S.account = r.account || ''; S.isGod = !!r.is_god; S.perms = r.perms || [];
}
const roleStyle = () => S.isGod ? {} : (S.roleColor ? {color: S.roleColor, background: `color-mix(in srgb, ${S.roleColor} 14%, transparent)`} : {});

const versionText = () => S.appVersion + (S.versionOk === true && S.versionNewer ? ' (Новейшая)' : '');

function brandBlock() {
  const cls = S.versionOk === true ? 'ok' : S.versionOk === false ? 'bad' : '';
  return h('div', {class: 'brand'},
    h('div', {class: 'shields'}, shield(), shield(), shield()),
    h('div', {class: 'by'}, 'Made by XV'),
    S.appVersion ? h('div', {class: 'ver ' + cls}, 'Version ' + versionText()) : null);
}

function screenBoot() {
  mount(h('div', {class: 'auth'}, brandBlock(),
    h('div', {class: 'boot'}, h('div', {class: 'spinner'}), h('div', {}, 'Загрузка...'))));
}

function screenLogin() {
  mount(h('div', {class: 'auth'}, brandBlock(),
    h('h1', {}, 'Выберите учётную запись:'),
    h('button', {class: 'opt on', id: 'opt-user', onclick: loginUser}, 'Пользователь'),
    h('button', {class: 'opt', id: 'opt-other', onclick: screenPassword}, 'Другая учётная запись')));
}

async function loginUser() {
  const r = await bridge.call('login_user');
  if (!r.ok) { toast(r.error || 'Не удалось войти', 'err'); return; }
  await enterMain();
}

function screenPassword() {
  const input = h('input', {type: 'password', id: 'pw', autocomplete: 'off', spellcheck: 'false', 'aria-label': 'Пароль'});
  const eye = h('button', {type: 'button', title: 'Показать пароль', 'aria-label': 'Показать пароль'}, icon('eye', 'ic big'));
  const err = h('div', {class: 'pw-err', id: 'pw-err', role: 'alert'});
  const box = h('div', {class: 'field-pw'}, input, eye);
  const go = h('button', {class: 'opt on', id: 'pw-go', style: {marginTop: '22px'}}, 'Войти');
  let busy = false;

  eye.onclick = () => {
    const show = input.type === 'password';
    input.type = show ? 'text' : 'password';
    eye.replaceChildren(icon(show ? 'eyeoff' : 'eye'));
    input.focus();
  };
  async function submit() {
    if (busy) return;
    busy = true; go.disabled = true;
    const r = await bridge.call('login_password', input.value);
    busy = false; go.disabled = false;
    if (r.ok) { await enterMain(); return; }
    box.classList.add('err');
    err.textContent = r.locked ? `Слишком много попыток. Подождите ${r.locked} с.` : (r.error || 'Не удалось войти');
    input.select();
  }
  input.addEventListener('input', () => { box.classList.remove('err'); err.textContent = ''; });
  input.addEventListener('keydown', e => { if (e.key === 'Enter') submit(); });
  go.onclick = submit;

  mount(h('div', {class: 'auth'}, brandBlock(), h('h1', {}, 'Введите пароль'), box, err, go,
    h('button', {class: 'opt', onclick: screenLogin}, 'Назад')));
  input.focus();
}

/* ---- Сообщения: нет интернета, ПО не работает, нужна новая версия ---- */
const MSG_ICON = {
  warn: ['rgba(242,168,138,.14)', 'var(--peach)'],
  x: ['rgba(255,122,133,.13)', 'var(--bad)'],
  up: ['rgba(122,162,255,.14)', 'var(--blue)'],
};

function screenMessage(kind, r) {
  r = r || {};
  const defs = {
    no_internet: {ic: 'warn', title: 'Нет подключения к интернету', text: 'Проверьте подключение к интернету.',
      buttons: [['Повторить', true, runBoot], ['Закрыть', false, closeApp]]},
    blocked: {ic: 'x', title: 'ПО не работает', text: 'Обратитесь к разработчику приложения.',
      buttons: [['Закрыть', true, closeApp]]},
    update_required: {ic: 'up', title: 'Доступна новая версия',
      text: `Ваша версия ${r.app_version}, в таблице доступа указана ${r.table_version}. Обновите программу, чтобы продолжить.`,
      buttons: [['Обновить', true, doUpdate], ['Закрыть', false, closeApp]]},
  };
  const d = defs[kind] || defs.blocked;
  const [bg, fg] = MSG_ICON[d.ic];
  const note = h('div', {class: 'note', id: 'msg-note'});
  async function doUpdate() {
    const x = await bridge.call('request_update');
    note.textContent = x.ok ? 'Обновление запущено.' : (x.error || 'Обновить не удалось.');
  }
  mount(h('div', {class: 'auth'}, brandBlock(),
    h('div', {class: 'ico', style: {background: bg, color: fg}}, icon(d.ic, 'ic big')),
    h('h2', {}, d.title),
    h('p', {class: 'lead'}, d.text),
    r.detail ? h('p', {class: 'lead', style: {fontSize: '13.5px', marginTop: '-4px'}}, r.detail) : null,
    r.code && kind !== 'update_required' ? h('div', {class: 'code'}, 'Код: ' + r.code) : h('div', {class: 'code'}),
    d.buttons.map(([label, primary, fn]) => h('button', {class: 'opt sm' + (primary ? ' on' : ''), onclick: fn}, label)),
    note));
}

async function closeApp() {
  const r = await bridge.call('close_app');
  if (!r.ok) toast(r.error || 'Закрыть окно не удалось', 'err');
  else if (!window.__closeNoop) { try { window.close(); } catch (e) { /* в браузере не закрывается */ } }
}
