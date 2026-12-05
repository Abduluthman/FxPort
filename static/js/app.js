window.FxPortFinancial = (() => { try { return typeof BroadcastChannel === 'function' ? new BroadcastChannel('fxport-financial-changes') : null; } catch { return null; } })();
window.FxPortDom = {
  element(tag, text = '', className = '') {
    const node = document.createElement(tag); node.textContent = text == null ? '' : String(text);
    if (className) node.className = className; return node;
  },
  button(text, action) { const node = this.element('button', text, 'btn btn-secondary'); node.type = 'button'; node.addEventListener('click', action); return node; },
};
window.FxPortActions = (() => {
  const busy = new WeakSet();
  async function run(owner, action) {
    if (busy.has(owner)) return;
    busy.add(owner); owner.setAttribute('aria-busy', 'true');
    const buttons = owner.matches('button') ? [owner] : [...owner.querySelectorAll('button')];
    const original = buttons.map(button => button.disabled); buttons.forEach(button => { button.disabled = true; });
    try { return await action(); }
    finally { busy.delete(owner); owner.setAttribute('aria-busy', 'false'); buttons.forEach((button, i) => { button.disabled = original[i]; }); }
  }
  return { run, busy: owner => busy.has(owner) };
})();
window.FxPortApi = (() => {
  const privatePages = new Set(['/dashboard', '/wallet', '/fund-wallet', '/esim', '/transactions', '/profile', '/orders', '/admin/orders', '/admin']);
  function safeNext(value) { return privatePages.has(value) ? value : null; }
  function csrf() { const value = document.cookie.split('; ').find(item => item.startsWith('csrf_access_token=')); return value ? decodeURIComponent(value.slice('csrf_access_token='.length)) : ''; }
  function uncertain(message, write, code) { const error = new Error(message); error.uncertain = write; error.code = code; return error; }
  async function request(path, options = {}) {
    if (!path.startsWith('/api/') || path.includes('\\')) throw new Error('Invalid API path');
    const { timeoutMs, sessionHandling = true, signal, ...settings } = options;
    const write = !['GET', 'HEAD', 'OPTIONS'].includes((settings.method || 'GET').toUpperCase());
    const duration = timeoutMs ?? (write ? 30000 : 20000);
    if (!Number.isFinite(duration) || duration < 1 || duration > 60000) throw new Error('Invalid request deadline');
    const controller = new AbortController(); let timer, cancel;
    const deadline = new Promise((_, reject) => {
      timer = setTimeout(() => { controller.abort(); reject(uncertain(write ? 'Confirmation is taking too long. The action may have completed. Check its status before starting another.' : 'The request took too long. Try loading the information again.', write, 'REQUEST_TIMEOUT')); }, duration);
      cancel = () => { controller.abort(); reject(uncertain('Request interrupted. Check the result before repeating a submitted action.', write, 'REQUEST_INTERRUPTED')); };
      if (signal?.aborted) cancel(); else signal?.addEventListener('abort', cancel, { once: true });
    });
    try {
      // Buffer under the same deadline: stalled JSON/blob bodies must also recover.
      const work = (async () => {
        const raw = await fetch(path, { ...settings, credentials: 'same-origin', signal: controller.signal, headers: { ...settings.headers, 'X-CSRF-TOKEN': csrf() } });
        const bytes = await raw.arrayBuffer();
        return new Response([204, 205, 304].includes(raw.status) ? null : bytes, { status: raw.status, statusText: raw.statusText, headers: raw.headers });
      })();
      const response = await Promise.race([work, deadline]);
      if (response.status === 401 && privatePages.has(location.pathname) && sessionHandling) {
        if (window.FxPortSession?.known()) window.FxPortSession.requireSignIn();
        else location.assign('/login?expired=1&next=' + encodeURIComponent(location.pathname));
      }
      return response;
    } catch (error) {
      if (error.code) throw error;
      throw uncertain('Connection lost. Try again. If you submitted a payment or order, check its history before starting another.', write, 'CONNECTION_LOST');
    } finally { clearTimeout(timer); signal?.removeEventListener('abort', cancel); }
  }
  async function json(path, options = {}) {
    const response = await request(path, options);
    let data;
    try { data = await response.json(); }
    catch { throw uncertain('The response could not be confirmed. Check the result before repeating a submitted action.', !['GET', 'HEAD'].includes((options.method || 'GET').toUpperCase()), 'INVALID_RESPONSE'); }
    if (!response.ok) {
      const error = new Error(data.error || 'The request could not be completed.'); error.reference = data.reference; error.requestId = response.headers.get('X-Request-ID'); error.status = response.status; if (typeof data.code === 'string') error.code = data.code; throw error;
    }
    if (path === '/api/auth/profile') window.FxPortSession?.identify(data);
    if ((options.method || 'GET').toUpperCase() !== 'GET' && /^\/api\/(orders|payments|admin\/refunds)(?:\/|$)/.test(path)) { window.FxPortFinancial?.postMessage('changed'); window.dispatchEvent(new Event('fxport:financial-changed')); }
    return data;
  }
  function post(path, data, options = {}) { return json(path, { ...options, method: 'POST', headers: { ...options.headers, 'Content-Type': 'application/json' }, body: JSON.stringify(data) }); }
  async function download(path, filename) {
    const response = await request(path, { timeoutMs: 60000 });
    if (!response.ok) throw new Error((await response.json()).error || 'Download unavailable');
    const url = URL.createObjectURL(await response.blob()), anchor = document.createElement('a'); anchor.href = url; anchor.download = filename; anchor.click(); setTimeout(() => URL.revokeObjectURL(url), 30000);
  }
  async function logout() { await post('/api/auth/logout', {}); location.assign('/login'); }
  return { request, json, post, download, logout, safeNext };
})();
window.showLoading = (show = true) => { const node = document.getElementById('loading'); if (node) node.style.display = show ? 'flex' : 'none'; node?.setAttribute('aria-hidden', String(!show)); };
window.notify = message => {
  let container = document.getElementById('notifications') || document.getElementById('page-status');
  if (!container) { container = FxPortDom.element('div'); document.body.append(container); }
  const node = FxPortDom.element('div', message, 'notification'); container.append(node); setTimeout(() => node.remove(), 6000);
};
document.addEventListener('DOMContentLoaded', async () => {
  try { ['token', 'role', 'currency', 'kycBannerDismissed'].forEach(key => localStorage.removeItem(key)); } catch {}
  document.getElementById('logout-btn')?.addEventListener('click', event => FxPortActions.run(event.currentTarget, () => FxPortApi.logout()).catch(error => notify(error.message)));
  const toggle = document.getElementById('notif-toggle'), panel = document.getElementById('notif-panel'), list = document.getElementById('notif-list');
  const close = () => { panel?.classList.add('hidden'); toggle?.setAttribute('aria-expanded', 'false'); };
  // Interaction bindings never depend on a successful profile/notification request.
  document.addEventListener('keydown', event => { if (event.key === 'Escape' && panel && !panel.classList.contains('hidden')) { event.preventDefault(); close(); toggle?.focus(); } });
  let revision = 0, notificationCursor = null, notificationBusy = false, notificationReload = false;
  async function loadNotifications(append = false) {
    if (!list) return;
    if (notificationBusy) { if (!append) notificationReload = true; return; }
    notificationBusy = true; const current = ++revision; list.setAttribute('aria-busy','true');
    try {
      const result = await FxPortApi.json('/api/v2/notifications?limit=20' + (append && notificationCursor ? '&cursor=' + encodeURIComponent(notificationCursor) : ''));
      if (current !== revision) return;
      list.querySelectorAll('[data-notification-more]').forEach(node => node.remove());
      if (!append) list.replaceChildren();
      if (!result.items.length && !append) list.append(FxPortDom.element('div','No notifications','empty-state'));
      for (const item of result.items) {
        const node = FxPortDom.element('div','','notif-item'); node.append(FxPortDom.element('strong',item.title),FxPortDom.element('div',item.message));
        if (!item.is_read) node.append(FxPortDom.button('Mark read',event => FxPortActions.run(event.currentTarget,async () => { await FxPortApi.post(`/api/notifications/${encodeURIComponent(item.id)}/read`,{}); await loadNotifications(); toggle?.focus(); }).catch(error => notify(error.message))));
        list.append(node);
      }
      notificationCursor = result.next_cursor;
      if (notificationCursor) { const more = FxPortDom.button('Load older notifications',() => loadNotifications(true)); more.dataset.notificationMore = 'true'; list.append(more); }
      const badge = document.getElementById('notif-badge'); if (badge) { badge.textContent = String(result.total_unread); badge.classList.toggle('hidden',result.total_unread===0); }
      toggle?.setAttribute('aria-label',result.total_unread ? `Notifications, ${result.total_unread} unread` : 'Notifications');
    } catch (error) {
      if (current !== revision) return;
      if (append) { notify('Older notifications unavailable. '+error.message); }
      else { const block = FxPortDom.element('div','','empty-state'); block.append(FxPortDom.element('p','Notifications unavailable. '+error.message),FxPortDom.button('Retry notifications',() => loadNotifications())); list.replaceChildren(block); }
    } finally { notificationBusy = false; if (current===revision) list.setAttribute('aria-busy','false'); if (notificationReload) { notificationReload = false; await loadNotifications(); } }
  }
  toggle?.addEventListener('click', () => { const open = panel.classList.contains('hidden'); panel.classList.toggle('hidden', !open); toggle.setAttribute('aria-expanded', String(open)); if (open) loadNotifications(); });
  if (!FxPortApi.safeNext(location.pathname)) return;
  try {
    const profile = await FxPortApi.json('/api/auth/profile', { sessionHandling: location.pathname !== '/esim' });
    const controls = document.getElementById('auth-controls'), nav = document.getElementById(profile.role === 'admin' ? 'admin-nav' : 'user-nav');
    if (controls) controls.style.display = 'flex'; if (nav) nav.style.display = 'flex';
    if (location.pathname.startsWith('/admin') && profile.role !== 'admin') { location.assign('/dashboard'); return; }
    await loadNotifications();
  } catch (error) { if (location.pathname !== '/esim' || error.status !== 401) notify(error.message); }
});
