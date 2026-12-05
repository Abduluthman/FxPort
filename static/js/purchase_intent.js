/* Opaque retry references only: never auth credentials, identity, prices or activation data. */
window.FxPortPurchase = (() => {
  const name = 'fxport.purchase.intent.v1'; let owner = null, available = true;
  const storageKey = () => name + '.' + owner;
  function read() {
    try {
      const raw = localStorage.getItem(storageKey()); if (!raw) return null;
      const value = JSON.parse(raw);
      if (value.owner !== owner) return null;
      if (!/^[a-f0-9]{32}$/.test(value.quote) || !/^[a-f0-9-]{36}$/.test(value.key) || !Number.isFinite(value.expires)) throw new Error('Invalid intent');
      return { owner, quote: value.quote, key: value.key, expires: value.expires };
    } catch { available = false; return null; }
  }
  function identify(id) { owner = String(id); try { localStorage.setItem(name + '.probe', '1'); localStorage.removeItem(name + '.probe'); } catch { available = false; } return available; }
  function remember(quote, key) {
    if (!available || owner === null) throw new Error('Safe purchase recovery needs browser storage. Enable storage for FxPort, then reload before purchasing.');
    const value = { owner, quote: quote.reference, key, expires: quote.expires_at }; localStorage.setItem(storageKey(), JSON.stringify(value)); return value;
  }
  function forget() { try { const value = read(); if (value) localStorage.removeItem(storageKey()); } catch {} }
  async function exclusive(action) {
    if (!navigator.locks) throw new Error('This browser cannot coordinate purchases safely across tabs. Use an up-to-date supported browser.');
    return navigator.locks.request('fxport.purchase.' + owner, { ifAvailable: true }, lock => { if (!lock) throw new Error('A purchase is being submitted in another tab. Check your orders first.'); return action(); });
  }
  window.addEventListener('storage', event => { if (owner !== null && event.key === storageKey()) window.dispatchEvent(new Event('fxport:purchase-changed')); });
  return { identify, read, remember, forget, exclusive, available: () => available && !!navigator.locks };
})();
