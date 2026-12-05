document.addEventListener('DOMContentLoaded', () => {
  const list = document.getElementById('orders-list'), status = document.getElementById('order-status');
  const ordersPager = FxPortHistory.mount(list, '/api/v2/history/orders', orders => {
    if (!orders.length) FxPortUi.empty(list, 'No travel plans ordered yet.', 'Choose an available plan after checking the intended device supports eSIM.', '/esim', 'Find a travel plan');
    for (const order of orders) {
      const card = FxPortDom.element('article', '', 'card');
      const labels = { reserved: 'Funds reserved. Waiting for delivery.', provisioning: 'Delivery in progress', pending: 'Waiting for provider confirmation', unknown: 'Confirmation delayed. Your funds remain reserved.', succeeded: 'Ready to install', failed: 'Delivery failed. Reserved funds released.', refund_pending: 'Refund being reviewed', partially_refunded: 'Partially refunded', refunded: 'Refunded' };
      const header = FxPortDom.element('div', '', 'record-header'), title = FxPortDom.element('div');
      title.append(FxPortDom.element('h2', order.title), FxPortDom.element('p', order.reference, 'reference'));
      header.append(title, FxPortDom.element('p', FxPortWallet.formatMoney(order.amount, order.currency), 'record-money'));
      const meta = FxPortDom.element('div', '', 'record-meta'); meta.append(FxPortUi.status(order.state, labels[order.state] || order.state));
      card.append(header, meta);
      const terms = order.customer_terms;
      if (terms) {
        const disclosure = FxPortDom.element('details'), summary = FxPortDom.element('summary', 'Conditions attached to this order'); disclosure.append(summary, FxPortDom.element('p', `Terms version: ${terms.version}`, 'reference'));
        for (const key of ['coverage','allowance','activation','compatibility','delivery','refunds']) disclosure.append(FxPortDom.element('p', terms[key]));
        card.append(disclosure);
      } else card.append(FxPortDom.element('p', 'Plan conditions were not recorded for this older order. Contact support with its original reference.'));

      if (order.fixture) card.append(FxPortDom.element('p', 'Test fixtures only; activation details cannot install a real eSIM.', 'muted'));
      const actions = FxPortDom.element('div', '', 'record-actions');
      if (order.activation_available) {
        let details = null;
        const install = FxPortDom.button('View private installation details', async () => {
          if (details) { details.remove(); details = null; install.textContent = 'View private installation details'; install.setAttribute('aria-expanded', 'false'); return; }
          install.disabled = true;
          try {
            const data = await FxPortApi.json(`/api/orders/${encodeURIComponent(order.reference)}/activation`);
            details = FxPortDom.element('section', '', 'activation-details');
            details.append(FxPortDom.element('h3', 'Private installation details'), FxPortDom.element('p', 'Only share these details with the person who will use this eSIM.'), FxPortDom.element('p', `SM-DP+: ${data.smdp_address}`), FxPortDom.element('p', `Activation code: ${data.activation_code}`), FxPortDom.element('p', `ICCID: ${data.iccid}`));
            for (const instruction of data.instructions) details.append(FxPortDom.element('p', instruction));
            details.append(FxPortDom.button('Download private installation QR', () => FxPortApi.download(`/api/orders/${encodeURIComponent(order.reference)}/qr`, 'esim-installation.svg').catch(error => { status.textContent = error.message; })));
            card.append(details); install.textContent = 'Hide installation details'; install.setAttribute('aria-expanded', 'true');
          } catch (error) { status.textContent = error.message; }
          finally { install.disabled = false; }
        }); install.setAttribute('aria-expanded', 'false'); actions.append(install);
      }
      actions.append(FxPortDom.button('Download transaction receipt', () => FxPortApi.download(`/api/transactions/${encodeURIComponent(order.receipt_reference)}/receipt`, 'receipt.pdf').catch(error => { status.textContent = error.message; })));
      const help = FxPortDom.element('a', 'Get help with this record', 'btn btn-secondary'); help.href = '/support#kind=order&reference=' + encodeURIComponent(order.reference); actions.append(help);
      card.append(actions); list.append(card);
    }
  }, status);
  const history = document.getElementById('refunds-list');
  const refundStatus = FxPortDom.element('p'); refundStatus.setAttribute('role','status'); history.before(refundStatus);
  const refundsPager = FxPortHistory.mount(history, '/api/v2/history/refunds', refunds => {
    if (!refunds.length) FxPortUi.empty(history, 'No refunds recorded.', 'Any wallet credits or payment refunds will be listed here with their status.');
    for (const row of refunds) {
      const record = FxPortDom.element('article', '', 'card');
      const header = FxPortDom.element('div', '', 'record-header'), title = FxPortDom.element('div');
      title.append(FxPortDom.element('h2', row.kind === 'purchase_wallet' ? 'Wallet credit' : 'Payment refund'), FxPortDom.element('p', row.reference, 'reference'));
      header.append(title, FxPortDom.element('p', FxPortWallet.formatMoney(row.amount, row.currency), 'record-money'));
      record.append(header, FxPortUi.status(row.state)); history.append(record);
    }
  }, refundStatus);
  const refresh = async () => {
    const button = document.getElementById('refresh-orders');
    if (button.disabled) return;
    button.disabled = true; status.textContent = 'Loading orders…'; list.setAttribute('aria-busy', 'true');
    try { await ordersPager.refresh(); await refundsPager.refresh(); }
    catch (error) { status.textContent = error.message + ' Use Refresh status to try again.'; }
    finally { button.disabled = false; list.setAttribute('aria-busy', 'false'); }
  };
  document.getElementById('refresh-orders').addEventListener('click', refresh); refresh();
});
