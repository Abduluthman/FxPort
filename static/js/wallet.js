window.FxPortWallet = (() => {
  const watchers = new Map();
  async function requestJson(path, options = {}) { return FxPortApi.json(path, options); }
  function formatMoney(amount, currency) {
    const value = String(amount);
    if (!/^\d+(\.\d{1,2})?$/.test(value) || !/^[A-Z]{3}$/.test(currency || '')) throw new Error('Balance unavailable');
    const [whole, fraction = ''] = value.split('.');
    return new Intl.NumberFormat('en-NG', { style: 'currency', currency }).formatToParts(BigInt(whole)).map(part => part.type === 'fraction' ? fraction.padEnd(2, '0') : part.value).join('');
  }
  async function load(element) {
    if (!element) return;
    let view = watchers.get(element);
    if (!view) {
      const block = FxPortDom.element('div', '', 'wallet-detail'), reserved = FxPortDom.element('p'), checked = FxPortDom.element('p', '', 'muted'); checked.setAttribute('role', 'status');
      const refresh = FxPortDom.button('Refresh balance', () => load(element).catch(() => {}));
      block.append(reserved, FxPortDom.element('p', 'Reserved funds are held for unfinished orders or refunds and cannot be spent again.'), checked, refresh); element.after(block);
      view = { reserved, checked, refresh, revision: 0, hasData: false, last: 0 }; watchers.set(element, view);
    }
    const current = ++view.revision; view.refresh.disabled = true; view.checked.textContent = 'Checking balance…';
    try {
      if (window.FxPortSession && !FxPortSession.known()) await requestJson('/api/auth/profile');
      const wallet = await requestJson('/api/wallet'); if (current !== view.revision) return wallet;
      if (window.FxPortSession && !FxPortSession.checkSubject(wallet.session_subject)) throw new Error('The signed-in account changed. Sign in again before viewing this balance.');
      element.textContent = formatMoney(wallet.balance, wallet.currency); view.reserved.textContent = 'Reserved: ' + formatMoney(wallet.reserved, wallet.currency);
      element.dataset.amount = wallet.balance; element.dataset.currency = wallet.currency; view.hasData = true; view.last = performance.now();
      view.checked.textContent = 'Last checked ' + new Date(wallet.checked_at * 1000).toLocaleString() + '. This is a snapshot; refresh before relying on it.';
      return wallet;
    } catch (error) {
      if (current === view.revision) {
        if (!view.hasData) { element.textContent = 'Balance unavailable'; view.reserved.textContent = 'Reserved amount unavailable'; }
        view.checked.textContent = 'Could not refresh. ' + (view.hasData ? 'The displayed amounts may be out of date. ' : '') + error.message;
      }
      throw error;
    } finally { if (current === view.revision) { view.refresh.disabled = false; if (view.pending) { view.pending = false; load(element).catch(() => {}); } } }
  }
  function revalidate(force = false) {
    if (document.hidden || window.FxPortSession?.locked()) return;
    for (const [element, view] of watchers) { if (!element.isConnected) continue; if (view.refresh.disabled) { if (force) view.pending = true; continue; } if (force || performance.now() - view.last > 5000) load(element).catch(() => {}); }
  }
  window.addEventListener('focus', () => revalidate(true)); document.addEventListener('visibilitychange', () => revalidate(true));
  window.addEventListener('pageshow', event => { if (event.persisted) revalidate(true); });
  window.addEventListener('online', () => revalidate(true)); window.addEventListener('fxport:session-restored', () => revalidate(true));
  window.FxPortFinancial?.addEventListener('message', event => { if (event.data === 'changed') revalidate(true); }); window.addEventListener('fxport:financial-changed', () => revalidate(true));
  return { requestJson, formatMoney, load };
})();
