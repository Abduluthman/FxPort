document.addEventListener('DOMContentLoaded', async () => {
  const container = document.getElementById('catalog'), status = document.getElementById('catalog-status');
  const country = document.getElementById('catalog-country'), count = document.getElementById('catalog-count');
  let offers = [], submitting = false, activeQuote = null, prior = [], quoteRevision = 0, syncing = false;
  let acknowledged = new Set(), guest = false, priorOverflow = false, nextCatalog = null, loadingPlans = false;
  const morePlans = FxPortDom.button('Load more plans', async () => { if (loadingPlans) return; loadingPlans = true; morePlans.disabled = true; try { await loadPlans(); render(); } catch (error) { status.textContent = error.message; } finally { loadingPlans = false; controls(); } }); morePlans.hidden = true; container.after(morePlans);
  async function loadPlans() { const result = await FxPortApi.json('/api/public/catalog' + (nextCatalog ? '?after=' + encodeURIComponent(nextCatalog) : '')); offers.push(...result.offers); nextCatalog = result.next_after; morePlans.hidden = !nextCatalog; } 
  const recovery = FxPortDom.element('section', '', 'notice'); recovery.hidden = true; status.after(recovery);
  function needsReview() { return priorOverflow || prior.some(row => !acknowledged.has(row.reference)); }
  function locked() { const intent = FxPortPurchase.read(); return submitting || syncing || !FxPortPurchase.available() || !!intent || needsReview(); }
  function controls() {
    country.disabled = !guest && !!locked(); morePlans.disabled = loadingPlans || (!guest && !!locked());
    container.querySelectorAll('button[data-review]').forEach(button => { button.disabled = !!locked(); });
    container.querySelectorAll('.quote-review').forEach(node => { if (locked() && node !== activeQuote) node.remove(); });
    if (submitting) container.querySelectorAll('.quote-review button,.quote-review input').forEach(node => { node.disabled = true; });
  }
  function showRecovery() {
    const intent = FxPortPurchase.read(); recovery.replaceChildren(); recovery.hidden = !intent && !needsReview(); controls();
    if (!FxPortPurchase.available()) status.textContent = 'Safe purchase recovery is unavailable in this browser. Your existing order history remains available.';
    if (intent) {
      recovery.append(FxPortDom.element('h2', 'Check the purchase already submitted'), FxPortDom.element('p', 'Its result may be delayed. Other plans are paused so they cannot be mistaken for a retry. A retry below uses the same quote and request reference.'));
      recovery.append(FxPortDom.button('Check original purchase', checkOriginal), FxPortDom.button('Retry original purchase', () => submit(intent)));
      recovery.append(FxPortDom.element('p', 'A submitted request cannot be cancelled here. Check its original result or retry that same request. No order is repeated automatically.'));
      recovery.querySelectorAll('button').forEach(button => { button.disabled = submitting; });
    } else if (needsReview()) {
      if (priorOverflow) recovery.append(FxPortDom.element('p', 'More than 100 orders remain open. Contact support before making another purchase. Your full history is still available.')); 
      recovery.append(FxPortDom.element('h2', 'An earlier order is still being processed'), FxPortDom.element('p', 'Check your existing orders before buying again. A separate purchase creates another order and reserves more money.'));
      const orders = FxPortDom.element('a', 'View existing orders', 'btn btn-secondary'); orders.href = '/orders';
      const label = FxPortDom.element('label', '', 'check-field'), check = document.createElement('input'); check.type = 'checkbox'; label.append(check, FxPortDom.element('span', 'I have reviewed my earlier order and intend to make a separate purchase.'));
      const proceed = FxPortDom.button('Start a separate purchase', () => { if (!check.checked || priorOverflow) return; acknowledged = new Set(prior.map(row => row.reference)); showRecovery(); }); proceed.disabled = true;
      check.addEventListener('change', () => { proceed.disabled = !check.checked || priorOverflow; }); recovery.append(orders, label, proceed);
    }
  }
  async function currentOrders() {
    const result = await FxPortApi.json('/api/orders/open'); prior = result.items; priorOverflow = result.overflow; return prior;
  }
  async function checkOriginal() {
    if (submitting) return;
    const intent = FxPortPurchase.read(); if (!intent) { await currentOrders(); showRecovery(); return; }
    submitting = true; controls(); status.textContent = 'Checking the original purchase…';
    try {
      const result = await FxPortApi.json('/api/orders/intent', { headers: { 'Idempotency-Key': intent.key, 'X-Quote-Reference': intent.quote } });
      if (result.order) { FxPortPurchase.forget(); location.assign('/orders'); return; }
      // Only authoritative server time plus the quote deadline can clear a non-arrival.
      if (result.server_time > result.quote_expires_at) { FxPortPurchase.forget(); await currentOrders(); status.textContent = 'No order was recorded for this request and its quote has expired. Review a fresh quote before purchasing.'; }
      else status.textContent = 'No order is recorded yet. Retry the original request below, or wait and check again. Do not start another purchase for the same intent.';
    } catch (error) { status.textContent = error.message; }
    finally { submitting = false; showRecovery(); }
  }
  async function submit(intent) {
    if (submitting || FxPortSession.locked()) return;
    submitting = true; controls(); recovery.querySelectorAll('button').forEach(button => { button.disabled = true; }); status.textContent = 'Submitting the original purchase…';
    try {
      await FxPortPurchase.exclusive(async () => {
        const stored = FxPortPurchase.read();
        if (stored && (stored.key !== intent.key || stored.quote !== intent.quote)) throw new Error('Another purchase needs review. Check its original result first.');
        if (!stored) { await currentOrders(); if (needsReview()) throw new Error('Review your earlier order before confirming a separate purchase.'); FxPortPurchase.remember({ reference: intent.quote, expires_at: intent.expires }, intent.key); }
        activeQuote = null; showRecovery();
        await FxPortApi.json('/api/orders', { method: 'POST', headers: { 'Content-Type': 'application/json', 'Idempotency-Key': intent.key }, body: JSON.stringify({ quote_reference: intent.quote }) });
        FxPortPurchase.forget(); location.assign('/orders');
      });
    } catch (error) {
      // Keep the same marker even for 409: it can refer to an already-recorded order.
      if (error.status === 400 && error.code === 'INSUFFICIENT_FUNDS') FxPortPurchase.forget();
      status.textContent = error.message + ' Check the original purchase before starting another.';
    } finally { submitting = false; if (!FxPortPurchase.read()) render(); showRecovery(); }
  }
  const regions = new Intl.DisplayNames(['en'], { type: 'region' });
  function render() {
    quoteRevision++;
    const filtered = offers.filter(offer => !country.value || offer.country === country.value);
    container.replaceChildren(); activeQuote = null; count.textContent = `${filtered.length} ${filtered.length === 1 ? 'plan' : 'plans'} available`;
    for (const offer of filtered) {
      const card = FxPortDom.element('article', '', 'card plan-row'), title = FxPortDom.element('div');
      title.append(FxPortDom.element('h2', offer.title), FxPortDom.element('p', `${regions.of(offer.country)} · ${offer.data_mb} MB · ${offer.duration_days} days`, 'muted'));
      if (guest) { const link = FxPortDom.element('a', 'Sign in to review a quote', 'btn btn-secondary'); link.href = '/login?next=%2Fesim'; card.append(title, FxPortDom.element('p', FxPortWallet.formatMoney(offer.amount,offer.currency), 'record-money'), link);
        const terms = offer.customer_terms, details = FxPortDom.element('details', '', 'public-plan-conditions'); details.append(FxPortDom.element('summary', 'Read plan conditions'));
        if (terms) for (const [key, label] of Object.entries({coverage:'Coverage',allowance:'Data and validity',activation:'When validity starts',compatibility:'Device requirements',delivery:'Delivery',refunds:'Refund conditions'})) details.append(FxPortDom.element('h3',label), FxPortDom.element('p',terms[key]));
        card.append(details); container.append(card); continue; }
      if (offer.fixture) title.append(FxPortDom.element('p', 'Test fixture. No installable eSIM is delivered.', 'reference'));
      const price = FxPortDom.element('div'); price.append(FxPortDom.element('p', FxPortWallet.formatMoney(offer.amount, offer.currency), 'record-money'), FxPortDom.element('p', 'All-inclusive price', 'muted'));
      const buy = FxPortDom.button('Review quote', () => FxPortActions.run(buy, async () => {
        if (locked()) return;
        const revision = ++quoteRevision;
        container.querySelectorAll('.quote-review').forEach(node => node.remove());
        try {
          const quote = await FxPortApi.post('/api/esim/quotes', { offer_id: offer.id });
          if (locked() || revision !== quoteRevision) { showRecovery(); return; }
          if (!quote.customer_terms) throw new Error('Plan conditions are unavailable. Do not confirm this purchase.');
          const intent = { quote: quote.reference, key: crypto.randomUUID(), expires: quote.expires_at };
          const review = FxPortDom.element('div', '', 'quote-review'); activeQuote = review;
          review.append(FxPortDom.element('h3', 'Before you confirm'), FxPortDom.element('p', 'Check the intended device and the exact price before reserving wallet funds.'));
          const terms = quote.customer_terms, summary = FxPortDom.element('dl', '', 'plan-conditions');
          for (const [key, label] of Object.entries({coverage:'Coverage',allowance:'Data and validity',activation:'When validity starts',compatibility:'Device requirements',delivery:'Delivery',refunds:'Refund conditions'})) summary.append(FxPortDom.element('dt', label), FxPortDom.element('dd', terms[key]));
          const policy = FxPortDom.element('a', 'Read purchase and refund information'); policy.href = '/purchase-terms';
          review.append(FxPortDom.element('p', `Terms version: ${terms.version}`, 'reference'), summary, policy);
          const label = FxPortDom.element('label', '', 'check-field'), check = document.createElement('input'); check.type = 'checkbox'; label.append(check, FxPortDom.element('span', 'I have reviewed these plan conditions and checked that the intended device supports eSIM and is network unlocked.'));
          const confirm = FxPortDom.button(`Confirm and reserve ${FxPortWallet.formatMoney(quote.amount, quote.currency)}`, () => { if (check.checked && !locked()) submit(intent); }); confirm.classList.add('btn-primary'); confirm.disabled = true;
          check.addEventListener('change', () => { confirm.disabled = !check.checked || !!locked(); });
          const cancel = FxPortDom.button('Cancel', () => { if (submitting || FxPortPurchase.read()) return; review.remove(); activeQuote = null; buy.focus(); });
          const actions = FxPortDom.element('div', '', 'record-actions'); actions.append(confirm, cancel); review.append(label, actions); card.append(review); check.focus();
        } catch (error) { status.textContent = error.message; }
      }).finally(controls)); buy.dataset.review = 'true'; card.append(title, price, buy); container.append(card);
    }
    controls();
  }
  window.addEventListener('fxport:purchase-changed', async () => { syncing = true; activeQuote = null; controls(); try { await currentOrders(); syncing = false; } catch (error) { status.textContent = error.message + ' Reload to check your orders before purchasing again.'; } finally { showRecovery(); } });
  window.addEventListener('fxport:session-restored', () => { checkOriginal().catch(error => { status.textContent = error.message; }); });
  country.addEventListener('change', () => { if (guest || !locked()) render(); });
  try {
    let profile; try { profile = await FxPortApi.json('/api/auth/profile', { sessionHandling: false }); } catch (error) { if (error.status !== 401) throw error; guest = true; }
    if (profile) FxPortPurchase.identify(profile.session_subject || profile.id);
    if (!FxPortPurchase.available()) status.textContent = 'Purchasing needs browser storage and safe tab coordination. Enable storage and use an up-to-date browser, then reload. Browsing and existing orders remain available.';
    await loadPlans(); if (!guest) await currentOrders();
    for (const code of [...new Set(offers.map(offer => offer.country))].sort()) { const option = FxPortDom.element('option', regions.of(code)); option.value = code; country.append(option); }
    if (!offers.length) FxPortUi.empty(container, 'No reviewed plans available.', 'Please check again later.', '/orders', 'View orders'); else render();
    if (!guest) showRecovery();
  } catch (error) { status.textContent = error.message; }
});
