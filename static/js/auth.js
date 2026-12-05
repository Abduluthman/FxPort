document.addEventListener('DOMContentLoaded', () => {
  if (new URLSearchParams(location.search).get('expired') === '1') document.getElementById('page-status').textContent = 'Your session expired. Sign in again to return to your task. Check order or payment history before repeating a submitted action.';
  for (const [id, endpoint] of [['login-form', '/api/auth/login'], ['register-form', '/api/auth/register']]) {
    document.getElementById(id)?.addEventListener('submit', event => {
      event.preventDefault(); const form = event.currentTarget, status = document.getElementById('page-status');
      FxPortActions.run(form, async () => {
        status.textContent = 'Working…';
        try {
          const data = new FormData(form);
          const result = id === 'login-form' ? await FxPortApi.post(endpoint, Object.fromEntries(data)) : await FxPortApi.json(endpoint, { method: 'POST', body: data, timeoutMs: 60000 });
          const next = FxPortApi.safeNext(new URLSearchParams(location.search).get('next'));
          location.assign(next && (!next.startsWith('/admin') || result.role === 'admin') ? next : result.role === 'admin' ? '/admin' : '/profile');
        } catch (error) { status.textContent = error.message; }
      });
    });
  }
});
