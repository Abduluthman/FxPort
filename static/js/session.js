/* Session credentials stay in HttpOnly cookies; drafts stay in this open DOM only. */
window.FxPortSession = (() => {
  let user = null, end = 0, warning, expiry, locked = false, previousFocus = null;
  const dialog = () => document.getElementById('session-dialog');
  function known() { return user !== null; }
  function identify(profile) {
    const id = profile.session_subject || String(profile.id);
    if (user && user.id !== id) { document.getElementById('main-content').hidden = true; location.assign('/login'); return; }
    user = { id, email: profile.email };
    if (Number.isFinite(profile.session_expires_at) && Number.isFinite(profile.server_time)) {
      end = performance.now() + Math.max(0, profile.session_expires_at - profile.server_time) * 1000;
      clearTimeout(warning); clearTimeout(expiry);
      warning = setTimeout(showWarning, Math.max(0, end - performance.now() - 120000));
      expiry = setTimeout(requireSignIn, Math.max(0, end - performance.now()));
    }
  }
  function showWarning() { if (!locked) { const banner = document.getElementById('session-warning'); if (banner) banner.hidden = false; } }
  function requireSignIn() {
    if (!user) return;
    if (locked) { show(true); return; }
    if (!dialog()?.open) previousFocus = document.activeElement;
    locked = true; document.getElementById('main-content').hidden = true;
    document.querySelectorAll('input[type=password],input[type=file]').forEach(node => { node.value = ''; });
    document.getElementById('notif-panel')?.classList.add('hidden'); document.getElementById('notif-toggle')?.setAttribute('aria-expanded', 'false');
    show(true);
  }
  function show(expired = false) {
    const node = dialog(); if (!node || !user) return;
    document.getElementById('session-title').textContent = expired ? 'Sign in to continue your task' : 'Extend your session';
    document.getElementById('session-email').textContent = user.email;
    document.getElementById('session-status').textContent = expired ? 'Your page is kept in memory. Passwords and selected files were cleared. Submitted payments or orders are never repeated automatically.' : 'Sign in again to keep this page open for another session.';
    if (!node.open) { if (!expired) previousFocus = document.activeElement; node.showModal(); document.getElementById('session-password').focus(); }
  }
  document.addEventListener('DOMContentLoaded', () => {
    document.getElementById('session-extend')?.addEventListener('click', () => show(false));
    document.getElementById('session-dialog')?.addEventListener('cancel', event => { if (locked) event.preventDefault(); });
    document.getElementById('session-dialog')?.addEventListener('close', () => { document.getElementById('session-password').value = ''; });
    document.getElementById('session-leave')?.addEventListener('click', () => { location.assign('/login?expired=1&next=' + encodeURIComponent(FxPortApi.safeNext(location.pathname) || '/profile')); });
    document.getElementById('session-form')?.addEventListener('submit', event => {
      event.preventDefault(); const form = event.currentTarget;
      FxPortActions.run(form, async () => {
        const password = document.getElementById('session-password'), value = password.value; password.value = '';
        const status = document.getElementById('session-status'); status.textContent = 'Checking your sign-in…';
        try {
          const owner = user.id;
          await FxPortApi.post('/api/auth/login', { email: user.email, password: value }, { sessionHandling: false });
          const profile = await FxPortApi.json('/api/auth/profile', { sessionHandling: false });
          if ((profile.session_subject || String(profile.id)) !== owner) { location.assign('/login'); return; }
          locked = false; document.getElementById('main-content').hidden = false; document.getElementById('session-warning').hidden = true;
          dialog().close();
          if (previousFocus?.isConnected && !previousFocus.closest('[hidden]')) previousFocus.focus(); else document.getElementById('main-content').focus();
          window.dispatchEvent(new Event('fxport:session-restored'));
          notify('Signed in again. Review your page before continuing. Select any cleared file again.');
        } catch (error) { status.textContent = error.message + ' Your task has not been submitted again.'; }
      });
    });
    document.addEventListener('visibilitychange', () => { if (!document.hidden && end) { if (performance.now() >= end) requireSignIn(); else if (end - performance.now() <= 120000) showWarning(); } });
    window.addEventListener('pageshow', event => { if (event.persisted && FxPortApi.safeNext(location.pathname)) FxPortApi.json('/api/auth/profile').catch(() => requireSignIn()); });
  });
  return { identify, known, requireSignIn, locked: () => locked, checkSubject: id => { if (user && user.id !== String(id)) { requireSignIn(); return false; } return true; } };
})();
