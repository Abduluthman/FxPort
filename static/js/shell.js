/* Presentation only; authentication and all requests remain in app.js. */
window.FxPortUi = {
  status(state, label) {
    const node = FxPortDom.element('span', label || String(state).replaceAll('_', ' '), 'status');
    if (['success', 'succeeded', 'approved', 'pending', 'reserved', 'provisioning', 'unknown', 'refund_pending', 'failed', 'rejected'].includes(state)) node.classList.add(state);
    return node;
  },
  empty(container, title, message, href, action) {
    const block = FxPortDom.element('section', '', 'empty-state');
    block.append(FxPortDom.element('h2', title), FxPortDom.element('p', message));
    if (href) { const link = FxPortDom.element('a', action, 'btn btn-secondary'); link.href = href; block.append(link); }
    container.replaceChildren(block);
  },
};
document.addEventListener('DOMContentLoaded', () => {
  const toggle = document.getElementById('nav-toggle');
  const content = document.getElementById('nav-content');
  const setMenu = open => {
    content.classList.toggle('is-open', open);
    toggle.setAttribute('aria-expanded', String(open));
  };
  toggle.addEventListener('click', () => setMenu(toggle.getAttribute('aria-expanded') !== 'true'));
  document.addEventListener('keydown', event => {
    if (event.target.closest('#notif-panel, #notif-toggle')) return;
    if (event.key === 'Escape' && toggle.getAttribute('aria-expanded') === 'true') {
      setMenu(false); toggle.focus();
    }
  });
  content.addEventListener('click', event => {
    if (event.target.closest('a') && matchMedia('(max-width: 767px)').matches) setMenu(false);
  });
  matchMedia('(min-width: 768px)').addEventListener('change', event => {
    if (event.matches) setMenu(false);
  });
});
