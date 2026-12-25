// DOM/media-event contract test for the *actual* application script; uses real local HTTP.
// This is not a real browser or a video decoder. FFmpeg checks media separately.
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const base=process.argv[2];if(!/^http:\/\/127\.0\.0\.1:\d+$/.test(base||''))throw Error('Expected local test server URL');
const html=fs.readFileSync('web/index.html','utf8');
class El{
 constructor(){this.hidden=false;this.value='';this.textContent='';this.innerHTML='';this.dataset={};this.style={};this.attrs={};this.listeners={};this.className='';this.classList={toggle(){}};this.open=false;this.disabled=false;this.currentTime=0;this.duration=8;this.ended=false;this._btn={disabled:false,textContent:''};}
 addEventListener(name,fn){this.listeners[name]=fn;}
 setAttribute(k,v){this.attrs[k]=v;}
 removeAttribute(k){delete this.attrs[k];if(k==='src')this.src='';}
 querySelector(){return this._btn;}
 click(){return this.listeners.click?.({target:this});}
 emit(name,event={}){return this.listeners[name]?.({target:this,preventDefault(){},...event});}
 showModal(){this.open=true;}
 close(){this.open=false;this.emit('close');}
 load(){}
 pause(){this.emit('pause');}
 play(){this.emit('play');return Promise.resolve();}
 closest(){return this;}
}
const ids=Object.fromEntries([...html.matchAll(/id="([^"]+)"/g)].map(x=>[x[1],new El()]));
ids.loginScreen.hidden=false;ids.appScreen.hidden=true;ids.username.value='viewer';ids.password.value='afterglow-demo';ids.player.duration=8;
const nav=['browse','watchlist','continue'].map(mode=>{const x=new El();x.dataset={mode};return x;});
const listeners={};
let cookie='';
const wrappedFetch=async(path,options={})=>{
 const headers=new Headers(options.headers||{});if(cookie)headers.set('Cookie',cookie);
 const response=await fetch(base+path,{...options,headers});
 const value=response.headers.get('set-cookie');if(value)cookie=value.split(';')[0];
 return response;
};
const document={getElementById:k=>ids[k],querySelectorAll:s=>s==='.nav'?nav:[],addEventListener:(n,fn)=>listeners[n]=fn};
const ctx={document,fetch:wrappedFetch,URLSearchParams,window:{},setTimeout,clearTimeout,console};
vm.runInNewContext(fs.readFileSync('web/app.js','utf8'),ctx,{filename:'web/app.js'});
async function wait(predicate,label){const end=Date.now()+5000;while(Date.now()<end){if(predicate())return;await new Promise(r=>setTimeout(r,20));}throw Error('Timeout: '+label);}
function clickData(dataset){const e=new El();e.dataset=dataset;listeners.click({target:e});}
async function real(path){const r=await wrappedFetch(path);assert.equal(r.status,200);return r.json();}
(async()=>{
 await ids.login.emit('submit');await wait(()=>!ids.appScreen.hidden&&ids.shelves.innerHTML.includes('Mile 79 of Nowhere'),'real catalog loaded');
 assert.equal(ids.profileName.textContent,'Alex');console.log('PASS UI: authentic demo login renders original catalog.');
 assert.ok(!ids.shelves.innerHTML.includes('REFERENCE ONLY'));
 assert.ok(ids.shelves.innerHTML.includes('Licensed photographic concept illustration'));
 clickData({mode:'shows'});await wait(()=>ids.heading.textContent==='Shows'&&ids.shelves.innerHTML.includes('Real show references'),'shows references');
 assert.ok(!ids.shelves.innerHTML.includes('data-play'));
 clickData({mode:'movies'});await wait(()=>ids.heading.textContent==='Movies'&&ids.shelves.innerHTML.includes('Real movie references'),'movie references');
 clickData({mode:'new'});await wait(()=>ids.heading.textContent==='New & Popular'&&ids.shelves.innerHTML.includes('2026'),'new releases');
 clickData({mode:'languages'});await wait(()=>ids.heading.textContent==='Browse by Languages'&&ids.shelves.innerHTML.includes('English metadata'),'languages');
 clickData({mode:'personal'});await wait(()=>ids.heading.textContent==='My Netflix'&&!ids.personalLinks.hidden,'personal routes');
 clickData({mode:'browse'});await wait(()=>ids.heading.textContent==='Discover'&&ids.shelves.innerHTML.includes('Mile 79 of Nowhere'),'home');
 console.log('PASS UI: new screenshot-style functional navigation routes.');

 clickData({mode:'movies'});await wait(()=>ids.heading.textContent==='Movies'&&ids.shelves.innerHTML.includes('REFERENCE ONLY'),'movie reference rail');
 clickData({reference:'ref-movie-1'});await wait(()=>ids.detailDialog.open&&ids.detailBody.innerHTML.includes('AnyMart')&&ids.detailBody.innerHTML.includes('NOT PLAYABLE'),'real title reference');
 assert.ok(!ids.detailBody.innerHTML.includes('data-play'));
 ids.closeDetail.click();
 console.log('PASS UI: real-title reference opens factual metadata and has no play control.');
 ids.search.value='lighthouse';ids.search.emit('input');await wait(()=>ids.shelves.innerHTML.includes('Tides Beneath the Glass')&&!ids.shelves.innerHTML.includes('Mile 79 of Nowhere'),'search');
 ids.search.value='no-such';ids.search.emit('input');await wait(()=>ids.shelves.innerHTML.includes('No matching titles'),'empty search');
 ids.search.value='';ids.search.emit('input');await wait(()=>ids.shelves.innerHTML.includes('Mile 79 of Nowhere'),'search clear');
 console.log('PASS UI: live API search, empty state and reset.');
 clickData({save:'mile-79',enabled:'true'});await wait(()=>ids.notice.textContent.includes('added to My List'),'save');
 clickData({mode:'watchlist'});await wait(()=>ids.heading.textContent==='My List'&&ids.shelves.innerHTML.includes('Mile 79 of Nowhere'),'watchlist');
 assert.equal((await real('/api/library')).watchlist.length,1);
 console.log('PASS UI: persisted watchlist write and dedicated My List view.');
 clickData({open:'mile-79'});await wait(()=>ids.detailDialog.open&&ids.detailBody.innerHTML.includes('Mile 79 of Nowhere'),'title detail');
 clickData({play:'mile-79'});await wait(()=>ids.playerDialog.open&&ids.player.src==='/assets/clips/mile-79.mp4','video source');
 ids.player.emit('loadedmetadata');ids.player.currentTime=3.4;ids.player.emit('timeupdate');
 await wait(()=>ids.playerStatus.textContent.includes('saved'),'progress write');
 assert.equal((await real('/api/library')).continue[0].progress.position_ms,3400);
 await ids.closePlayer.emit('click');await wait(()=>!ids.playerDialog.open,'close media');
 clickData({mode:'continue'});await wait(()=>ids.heading.textContent==='Continue watching'&&ids.shelves.innerHTML.includes('Mile 79 of Nowhere'),'continue');
 console.log('PASS UI: title dialog, actual local original clip URL, simulated playback event persists resume position.');
 clickData({play:'mile-79'});await wait(()=>ids.playerDialog.open,'reopen media');ids.player.currentTime=0;ids.player.ended=false;ids.player.emit('loadedmetadata');
 assert.equal(ids.player.currentTime,3.4);ids.player.currentTime=8;ids.player.ended=true;ids.player.emit('ended');
 await wait(()=>ids.playerStatus.textContent.includes('completed'),'completion');
 assert.equal((await real('/api/library')).completed.length,1);
 await ids.closePlayer.emit('click');await wait(()=>!ids.playerDialog.open,'close completed');
 const profileState=await real('/api/me');
 clickData({addProfile:'true'});await wait(()=>ids.editProfileDialog.open,'add profile');
 ids.editProfileName.value='Nova';ids.editProfileColor.value='violet';await ids.editProfileForm.emit('submit');
 await wait(()=>ids.profileChooser.innerHTML.includes('Nova')&&!ids.profileChooser.innerHTML.includes('Add Profile'),'fifth profile created');
 assert.equal((await real('/api/me')).profiles.length,5);
 console.log('PASS UI: Add Profile creates a fifth session-scoped fictional profile.');
 
 clickData({editProfile:String(profileState.active_profile)});await wait(()=>ids.editProfileDialog.open,'edit profile');
 ids.editProfileName.value='Sky';ids.editProfileColor.value='red';await ids.editProfileForm.emit('submit');
 await wait(()=>ids.profileName.textContent==='Sky','profile update');
 assert.equal((await real('/api/me')).profiles.find(p=>p.id===profileState.active_profile).color,'red');
 clickData({mode:'browse'});await wait(()=>ids.shelves.innerHTML.includes('From your saved and viewed genres'),'actual recommendations');
 console.log('PASS UI: fictional editable profile and activity-driven recommendations.');
 const profile=(await real('/api/me')).profiles[1];clickData({profile:String(profile.id)});await wait(()=>ids.profileName.textContent==='Riley','profile switch');
 assert.equal((await real('/api/library')).watchlist.length,0);
 console.log('PASS UI: resume seek, completion update and isolated profile switch.');
 await ids.logout.emit('click');await wait(()=>ids.appScreen.hidden&&!ids.loginScreen.hidden,'logout');
 assert.equal((await wrappedFetch('/api/me')).status,401);
 console.log('PASS UI: logout revokes API session.');
})().catch(err=>{console.error(err);process.exitCode=1;});
