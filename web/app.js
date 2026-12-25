'use strict';
(() => {
const $=id=>document.getElementById(id),e=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const asset=p=>'/assets/'+String(p).split('/').map(encodeURIComponent).join('/');
let me=null,mode='browse',genre='',query='',gen=0,detailGen=0,searchTimer=null,currentDetail=null,playing=null,saveChain=Promise.resolve(),lastSaved=-1,playerDone=false,closingPlayer=false,introTimer=null,editingProfile=null,managingProfiles=false;
const all=new Map();let refs=null;
function notice(text='',err=false){const n=$('notice');n.hidden=!text;n.textContent=text;n.classList.toggle('error',err);}
function loginError(text=''){$('loginError').hidden=!text;$('loginError').textContent=text;}
async function api(path,body){
 const response=await fetch(path,body===undefined?{cache:'no-store',credentials:'same-origin'}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body),cache:'no-store',credentials:'same-origin'});
 let data;try{data=await response.json();}catch{throw new Error('Unexpected server response.');}
 if(!response.ok){const error=new Error(data.error?.message||'Local API request failed.');error.status=response.status;error.code=data.error?.code;throw error;}
 return data;
}
function active(){return me?.profiles.find(p=>p.id===me.active_profile);}
function signedOut(){
 gen++;detailGen++;me=null;all.clear();mode='browse';query='';genre='';$('search').value='';$('appScreen').hidden=true;$('loginScreen').hidden=false;currentDetail=null;
 if($('detailDialog').open)$('detailDialog').close();
 if($('profileDialog').open)$('profileDialog').close();
 if($('introDialog').open)$('introDialog').close();if($('editProfileDialog').open)$('editProfileDialog').close();clearTimeout(introTimer);introTimer=null;editingProfile=null;managingProfiles=false;
 if($('playerDialog').open)$('playerDialog').close();
 playing=null;playerDone=false;lastSaved=-1;video.pause();video.removeAttribute('src');video.load();
}
function handleError(err){if(err.status===401){signedOut();loginError(err.message);return;}notice(err.message,true);}
function setProfiles(){
 const p=active();if(!p)return;
 $('profileAvatar').className='avatar header-smile '+p.color;$('profileAvatar').textContent='';$('profileName').textContent=p.name;$('activeProfileLabel').textContent=p.name.toUpperCase();
 $('profileOptions').innerHTML=me.profiles.map(p=>'<button class="profile-option '+(p.id===me.active_profile?'selected':'')+'" data-profile="'+p.id+'"><span class="avatar '+e(p.color)+'">'+e(p.name[0])+'</span>'+e(p.name)+(p.id===me.active_profile?' · Active':'')+'</button>').join('');
}
function endIntro(){
 if(introTimer!==null){clearTimeout(introTimer);introTimer=null;}
 if($('introDialog').open)$('introDialog').close();
 if(me)showProfileChooser();
}
function playIntro(){
 // Original CSS-only silent motion, never imitates a protected sound.
 if(typeof window.matchMedia!=='function'||window.matchMedia('(prefers-reduced-motion: reduce)').matches){showProfileChooser();return;}
 $('introDialog').showModal();
 introTimer=setTimeout(endIntro,1300);
}
function showProfileChooser(){
 if(!me)return;
 $('chooserHeading').textContent=managingProfiles?'Manage profiles':'Who’s watching?';
 $('manageProfiles').textContent=managingProfiles?'Done':'Manage Profiles';
 $('profileChooser').innerHTML=me.profiles.map(p=>'<button class="profile-choice" '+(managingProfiles?'data-edit-profile':'data-profile')+'="'+p.id+'" aria-label="'+(managingProfiles?'Edit ':'Select ')+e(p.name)+' profile"><span class="chooser-avatar '+e(p.color)+'"><span class="smile-eyes"></span><span class="smile-mouth"></span>'+(p.name==='Junior'?'<span class="junior-badge">JUNIOR</span>':'')+(managingProfiles?'<span class="edit-indicator" aria-hidden="true">✎</span>':'')+'</span><span>'+e(p.name)+'</span></button>').join('')+(me.profiles.length<me.max_profiles?'<button class="profile-choice" data-add-profile="true" aria-label="Add Profile"><span class="chooser-avatar add-avatar">+</span><span>Add Profile</span></button>':'');
 if(!$('profileDialog').open)$('profileDialog').showModal();
}
function openProfileEdit(id){
 const p=id==='new'?null:me?.profiles.find(x=>x.id===id);if(id!=='new'&&!p)return;
 if(id==='new'&&me.profiles.length>=me.max_profiles)return;
 editingProfile=id;
 const aliases=me.alias_options.filter(x=>x===p?.name||!me.profiles.some(y=>y.name===x));
 $('editProfileTitle').textContent=p?'Edit fictional profile':'Add fictional profile';
 $('saveProfileButton').textContent=p?'Save profile':'Create profile';
 $('editProfileName').innerHTML=aliases.map(x=>'<option value="'+e(x)+'" '+(x===p?.name?'selected':'')+'>'+e(x)+'</option>').join('');
 $('editProfileColor').innerHTML=me.avatar_colors.map(x=>'<option value="'+e(x)+'" '+(x===p?.color?'selected':'')+'>'+e(x)+'</option>').join('');
 $('editProfileError').hidden=true;
 if($('profileDialog').open)$('profileDialog').close();
 $('editProfileDialog').showModal();
}
function closeProfileEdit(){
 editingProfile=null;if($('editProfileDialog').open)$('editProfileDialog').close();showProfileChooser();
}
function setMenu(v){$('profileMenu').hidden=!v;$('profileButton').setAttribute('aria-expanded',String(v));}
function remember(titles){titles.forEach(t=>all.set(t.id,t));}
function card(t){
 const saved=t.in_watchlist;
 return '<article class="card"><button class="poster-button" type="button" data-open="'+e(t.id)+'" aria-label="Details for '+e(t.title)+'"><img loading="lazy" src="'+e(asset(t.backdrop))+'" alt="Licensed photographic concept illustration for '+e(t.title)+'" width="1200" height="675"><span class="thumbnail-mark">'+(t.year===2026?'2026 · FICTIONAL':'FICTIONAL')+'</span><span class="thumbnail-title">'+e(t.title)+'</span>'+(saved?'<span class="list-badge">✓ SAVED</span>':'')+(t.progress&&t.progress.position_ms>0?'<span class="thumbnail-progress" aria-hidden="true"><span style="width:'+Math.min(100,Math.max(0,t.progress.position_ms/(t.duration*1000)*100))+'%"></span></span>':'')+'<span class="play-overlay" aria-hidden="true">▶</span></button><div class="card-body"><div class="card-title" title="'+e(t.title)+'">'+e(t.title)+'</div><div class="card-meta"><span>'+e(t.genre)+' · '+e(t.year)+'</span><span>8s demo</span></div>'+(t.progress&&t.progress.position_ms>0?'<div class="progressbar" aria-label="'+Math.round(t.progress.position_ms/(t.duration*1000)*100)+'% watched"><span style="width:'+Math.min(100,Math.max(0,t.progress.position_ms/(t.duration*1000)*100))+'%"></span></div>':'')+'<div class="card-actions"><button class="mini play" data-play="'+e(t.id)+'">'+(t.progress&&!t.progress.completed&&t.progress.position_ms>0?'Resume':'▶ Play')+'</button><button class="mini '+(saved?'saved':'')+'" data-save="'+e(t.id)+'" data-enabled="'+(!saved)+'" aria-label="'+(saved?'Remove from My List':'Add to My List')+': '+e(t.title)+'">'+(saved?'✓ Saved':'＋ List')+'</button></div></div></article>';
}
function shelf(title,items,layout='rail'){
 if(!items.length)return '';
 const heading='<div class="shelf-title"><h3>'+e(title)+'</h3><span>'+items.length+' '+(items.length===1?'story':'stories')+'</span></div>';
 const cards='<div class="poster-grid '+(layout==='rail'?'rail':'')+'"'+(layout==='rail'?' tabindex="0" aria-label="'+e(title)+' horizontal collection"':'')+'>'+items.map(card).join('')+'</div>';
 const arrows=layout==='rail'?'<button class="rail-arrow left" data-scroll="left" aria-label="Scroll '+e(title)+' left" disabled>‹</button><button class="rail-arrow right" data-scroll="right" aria-label="Scroll '+e(title)+' right">›</button>':'';
 return '<section class="shelf">'+heading+'<div class="rail-shell">'+cards+arrows+'</div></section>';
}
function updateRail(shell){
 const rail=shell?.querySelector('.rail');if(!rail)return;
 const left=shell.querySelector('.rail-arrow.left'),right=shell.querySelector('.rail-arrow.right');
 if(left)left.disabled=rail.scrollLeft<=2;
 if(right)right.disabled=rail.scrollLeft+rail.clientWidth>=rail.scrollWidth-2;
}
function updateRails(){document.querySelectorAll('.rail-shell').forEach(updateRail);}
function afterRails(){if(typeof requestAnimationFrame==='function')requestAnimationFrame(updateRails);}
function referenceRail(kind){
 if(!refs)return '';
 let items=refs.titles.filter(t=>t.kind===kind);
 const label='Real '+(kind==='Movie'?'movie':'show')+' references · Japan';
 return '<section class="shelf refs"><div class="shelf-title"><h3>'+e(label)+'</h3><span>Metadata only · '+e(refs.week)+'</span></div><div class="reference-note">Official Top 10 chart snapshot · These titles cannot be played in this unofficial portfolio demo.</div><div class="rail-shell"><div class="poster-grid rail" tabindex="0" aria-label="'+e(label)+'">'+items.map(t=>'<article class="card reference-card reference-'+t.rank+'"><button class="poster-button reference-poster" data-reference="'+e(t.id)+'" aria-label="Reference information for '+e(t.title)+'"><span class="reference-rank">#'+t.rank+'</span><span class="reference-badge">REFERENCE ONLY</span><span class="thumbnail-title">'+e(t.title)+'</span></button><div class="reference-foot">Not playable here · View metadata</div></article>').join('')+'</div><button class="rail-arrow left" data-scroll="left" aria-label="Scroll '+e(label)+' left" disabled>‹</button><button class="rail-arrow right" data-scroll="right" aria-label="Scroll '+e(label)+' right">›</button></div></section>';
}
function openReference(id){
 const t=refs?.titles.find(x=>x.id===id);if(!t)return;
 currentDetail=null;detailGen++;
 const link=refs.sources[t.kind];
 $('detailBody').innerHTML='<div class="reference-detail"><div class="eyebrow">REAL TITLE REFERENCE · NOT PLAYABLE</div><h2>'+e(t.title)+'</h2><div class="hero-meta"><span>'+e(t.kind)+'</span><span>Japan Top 10 chart · #'+t.rank+'</span></div><p>Listed on the official Netflix Tudum Japan chart for '+e(refs.week)+'. This independent portfolio demo carries title metadata only. No poster, trailer, recording, rights or playback is supplied.</p><p class="muted">This is a dated snapshot, not a live catalog. Availability can change. For legitimate streaming details, visit the official source.</p><a class="primary" href="'+e(link)+'" target="_blank" rel="noopener noreferrer">Official chart reference</a></div>';
 if(!$('detailDialog').open)$('detailDialog').showModal();
}
function empty(title,body){return '<div class="empty"><h3>'+e(title)+'</h3><p>'+e(body)+'</p></div>';}
function setHero(t){
 if(!t){$('hero').hidden=true;return;}
 $('hero').hidden=false;$('hero').style.backgroundImage='url("'+asset(t.backdrop)+'")';
 $('heroContent').innerHTML='<span class="flag">AFTERGLOW ORIGINAL · FICTIONAL DEMO</span><h1>'+e(t.title)+'</h1><div class="hero-meta"><span>'+e(t.year)+'</span><span class="bullet">·</span><span>'+e(t.genre)+'</span><span class="bullet">·</span><span>'+e(t.duration)+'-second silent study</span></div><p>'+e(t.description)+'</p><div class="hero-buttons"><button class="primary" data-play="'+e(t.id)+'">▶ &nbsp; Play</button><button class="secondary" data-open="'+e(t.id)+'">ⓘ &nbsp; More Info</button><button class="secondary" data-save="'+e(t.id)+'" data-enabled="'+(!t.in_watchlist)+'">'+(t.in_watchlist?'✓ Saved':'＋ My List')+'</button></div>';
}
function genreChips(genres){
 $('genreFilters').innerHTML=['',...genres].map(g=>'<button class="chip '+(genre===g?'active':'')+'" data-genre="'+e(g)+'" aria-pressed="'+(genre===g)+'">'+e(g||'All genres')+'</button>').join('');
 $('genreFilters').hidden=mode!=='browse'&&mode!=='collections';
}
async function refresh(){
 if(!me)return;
 const n=++gen;
 try{
  const params=new URLSearchParams();if(query)params.set('q',query);if(genre)params.set('genre',genre);
  const [catalog,library,referenceData,recommendations]=await Promise.all([api('/api/catalog?'+params.toString()),api('/api/library'),api('/api/references'),api('/api/recommendations')]);
  if(n!==gen||!me)return;refs=referenceData;
  remember(catalog.titles);remember(recommendations.titles);remember(library.watchlist);remember(library.continue);remember(library.completed);
  genreChips(catalog.genres);
  $('personalLinks').hidden=!['personal','watchlist','continue'].includes(mode);
  if(mode==='browse'||mode==='collections'){
   const isFiltered=!!query||!!genre||mode==='collections';
   $('collectionLabel').textContent=isFiltered?'Explore original studies':'AFTERGLOW ORIGINALS';
   $('heading').textContent=query?'Search results':genre?genre+' collection':mode==='collections'?'Collections':'Discover';
   $('subheading').textContent=query?catalog.titles.length+' fictional '+(catalog.titles.length===1?'title':'titles')+' matching “'+query+'”':'Fictional concepts · licensed photographic artwork · original silent motion studies.';
   setHero(null);
   let body='';
   if(!isFiltered){
    if(library.continue.length)body+=shelf('Continue Watching for '+active().name,library.continue);
    if(library.watchlist.length)body+=shelf('My List',library.watchlist);
    if(recommendations.personalized)body+=shelf('From your saved and viewed genres',recommendations.titles);
    body+=shelf('The Afterglow collection',catalog.titles);
    body+=shelf('New fictional titles · 2026',catalog.titles.filter(t=>t.year===2026));
    body+=shelf('Sci-Fi & Mystery',catalog.titles.filter(t=>['Sci-Fi','Mystery'].includes(t.genre)));
    body+=shelf('Drama & Adventure',catalog.titles.filter(t=>['Drama','Adventure'].includes(t.genre)));
   }else body+=shelf(query?'Matching stories':genre?genre:'All original titles',catalog.titles,'grid');
   $('shelves').innerHTML=body||empty('No matching titles','Try another search term or genre.');
  }else if(['shows','movies','new','languages','personal'].includes(mode)){
   setHero(null);$('genreFilters').hidden=true;
   $('collectionLabel').textContent='PORTFOLIO DEMO';
   let result='',heading='',subtitle='';
   if(mode==='shows'||mode==='movies'){
    heading=mode==='shows'?'Shows':'Movies';subtitle='Real title references from an official dated chart. No copyrighted media is supplied.';
    result=referenceRail(mode==='shows'?'Show':'Movie');
   }else if(mode==='new'){
    heading='New & Popular';subtitle='Recent fictional visual studies and separate dated official chart references.';
    result=shelf('New original fictional titles · 2026',catalog.titles.filter(t=>t.year===2026))+referenceRail('Movie')+referenceRail('Show');
   }else if(mode==='languages'){
    heading='Browse by Languages';subtitle='English catalog text · all original demo clips are intentionally silent. No other audio tracks or subtitle claims.';
    result=shelf('English metadata · original silent studies',catalog.titles);
   }else{
    heading='My Netflix';subtitle='Your fictional profile’s activity in this unofficial portfolio demo.';
    result=shelf('My List',library.watchlist)+shelf('Continue Watching',library.continue)+shelf('Completed studies',library.completed);
   }
   $('heading').textContent=heading;$('subheading').textContent=subtitle;
   $('shelves').innerHTML=result||empty('Nothing saved yet','Explore Home and save or watch an original silent study.');
  }else{
   $('hero').hidden=true;$('collectionLabel').textContent='YOUR SCREENING ROOM';
   if(mode==='watchlist'){
    $('heading').textContent='My List';$('subheading').textContent='Saved for this profile only.';
    $('shelves').innerHTML=shelf('Saved stories',library.watchlist,'grid')||empty('Your list is empty','Browse the collection and add a fictional title to My List.');
   }else{
    $('heading').textContent='Continue watching';$('subheading').textContent='Resume silent clips where you left them.';
    $('shelves').innerHTML=shelf('In progress',library.continue)+shelf('Completed studies',library.completed)||empty('No playback history','Play an original silent clip to begin recording progress for this profile.');
   }
  }
  afterRails();
 }catch(err){if(n===gen)handleError(err);}
}
function selectMode(next){
 mode=next;if(mode!=='browse'){query='';genre='';$('search').value='';}
 document.querySelectorAll('.nav').forEach(b=>b.classList.toggle('active',b.dataset.mode===mode));
 refresh();
}
async function openDetail(id){
 const n=++detailGen;
 try{
  const t=await api('/api/titles/'+encodeURIComponent(id));
  if(n!==detailGen||!me)return;
  all.set(t.id,t);currentDetail=t.id;
  $('detailBody').innerHTML='<div class="detail-art" style="background-image:url(&quot;'+e(asset(t.backdrop))+'&quot;)"><h2>'+e(t.title)+'</h2></div><div class="detail-info"><div class="tagline">'+e(t.tagline)+'</div><div class="hero-meta"><span>'+e(t.genre)+'</span><span class="bullet">·</span><span>'+e(t.year)+'</span><span>'+e(t.duration)+'s original silent study</span></div><div class="description">'+e(t.description)+'</div><div class="hero-buttons"><button class="primary" data-play="'+e(t.id)+'">▶ '+(t.progress&&!t.progress.completed&&t.progress.position_ms>0?'Resume clip':'Play clip')+'</button><button class="secondary" data-save="'+e(t.id)+'" data-enabled="'+(!t.in_watchlist)+'">'+(t.in_watchlist?'✓ Remove from My List':'＋ Add to My List')+'</button></div><p class="muted">Original fictional concept. The licensed stock photograph illustrates the mood; the playable silent motion study is separate. No feature-length film.</p></div>';
  if(!$('detailDialog').open)$('detailDialog').showModal();
 }catch(err){handleError(err);}
}
async function toggleSaved(id,enabled){
 if(!me)return;
 try{const t=await api('/api/watchlist',{title_id:id,enabled,profile_id:me.active_profile});all.set(id,t);notice(enabled?t.title+' added to My List.':t.title+' removed from My List.');await refresh();if(currentDetail===id&&$('detailDialog').open)await openDetail(id);}
 catch(err){handleError(err);}
}
const video=$('player');
function queueProgress(force=false,completed=false){
 if(!playing||!Number.isFinite(video.currentTime)||!playing.ready)return Promise.resolve();
 const p=playing,position=Math.min(p.duration*1000,Math.max(0,Math.round(video.currentTime*1000)));
 if(!force&&Math.abs(position-lastSaved)<1500)return saveChain;
 lastSaved=position;
 const final=completed||position>=p.duration*1000-100&&video.ended;
 saveChain=saveChain.catch(()=>{}).then(async()=>{
  if(!me)return;
  const result=await api('/api/progress',{title_id:p.id,profile_id:p.profile_id,position_ms:final?p.duration*1000:position,completed:final});
  all.set(p.id,result);if(playing?.id===p.id)$('playerStatus').textContent=final?'Clip completed · saved':'Playback position saved';
 }).catch(err=>{if(playing?.id===p.id)$('playerStatus').textContent='Progress not saved: '+err.message;});
 return saveChain;
}
async function closePlayer(){
 if(!playing||closingPlayer)return;
 closingPlayer=true;video.pause();
 if(!playerDone)await queueProgress(true,false);else await saveChain;
 playing=null;lastSaved=-1;playerDone=false;video.removeAttribute('src');video.load();
 if($('playerDialog').open)$('playerDialog').close();closingPlayer=false;
 if(me)await refresh();
}
async function play(id){
 if(closingPlayer)return;
 try{
  if(playing)await closePlayer();
  const t=await api('/api/titles/'+encodeURIComponent(id));if(!me)return;
  if($('detailDialog').open)$('detailDialog').close();
  playing={id:t.id,duration:t.duration,profile_id:me.active_profile,resume:t.progress&&!t.progress.completed?t.progress.position_ms/1000:0,ready:false};
  lastSaved=-1;playerDone=false;
  $('playerTitle').textContent=t.title;$('playerStatus').textContent='Loading original silent clip…';video.src=asset(t.clip);$('playerDialog').showModal();video.load();
  // Actual browser media controls remain available if autoplay is blocked.
  video.play().catch(()=>{$('playerStatus').textContent='Press play to start the original silent clip.';});
 }catch(err){handleError(err);}
}
video.addEventListener('loadedmetadata',()=>{if(!playing)return;const r=Math.min(playing.resume,Math.max(0,video.duration-.15));if(Number.isFinite(r)&&r>0)video.currentTime=r;playing.ready=true;$('playerStatus').textContent=r>0?'Resuming saved position':'Ready · original silent motion study';});
video.addEventListener('timeupdate',()=>{if(playing&&!playerDone&&!closingPlayer)queueProgress();});
video.addEventListener('pause',()=>{if(playing&&!playerDone&&!closingPlayer)queueProgress(true);});
video.addEventListener('ended',()=>{if(playing&&!playerDone){playerDone=true;queueProgress(true,true);}});
video.addEventListener('play',()=>{if(playerDone){playerDone=false;lastSaved=-1;}});
video.addEventListener('error',()=>{if(playing)$('playerStatus').textContent='Clip could not load. Check the local server and media files.';});
$('closePlayer').addEventListener('click',closePlayer);
$('playerDialog').addEventListener('cancel',ev=>{ev.preventDefault();closePlayer();});
$('closeDetail').addEventListener('click',()=>{$('detailDialog').close();currentDetail=null;});
$('detailDialog').addEventListener('close',()=>{currentDetail=null;detailGen++;});
document.addEventListener('click',ev=>{
 const b=ev.target.closest('button');if(!b||!me)return;
 if(b.dataset.open)openDetail(b.dataset.open);
 else if(b.dataset.reference)openReference(b.dataset.reference);
 else if(b.dataset.play)play(b.dataset.play);
 else if(b.dataset.save){b.disabled=true;toggleSaved(b.dataset.save,b.dataset.enabled==='true').finally(()=>{b.disabled=false;});}
 else if(b.dataset.mode)selectMode(b.dataset.mode);
 else if(b.dataset.scroll){const shell=b.closest('.rail-shell'),rail=shell?.querySelector('.rail');if(rail){rail.scrollBy({left:(b.dataset.scroll==='right'?1:-1)*Math.max(1,rail.clientWidth*.78),behavior:'smooth'});afterRails();}}
 else if(b.dataset.genre!==undefined){genre=b.dataset.genre;refresh();}
 else if(b.dataset.addProfile)openProfileEdit("new");
 else if(b.dataset.editProfile)openProfileEdit(Number(b.dataset.editProfile));
 else if(b.dataset.profile){managingProfiles=false;setMenu(false);if($('profileDialog').open)$('profileDialog').close();(async()=>{try{if(playing)await closePlayer();const oldId=me.active_profile;me=await api('/api/profiles/select',{profile_id:Number(b.dataset.profile)});all.clear();setProfiles();if(oldId!==me.active_profile)notice('Switched to '+active().name+' profile.');await refresh();}catch(err){handleError(err);}})();}
});
$('profileButton').addEventListener('click',()=>setMenu($('profileMenu').hidden));
$('chooseProfiles').addEventListener('click',()=>{managingProfiles=false;setMenu(false);showProfileChooser();});
$('manageProfiles').addEventListener('click',()=>{managingProfiles=!managingProfiles;showProfileChooser();});
$('cancelProfiles').addEventListener('click',()=>{if($('profileDialog').open)$('profileDialog').close();});
$('editProfileForm').addEventListener('submit',async ev=>{
 ev.preventDefault();if(editingProfile===null)return;
 try{const fields={name:$('editProfileName').value,color:$('editProfileColor').value};const adding=editingProfile==='new';me=adding?await api('/api/profiles/create',fields):await api('/api/profiles/update',{profile_id:editingProfile,...fields});setProfiles();notice(adding?'Fictional profile created.':'Fictional profile updated.');closeProfileEdit();refresh();}
 catch(err){$('editProfileError').textContent=err.message;$('editProfileError').hidden=false;}
});
$('cancelProfileEdit').addEventListener('click',closeProfileEdit);
$('editProfileDialog').addEventListener('cancel',ev=>{ev.preventDefault();closeProfileEdit();});
$('skipIntro').addEventListener('click',endIntro);$('introDialog').addEventListener('cancel',ev=>{ev.preventDefault();endIntro();});
document.addEventListener('scroll',ev=>{if(ev.target?.classList?.contains?.('rail'))updateRail(ev.target.parentElement);},true);
if(typeof window.addEventListener==='function'){
 window.addEventListener('resize',afterRails);
 window.addEventListener('scroll',()=>{$('top').classList.toggle('scrolled',window.scrollY>30);},{passive:true});
}

