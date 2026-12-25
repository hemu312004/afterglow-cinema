// DOM/media-event contract for actual browser edition using its real localStorage adapter.
// This is not a real browser or a video decoder. FFmpeg checks media separately.
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');

const html=fs.readFileSync('index.html','utf8');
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
ids.loginScreen.hidden=false;ids.appScreen.hidden=true;ids.player.duration=8;
const nav=['browse','watchlist','continue'].map(mode=>{const x=new El();x.dataset={mode};return x;});
const listeners={};
const {create}=require('./browser-store.js');
const m=new Map(),store={getItem:k=>m.get(k)||null,setItem:(k,v)=>m.set(k,v),removeItem:k=>m.delete(k)};
const load=async p=>JSON.parse(fs.readFileSync(p,'utf8'));
const adapter=create(store,load);
const document={getElementById:k=>ids[k],querySelectorAll:s=>s==='.nav'?nav:[],addEventListener:(n,fn)=>listeners[n]=fn};
const ctx={document,URLSearchParams,window:{BrowserCinema:adapter,AfterglowDiscovery:require('./discovery.js')},setTimeout,clearTimeout,console};
vm.runInNewContext(fs.readFileSync('app.js','utf8'),ctx,{filename:'web/app.js'});
async function wait(predicate,label){const end=Date.now()+5000;while(Date.now()<end){if(predicate())return;await new Promise(r=>setTimeout(r,20));}throw Error('Timeout: '+label);}
function clickData(dataset){const e=new El();e.dataset=dataset;listeners.click({target:e});}
async function real(path){return adapter.request(path);}
(async()=>{
 await ids.login.emit('submit');await wait(()=>!ids.appScreen.hidden&&ids.shelves.innerHTML.includes('Mile 79 of Nowhere'),'real catalog loaded');
 assert.equal(ids.profileName.textContent,'Alex');console.log('PASS UI: browser workspace renders original catalog.');
 clickData({mode:'references'});await wait(()=>ids.heading.textContent==='Reference catalog'&&ids.shelves.innerHTML.includes('REFERENCE ONLY'),'separate references');
 clickData({reference:'ref-movie-1'});await wait(()=>ids.detailDialog.open&&ids.detailBody.innerHTML.includes('NOT PLAYABLE'),'reference details');
 assert.ok(!ids.detailBody.innerHTML.includes('data-play'));ids.closeDetail.click();
 clickData({mode:'browse'});await wait(()=>ids.heading.textContent==='Discover','back to home');
 console.log('PASS UI: separated metadata-only reference title never exposes playback.');
 assert.ok(!ids.shelves.innerHTML.includes('REFERENCE ONLY'));
 assert.ok(ids.shelves.innerHTML.includes('Licensed photographic concept illustration'));
 clickData({mode:'shows'});await wait(()=>ids.heading.textContent==='Shows'&&ids.shelves.innerHTML.includes('Series concepts'),'shows');
 assert.ok(ids.shelves.innerHTML.includes('data-play'));
 clickData({mode:'movies'});await wait(()=>ids.heading.textContent==='Movies'&&ids.shelves.innerHTML.includes('Film concepts'),'movies');
 clickData({mode:'new'});await wait(()=>ids.heading.textContent==='New & Popular'&&ids.shelves.innerHTML.includes('2026'),'new previews');
 clickData({mode:'languages'});await wait(()=>ids.heading.textContent==='Browse by Languages'&&ids.shelves.innerHTML.includes('English metadata'),'languages');
 clickData({locale:'ja'});await wait(()=>ids.shelves.innerHTML.includes('終電の秘密'),'Japanese metadata');
 assert.ok(!ids.shelves.innerHTML.includes('Mile 79 of Nowhere'));
 clickData({locale:'hi'});await wait(()=>ids.shelves.innerHTML.includes('आधी रात की तरंग'),'Hindi metadata');
 clickData({mode:'personal'});await wait(()=>ids.heading.textContent==='My Library'&&!ids.personalLinks.hidden,'personal routes');
 clickData({mode:'browse'});await wait(()=>ids.heading.textContent==='Discover'&&ids.shelves.innerHTML.includes('Mile 79 of Nowhere'),'home');
 assert.ok(!ids.loadMoreWrap.hidden);await ids.loadMore.emit('click');await ids.loadMore.emit('click');await ids.loadMore.emit('click');await wait(()=>ids.shelves.innerHTML.includes('Science Fiction'),'additional unique sections');
 console.log('PASS UI: categories, actual localized metadata and finite progressive browse sections.');
 clickData({like:'train-station',enabled:'true'});await wait(()=>ids.notice.textContent.includes('Liked Last Light Express'),'like');
 assert.equal((await real('/api/titles/train-station')).liked,true);
 console.log('PASS UI: persisted like feedback.');
 ids.search.value='Last Light Expres';await ids.search.emit('keydown',{key:'Enter'});await wait(()=>ids.shelves.innerHTML.includes('Last Light Express'),'fuzzy actual query');
 assert.ok((await real('/api/search/history')).searches.includes('Last Light Expres'));
 ids.search.value='';ids.search.emit('input');await wait(()=>ids.heading.textContent==='Discover','clear search');
 ids.filterYear.value='2024';await ids.filterYear.emit('change');await wait(()=>ids.shelves.innerHTML.includes('A Map of Rain')&&!ids.shelves.innerHTML.includes('Last Light Express'),'actual year filter');
 await ids.clearFilters.emit('click');await wait(()=>ids.shelves.innerHTML.includes('Mile 79 of Nowhere'),'reset filters');
 console.log('PASS UI: fuzzy search, stored search history and year filtering.');
 ids.filterKind.value='Film concept';await ids.filterKind.emit('change');await wait(()=>ids.shelves.innerHTML.includes('A Map of Rain')||ids.shelves.innerHTML.includes('The Atlas of Silence'),'film filter');
 ids.filterYear.value='';ids.filterBatch.value='photo';await ids.filterBatch.emit('change');await wait(()=>ids.shelves.innerHTML.includes('An Ocean Between Us')&&!ids.shelves.innerHTML.includes('Mile 79 of Nowhere')&&ids.collectionLabel.textContent==='Explore original studies','combined photo batch filter');
 assert.ok(!ids.shelves.innerHTML.includes('Mile 79 of Nowhere'));
 await ids.clearFilters.emit('click');await wait(()=>ids.shelves.innerHTML.includes('Mile 79 of Nowhere'),'combined reset');
 ids.filterState.value='liked';await ids.filterState.emit('change');await wait(()=>ids.shelves.innerHTML.includes('Last Light Express')&&!ids.shelves.innerHTML.includes('Mile 79 of Nowhere'),'liked activity filter');
 ids.filterLanguage.value='ja';await ids.filterLanguage.emit('change');await wait(()=>ids.shelves.innerHTML.includes('Last Light Express'),'combined metadata language + liked filter');
 await ids.clearFilters.emit('click');await wait(()=>ids.heading.textContent==='Discover','clear combined filters');
 ids.search.value='2024';await ids.search.emit('input');await wait(()=>ids.shelves.innerHTML.includes('A Map of Rain')&&!ids.shelves.innerHTML.includes('Mile 79 of Nowhere'),'year search');
 ids.search.value='';await ids.search.emit('input');await wait(()=>ids.heading.textContent==='Discover','clear year search');
 assert.equal((await real('/api/catalog?kind=Film+concept&batch=photo')).titles.every(t=>t.format==='Film concept'&&t.media_kind==='Silent photographic motion preview'),true);
 console.log('PASS UI: combinable format, batch, real profile activity, metadata language and year search.');

 ids.search.value='lighthouse';ids.search.emit('input');await wait(()=>ids.shelves.innerHTML.includes('Tides Beneath the Glass')&&!ids.shelves.innerHTML.includes('Mile 79 of Nowhere'),'search');
 ids.search.value='no-such';ids.search.emit('input');await wait(()=>ids.shelves.innerHTML.includes('No matching titles'),'empty search');
 ids.search.value='';ids.search.emit('input');await wait(()=>ids.shelves.innerHTML.includes('Mile 79 of Nowhere'),'search clear');
 console.log('PASS UI: bundled catalog search, empty state and reset.');
 clickData({save:'mile-79',enabled:'true'});await wait(()=>ids.notice.textContent.includes('added to My List'),'save');
 clickData({mode:'watchlist'});await wait(()=>ids.heading.textContent==='My List'&&ids.shelves.innerHTML.includes('Mile 79 of Nowhere'),'watchlist');
 assert.equal((await real('/api/library')).watchlist.length,1);
 console.log('PASS UI: persisted watchlist write and dedicated My List view.');
 await ids.notificationButton.emit('click');await wait(()=>ids.notificationEvents.innerHTML.includes('Added to My List'),'persisted Activity Centre entries');
 assert.ok((await real('/api/activity')).unread>0);
 await ids.activityReadAll.emit('click');await wait(()=>ids.notificationCount.hidden,'marked activity read');
 assert.equal((await real('/api/activity')).unread,0);
 const backup=JSON.stringify(await real('/api/workspace/export'));const profileBackup=await real('/api/profile/export');assert.ok(profileBackup.profile);
 await ids.importWorkspace.emit('change',{target:{files:[{size:backup.length,text:async()=>backup}],value:'test.json'}});await wait(()=>ids.confirmDialog.open,'workspace validation and confirm');
 await ids.confirmApply.emit('click');await wait(()=>ids.notice.textContent==='Workspace imported.','workspace restore');
 assert.equal((await real('/api/library')).watchlist.length,1);
 console.log('PASS UI: persistent Activity Centre read-all and confirmed local workspace import.');
 clickData({open:'mile-79'});await wait(()=>ids.detailDialog.open&&ids.detailBody.innerHTML.includes('Mile 79 of Nowhere'),'title detail');
 clickData({play:'mile-79'});await wait(()=>ids.playerDialog.open&&ids.player.src==='./assets/clips/mile-79.mp4','video source');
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
 assert.equal((await create(store,load).request('/api/me')).active_profile,profileState.active_profile);
 assert.equal((await create(store,load).request('/api/library')).watchlist.length,1);
 clickData({addProfile:'true'});await wait(()=>ids.editProfileDialog.open,'add profile');
 ids.editProfileName.value='Nova';ids.editProfileColor.value='violet';await ids.editProfileForm.emit('submit');
 await wait(()=>ids.profileChooser.innerHTML.includes('Nova')&&!ids.profileChooser.innerHTML.includes('Add Profile'),'fifth profile created');
 assert.equal((await real('/api/me')).profiles.length,5);
 console.log('PASS UI: Add Profile creates a fifth session-scoped fictional profile.');
 
 clickData({editProfile:String(profileState.active_profile)});await wait(()=>ids.editProfileDialog.open,'edit profile');
 ids.editProfileName.value='Sky';ids.editProfileColor.value='red';await ids.editProfileForm.emit('submit');
 await wait(()=>ids.profileName.textContent==='Sky','profile update');
 assert.equal((await real('/api/me')).profiles.find(p=>p.id===profileState.active_profile).color,'red');
 clickData({mode:'browse'});await wait(()=>ids.shelves.innerHTML.includes('Original collection'),'browse');await ids.loadMore.emit('click');await wait(()=>ids.shelves.innerHTML.includes('From your saved and viewed genres'),'actual recommendations');
 console.log('PASS UI: fictional editable profile and activity-driven recommendations.');
 const profile=(await real('/api/me')).profiles[1];clickData({profile:String(profile.id)});await wait(()=>ids.profileName.textContent==='Riley','profile switch');
 assert.equal((await real('/api/library')).watchlist.length,0);
 console.log('PASS UI: resume seek, completion update and isolated profile switch.');
 await ids.openSettings.emit('click');await wait(()=>ids.settingsDialog.open,'settings dialog');
 ids.uiLanguage.value='te';ids.tvMode.checked=true;ids.hoverPreviews.checked=false;await ids.uiLanguage.emit('change');await wait(()=>ids.heading.textContent==='అన్వేషించండి'||ids.heading.textContent==='Continue watching','Telugu interface preference');
 const settingsProfile=(await real('/api/me')).profiles.find(x=>x.id===profile.id);assert.equal(settingsProfile.ui_language,'te');assert.equal(settingsProfile.tv_mode,true);assert.equal(settingsProfile.hover_preview,false);
 ids.uiLanguage.value='en';await ids.uiLanguage.emit('change');
 console.log('PASS UI: persistent Telugu interface, TV navigation and hover preference.');

 ids.reduceAnimations.checked=true;await ids.reduceAnimations.emit('change');
 assert.equal((await real('/api/me')).profiles.find(x=>x.id===profile.id).reduce_motion,true);
 await ids.clearHistory.emit('click');await wait(()=>ids.confirmDialog.open,'history confirmation');
 await ids.confirmCancel.emit('click');
 assert.ok(!ids.confirmDialog.open);
 await ids.openSettings.emit('click');await ids.clearHistory.emit('click');await ids.confirmApply.emit('click');
 assert.equal((await real('/api/library')).continue.length,0);
 console.log('PASS UI: persisted profile settings and confirmed history clear.');
 await ids.logout.emit('click');await wait(()=>ids.confirmDialog.open,'reset confirmation');await ids.confirmApply.emit('click');await wait(()=>ids.appScreen.hidden&&!ids.loginScreen.hidden,'logout');
 await assert.rejects(adapter.request('/api/me'),{status:401});
 console.log('PASS UI: reset clears local demo workspace.');
})().catch(err=>{console.error(err);process.exitCode=1;});
