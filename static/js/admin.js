document.addEventListener('DOMContentLoaded', async () => {
  const status = document.getElementById('admin-status'), cell = value => FxPortDom.element('td',value);
  const form = document.getElementById('admin-user-form'), pagers = [];
  async function refreshAll() { for (const pager of pagers) await pager.refresh(); }
  async function action(owner,fn) { return FxPortActions.run(owner,async () => { try { await fn(); await refreshAll(); } catch (error) { status.textContent = error.message; } }); }
  function reset() { form.reset(); delete form.dataset.userId; form.elements.email.disabled = false; form.elements.password.disabled = false; form.elements.password.required = true; }
  function list(id,path,fields,render,initial={}) {
    const target = document.getElementById(id), region = target.closest('.table-container'), message = FxPortDom.element('p','','list-status'); message.setAttribute('role','status'); region.before(message);
    let pager; const query = FxPortHistory.filters(region,fields,() => pager.refresh(),initial);
    pager = FxPortHistory.mount(target,path,items => { if (!items.length) { const row = document.createElement('tr'), empty = cell('No matching records.'); empty.colSpan = target.closest('table').querySelectorAll('th').length; row.append(empty); target.append(row); } for (const item of items) target.append(render(item)); },message,{query});
    const refresh = FxPortDom.button('Refresh '+id.replace('-table',''),pager.refresh); message.before(refresh); pagers.push(pager);
  }
  const states = [['','Any account state'],['active','Active'],['suspended','Suspended'],['closed','Closed']];
  list('users-table','/api/v2/admin/users',[['email','Exact email'],['status','Account state',states]],user => {
    const row = document.createElement('tr'), controls = cell(''); controls.className = 'admin-actions-cell'; row.append(...[user.id,user.email,user.country,user.currency,user.account_state].map(cell));
    controls.append(FxPortDom.button('Edit',() => { form.dataset.userId = user.id; for (const key of ['email','first_name','middle_name','last_name','country','currency']) form.elements[key].value = user[key] || ''; form.elements.email.disabled = true; form.elements.password.disabled = true; form.elements.password.required = false; form.scrollIntoView({block:'start'}); form.elements.first_name.focus(); status.textContent = 'Editing user '+user.id; }));
    for (const command of ['suspend','reactivate','close']) controls.append(FxPortDom.button(command,event => { const reason = prompt(`Reason to ${command} this account:`); if (reason) action(event.currentTarget,() => FxPortApi.post(`/api/admin/users/${encodeURIComponent(user.id)}/lifecycle`,{action:command,reason})); }));
    row.append(controls); return row;
  });
  list('kyc-table','/api/v2/admin/users',[['email','Exact identity-review email'],['kyc_state','Current submission state',[['','Any current state'],['pending','Pending'],['approved','Approved'],['rejected','Rejected'],['needs_resubmission','Needs resubmission']]]],user => {
    const row = document.createElement('tr'), review = cell(''); review.className = 'admin-actions-cell'; row.append(...[user.id,user.email,user.country,user.kyc_document_type,`v${user.kyc.version}: ${user.kyc.state}`].map(cell));
    review.append(FxPortDom.button('Download document',event => action(event.currentTarget,() => FxPortApi.download(`/api/admin/kyc/${encodeURIComponent(user.id)}/document?version=${encodeURIComponent(user.kyc.version)}`,'identity-document'))));
    for (const state of ['approved','rejected']) review.append(FxPortDom.button(state,event => { const reason = state==='rejected' ? prompt('Rejection/revocation reason:') : ''; if (reason!==null) action(event.currentTarget,() => FxPortApi.post(`/api/admin/users/${encodeURIComponent(user.id)}/kyc`,{version:user.kyc.version,state,reason})); })); row.append(review);return row;
  },{kyc_state:'pending'});
  list('transactions-table','/api/v2/admin/transactions',[['reference','Exact transaction reference'],['user_id','Transaction customer ID'],['status','Exact transaction status']],tx => { const row = document.createElement('tr');row.append(...[tx.id,tx.email,tx.reference,tx.type,FxPortWallet.formatMoney(tx.amount,tx.currency),tx.status].map(cell));return row; });
  list('audit-table','/api/v2/admin/audit',[['user_id','Audit target customer ID'],['action','Exact audit action']],audit => { const row = document.createElement('tr');row.append(...[audit.created_at,audit.admin_email,audit.action,audit.target_user_id,audit.ip].map(cell));return row; });
  document.getElementById('new-user').addEventListener('click',reset);
  form.addEventListener('submit',event => { event.preventDefault(); action(form,async () => { const body = Object.fromEntries(new FormData(form)); if (form.dataset.userId) await FxPortApi.json(`/api/admin/users/${encodeURIComponent(form.dataset.userId)}`,{method:'PATCH',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}); else await FxPortApi.post('/api/admin/users',body); reset();status.textContent = 'Saved.'; }); });
  await refreshAll();
});
