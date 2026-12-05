window.FxPortHistory = {
  mount(container, path, render, status, options = {}) {
    let cursor = null, busy = false, revision = 0, activeQuery = '';
    const controls = FxPortDom.element('div', '', 'record-actions');
    const more = FxPortDom.button(options.moreLabel || 'Load more records', () => load(true)); more.hidden = true;
    controls.append(more); (container.closest('.table-container') || container).after(controls);
    async function load(append = false) {
      if (busy) return; busy = true; const filterForm = options.query?.form; if (filterForm) { filterForm.setAttribute('aria-busy','true'); filterForm.querySelector('button[type=submit]').disabled = true; } const current = ++revision; more.disabled = true; container.setAttribute('aria-busy', 'true');
      try {
        if (!append) activeQuery = new URLSearchParams(Object.entries(options.query?.() || {}).filter(([,value]) => value !== '')).toString();
        const result = await FxPortApi.json(path + '?limit=20' + (activeQuery ? '&' + activeQuery : '') + (append && cursor ? '&cursor=' + encodeURIComponent(cursor) : ''));
        if (current !== revision) return;
        if (!append) container.replaceChildren(); render(result.items); cursor = result.next_cursor; more.hidden = !cursor;
        if (status) status.textContent = 'Records checked at ' + new Date(result.checked_at * 1000).toLocaleTimeString() + '.';
      } catch (error) { if (status) status.textContent = error.message + ' Refresh to try again. Previously loaded records may be out of date.'; else notify(error.message); }
      finally { busy = false; more.disabled = false; container.setAttribute('aria-busy', 'false'); if (filterForm) { filterForm.setAttribute('aria-busy','false'); filterForm.querySelector('button[type=submit]').disabled = false; } }
    }
    return { refresh: () => load(false), next: () => load(true) };
  }
};
window.FxPortHistory.filters = (anchor, fields, apply, initial = {}) => {
  const form = FxPortDom.element('form', '', 'record-filters'), inputs = {};
  const prefix = anchor.id || anchor.closest('section')?.id || crypto.randomUUID();
  for (const [name,label,choices] of fields) {
    const field = FxPortDom.element('div', '', 'field'), caption = FxPortDom.element('label',label), input = document.createElement(choices ? 'select' : 'input');
    input.id = prefix + '-' + name; caption.htmlFor = input.id;
    if (choices) for (const [value,title] of choices) { const option = FxPortDom.element('option',title); option.value = value; input.append(option); }
    else { input.type = 'text'; input.maxLength = 120; input.autocomplete = 'off'; }
    input.value = initial[name] || ''; inputs[name] = input; field.append(caption,input); form.append(field);
  }
  const submit = FxPortDom.element('button','Apply filters','btn btn-secondary'); submit.type = 'submit'; form.append(submit); anchor.before(form);
  form.addEventListener('submit',event => { event.preventDefault(); if (form.getAttribute('aria-busy') !== 'true') FxPortActions.run(form,apply); });
  const query = () => Object.fromEntries(Object.entries(inputs).map(([name,input]) => [name,input.value.trim()])); query.form = form; return query;
};