$('logout').addEventListener('click',async()=>{try{if(playing)await closePlayer();await api('/api/logout',{});setMenu(false);signedOut();loginError('Demo session ended. Sign in to create a new isolated workspace.');}catch(err){handleError(err);}});
$('search').addEventListener('input',()=>{query=$('search').value.trim();mode='browse';genre='';document.querySelectorAll('.nav').forEach(b=>b.classList.toggle('active',b.dataset.mode==='browse'));clearTimeout(searchTimer);searchTimer=setTimeout(refresh,160);});
$('login').addEventListener('submit',async ev=>{
 ev.preventDefault();loginError('');const btn=$('login').querySelector('button');btn.disabled=true;btn.textContent='Starting isolated session…';
 try{me=await api('/api/login',{username:$('username').value,password:$('password').value});showApp(true);}
 catch(err){loginError(err.message);}finally{btn.disabled=false;btn.textContent='Enter screening room →';}
});
function showApp(firstLogin=false){$('loginScreen').hidden=true;$('appScreen').hidden=false;setProfiles();setMenu(false);notice('');selectMode('browse');if(firstLogin)playIntro();}
(async()=>{try{me=await api('/api/me');showApp();}catch(err){if(err.status!==401)loginError('Local API unavailable. Run python server.py, then refresh.');}})();
})();
