document.addEventListener('DOMContentLoaded', async () => {
  const container = document.getElementById('transactions-list');
  const status = FxPortDom.element('p'); status.setAttribute('role','status'); container.before(status);
  const pager = FxPortHistory.mount(container, '/api/v2/history/transactions', transactions => {
    if (!transactions.length) FxPortUi.empty(container, 'Your activity will appear here.', 'Once you add money or purchase a plan, you can follow its status and download a receipt here.', '/wallet', 'View wallet');
    for (const tx of transactions) {
      const row = FxPortDom.element('article', '', 'card');
      const header = FxPortDom.element('div', '', 'record-header');
      const title = FxPortDom.element('div');
      title.append(FxPortDom.element('h2', tx.type.replaceAll('_', ' ')), FxPortDom.element('p', tx.reference, 'reference'));
      header.append(title, FxPortDom.element('p', FxPortWallet.formatMoney(tx.amount, tx.currency), 'record-money'));
      const meta = FxPortDom.element('div', '', 'record-meta'); meta.append(FxPortUi.status(tx.status));
      const actions = FxPortDom.element('div', '', 'record-actions');
      actions.append(FxPortDom.button('Download receipt', () => FxPortApi.download(`/api/transactions/${encodeURIComponent(tx.reference)}/receipt`, 'receipt.pdf').catch(error => notify(error.message))));
      const help = FxPortDom.element('a', 'Get help with this record', 'btn btn-secondary'); help.href = '/support#kind=transaction&reference=' + encodeURIComponent(tx.reference); actions.append(help);
      row.append(header, meta, actions); container.append(row);
    }
  }, status);
  const refresh = FxPortDom.button('Refresh transactions', pager.refresh); status.before(refresh); await pager.refresh();
});
