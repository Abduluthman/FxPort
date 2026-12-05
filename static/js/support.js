document.addEventListener('DOMContentLoaded', () => {
  const form = document.getElementById('support-context-form'), status = document.getElementById('support-status'), result = document.getElementById('support-result');
  const kind = document.getElementById('support-kind'), reference = document.getElementById('support-reference');
  if (location.hash) {
    const params = new URLSearchParams(location.hash.slice(1)); history.replaceState(null, '', '/support');
    if (['order', 'transaction'].includes(params.get('kind'))) kind.value = params.get('kind');
    const value = params.get('reference') || ''; if (/^[\x21-\x7e]{1,100}$/.test(value)) reference.value = value;
  }
  let revision = 0;
  function clear() { revision++; result.hidden = true; document.getElementById('support-compose').removeAttribute('href'); }
  form.addEventListener('input', clear); form.addEventListener('change', clear);
  form.addEventListener('submit', event => {
    event.preventDefault(); FxPortActions.run(form, async () => {
      clear(); const current = revision; status.textContent = 'Checking the record in your account…';
      try {
        const data = await FxPortApi.json('/api/support/context', { headers: { 'X-Support-Kind': kind.value, 'X-Support-Reference': reference.value.trim() }, sessionHandling: false });
        if (current !== revision) { status.textContent = 'The reference changed. Check the current reference before preparing a request.'; return; }
        document.getElementById('support-record').textContent = `${data.kind === 'order' ? 'Order' : 'Transaction'} ${data.reference}: ${data.state}`;
        result.hidden = false; status.textContent = 'Record checked. No support request has been sent.';
        const contact = document.getElementById('support-email'), compose = document.getElementById('support-compose');
        if (contact) {
          compose.href = contact.getAttribute('href') + '?subject=' + encodeURIComponent(`FxPort ${data.kind} ${data.reference}`) + '&body=' + encodeURIComponent(`Reference: ${data.reference}\nRecord type: ${data.kind}\nStatus when checked: ${data.state}\n\nWhat happened:\n\nWhen it happened:\n\nWhat I expected:\n`);
          compose.hidden = false; document.getElementById('support-draft-note').hidden = false;
        }
      } catch (error) { if (current === revision) status.textContent = error.status === 401 ? 'Sign in to the account that owns this record, then check its reference here. No support request has been sent.' : error.message; }
    });
  });
  window.addEventListener('fxport:session-restored', clear);
});
