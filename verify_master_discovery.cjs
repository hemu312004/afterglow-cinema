const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),D=require('./web/discovery.js');
const base=process.argv[2];assert.match(base,/^http:\/\/127\.0\.0\.1:\d+$/);
class El{
 constructor(){this.hidden=false;this.value='';this.textContent='';this.innerHTML='';this.dataset={};this.style={};this.attrs={};this.listeners={};this.className='';this.classList={toggle(){}};this.open=false;this.disabled=false;this.currentTime=0;this.duration=8;this.ended=false;this._btn={disabled:false,textContent:''};}
 addEventListener(name,fn){this.listeners[name]=fn;}
 setAttribute(k,v){this.attrs[k]=v;} removeAttribute(k){delete this.attrs[k];if(k==='src')this.src='';}
 querySelector(){return this._btn;} focus(){} click(){return this.listeners.click?.({target:this});}
 emit(name,event={}){return this.listeners[name]?.({target:this,preventDefault(){},...event});}
 showModal(){this.open=true;} close(){this.open=false;this.emit('close');}
 load(){} pause(){this.emit('pause');} play(){return Promise.resolve();} closest(){return this;}
}
const html=fs.readFileSync('web/index.html','utf8'),ids=Object.fromEntries([...html.matchAll(/id="([^"]+)"/g)].map(x=>[x[1],new El()]));
ids.loginScreen.hidden=false;ids.appScreen.hidden=true;ids.filterSort.value='featured';
const nav=['browse','shows','movies','new','personal','languages','watchlist','continue'].map(mode=>{const x=new El();x.dataset={mode};return x;});
const listeners={},document={getElementById:k=>ids[k],querySelectorAll:s=>s==='.nav'?nav:[],addEventListener:(n,fn)=>listeners[n]=fn};
let cookie='';
async function wrappedFetch(path,options={}){
 const headers=new Headers(options.headers||{});if(cookie)headers.set('Cookie',cookie);if(options.method==='POST')headers.set('Origin',base);
 const r=await fetch(base+path,{...options,headers});const set=r.headers.get('set-cookie');if(set)cookie=set.split(';')[0];return r;
}
async function real(path){const r=await wrappedFetch(path);assert.equal(r.status,200);return r.json();}
async function wait(predicate,label){const end=Date.now()+6000;while(Date.now()<end){if(predicate())return;await new Promise(r=>setTimeout(r,25));}throw Error('Timeout: '+label);}
function clickData(dataset){const el=new El();el.dataset=dataset;listeners.click({target:el});}
(async()=>{
 const sign=await wrappedFetch('/api/signup',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({username:'discovery_qa_viewer',password:'LocalTest!90317long'})});assert.equal(sign.status,201);
 const ctx={document,window:{AfterglowDiscovery:D},URLSearchParams,fetch:wrappedFetch,setTimeout,clearTimeout,console,performance};
 vm.runInNewContext(fs.readFileSync('web/app.js','utf8'),ctx,{filename:'web/app.js'});
 await wait(()=>!ids.appScreen.hidden&&ids.shelves.innerHTML.includes('The Afterglow collection'),'authenticated home');
 assert.ok(ids.heroContent.innerHTML.includes('Mile 79'));assert.ok(ids.heroContent.innerHTML.includes('data-hero="next"'));
 console.log('PASS master UI: actual account, authenticated catalog, rotating-feature controls.');
 const first=ids.heroContent.innerHTML;clickData({hero:'next'});assert.notEqual(ids.heroContent.innerHTML,first);
 ids.search.value='Mile 79';await ids.search.emit('keydown',{key:'Enter'});await wait(()=>ids.shelves.innerHTML.includes('Mile 79')&&ids.heading.textContent==='Search results','actual search');
 const h=await real('/api/search/history');assert.ok(h.searches.includes('Mile 79'));
 ids.search.value='';ids.search.emit('input');await wait(()=>ids.heading.textContent==='Discover','search clear');
 await ids.openSettings.emit('click');await wait(()=>ids.settingsDialog.open,'settings');
 ids.uiLanguage.value='te';ids.tvMode.checked=true;ids.hoverPreviews.checked=false;await ids.uiLanguage.emit('change');
 await wait(()=>ids.heading.textContent==='అన్వేషించండి','translated heading');
 let me=await real('/api/me');let profile=me.profiles.find(p=>p.id===me.active_profile);assert.equal(profile.ui_language,'te');assert.equal(profile.tv_mode,true);assert.equal(profile.hover_preview,false);
 ids.uiLanguage.value='en';await ids.uiLanguage.emit('change');await wait(()=>ids.heading.textContent==='Discover','back to English');
 ids.settingsClose.emit('click');console.log('PASS master UI: real server search history and persistent Telugu/TV/hover settings.');
 await ids.logout.emit('click');await wait(()=>ids.appScreen.hidden&&!ids.loginScreen.hidden,'registered direct logout');
 assert.ok(!ids.confirmDialog.open);assert.equal((await wrappedFetch('/api/me')).status,401);
 console.log('PASS master UI: registered direct sign-out revokes real session, no stale view.');
 await ids.login.emit('submit');await wait(()=>!ids.appScreen.hidden,'guest entry');await ids.logout.emit('click');await wait(()=>ids.confirmDialog.open,'guest confirmation');
 await ids.confirmCancel.emit('click');assert.equal((await wrappedFetch('/api/me')).status,200);await ids.logout.emit('click');await ids.confirmApply.emit('click');await wait(()=>ids.appScreen.hidden&&!ids.loginScreen.hidden,'guest logout');assert.equal((await wrappedFetch('/api/me')).status,401);
 console.log('PASS master UI: guest sign-out requires confirm, cancel preserves live real session.');
})().catch(e=>{console.error(e);process.exitCode=1;});
