document.addEventListener('DOMContentLoaded', async () => {
  const status = document.getElementById('profile-status'), form = document.getElementById('profile-form');
  const fields = ['first_name', 'middle_name', 'last_name', 'dob', 'phone', 'country', 'kyc_document_type'];
  const revisions = Object.fromEntries(fields.map(name => [name, 0])); let ready = false, loadRevision = 0;
  let accepted = { ...revisions };
  const stored = {};
  for (const name of fields) for (const event of ['input', 'change']) document.getElementById(name).addEventListener(event, () => { revisions[name]++; });
  const saveButton = form.querySelector('button'); saveButton.disabled = true;
  const discard = FxPortDom.button('Discard unsaved edits', () => {
    if (!ready || FxPortActions.busy(form)) return;
    for (const name of fields) document.getElementById(name).value = stored[name] || '';
    accepted = snapshot(); status.textContent = 'Unsaved edits discarded.';
  }); discard.disabled = true; form.append(discard);
  const retry = FxPortDom.button('Retry loading profile', () => load()); retry.hidden = true; status.after(retry);
  function snapshot() { return { ...revisions }; }
  async function load(baseline = { ...accepted }) {
    const current = ++loadRevision; form.setAttribute('aria-busy', 'true'); retry.hidden = true;
    if (!ready) status.textContent = 'Loading your current details. Your edits will be kept.';
    try {
      const user = await FxPortApi.json('/api/auth/profile'); if (current !== loadRevision) return;
      document.getElementById('profile-email').textContent = user.email;
      document.getElementById('profile-verified').textContent = user.email_verified ? 'Verified' : 'Verification required';
      document.getElementById('profile-kyc').textContent = `Version ${user.kyc.version}: ${user.kyc.state}${user.kyc.reason ? '. ' + user.kyc.reason : ''}`;
      for (const name of fields) if (revisions[name] === baseline[name]) document.getElementById(name).value = user[name] || '';
      for (const name of fields) stored[name] = user[name] || '';
      for (const name of fields) if (revisions[name] === baseline[name]) accepted[name] = baseline[name];
      ready = true; if (!FxPortActions.busy(form)) { saveButton.disabled = false; discard.disabled = false; }
      if (status.textContent.startsWith('Loading')) status.textContent = 'Your current details are loaded.';
      FxPortWallet.load(document.getElementById('wallet-balance')).catch(() => {});
    } catch (error) { status.textContent = error.message + ' Your edits are kept on this page.'; retry.hidden = false; }
    finally { if (current === loadRevision) form.setAttribute('aria-busy', 'false'); }
  }
  function bind(id, action) {
    const target = document.getElementById(id);
    target.addEventListener('submit', event => {
      event.preventDefault(); if (!ready || FxPortSession.locked()) return;
      FxPortActions.run(target, async () => { try { await action(target); } catch (error) { status.textContent = error.message; } });
    });
  }
  bind('profile-form', async () => {
    const baseline = snapshot(), body = Object.fromEntries(fields.map(name => [name, document.getElementById(name).value]));
    status.textContent = 'Saving your details…';
    const result = await FxPortApi.post('/api/auth/profile/update', body);
    Object.assign(stored, body);
    status.textContent = result.kyc_resubmission_required ? 'Saved. Submit a new identity document for review.' : 'Saved.';
    await load(baseline);
    if (fields.some(name => revisions[name] !== baseline[name])) status.textContent += ' New edits are kept and have not been saved yet.';
  });
  bind('kyc-form', async target => { const baseline = snapshot(); status.textContent = 'Submitting your document…'; const result = await FxPortApi.json('/api/kyc/submissions', { method: 'POST', body: new FormData(target), timeoutMs: 60000 }); status.textContent = result.duplicate ? `Version ${result.version} is already pending. No extra document copy was saved.` : `Submission version ${result.version} is pending review.`; target.reset(); await load(baseline); });
  bind('password-form', async target => { await FxPortApi.post('/api/auth/password', Object.fromEntries(new FormData(target))); target.reset(); location.assign('/login'); });
  bind('email-form', async target => { const result = await FxPortApi.post('/api/auth/email', Object.fromEntries(new FormData(target))); target.reset(); status.textContent = result.message; });
  document.getElementById('resend-verification').addEventListener('click', event => FxPortActions.run(event.currentTarget, async () => { try { status.textContent = (await FxPortApi.post('/api/auth/request-link', { email: document.getElementById('profile-email').textContent, purpose: 'verify_email' })).message; } catch (error) { status.textContent = error.message; } }));
  window.addEventListener('fxport:session-restored', () => { load(Object.fromEntries(fields.map(name => [name, -1]))).then(() => { status.textContent = 'Signed in again. Review your edits and select any cleared file again before submitting.'; }); });
  window.addEventListener('beforeunload', event => { if (fields.some(name => revisions[name] !== accepted[name])) { event.preventDefault(); event.returnValue = ''; } });
  await load();
});
