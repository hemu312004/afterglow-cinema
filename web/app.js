'use strict';
(() => {
const $=id=>document.getElementById(id),e=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const asset=p=>'/assets/'+String(p).split('/').map(encodeURIComponent).join('/');
let me=null,mode='browse',genre='',query='',gen=0,detailGen=0,searchTimer=null,currentDetail=null,playing=null,saveChain=Promise.resolve(),lastSaved=-1,playerDone=false,closingPlayer=false;
const all=new Map();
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
 if($('playerDialog').open)$('playerDialog').close();
 playing=null;playerDone=false;lastSaved=-1;video.pause();video.removeAttribute('src');video.load();
}
function handleError(err){if(err.status===401){signedOut();loginError(err.message);return;}notice(err.message,true);}
function setProfiles(){
 const p=active();if(!p)return;
 $('profileAvatar').className='avatar '+p.color;$('profileAvatar').textContent=p.name[0];$('profileName').textContent=p.name;$('activeProfileLabel').textContent=p.name.toUpperCase();
 $('profileOptions').innerHTML=me.profiles.map(p=>'<button class="profile-option '+(p.id===me.active_profile?'selected':'')+'" data-profile="'+p.id+'"><span class="avatar '+e(p.color)+'">'+e(p.name[0])+'</span>'+e(p.name)+(p.id===me.active_profile?' · Active':'')+'</button>').join('');
}
function setMenu(v){$('profileMenu').hidden=!v;$('profileButton').setAttribute('aria-expanded',String(v));}
function remember(titles){titles.forEach(t=>all.set(t.id,t));}
function card(t){
 const saved=t.in_watchlist;
 return '<article class="card"><button class="poster-button" type="button" data-open="'+e(t.id)+'" aria-label="Details for '+e(t.title)+'"><img loading="lazy" src="'+e(asset(t.poster))+'" alt="Original illustrated poster for '+e(t.title)+'" width="360" height="540">'+(saved?'<span class="list-badge">✓ SAVED</span>':'')+'<span class="play-overlay" aria-hidden="true">▶</span></button><div class="card-body"><div class="card-title">'+e(t.title)+'</div><div class="card-meta"><span>'+e(t.genre)+' · '+e(t.year)+'</span><span>8s demo</span></div>'+(t.progress&&t.progress.position_ms>0?'<div class="progressbar" aria-label="'+Math.round(t.progress.position_ms/(t.duration*1000)*100)+'% watched"><span style="width:'+Math.min(100,Math.max(0,t.progress.position_ms/(t.duration*1000)*100))+'%"></span></div>':'')+'<div class="card-actions"><button class="mini" data-play="'+e(t.id)+'">'+(t.progress&&!t.progress.completed&&t.progress.position_ms>0?'Resume':'▶ Play')+'</button><button class="mini '+(saved?'saved':'')+'" data-save="'+e(t.id)+'" data-enabled="'+(!saved)+'" aria-label="'+(saved?'Remove from My List':'Add to My List')+': '+e(t.title)+'">'+(saved?'✓ Saved':'＋ List')+'</button></div></div></article>';
}
function shelf(title,items){
 if(!items.length)return '';
 return '<section class="shelf"><div class="shelf-title"><h3>'+e(title)+'</h3><span>'+items.length+' '+(items.length===1?'story':'stories')+'</span></div><div class="poster-grid">'+items.map(card).join('')+'</div></section>';
}
function empty(title,body){return '<div class="empty"><h3>'+e(title)+'</h3><p>'+e(body)+'</p></div>';}
function setHero(t){
 if(!t){$('hero').hidden=true;return;}
 $('hero').hidden=false;$('hero').style.backgroundImage='url("'+asset(t.backdrop)+'")';
 $('heroContent').innerHTML='<span class="flag">◈ &nbsp; ORIGINAL FICTIONAL TITLE</span><h1>'+e(t.title)+'</h1><div class="hero-meta"><span>'+e(t.year)+'</span><span class="bullet">·</span><span>'+e(t.genre)+'</span><span class="bullet">·</span><span>'+e(t.duration)+'-second silent study</span></div><p>'+e(t.description)+'</p><div class="hero-buttons"><button class="primary" data-play="'+e(t.id)+'">▶ &nbsp; Play original clip</button><button class="secondary" data-open="'+e(t.id)+'">ⓘ &nbsp; More details</button><button class="secondary" data-save="'+e(t.id)+'" data-enabled="'+(!t.in_watchlist)+'">'+(t.in_watchlist?'✓ Saved':'＋ My List')+'</button></div>';
}
function genreChips(genres){
 $('genreFilters').innerHTML=['',...genres].map(g=>'<button class="chip '+(genre===g?'active':'')+'" data-genre="'+e(g)+'" aria-pressed="'+(genre===g)+'">'+e(g||'All genres')+'</button>').join('');
 $('genreFilters').hidden=mode!=='browse';
}
async function refresh(){
 if(!me)return;
 const n=++gen;
 try{
  const params=new URLSearchParams();if(query)params.set('q',query);if(genre)params.set('genre',genre);
  const [catalog,library]=await Promise.all([api('/api/catalog?'+params.toString()),api('/api/library')]);
  if(n!==gen||!me)return;
  remember(catalog.titles);remember(library.watchlist);remember(library.continue);remember(library.completed);
  genreChips(catalog.genres);
  if(mode==='browse'){
   $('collectionLabel').textContent='DISCOVER THE COLLECTION';$('heading').textContent=query?'Search results':genre?genre+' collection':'Find your next story';
   $('subheading').textContent=query?catalog.titles.length+' fictional titles matching “'+query+'”':'Original fictional titles · silent eight-second visual studies';
   setHero(!query&&!genre?catalog.titles.find(t=>t.featured)||catalog.titles[0]:null);
   let body='';
   if(!query&&!genre&&library.continue.length)body+=shelf('Continue watching',library.continue);
   if(!query&&!genre&&library.watchlist.length)body+=shelf('Your saved stories',library.watchlist);
   body+=shelf(query?'Matching stories':genre?genre:'The Afterglow collection',catalog.titles);
   $('shelves').innerHTML=body||empty('No matching titles','Try another search term or genre.');
  }else{
   $('hero').hidden=true;$('collectionLabel').textContent='YOUR SCREENING ROOM';
   if(mode==='watchlist'){
    $('heading').textContent='My List';$('subheading').textContent='Saved for this profile only.';
    $('shelves').innerHTML=shelf('Saved stories',library.watchlist)||empty('Your list is empty','Browse the collection and add a fictional title to My List.');
   }else{
    $('heading').textContent='Continue watching';$('subheading').textContent='Resume silent clips where you left them.';
    $('shelves').innerHTML=shelf('In progress',library.continue)+shelf('Completed studies',library.completed)||empty('No playback history','Play an original silent clip to begin recording progress for this profile.');
   }
  }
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
  $('detailBody').innerHTML='<div class="detail-art" style="background-image:url(&quot;'+e(asset(t.backdrop))+'&quot;)"><h2>'+e(t.title)+'</h2></div><div class="detail-info"><div class="tagline">'+e(t.tagline)+'</div><div class="hero-meta"><span>'+e(t.genre)+'</span><span class="bullet">·</span><span>'+e(t.year)+'</span><span>'+e(t.duration)+'s original silent study</span></div><div class="description">'+e(t.description)+'</div><div class="hero-buttons"><button class="primary" data-play="'+e(t.id)+'">▶ '+(t.progress&&!t.progress.completed&&t.progress.position_ms>0?'Resume clip':'Play clip')+'</button><button class="secondary" data-save="'+e(t.id)+'" data-enabled="'+(!t.in_watchlist)+'">'+(t.in_watchlist?'✓ Remove from My List':'＋ Add to My List')+'</button></div><p class="muted">Original fictional concept; no feature-length film. Clip is silent by design.</p></div>';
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
 else if(b.dataset.play)play(b.dataset.play);
 else if(b.dataset.save){b.disabled=true;toggleSaved(b.dataset.save,b.dataset.enabled==='true').finally(()=>{b.disabled=false;});}
 else if(b.dataset.mode)selectMode(b.dataset.mode);
 else if(b.dataset.genre!==undefined){genre=b.dataset.genre;refresh();}
 else if(b.dataset.profile){setMenu(false);(async()=>{try{if(playing)await closePlayer();me=await api('/api/profiles/select',{profile_id:Number(b.dataset.profile)});all.clear();setProfiles();notice('Switched to '+active().name+' profile.');await refresh();}catch(err){handleError(err);}})();}
});
$('profileButton').addEventListener('click',()=>setMenu($('profileMenu').hidden));
$('logout').addEventListener('click',async()=>{try{if(playing)await closePlayer();await api('/api/logout',{});setMenu(false);signedOut();loginError('Demo session ended. Sign in to create a new isolated workspace.');}catch(err){handleError(err);}});
$('search').addEventListener('input',()=>{query=$('search').value.trim();mode='browse';genre='';document.querySelectorAll('.nav').forEach(b=>b.classList.toggle('active',b.dataset.mode==='browse'));clearTimeout(searchTimer);searchTimer=setTimeout(refresh,160);});
$('login').addEventListener('submit',async ev=>{
 ev.preventDefault();loginError('');const btn=$('login').querySelector('button');btn.disabled=true;btn.textContent='Starting isolated session…';
 try{me=await api('/api/login',{username:$('username').value,password:$('password').value});showApp();}
 catch(err){loginError(err.message);}finally{btn.disabled=false;btn.textContent='Enter screening room →';}
});
function showApp(){$('loginScreen').hidden=true;$('appScreen').hidden=false;setProfiles();setMenu(false);notice('');selectMode('browse');}
(async()=>{try{me=await api('/api/me');showApp();}catch(err){if(err.status!==401)loginError('Local API unavailable. Run python server.py, then refresh.');}})();
})();
