(() => {
  'use strict';
  const $ = (selector, scope=document) => scope.querySelector(selector);
  const $$ = (selector, scope=document) => [...scope.querySelectorAll(selector)];
  const studies=window.FX_STUDIES;
  let toastTimer, selectedPlan=studies.plans[0];
  function tell(message) {
    clearTimeout(toastTimer);$('#toast-message').textContent=message;$('#kit-toast').hidden=false;
    toastTimer=setTimeout(()=>{$('#kit-toast').hidden=true;},6000);
  }
  async function copy(value) {
    try {
      if(navigator.clipboard&&window.isSecureContext) await navigator.clipboard.writeText(value);
      else {
        const input=document.createElement('textarea');input.value=value;input.style.position='fixed';input.style.left='-9999px';document.body.append(input);input.select();
        const copied=document.execCommand('copy');input.remove();if(!copied)throw new Error();
      }
      tell('Copied: '+value);
    } catch {tell('Copy was blocked by this browser. Select and copy the displayed value manually.');}
  }
  function openDialog(id) {
    const dialog=document.getElementById(id);if(!dialog)return;
    if(id==='purchase-dialog')resetPurchase(selectedPlan);
    dialog.showModal();const heading=$('h2',dialog);if(heading){heading.tabIndex=-1;heading.focus();}
    if(id==='contents-dialog')$('#contents-open').setAttribute('aria-expanded','true');
  }
  function resetPurchase(plan) {
    $('#purchase-review').hidden=false;$('#purchase-result').hidden=true;$('#purchase-error').hidden=true;$('#device-check').checked=false;$('#device-check').removeAttribute('aria-invalid');
    const values=$$('.fx-dl dd',$('#purchase-review'));
    values[0].textContent=plan.country;values[1].textContent=plan.data+' / '+plan.validity;values[3].textContent=studies.money(plan.minor);
    $('#purchase-confirm').textContent='Reserve '+studies.money(plan.minor);
  }
  function jump(id) {
    const target=document.getElementById(id);if(!target)return;
    history.replaceState(null,'','#'+id);target.scrollIntoView({block:'start',behavior:'auto'});target.focus({preventScroll:true});
  }
  function renderStudy() {
    const view=$('#screen-select').value,state=$('#screen-condition').value;
    $('#product-preview').innerHTML=studies.render(view,state);$('#screen-description').textContent=studies.description[view];
  }
  function goScreen(view) {
    if(!studies.description[view])return;
    $('#screen-select').value=view;$('#screen-condition').value='default';renderStudy();jump('screens');
  }
  document.addEventListener('click',event=>{
    const trigger=event.target.closest('[data-copy],[data-open],[data-close],[data-toast],[data-demo-link],[data-screen],[data-go],[data-review-plan]');
    if(!trigger)return;
    if(trigger.hasAttribute('data-copy'))copy(trigger.dataset.copy);
    else if(trigger.hasAttribute('data-open'))openDialog(trigger.dataset.open);
    else if(trigger.hasAttribute('data-close'))trigger.closest('dialog')?.close();
    else if(trigger.hasAttribute('data-toast'))tell(trigger.dataset.toast);
    else if(trigger.hasAttribute('data-demo-link'))goScreen(trigger.dataset.demoLink);
    else if(trigger.hasAttribute('data-screen'))goScreen(trigger.dataset.screen);
    else if(trigger.hasAttribute('data-go'))jump(trigger.dataset.go);
    else if(trigger.hasAttribute('data-review-plan')){
      selectedPlan=studies.plans.find(p=>p.id===trigger.dataset.reviewPlan)||studies.plans[0];openDialog('purchase-dialog');
    }
  });
  $('#toast-close').addEventListener('click',()=>{$('#kit-toast').hidden=true;clearTimeout(toastTimer);});
  $('#print-guide').addEventListener('click',()=>window.print());
  $('#contents-open').addEventListener('click',()=>openDialog('contents-dialog'));
  $('#contents-dialog').addEventListener('close',()=>$('#contents-open').setAttribute('aria-expanded','false'));
  $$('#contents-dialog a[href^="#"]').forEach(link=>link.addEventListener('click',event=>{event.preventDefault();$('#contents-dialog').close();jump(link.hash.slice(1));}));
  $('#section-search').addEventListener('input',event=>{
    const query=event.target.value.trim().toLowerCase();let shown=0;
    $$('.kit-nav .nav-group').forEach(group=>{
      let count=0;$$('a',group).forEach(link=>{link.hidden=!link.textContent.toLowerCase().includes(query);if(!link.hidden)count++;});
      group.hidden=!count;shown+=count;
    });$('#nav-empty').hidden=!!shown;
  });
  const observer=new IntersectionObserver(entries=>{
    for(const entry of entries){if(!entry.isIntersecting)continue;$$('.nav-group a').forEach(link=>{if(link.hash==='#'+entry.target.id)link.setAttribute('aria-current','location');else link.removeAttribute('aria-current');});}
  },{rootMargin:'-80px 0px -70% 0px',threshold:0});
  $$('.chapter').forEach(section=>observer.observe(section));
  document.addEventListener('keydown',event=>{
    if(event.key==='/'&&!['INPUT','TEXTAREA','SELECT'].includes(document.activeElement.tagName)&&innerWidth>=960&&!document.querySelector('dialog[open]')){event.preventDefault();$('#section-search').focus();}
  });
  $('#type-edit').addEventListener('input',event=>{$('#type-live').textContent=event.target.value||'Your data plan is ready to install';});
  $('#type-weight').addEventListener('input',event=>{$('#type-live').style.fontWeight=event.target.value;$('#weight-label').value=event.target.value;});
  const palettes={blue:'#2446B9',ink:'#152238',text:'#26364C',muted:'#4C5D73',white:'#FFFFFF',paper:'#F3F6FB',control:'#738198',lime:'#D7E991',success:'#176348','success-soft':'#E9F5EE',warning:'#805300','warning-soft':'#FFF2D8',danger:'#A62E2A','danger-soft':'#FCEDEC',info:'#22509C','info-soft':'#EDF3FF'};
  function luminance(hex){const rgb=hex.slice(1).match(/../g).map(h=>parseInt(h,16)/255).map(c=>c<=.04045?c/12.92:((c+.055)/1.055)**2.4);return rgb[0]*.2126+rgb[1]*.7152+rgb[2]*.0722;}
  function ratio(a,b){const x=luminance(a),y=luminance(b);return (Math.max(x,y)+.05)/(Math.min(x,y)+.05);}
  const pairs=[['ink','white','Headings and financial amounts'],['text','white','Reading text'],['muted','white','Secondary text'],['white','blue','Primary button and brand field'],['blue','white','Links and focus outline'],['control','white','Essential field boundary'],['success','success-soft','Confirmed state'],['warning','warning-soft','Attention state'],['danger','danger-soft','Failure state'],['info','info-soft','Information state'],['ink','lime','Accent illustration label']];
  $('#contrast-pairs').innerHTML=pairs.map(([a,b,use])=>`<tr><td>${a}</td><td>${b}</td><td class="mono">${ratio(palettes[a],palettes[b]).toFixed(2)}:1</td><td>${use}</td></tr>`).join('');
  for(const id of ['contrast-fg','contrast-bg']){
    $('#'+id).innerHTML=Object.keys(palettes).map(name=>`<option value="${name}">${name} · ${palettes[name]}</option>`).join('');
    $('#'+id).addEventListener('change',updateContrast);
  }
  $('#contrast-fg').value='ink';$('#contrast-bg').value='white';
  function updateContrast(){const a=palettes[$('#contrast-fg').value],b=palettes[$('#contrast-bg').value],r=ratio(a,b);const area=$('#contrast-output');area.style.color=a;area.style.background=b;area.textContent=`${r.toFixed(2)}:1. ${r>=4.5?'Passes normal-text target.':r>=3?'Large text / non-text target only.':'Does not meet either target.'} Travel data, clearly priced.`;}
  updateContrast();
  $('#icon-grid').innerHTML=Object.keys(window.FX_ICONS).map(name=>`<div class="icon-cell">${studies.icon(name)}<span>${name}</span><a href="assets/icons/${name}.svg" download aria-label="Download ${name} icon">SVG</a></div>`).join('');
  $('#validation-demo').addEventListener('submit',event=>{
    event.preventDefault();const input=$('#demo-email'),valid=input.validity.valid&&!!input.value.trim();
    $('#demo-email-error').hidden=valid;$('#demo-email-error').textContent=valid?'':'Enter a complete email address, such as amaka@example.invalid.';
    input.setAttribute('aria-invalid',String(!valid));$('#validation-result').textContent=valid?'Address format accepted in this example. No message was sent.':'';if(!valid)input.focus();
  });
  $('#email-switch').addEventListener('change',event=>{$('#switch-result').textContent='Email order updates are '+(event.target.checked?'on':'off')+' in this example.';});
  $('#document-demo').addEventListener('change',event=>{
    const file=event.target.files[0],result=$('#document-result');
    if(!file){result.textContent='No file selected.';return;}
    const valid=file.size<=5*1024*1024&&/\.(pdf|png|jpe?g)$/i.test(file.name);
    event.target.setAttribute('aria-invalid',String(!valid));result.className=valid?'help':'field-error';result.textContent=valid?`${file.name} · ${(file.size/1024).toFixed(1)} KiB. Selected locally; nothing uploaded.`:'Choose a PNG, JPEG or PDF no larger than 5 MiB. The server must also validate its content.';
  });
  $$('.fx-tabs[role="tablist"]').forEach(list=>{
    const tabs=$$('[role="tab"]',list);
    function activate(tab){tabs.forEach(item=>{const active=item===tab;item.setAttribute('aria-selected',String(active));item.tabIndex=active?0:-1;document.getElementById(item.getAttribute('aria-controls')).hidden=!active;});}
    tabs.forEach((tab,index)=>{tab.addEventListener('click',()=>activate(tab));tab.addEventListener('keydown',event=>{
      let next;if(event.key==='ArrowRight')next=(index+1)%tabs.length;else if(event.key==='ArrowLeft')next=(index+tabs.length-1)%tabs.length;else if(event.key==='Home')next=0;else if(event.key==='End')next=tabs.length-1;else return;
      event.preventDefault();activate(tabs[next]);tabs[next].focus();
    });});
  });
  const records=Array.from({length:12},(_,index)=>({ref:'FXP-SAMPLE-'+(1042-index),country:['United Kingdom','France','United States','Germany'][index%4],state:['ready','pending','failed','ready'][index%4],amount:BigInt([750000,600000,1200000,900000,1400000,550000,420000,800000,950000,300000,1100000,700000][index])}));
  let recordPage=0,ascending=false;
  function renderRecords(){
    const query=$('#record-search').value.trim().toLowerCase(),state=$('#record-status').value;
    const rows=records.filter(row=>(state==='all'||row.state===state)&&(row.ref+' '+row.country).toLowerCase().includes(query)).sort((a,b)=>a.amount===b.amount?0:(a.amount>b.amount?1:-1)*(ascending?1:-1));
    const pages=Math.max(1,Math.ceil(rows.length/5));recordPage=Math.min(recordPage,pages-1);
    $('#record-rows').innerHTML=rows.slice(recordPage*5,recordPage*5+5).map(row=>`<tr><td class="mono">${row.ref}</td><td>${row.country}</td><td>${row.state==='ready'?studies.status('Ready to install','success','check'):row.state==='pending'?studies.status('Awaiting confirmation','warning','clock'):studies.status('Delivery failed','danger','warning')}</td><td class="money" style="text-align:right">${studies.money(row.amount)}</td></tr>`).join('')||( '<tr><td colspan="4">No orders match. Clear the search or choose another status.</td></tr>');
    $('#record-count').textContent=rows.length+' sample order'+(rows.length===1?'':'s');$('#page-count').textContent=`${recordPage+1} / ${pages}`;$('#page-prev').disabled=recordPage===0;$('#page-next').disabled=recordPage>=pages-1;
    $('#amount-heading').setAttribute('aria-sort',ascending?'ascending':'descending');$('#sort-amount').setAttribute('aria-label','Sort amount '+(ascending?'descending':'ascending'));
  }
  for(const name of ['record-search','record-status'])$('#'+name).addEventListener(name==='record-search'?'input':'change',()=>{recordPage=0;renderRecords();});
  $('#sort-amount').addEventListener('click',()=>{ascending=!ascending;recordPage=0;renderRecords();});$('#page-prev').addEventListener('click',()=>{recordPage--;renderRecords();});$('#page-next').addEventListener('click',()=>{recordPage++;renderRecords();});
  $('#clear-record-filters').addEventListener('click',()=>{$('#record-search').value='';$('#record-status').value='all';recordPage=0;renderRecords();tell('Search and status filters cleared.');});renderRecords();
  for(const id of ['screen-select','screen-condition'])$('#'+id).addEventListener('change',renderStudy);
  function setWidth(mobile){$('#prototype-wrap').classList.toggle('mobile',mobile);$('#preview-wide').setAttribute('aria-pressed',String(!mobile));$('#preview-mobile').setAttribute('aria-pressed',String(mobile));}
  $('#preview-wide').addEventListener('click',()=>setWidth(false));$('#preview-mobile').addEventListener('click',()=>setWidth(true));renderStudy();
  $('#purchase-confirm').addEventListener('click',()=>{
    if(!$('#device-check').checked){$('#purchase-error').hidden=false;$('#purchase-error').textContent='Confirm that your device supports eSIM and is unlocked.';$('#device-check').setAttribute('aria-invalid','true');$('#device-check').focus();return;}
    const outcome=$('#outcome-select').value,amount=studies.money(selectedPlan.minor);
    const messages={ready:['Ready to install',`Delivery is confirmed in this demonstration. ${amount} is captured once, and private installation details become available.`,'success','check'],pending:['Awaiting confirmation',`${amount} remains reserved. Check the original order before making another purchase.`,'warning','clock'],unknown:['Confirmation delayed',`The result is uncertain. ${amount} remains reserved while the original provider reference is checked. Do not start a replacement purchase.`,'warning','clock'],failed:['Delivery failed',`The provider failure is confirmed in this demonstration. The reserved ${amount} is released once.`,'danger','warning']};
    const [title,message,kind,glyph]=messages[outcome];$('#purchase-review').hidden=true;const result=$('#purchase-result');result.hidden=false;
    result.innerHTML=studies.status(title,kind,glyph)+'<p id="outcome-copy" style="margin-top:18px"></p><div class="fx-actions"><button class="fx-btn secondary" type="button" id="explore-orders">Explore order screen</button><button class="fx-btn quiet" type="button" data-close>Close preview</button></div>';
    $('#outcome-copy').textContent=message;result.tabIndex=-1;result.focus();$('#explore-orders').addEventListener('click',()=>{$('#purchase-dialog').close();goScreen('orders');});
  });
  $('#suspend-form').addEventListener('submit',event=>{event.preventDefault();$('#suspend-result').textContent='Suspension example reviewed. No account was changed; a real operation must commit its required audit and access revocation together.';});
  function showAction(title,message){let dialog=$('#action-dialog');if(!dialog){dialog=document.createElement('dialog');dialog.id='action-dialog';dialog.setAttribute('aria-labelledby','action-title');dialog.innerHTML='<h2 id="action-title"></h2><p id="action-copy"></p><button class="fx-btn secondary" type="button" data-close>Close preview</button>';document.body.append(dialog);}$('#action-title').textContent=title;$('#action-copy').textContent=message;openDialog('action-dialog');}
  $('#product-preview').addEventListener('change',event=>{if(event.target.id==='proto-country')$('#proto-plans').innerHTML=studies.planRows(event.target.value);if(event.target.id==='refund-type'){const external=event.target.value==='external';$('#refund-original').value=external?'FXP-SAMPLE-PAY-1007':'FXP-SAMPLE-1042';const labels=$$('dt',$('#refund-evidence')),values=$$('dd',$('#refund-evidence'));labels[0].textContent=external?'Payment reference':'Order reference';values[0].textContent=$('#refund-original').value;labels[1].textContent=external?'Original payment':'Customer charge';values[1].textContent=external?'₦10,000.00':'₦7,500.00';labels[2].textContent=external?'Payment provider':'Expected supplier cost';values[2].textContent=external?'Paystack':'USD 1.5000';labels[3].textContent=external?'Processed refund':'Confirmed supplier credit';values[3].textContent='Not yet verified';$('#refund-original-help').textContent=external?'Original wallet funding: ₦10,000.00. Use its payment reference, not an eSIM order ID.':'Original captured purchase: ₦7,500.00. Retain cancellation and compensation evidence.';}});
  $('#product-preview').addEventListener('click',event=>{
    if(event.target.closest('#reveal-installation')){const button=$('#reveal-installation'),details=$('#private-installation');details.hidden=!details.hidden;button.textContent=details.hidden?'View installation details':'Hide installation details';button.setAttribute('aria-expanded',String(!details.hidden));}
    if(event.target.closest('[data-proto-check]'))$('#proto-order-message').textContent='Still awaiting provider confirmation in this example. Keep reference FXP-SAMPLE-1041.';
    if(event.target.closest('[data-proto-retry]')){$('#screen-condition').value='default';renderStudy();}
    if(event.target.closest('[data-proto-settings]'))showAction('Account settings','In the application, password and email changes require the current password or new-address proof. A financial wallet currency is never relabelled by a display preference.');
    if(event.target.closest('[data-proto-recovery]'))showAction('Reset your password','Enter your email on the recovery screen. If an account matches, FxPort offers a private expiring link. This preview sends no email and does not reveal whether an address is registered.');
  });
  $('#product-preview').addEventListener('submit',event=>{
    const form=event.target.closest('[data-proto-form]');if(!form)return;event.preventDefault();const result=$('[data-form-result]',form),kind=form.dataset.protoForm;
    if(!form.checkValidity()){result.textContent='Check the required fields and enter valid values.';form.querySelector(':invalid')?.focus();return;}
    if(kind==='funding'){
      const raw=$('#proto-amount').value.trim();if(!/^\d+(\.\d{1,2})?$/.test(raw)){result.textContent='Enter a positive NGN amount with up to two decimal places.';$('#proto-amount').focus();return;}
      const [whole,fraction='']=raw.split('.'),minor=BigInt(whole)*100n+BigInt(fraction.padEnd(2,'0'));
      if(minor<=0n||minor>9000000000000000n){result.textContent='Enter a positive amount within the supported wallet limit.';return;}
      showAction('Checkout handoff',`The application would open Paystack for ${studies.money(minor)} using the same durable payment reference. Returning from checkout stays pending until payment evidence is verified. No checkout opens and no money moves in this preview.`);
    }else if(kind==='review'){
      if($('#review-decision').value==='rejected'&&!$('#review-reason').value.trim()){result.textContent='Enter a specific correction before returning this document.';$('#review-reason').focus();return;}
      result.textContent='Decision pattern reviewed for version 2. No identity record was changed in this kit.';
    }else if(kind==='refund'){
      const raw=$('#refund-amount').value.trim();if(!/^\d+(\.\d{1,2})?$/.test(raw)||!$('#refund-reason').value.trim()){result.textContent='Enter a positive amount and a reason.';return;}
      const [w,f='']=raw.split('.'),minor=BigInt(w)*100n+BigInt(f.padEnd(2,'0'));
      if(minor<=0n||minor>($('#refund-type').value==='external'?1000000n:750000n)){result.textContent='The reviewed amount must be positive and cannot exceed the original amount less prior refunds.';return;}
      result.textContent=$('#refund-type').value==='external'?'External refund review example. Provider-processed evidence is required before recording repayment. No refund was issued.':'Wallet-credit review example. Cancellation evidence, linked compensation and aggregate limits must be checked. No credit was issued.';
    }else if(kind==='identity')result.textContent='Submission pattern reviewed. A real new document would remain pending until an attributable review; this kit uploads nothing.';
    else if(kind==='signin'){showAction('Sign-in preview','The form layout and validation are demonstrated here. This kit does not authenticate, store a password or create a session. Use the screen selector to explore the customer overview.');form.reset();}
    else if(kind==='register'){result.textContent='Registration pattern reviewed. A real account requires server validation, email ownership proof and identity review. No account was created.';}
  });
  window.FX_KIT_CHECKS={contrast:ratio,palette:palettes,screenCount:Object.keys(studies.description).length};
})();
