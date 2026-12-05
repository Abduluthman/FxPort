document.addEventListener('DOMContentLoaded', () => {
  const status = document.getElementById('page-status'), consume = document.getElementById('consume-link'), request = document.getElementById('request-link');
  let active = null, revision = 0, busy = false;
  function initialize() {
    if (!location.hash) return;
    const fragment = new URLSearchParams(location.hash.slice(1)), token = fragment.get('token'), purpose = fragment.get('purpose');
    history.replaceState(null, '', '/account'); revision++;
    document.getElementById('new-password').value = '';
    active = token && /^[A-Za-z0-9_-]{20,200}$/.test(token) && ['reset_password', 'verify_email', 'change_email'].includes(purpose) ? { token, purpose } : null;
    consume.hidden = !active; document.getElementById('new-password-label').hidden = purpose !== 'reset_password';
    document.getElementById('new-password').required = !!active && purpose === 'reset_password';
    status.textContent = active ? 'Review this confirmation before continuing.' : 'This link is incomplete or invalid. Request a new link below.';
  }
  function freeze(value) { busy = value; for (const form of [consume, request]) { form.setAttribute('aria-busy', String(value)); form.querySelectorAll('button').forEach(button => { button.disabled = value; }); } }
  consume.addEventListener('submit', async event => {
    event.preventDefault(); if (busy || !active) return;
    const current = revision, link = active, password = document.getElementById('new-password'); const value = password.value; password.value = '';
    freeze(true); status.textContent = 'Confirming your link…';
    try {
      const result = await FxPortApi.post('/api/auth/consume-link', { ...link, password: value });
      if (current !== revision) return;
      active = null; consume.hidden = true; status.textContent = result.message;
    } catch (error) {
      if (current !== revision) return;
      if (error.uncertain) { active = null; consume.hidden = true; status.textContent = 'Confirmation may have completed. Try signing in before requesting another link.'; }
      else status.textContent = error.message + ' You can request a fresh link below.';
    } finally { freeze(false); }
  });
  request.addEventListener('submit', async event => {
    event.preventDefault(); if (busy) return;
    const current = revision; freeze(true); status.textContent = 'Requesting your link…';
    try {
      const result = await FxPortApi.post('/api/auth/request-link', { email: document.getElementById('email').value, purpose: document.getElementById('purpose').value });
      if (current === revision) status.textContent = result.message;
    } catch (error) { if (current === revision) status.textContent = error.message; }
    finally { freeze(false); }
  });
  window.addEventListener('hashchange', initialize);
  window.addEventListener('pageshow', event => { if (event.persisted) { document.getElementById('new-password').value = ''; initialize(); } });
  window.addEventListener('pagehide', () => { document.getElementById('new-password').value = ''; });
  initialize();
});
