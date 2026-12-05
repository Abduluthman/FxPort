const {test}=require('node:test');
const assert=require('node:assert/strict');
const vm=require('node:vm');
const fs=require('node:fs');
const path=require('node:path');
function client(fetch,globals={}){
  const assigned=[];
  const context={fetch,Response,AbortController,FormData,URLSearchParams,setTimeout,clearTimeout,WeakSet,document:{cookie:'csrf_access_token=synthetic-csrf',addEventListener(){}},location:{pathname:'/login',assign:value=>assigned.push(value)}};
  Object.assign(context,globals);context.window=context;vm.createContext(context);
  vm.runInContext(fs.readFileSync(path.join(__dirname,'../static/js/app.js'),'utf8'),context);
  return {api:context.FxPortApi,actions:context.FxPortActions,context,assigned};
}

test('denied optional cross-tab capability does not break account requests',async()=>{
  const {api}=client(async()=>new Response('{"ok":true}'),{BroadcastChannel:class{constructor(){throw Error('Denied capability');}}});
  assert.equal((await api.json('/api/test')).ok,true);
});
test('financial change signals contain no request or account details',async()=>{
  const messages=[],events=[];
  const {api}=client(async()=>new Response('{"reference":"synthetic-private-reference"}'),{Event,BroadcastChannel:class{postMessage(value){messages.push(value);}},dispatchEvent:event=>events.push(event.type)});
  await api.post('/api/orders',{quote_reference:'synthetic-quote'},{headers:{'Idempotency-Key':'synthetic-key'}});
  assert.deepEqual(messages,['changed']);assert.deepEqual(events,['fxport:financial-changed']);
});
test('requests retain same-origin cookies and current CSRF token',async()=>{
  let sent;const {api}=client(async(p,o)=>{sent=o;return new Response('{"ok":true}',{headers:{'Content-Type':'application/json'}});});
  assert.equal((await api.post('/api/test',{value:1})).ok,true);
  assert.equal(sent.credentials,'same-origin');assert.equal(sent.headers['X-CSRF-TOKEN'],'synthetic-csrf');
});
test('a stalled header request has a bounded read deadline',async()=>{
  const {api}=client(()=>new Promise(()=>{}));
  await assert.rejects(api.json('/api/test',{timeoutMs:20}),e=>e.code==='REQUEST_TIMEOUT'&&!e.uncertain);
});
test('a stalled body is bounded and a write outcome remains uncertain',async()=>{
  const {api}=client(async()=>new Response(new ReadableStream({start(){}})));
  await assert.rejects(api.post('/api/test',{}, {timeoutMs:20}),e=>e.code==='REQUEST_TIMEOUT'&&e.uncertain===true);
});
test('external cancellation cannot report a submitted write as cancelled on server',async()=>{
  const {api}=client(()=>new Promise(()=>{})),controller=new AbortController();
  const result=api.post('/api/test',{}, {signal:controller.signal});controller.abort();
  await assert.rejects(result,e=>e.code==='REQUEST_INTERRUPTED'&&e.uncertain===true);
});
test('safe task returns reject external and credential-bearing destinations',()=>{
  const {api}=client(async()=>new Response('{}'));
  assert.equal(api.safeNext('/orders'),'/orders');
  for(const value of ['https://example.invalid','//example.invalid','/orders?token=secret','/admin/../profile',null])assert.equal(api.safeNext(value),null);
});
test('known-session expiry locks in place instead of discarding the task',async()=>{
  const {api,context,assigned}=client(async()=>new Response('{"error":"Expired"}',{status:401}));let locked=0;
  context.location.pathname='/profile';context.FxPortSession={known:()=>true,requireSignIn:()=>locked++};
  await assert.rejects(api.json('/api/auth/profile'),e=>e.status===401);
  assert.equal(locked,1);assert.equal(assigned.length,0);
});
test('repeated action events produce one in-flight operation and restore controls',async()=>{
  const {actions}=client(async()=>new Response('{}'));const button={disabled:false};const owner={matches:()=>false,querySelectorAll:()=>[button],setAttribute(){}};
  let release,calls=0;const pending=actions.run(owner,()=>{calls++;return new Promise(resolve=>{release=resolve;});});
  await actions.run(owner,()=>{calls++;});assert.equal(calls,1);assert.equal(button.disabled,true);release();await pending;assert.equal(button.disabled,false);
});
