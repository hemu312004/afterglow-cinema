'use strict';
(() => {
const $=id=>document.getElementById(id),e=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const asset=p=>'/assets/'+String(p).split('/').map(encodeURIComponent).join('/');
let me=null,mode='browse',genre='',query='',gen=0,detailGen=0,searchTimer=null,currentDetail=null,playing=null,saveChain=Promise.resolve(),lastSaved=-1,playerDone=false,closingPlayer=false,introTimer=null,editingProfile=null,managingProfiles=false;
const Discovery=window.AfterglowDiscovery;const all=new Map();let refs=null,locale='en',metadataLocales=['en'],moreSections=[],sectionCount=4,loadObserver=null;const events=[];
let suggestEpoch=0,suggestTimer=null,suggestionResolved=false,historyEnabled=true,uiLocale='en',fullCatalog=[],searchHistory=[],suggestionMatches=[],trendingSearches=[],filters={},heroItems=[],heroIndex=0,heroTimer=null,heroPaused=false,heroHover=false,hoverController=null;
const tr=k=>Discovery.tr(uiLocale,k);
function updateInterface(){uiLocale=active()?.ui_language||'en';if(typeof document.documentElement?.setAttribute==='function')document.documentElement.setAttribute('lang',uiLocale);document.querySelectorAll('[data-i18n]').forEach(n=>n.textContent=tr(n.dataset.i18n));$('search').setAttribute('placeholder',tr('search'));$('search').setAttribute('aria-label',tr('search'));$('notificationButton').setAttribute('aria-label',tr('activityCentre')==='activityCentre'?'Activity centre':tr('activityCentre'));}
const selectFilters={filterFormat:'format',filterYear:'year',filterGenre:'genre',filterLanguage:'language'};
const activityFilters={filterRecent:['recent','labelRecent','Recently added'],filterRecommended:['recommended','labelRecommended','Recommended'],filterSaved:['saved','labelSaved','Saved'],filterLiked:['liked','labelLiked','Liked'],filterWatched:['watched','labelWatched','Watched'],filterUnwatched:['unwatched','labelUnwatched','Unwatched']};
function filterParams(){const f={};for(const [id,key] of Object.entries(selectFilters)){if($(id).value)f[key]=$(id).value}if(genre&&!f.genre)f.genre=genre;for(const [id,[key]] of Object.entries(activityFilters)){if($(id).checked)f[key]='1'}if($('filterSort').value!=='featured')f.sort=$('filterSort').value;return f}
function clearFilterInputs(){for(const id of Object.keys(selectFilters))$(id).value='';for(const id of Object.keys(activityFilters))$(id).checked=false;$('filterSort').value='featured';filters={};genre=''}
function facetOptions(id,items,customLabel){const el=$(id),chosen=el.value|| (id==='filterGenre'?genre:'');const list=Array.isArray(items)?items:[];el.innerHTML='<option value="">'+e(tr('all'))+'</option>'+list.filter(x=>Number(x.count)>0).map(x=>'<option value="'+e(x.value)+'">'+e(customLabel?customLabel(x.value,x.label):x.label)+' ('+Number(x.count)+')</option>').join('');if(chosen&&!list.some(x=>String(x.value)===chosen&&Number(x.count)>0)){const selected=document.createElement('option');selected.value=chosen;selected.textContent=chosen+' ('+tr('noResults')+')';selected.disabled=true;el.append(selected)}el.value=chosen}
function populateFilterOptions(catalog){
 const facet=catalog.facets||{};const actual=catalog.titles||[];
 const fallback=(values,get)=>[...new Set(values.map(String))].map(v=>({value:v,label:v,count:actual.filter(t=>get(t,v)).length}));
 facetOptions('filterFormat',facet.formats||[],(v,label)=>v==='film'?tr('filmConcept'):v==='series'?tr('seriesConcept'):label);
 facetOptions('filterYear',facet.years||fallback(catalog.years||[],(t,y)=>String(t.year)===y));
 facetOptions('filterGenre',facet.genres||fallback(catalog.genres||[],(t,g)=>(t.genres||[t.genre]).includes(g)));
 const langs=Discovery.languageNames||{};facetOptions('filterLanguage',facet.languages||fallback(catalog.languages||[],(t,l)=>l==='en'||!!t.localizations?.[l]),(v,label)=>langs[v]||label||v);
 const activity=new Map((facet.activities||[]).map(x=>[x.value,x]));
 for(const [id,[key,label,defaultText]] of Object.entries(activityFilters)){const input=$(id),row=key==='recent'?{count:facet.recently_added}:activity.get(key);const count=Number(row?.count||0);input.disabled=!input.checked&&count===0;const uiKey=key==='recent'?'recentlyAdded':key;$(label).textContent=(tr(uiKey)===uiKey?(row?.label||defaultText):tr(uiKey))+' ('+count+')';}
}
function showSuggestions(){const q=$('search').value.trim();const results=q?((suggestionResolved?suggestionMatches:Discovery.filter(fullCatalog,{q,sort:'relevance'})).slice(0,5)):[];const entries=results.length?results.map(t=>'<button type="button" data-query="'+e(t.title)+'">'+e(t.title)+'</button>').join(''):'';
 const history=searchHistory.length?'<h4>'+e(tr('searchHistory'))+'</h4>'+searchHistory.map(x=>'<button type="button" data-query="'+e(x)+'">'+e(x)+'</button>').join('')+'<button type="button" class="clear-search" data-clear-search="true">'+e(tr('clearSearchHistory'))+'</button>':'';
 const trending=trendingSearches.length?'<h4>Trending searches</h4>'+trendingSearches.map(x=>'<button type="button" data-query="'+e(x.query)+'">'+e(x.query)+'</button>').join(''):'';
 $('searchSuggestions').innerHTML=(entries?'<h4>'+e(tr('suggestions'))+'</h4>'+entries:'')+(!q?history+trending:'');$('searchSuggestions').hidden=!(entries||(!q&&(history||trending)));$('search').setAttribute('aria-expanded',String(!$('searchSuggestions').hidden));}
function requestSuggestions(q){clearTimeout(suggestTimer);const n=++suggestEpoch,pid=me?.active_profile;if(!q)return;suggestTimer=setTimeout(async()=>{try{const r=await api('/api/search/suggest?q='+encodeURIComponent(q));if(n!==suggestEpoch||pid!==me?.active_profile||q!==$('search').value.trim())return;suggestionMatches=Array.isArray(r.titles)?r.titles:[];suggestionResolved=true;showSuggestions();}catch(err){if(err.status===401)handleError(err);}},110);}
function closeSuggestions(){++suggestEpoch;clearTimeout(suggestTimer);$('searchSuggestions').hidden=true;$('search').setAttribute('aria-expanded','false');}
async function getSearchHistory(){try{const pid=me?.active_profile,h=await api('/api/search/history');if(pid!==me?.active_profile)return;historyEnabled=h.history_enabled!==false;searchHistory=Array.isArray(h.searches)?h.searches:(h.history||[]).map(x=>x.query);}catch{searchHistory=[];}try{const t=await api('/api/search/trending');trendingSearches=Array.isArray(t.searches)?t.searches.slice(0,8):[];}catch{trendingSearches=[];}}
async function commitSearch(q){q=String(q||'').trim().slice(0,80);if(!q)return;$('search').value=q;query=q;mode='browse';genre='';closeSuggestions();clearTimeout(searchTimer);try{if(historyEnabled){const h=await api('/api/search/history',{query:q,profile_id:me.active_profile});historyEnabled=h.history_enabled!==false;searchHistory=h.searches||(h.history||[]).map(x=>x.query);}}catch{}await refresh();}
function stopHero(){clearTimeout(heroTimer);heroTimer=null;}
function heroControls(){return '<div class="feature-controls"><button data-hero="prev" aria-label="'+e(tr('previous'))+'">‹</button><button data-hero="pause" aria-label="'+e(heroPaused?tr('rotate'):tr('pause'))+'">'+(heroPaused?'▶':'Ⅱ')+'</button><button data-hero="next" aria-label="'+e(tr('next'))+'">›</button><span>'+String(heroIndex+1)+' / '+String(heroItems.length)+'</span></div>'}
function reduced(){return !!active()?.reduce_motion||(typeof window.matchMedia==='function'&&window.matchMedia('(prefers-reduced-motion: reduce)').matches);}
function showCurrentHero(){stopHero();const t=heroItems[heroIndex];setHero(t||null);if(!t)return;$('heroContent').innerHTML+=heroControls();scheduleHero();}
function scheduleHero(){stopHero();if(heroItems.length<2||heroPaused||heroHover||reduced()||typeof window.addEventListener!=='function'||document.hidden||$('hero').hidden)return;heroTimer=setTimeout(()=>{if(heroPaused||heroHover||reduced())return;if(document.hidden||$('hero').contains?.(document.activeElement)){scheduleHero();return;}heroIndex=(heroIndex+1)%heroItems.length;showCurrentHero();},8000);}
function configureHero(items){const candidates=items.filter(t=>t.playable===true&&t.available!==false);const desired=[...candidates.filter(t=>t.featured),...candidates.filter(t=>!t.featured)].slice(0,4);const id=heroItems[heroIndex]?.id;heroItems=desired;heroIndex=Math.max(0,desired.findIndex(t=>t.id===id));showCurrentHero();}
function heroAction(action){if(action==='pause'){heroPaused=!heroPaused;showCurrentHero();}else if(heroItems.length){heroIndex=(heroIndex+(action==='next'?1:-1)+heroItems.length)%heroItems.length;showCurrentHero();}}
function disableHero(){stopHero();heroItems=[];setHero(null);}
function skeleton(){return '<div class="skeleton-shelf" aria-hidden="true"><div></div><div></div><div></div><div></div><div></div></div><p class="muted loading-label">'+e(tr('loading'))+'</p>';}
function notice(text='',err=false){const n=$('notice');n.hidden=!text;n.textContent=text;n.classList.toggle('error',err);if(text&&me){events.unshift({profile:me.active_profile,text,time:new Date().toLocaleTimeString()});if(events.length>30)events.pop();renderNotifications();}}
function renderNotifications(){const list=events.filter(x=>x.profile===me?.active_profile);$('notificationEvents').innerHTML=list.length?list.map(x=>'<div class="notification-item"><strong>'+e(x.text)+'</strong><span>'+e(x.time)+'</span></div>').join(''):'<p>No activity in this session yet.</p>';$('notificationCount').hidden=!list.length;$('notificationCount').textContent=String(list.length);}
function wireNotifications(){const el=$('notificationPanel');el.hidden=!el.hidden;$('notificationButton').setAttribute('aria-expanded',String(!el.hidden));if(!el.hidden)renderNotifications();}
function localized(t){return mode==='languages'&&locale!=='en'&&t.localizations?.[locale]?{...t,...t.localizations[locale]}:t;}
function languageUI(){const options=metadataLocales.map(id=>[id,Discovery.languageNames?.[id]||id]);$('languageFilters').hidden=mode!=='languages';$('languageFilters').innerHTML=options.map(([id,label])=>'<button class="chip '+(id===locale?'active':'')+'" data-locale="'+e(id)+'" aria-pressed="'+(id===locale)+'">'+e(label)+'</button>').join('');}
function loadMoreSections(){
 if(!moreSections.length)return;const chunk=moreSections.splice(0,3).join('');sectionCount+=3;
 const box=$('shelves');if(typeof box.insertAdjacentHTML==='function')box.insertAdjacentHTML('beforeend',chunk);else box.innerHTML+=chunk;
 $('loadMoreWrap').hidden=!moreSections.length;afterRails();
}
function renderShelfSections(sections){
 const valid=sections.filter(Boolean);$('shelves').innerHTML=valid.slice(0,sectionCount).join('')||empty('Nothing to show','Explore the catalog.');
 moreSections=valid.slice(sectionCount);$('loadMoreWrap').hidden=!moreSections.length;
 if(typeof IntersectionObserver==='function'&&!loadObserver){loadObserver=new IntersectionObserver(entries=>{if(entries.some(x=>x.isIntersecting))loadMoreSections();},{rootMargin:'160px'});loadObserver.observe($('loadMoreWrap'));}
}

function loginError(text=''){$('loginError').hidden=!text;$('loginError').textContent=text;}
async function api(path,body){
 const response=await fetch(path,body===undefined?{cache:'no-store',credentials:'same-origin'}:{method:'POST',headers:{'Content-Type':'application/json',...(me?.csrf_token?{'X-CSRF-Token':me.csrf_token}:{})},body:JSON.stringify(body),cache:'no-store',credentials:'same-origin'});
 let data;try{data=await response.json();}catch{throw new Error('Unexpected server response.');}
 if(!response.ok){const error=new Error(data.error?.message||'Local API request failed.');error.status=response.status;error.code=data.error?.code;throw error;}
 return data;
}
function active(){return me?.profiles.find(p=>p.id===me.active_profile);}
function signedOut(){
 ++playRequest;controls?.cancelCountdown?.();try{stream?.reset?.();Promise.resolve(stream?.clearAll?.()).catch(()=>{});}catch{}
 events.length=0;locale='en';searchHistory=[];fullCatalog=[];suggestionMatches=[];++suggestEpoch;clearTimeout(suggestTimer);stopHero();hoverController?.stop();moreSections=[];sectionCount=4;gen++;detailGen++;me=null;all.clear();mode='browse';query='';genre='';clearFilterInputs();$('search').value='';$('appScreen').hidden=true;$('loginScreen').hidden=false;currentDetail=null;
 if($('detailDialog').open)$('detailDialog').close();
 if($('profileDialog').open)$('profileDialog').close();
 if($('introDialog').open)$('introDialog').close();if($('editProfileDialog').open)$('editProfileDialog').close();clearTimeout(introTimer);introTimer=null;editingProfile=null;managingProfiles=false;
 if($('playerDialog').open)$('playerDialog').close();
 playing=null;playerDone=false;lastSaved=-1;video.pause();video.removeAttribute('src');video.load();
}
function handleError(err){if(err.status===401){signedOut();loginError(err.message);return;}notice(err.message,true);}
function setProfiles(){
 const p=active();if(!p)return;if($('adminLink'))$('adminLink').hidden=me.role!=='admin'||!!p.kids;
 $('appScreen').classList.toggle('reduce-motion',!!p.reduce_motion);if(reduced()){stopHero();hoverController?.stop();}renderNotifications();updateInterface();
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
 if(active()?.reduce_motion||typeof window.matchMedia!=='function'||window.matchMedia('(prefers-reduced-motion: reduce)').matches){showProfileChooser();return;}
 $('introDialog').showModal();
 introTimer=setTimeout(endIntro,1300);
}
function showProfileChooser(){
 hoverController?.stop();if(!me)return;
 $('chooserHeading').textContent=managingProfiles?'Manage profiles':'Who’s watching?';
 $('manageProfiles').textContent=managingProfiles?'Done':'Manage Profiles';
 $('profileChooser').innerHTML=me.profiles.map(p=>'<button class="profile-choice" '+(managingProfiles?'data-edit-profile':'data-profile')+'="'+p.id+'" aria-label="'+(managingProfiles?'Edit ':'Select ')+e(p.name)+' profile"><span class="chooser-avatar '+e(p.color)+'"><span class="smile-eyes"></span><span class="smile-mouth"></span>'+(p.name==='Junior'?'<span class="junior-badge">JUNIOR</span>':'')+(managingProfiles?'<span class="edit-indicator" aria-hidden="true">✎</span>':'')+'</span><span>'+e(p.name)+'</span></button>').join('')+(me.profiles.length<me.max_profiles?'<button class="profile-choice" data-add-profile="true" aria-label="Add Profile"><span class="chooser-avatar add-avatar">+</span><span>Add Profile</span></button>':'');
 if(!$('profileDialog').open)$('profileDialog').showModal();
}
function openProfileEdit(id){
 if(!me?.guest){window.location.href='/account.html';return;}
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
 t=localized(t);const saved=t.in_watchlist;
 if(t.available===false||t.playable===false)return '<article class="card preview-unavailable"><button class="poster-button" data-open="'+e(t.id)+'" aria-label="Details for '+e(t.title)+'"><img loading="lazy" src="'+e(asset(t.backdrop))+'" alt="'+e(t.title)+'" width="1200" height="675"><span class="thumbnail-mark">'+e(t.effective_available_from||t.available_from?tr('coming'):'Not available')+'</span><span class="thumbnail-title">'+e(t.title)+'</span></button></article>';

 return '<article class="card"><button class="poster-button" type="button" data-open="'+e(t.id)+'" aria-label="Details for '+e(t.title)+'"><img loading="lazy" src="'+e(asset(t.backdrop))+'" alt="Licensed photographic concept illustration for '+e(t.title)+'" width="1200" height="675"><span class="thumbnail-mark">'+(t.kind==='series'?'SERIES CONCEPT':'8s PREVIEW')+'</span><span class="thumbnail-title">'+e(t.title)+'</span>'+(saved?'<span class="list-badge">✓ SAVED</span>':'')+(t.progress&&t.progress.position_ms>0?'<span class="thumbnail-progress" aria-hidden="true"><span style="width:'+Math.min(100,Math.max(0,t.progress.position_ms/(t.duration*1000)*100))+'%"></span></span>':'')+'<span class="play-overlay" aria-hidden="true">▶</span></button><div class="card-body"><div class="card-title" title="'+e(t.title)+'">'+e(t.title)+'</div><div class="card-meta"><span>'+e(t.recommendation_score?'Affinity '+t.recommendation_score+' pts · '+t.genre:t.genre)+' · '+e(t.format||'Preview')+'</span><span>'+(t.kind==='series'?'Collection':'8s PREVIEW')+'</span></div>'+(t.progress&&t.progress.position_ms>0?'<div class="progressbar" aria-label="'+Math.round(t.progress.position_ms/(t.duration*1000)*100)+'% watched"><span style="width:'+Math.min(100,Math.max(0,t.progress.position_ms/(t.duration*1000)*100))+'%"></span></div>':'')+'<div class="card-actions"><button class="mini play" data-play="'+e(t.id)+'">'+(t.progress&&!t.progress.completed&&t.progress.position_ms>0?'Resume':'▶ Preview')+'</button><button class="mini '+(saved?'saved':'')+'" data-save="'+e(t.id)+'" data-enabled="'+(!saved)+'" aria-label="'+(saved?'Remove from My List':'Add to My List')+': '+e(t.title)+'">'+(saved?'✓ Saved':'＋ List')+'</button><button class="mini like-mini" data-like="'+e(t.id)+'" data-enabled="'+(!t.liked)+'" aria-label="'+(t.liked?'Remove like':'Like')+': '+e(t.title)+'">'+(t.liked?'♥':'♡')+'</button><button class="mini detail-mini" data-open="'+e(t.id)+'" aria-label="More info for '+e(t.title)+'">⌄</button></div></div></article>';
}
function shelf(title,items,layout='rail',reason=''){
 if(!items.length)return '';
 const heading='<div class="shelf-title"><h3>'+e(title)+'</h3><span>'+items.length+' '+(items.length===1?'story':'stories')+'</span></div>';
 const cards='<div class="poster-grid '+(layout==='rail'?'rail':'')+'"'+(layout==='rail'?' tabindex="0" aria-label="'+e(title)+' horizontal collection"':'')+'>'+items.map(card).join('')+'</div>';
 const arrows=layout==='rail'?'<button class="rail-arrow left" data-scroll="left" aria-label="Scroll '+e(title)+' left" disabled>‹</button><button class="rail-arrow right" data-scroll="right" aria-label="Scroll '+e(title)+' right">›</button>':'';
 return '<section class="shelf">'+heading+(reason?'<p class="shelf-reason">'+e(reason)+'</p>':'')+'<div class="rail-shell">'+cards+arrows+'</div></section>';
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
 $('heroContent').innerHTML='<span class="flag">'+(t.kind==='series'?'FICTIONAL SERIES CONCEPT':'ORIGINAL 8s PREVIEW')+'</span><h1>'+e(t.title)+'</h1><div class="hero-meta"><span>'+e(t.year)+'</span><span class="bullet">·</span><span>'+e(t.genre)+'</span><span class="bullet">·</span><span>'+(t.kind==='series'?'Fictional series concept':'8s PREVIEW · silent')+'</span></div><p>'+e(t.description)+'</p><div class="hero-buttons"><button class="primary" data-play="'+e(t.id)+'">▶ &nbsp; Play preview</button><button class="secondary" data-open="'+e(t.id)+'">ⓘ &nbsp; More Info</button><button class="secondary" data-save="'+e(t.id)+'" data-enabled="'+(!t.in_watchlist)+'">'+(t.in_watchlist?'✓ Saved':'＋ My List')+'</button></div>';
}
function genreChips(genres){
 $('genreFilters').innerHTML=['',...genres].map(g=>'<button class="chip '+(genre===g?'active':'')+'" data-genre="'+e(g)+'" aria-pressed="'+(genre===g)+'">'+e(g||'All genres')+'</button>').join('');
 $('genreFilters').hidden=mode!=='browse'&&mode!=='collections';
}
async function refresh(){
 if(!me)return;
 const n=++gen;
 try{
  const selected=filterParams();const params=new URLSearchParams(selected);if(query)params.set('q',query);const filtered=!!query||Object.keys(selected).length>0;if(!$('shelves').innerHTML||$('shelves').innerHTML.includes('loader'))$('shelves').innerHTML=skeleton();$('shelves').setAttribute('aria-busy','true');
  const homeView=!filtered&&mode==='browse';const needsLibrary=homeView||['personal','watchlist','continue'].includes(mode);const [catalog,library,recommendations,discover]=await Promise.all([api('/api/catalog?'+params.toString()),needsLibrary?api('/api/library'):Promise.resolve({watchlist:[],continue:[],completed:[]}),homeView?api('/api/recommendations'):Promise.resolve({titles:[],personalized:false}),homeView?api('/api/discover').catch(err=>{if(err.status===404)return null;throw err;}):Promise.resolve(null)]);
  if(n!==gen||!me)return;
  if(!filtered){fullCatalog=catalog.titles;metadataLocales=[...new Set(['en',...(catalog.languages||[]).map(v=>typeof v==='string'?v:v.value).filter(Boolean)])];}populateFilterOptions(catalog);if(discover){for(const list of Object.values(discover))if(Array.isArray(list))remember(list.filter(x=>x&&x.id));}
  remember(catalog.titles);remember(recommendations.titles);remember(library.watchlist);remember(library.continue);remember(library.completed);
  genreChips(catalog.facets?.genres?.map(x=>x.value)||catalog.genres);languageUI();moreSections=[];$('loadMoreWrap').hidden=true;
  $('personalLinks').hidden=!['personal','watchlist','continue'].includes(mode);
  if(mode==='browse'||mode==='collections'){
   const isFiltered=filtered||mode==='collections';
   $('collectionLabel').textContent=isFiltered?'Explore original studies':'ORIGINAL 8s PREVIEWS';
   $('heading').textContent=query?tr('searchResults'):genre?genre+' collection':mode==='collections'?'Collections':tr('discover');
   $('subheading').textContent=isFiltered?(catalog.total??catalog.titles.length)+' matching fictional '+((catalog.total??catalog.titles.length)===1?'concept':'concepts')+(query?' for “'+query+'”':''):'Fictional concepts · original eight-second silent previews.';
   if(!isFiltered)configureHero(catalog.titles);else disableHero();
   if(!isFiltered){
    const t=catalog.titles;
    const sections=[
     
     shelf('Continue Watching for '+active().name,library.continue),
     shelf(tr('coming'),discover?.coming_soon||[]),
     shelf(tr('leaving'),discover?.leaving_soon||[]),
     shelf('Your Saved Collection',discover?.saved_collection||library.watchlist),
     shelf('Recently Watched',discover?.recently_watched||[]),


     shelf('Original animated previews',t.filter(x=>x.media_kind==='Original animated motion study')),
     shelf('New photographic previews',t.filter(x=>x.media_kind==='Silent photographic motion preview')),
     shelf(tr('topPicks'),discover?.top10||[],'rail',discover?.recommendation_reason||''),
     shelf(tr('watchAgain'),discover?.because_watched||[]),
     shelf(tr('today'),discover?.trending_today||[],'rail',discover?.trending_note||''),
     shelf(tr('week'),discover?.trending_week||[]),
     shelf(tr('recent'),discover?.recently_added||[]),
     shelf('Unwatched Discoveries',discover?.unwatched_discoveries||discover?.hidden_gems||[]),
     shelf('Your Favourite Genres',recommendations.personalized?recommendations.titles:[],'rail',(discover?.favourite_genres||[]).map(x=>x.genre).join(' · ')),

     shelf('Series concepts',t.filter(x=>x.kind==='series'||x.format==='Series concept')),
     shelf('Film concepts',t.filter(x=>x.format==='Film concept')),
     shelf('Thriller & Mystery',t.filter(x=>['Thriller','Mystery'].includes(x.genre))),
     shelf('Science Fiction',t.filter(x=>x.genre==='Sci-Fi')),
     shelf('Drama',t.filter(x=>x.genre==='Drama')),
     shelf('Adventure',t.filter(x=>x.genre==='Adventure')),
     shelf('Japanese metadata · 日本語',t.filter(x=>x.localizations?.ja)),
     shelf('Hindi metadata · हिन्दी',t.filter(x=>x.localizations?.hi))];
    renderShelfSections(sections);
   }else $('shelves').innerHTML=shelf(query?'Matching stories':genre?genre:'All preview concepts',catalog.titles,'grid')||empty('No matching titles','Try a different search or reset the catalogue filters.');
  }else if(['shows','movies','new','languages','personal'].includes(mode)){
   disableHero();$('genreFilters').hidden=true;
   $('collectionLabel').textContent='PORTFOLIO DEMO';
   let result='',heading='',subtitle='';
   if(mode==='shows'||mode==='movies'){
    const isShows=mode==='shows',name=isShows?'Series concept':'Film concept',items=catalog.titles.filter(t=>isShows?t.kind==='series'||t.format==='Series concept':t.format==='Film concept');
    heading=isShows?tr('shows'):tr('movies');subtitle='Explore '+(isShows?'series':'film')+' concepts through original silent previews.';
    result=shelf(isShows?'Series concepts':'Film concepts',items)+shelf('Thriller & Mystery',items.filter(t=>['Thriller','Mystery'].includes(t.genre)))+shelf('Drama & Adventure',items.filter(t=>['Drama','Adventure'].includes(t.genre)))+shelf('Sci-Fi',items.filter(t=>t.genre==='Sci-Fi'));
   }else if(mode==='new'){
    heading=tr('new');subtitle='Recently created original preview concepts.';
    result=shelf('2026 preview concepts',catalog.titles.filter(t=>t.year===2026))+shelf('New motion previews',catalog.titles.filter(t=>t.media_kind==='Silent photographic motion preview'));
   }else if(mode==='languages'){
    heading=tr('languages');subtitle='Choose catalog text. Preview clips are silent.';
    const items=catalog.titles.filter(t=>locale==='en'||!!t.localizations?.[locale]);
    result=shelf((Discovery.languageNames?.[locale]||locale)+' metadata',items)+shelf('Series concepts',items.filter(t=>t.kind==='series'||t.kind==='episode'))+shelf('Film concepts',items.filter(t=>t.kind==='movie'));
   }else{
    heading=tr('library');subtitle='Your viewing activity.';
    result=shelf('My List',library.watchlist)+shelf('Continue Watching',library.continue)+shelf('Completed studies',library.completed);
   }
   $('heading').textContent=heading;$('subheading').textContent=subtitle;
   $('shelves').innerHTML=result||empty('Nothing saved yet','Explore Home and save or watch an original silent study.');
  }else{
   disableHero();$('collectionLabel').textContent='YOUR SCREENING ROOM';
   if(mode==='watchlist'){
    $('heading').textContent='My List';$('subheading').textContent='Saved for this profile only.';
    $('shelves').innerHTML=shelf('Saved stories',library.watchlist,'grid')||empty('Your list is empty','Browse the collection and add a fictional title to My List.');
   }else{
    $('heading').textContent='Continue watching';$('subheading').textContent='Resume silent clips where you left them.';
    $('shelves').innerHTML=shelf('In progress',library.continue)+shelf('Completed studies',library.completed)||empty('No playback history','Play an original silent clip to begin recording progress for this profile.');
   }
  }
  afterRails();$('shelves').setAttribute('aria-busy','false');
 }catch(err){if(n===gen){$('shelves').setAttribute('aria-busy','false');if(err.status!==401)$('shelves').innerHTML=empty('Unable to load catalog',err.message)+'<button class="secondary retry-discovery" data-retry="true">'+e(tr('retry'))+'</button>';handleError(err);}}
}
function selectMode(next){
 mode=next;sectionCount=4;moreSections=[];locale='en';clearFilterInputs();closeSuggestions();query='';genre='';$('search').value='';
 document.querySelectorAll('.nav').forEach(b=>b.classList.toggle('active',b.dataset.mode===mode));
 refresh();
}
async function openDetail(id){
 hoverController?.stop();const n=++detailGen;
 try{
  const t=await api('/api/titles/'+encodeURIComponent(id));
  if(n!==detailGen||!me)return;
  all.set(t.id,t);currentDetail=t.id;const item=localized(t);
  const progress=t.progress?.position_ms||0;
  if(t.available===false||t.playable===false){const from=t.effective_available_from||t.available_from;$('detailBody').innerHTML='<div class="detail-art rich-detail" style="background-image:url(&quot;'+e(asset(t.backdrop))+'&quot;)"><div class="detail-art-content"><h2>'+e(t.title)+'</h2></div></div><div class="detail-info"><p>'+e(t.description)+'</p><p>'+e(from?'Available from '+new Date(from*1000).toLocaleDateString():'Not available for playback')+'</p></div>';if(!$('detailDialog').open)$('detailDialog').showModal();return;}

  const episodeMarkup=(t.seasons||[]).map(season=>'<section class="episode-season"><h3>Season '+e(season.number)+' · '+e(season.title)+'</h3>'+season.episodes.map(ep=>'<button class="episode-card secondary" data-play="'+e(ep.id)+'"><img alt="" src="'+e(asset(ep.backdrop))+'"><span>'+e(ep.number)+'. '+e(ep.title)+'</span><span>▶ '+e(ep.duration)+'s</span></button>').join('')+'</section>').join('');
  const related=[...all.values()].filter(x=>x.id!==t.id&&x.genre===t.genre).slice(0,6);
  $('detailBody').innerHTML='<div class="detail-art rich-detail" style="background-image:url(&quot;'+e(asset(t.backdrop))+'&quot;)"><div class="detail-art-content"><h2>'+e(item.title)+'</h2><div class="hero-buttons"><button class="primary" data-play="'+e(t.id)+'">▶ '+(t.progress&&!t.progress.completed&&progress>0?'Resume preview':'Play preview')+'</button><button class="secondary" data-save="'+e(t.id)+'" data-enabled="'+(!t.in_watchlist)+'">'+(t.in_watchlist?'✓ My List':'＋ My List')+'</button><button class="secondary like-action" data-like="'+e(t.id)+'" data-enabled="'+(!t.liked)+'">'+(t.liked?'♥ Liked':'♡ Like')+'</button></div>'+(progress?'<div class="progressbar" aria-label="Playback progress"><span style="width:'+Math.min(100,progress/(t.duration*1000)*100)+'%"></span></div>':'')+'</div></div><div class="detail-info"><div class="detail-columns"><div><div class="hero-meta"><span>'+e(t.year)+'</span><span>'+(t.kind==='series'?'Fictional series concept':e(t.duration)+'s PREVIEW · silent')+'</span></div><p class="description">'+e(item.description)+'</p></div><div class="detail-facts"><p><strong>Genre:</strong> '+e(t.genre)+'</p><p><strong>Format:</strong> '+e(t.format||'Preview concept')+'</p><p><strong>Media:</strong> '+e(t.media_kind||'Original silent study')+'</p></div></div>'+episodeMarkup+shelf('More like this',related,'grid')+'<p class="muted">Concept artwork and original preview; no feature-length film or episode.</p></div>';
  if(!$('detailDialog').open)$('detailDialog').showModal();
 }catch(err){handleError(err);}
}
async function toggleLike(id,enabled){
 try{const t=await api('/api/like',{title_id:id,enabled,profile_id:me.active_profile});all.set(id,t);notice(enabled?'Liked '+t.title+'.':'Removed like for '+t.title+'.');await refresh();if(currentDetail===id&&$('detailDialog').open)await openDetail(id);}catch(err){handleError(err);}
}
async function toggleSaved(id,enabled){
 if(!me)return;
 try{const t=await api('/api/watchlist',{title_id:id,enabled,profile_id:me.active_profile});all.set(id,t);notice(enabled?t.title+' added to My List.':t.title+' removed from My List.');await refresh();if(currentDetail===id&&$('detailDialog').open)await openDetail(id);}
 catch(err){handleError(err);}
}
const video=$('player');
let playRequest=0,closePromise=null;
const controls=window.AfterglowPlayer?.mount(video,{onEpisodeChange:async ep=>{await play(ep.id);},onAutoplayChange:async enabled=>{try{me=await api('/api/settings',{profile_id:me.active_profile,reduce_motion:!!active()?.reduce_motion,autoplay_next:enabled});}catch(err){handleError(err);}}});
const stream=window.AfterglowStreaming?.mount(video,{onSwitching:v=>{if(playing&&!v)playing.ready=true;}});
let startupClock=0,startReported=false,buffering=false;
function diagnose(event,value_ms){if(!me||!playing||stream?.isSwitching())return;const payload={profile_id:playing.profile_id,title_id:playing.id,event};if(value_ms!==undefined)payload.value_ms=value_ms;api('/api/playback/event',payload).catch(()=>{});}
function queueProgress(force=false,completed=false){
 if(stream?.isSwitching()||!playing||!Number.isFinite(video.currentTime)||!playing.ready)return Promise.resolve();
 const p=playing,position=Math.min(p.duration*1000,Math.max(0,Math.round(video.currentTime*1000)));
 if(!force&&Math.abs(position-lastSaved)<1500)return saveChain;
 lastSaved=position;
 const final=completed||position>=p.duration*1000-100&&video.ended;
 saveChain=saveChain.catch(()=>{}).then(async()=>{
  if(!me||me.active_profile!==p.profile_id)return;
  const result=await api('/api/progress',{title_id:p.id,profile_id:p.profile_id,position_ms:final?p.duration*1000:position,completed:final});
  if(me?.active_profile===p.profile_id)all.set(p.id,result);if(playing===p)$('playerStatus').textContent=final?'Clip completed · saved':'Playback position saved';
 }).catch(err=>{if(playing===p)$('playerStatus').textContent='Progress not saved: '+err.message;});
 return saveChain;
}
async function closePlayer(invalidate=true){
 if(invalidate!==false)++playRequest;
 if(closePromise)return closePromise;
 if(!playing)return;
 closingPlayer=true;controls?.cancelCountdown?.();
 closePromise=(async()=>{
  video.pause();
  if(!playerDone)await queueProgress(true,false);else await saveChain;
  playing=null;lastSaved=-1;playerDone=false;stream?.reset();video.removeAttribute('src');video.load();
  if($('playerDialog').open)$('playerDialog').close();
  if(me)await refresh();
 })().finally(()=>{closingPlayer=false;closePromise=null;});
 return closePromise;
}
async function play(id){
 hoverController?.stop();const request=++playRequest,profile=me?.active_profile;
 let current=null;
 const valid=()=>!!me&&me.active_profile===profile&&request===playRequest;
 try{
  if(playing||closingPlayer)await closePlayer(false);if(!valid())return;
  let t=await api('/api/titles/'+encodeURIComponent(id));if(!valid())return;if(t.available===false||t.playable===false)throw new Error('This title is not available for playback.');
  if(t.kind==='series'){if(!t.play_title_id)throw new Error('No episodes available');t=await api('/api/titles/'+encodeURIComponent(t.play_title_id));if(!valid())return;}
  const series=t.series_id?await api('/api/series/'+encodeURIComponent(t.series_id)):null;if(!valid())return;
  const episodes=(series?.seasons||[]).flatMap(season=>season.episodes.map(ep=>({id:ep.title_id||ep.id,title:ep.title})));
  controls?.setContext({title:series?.title||t.title,episode:t.series_id?{id:t.id,title:t.title}:null,episodes,autoplay:!!active()?.autoplay_next,hasAudio:false,descriptionTracks:(t.subtitles||[]).map(track=>({...track,src:asset(track.src)}))});
  if($('detailDialog').open)$('detailDialog').close();
  playing=current={id:t.id,duration:t.duration,profile_id:me.active_profile,resume:t.progress&&!t.progress.completed?t.progress.position_ms/1000:0,ready:false};
  lastSaved=-1;playerDone=false;
  $('playerTitle').textContent=t.title;$('playerStatus').textContent='Loading preview…';$('playerDialog').showModal();
  startupClock=performance.now();startReported=false;buffering=false;
  let rendition=null;if(stream){try{rendition=await api('/api/stream/'+encodeURIComponent(t.id));}catch(err){if(err.status!==404)throw err;}}
  if(!valid()||playing!==current)return;
  if(rendition){stream.configure({media:rendition,mediaBase:'/assets/streams/',profileId:String(me.active_profile),initialPosition:playing.resume,autoplay:true});}
  else{stream?.reset();video.src=asset(t.clip);video.load();video.play().catch(()=>{if(valid()&&playing===current)$('playerStatus').textContent='Press play to start.';});}
 }catch(err){if(valid()){if(current&&playing===current)await closePlayer(false);if(valid())handleError(err);}}
}
video.addEventListener('loadedmetadata',()=>{if(!playing||stream?.isSwitching())return;const r=Math.min(playing.resume,Math.max(0,video.duration-.15));if(Number.isFinite(r)&&r>0)video.currentTime=r;playing.ready=true;$('playerStatus').textContent=r>0?'Resuming saved position':'Ready · original silent motion study';});
video.addEventListener('timeupdate',()=>{if(playing&&!playerDone&&!closingPlayer)queueProgress();});
video.addEventListener('pause',()=>{if(playing&&!playerDone&&!closingPlayer)queueProgress(true);});
video.addEventListener('ended',()=>{if(playing&&!playerDone){playerDone=true;queueProgress(true,true);}});
video.addEventListener('play',()=>{diagnose('play');if(playerDone){playerDone=false;lastSaved=-1;}});
video.addEventListener('error',()=>{diagnose('error');if(playing)$('playerStatus').textContent='Clip could not load. Check the local server and media files.';});
video.addEventListener('waiting',()=>{if(playing&&!stream?.isSwitching()&&!buffering){buffering=true;diagnose('buffer_start');}});
video.addEventListener('playing',()=>{if(playing&&!stream?.isSwitching()){if(buffering){buffering=false;diagnose('buffer_end');}if(!startReported){startReported=true;diagnose('startup',Math.min(120000,Math.max(0,Math.round(performance.now()-startupClock))));}}});
$('closePlayer').addEventListener('click',closePlayer);
$('playerDialog').addEventListener('cancel',ev=>{ev.preventDefault();closePlayer();});
$('closeDetail').addEventListener('click',()=>{$('detailDialog').close();currentDetail=null;});
$('detailDialog').addEventListener('close',()=>{currentDetail=null;detailGen++;});
document.addEventListener('click',ev=>{
 const b=ev.target.closest('button');if(!b||!me)return;
 if(b.dataset.query!==undefined){commitSearch(b.dataset.query);}
 else if(b.dataset.clearSearch){api('/api/search/history/clear',{profile_id:me.active_profile}).then(()=>{searchHistory=[];showSuggestions();}).catch(handleError);}
 else if(b.dataset.hero)heroAction(b.dataset.hero);
 else if(b.dataset.retry)refresh();
 else if(b.dataset.open)openDetail(b.dataset.open);
 else if(b.dataset.reference)openReference(b.dataset.reference);
 else if(b.dataset.play)play(b.dataset.play);
 else if(b.dataset.like){b.disabled=true;toggleLike(b.dataset.like,b.dataset.enabled==='true').finally(()=>{b.disabled=false;});}
 else if(b.dataset.save){b.disabled=true;toggleSaved(b.dataset.save,b.dataset.enabled==='true').finally(()=>{b.disabled=false;});}
 else if(b.dataset.mode)selectMode(b.dataset.mode);
 else if(b.dataset.scroll){const shell=b.closest('.rail-shell'),rail=shell?.querySelector('.rail');if(rail){rail.scrollBy({left:(b.dataset.scroll==='right'?1:-1)*Math.max(1,rail.clientWidth*.78),behavior:active()?.reduce_motion?'auto':'smooth'});afterRails();}}
 else if(b.dataset.locale){locale=b.dataset.locale;refresh();}
 else if(b.dataset.genre!==undefined){genre=b.dataset.genre;$('filterGenre').value=genre;sectionCount=4;refresh();}
 else if(b.dataset.addProfile)openProfileEdit("new");
 else if(b.dataset.editProfile)openProfileEdit(Number(b.dataset.editProfile));
 else if(b.dataset.profile){chooseProfile(Number(b.dataset.profile));}
});
let pinTarget=null;
async function chooseProfile(id,pin){
  hoverController?.stop();managingProfiles=false;setMenu(false);if($('profileDialog').open)$('profileDialog').close();
  try{await closePlayer();const oldId=me.active_profile;const body={profile_id:id};if(pin!==undefined)body.pin=pin;me=await api('/api/profiles/select',body);pinTarget=null;if($('pinDialog').open)$('pinDialog').close();$('pinInput').value='';all.clear();fullCatalog=[];searchHistory=[];suggestionMatches=[];suggestionResolved=false;gen++;detailGen++;clearFilterInputs();query='';mode='browse';$('search').value='';++suggestEpoch;clearTimeout(suggestTimer);heroPaused=false;setProfiles();getSearchHistory();if(oldId!==me.active_profile){await stream?.clearProfile(oldId);notice('Switched to '+active().name+' profile.');}await refresh();}
  catch(err){if(['parental_pin_required','parental_pin_invalid','parental_pin_throttle'].includes(err.code)){pinTarget=id;$('pinError').textContent=err.message;$('pinInput').value='';if(!$('pinDialog').open)$('pinDialog').showModal();$('pinInput').focus();}else handleError(err);}
}
$('pinForm').addEventListener('submit',ev=>{ev.preventDefault();if(pinTarget!==null)chooseProfile(pinTarget,$('pinInput').value);});
$('cancelPin').addEventListener('click',()=>{pinTarget=null;$('pinInput').value='';$('pinDialog').close();});
$('pinDialog').addEventListener('cancel',()=>{pinTarget=null;$('pinInput').value='';});
$('notificationButton').addEventListener('click',wireNotifications);$('loadMore').addEventListener('click',loadMoreSections);
$('profileButton').addEventListener('click',()=>setMenu($('profileMenu').hidden));
$('chooseProfiles').addEventListener('click',()=>{managingProfiles=false;setMenu(false);showProfileChooser();});
$('manageProfiles').addEventListener('click',()=>{managingProfiles=!managingProfiles;showProfileChooser();});
$('cancelProfiles').addEventListener('click',()=>{if($('profileDialog').open)$('profileDialog').close();});
$('editProfileForm').addEventListener('submit',async ev=>{
 ev.preventDefault();if(editingProfile===null)return;
 try{const fields={name:$('editProfileName').value,color:$('editProfileColor').value};const adding=editingProfile==='new';me=adding?await api('/api/profiles/create',fields):await api('/api/profiles/update',{profile_id:editingProfile,...fields});setProfiles();notice(adding?'Profile created.':'Profile updated.');closeProfileEdit();refresh();}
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

let confirmMode='';
function closeSettings(){if($('settingsDialog').open)$('settingsDialog').close();}
$('openSettings').addEventListener('click',()=>{setMenu(false);$('settingsAlias').textContent='Current profile: '+active().name;$('reduceAnimations').checked=!!active().reduce_motion;$('uiLanguage').value=active().ui_language||'en';$('tvMode').checked=!!active().tv_mode;$('hoverPreviews').checked=active().hover_preview!==false;$('settingsDialog').showModal();});
$('settingsClose').addEventListener('click',closeSettings);
$('settingsEdit').addEventListener('click',()=>{closeSettings();managingProfiles=true;openProfileEdit(active().id);});
async function saveDiscoveryPrefs(){try{me=await api('/api/discovery/settings',{profile_id:me.active_profile,ui_language:$('uiLanguage').value,tv_mode:$('tvMode').checked,hover_preview:$('hoverPreviews').checked});setProfiles();if(active().hover_preview===false||reduced())hoverController?.stop();refresh();}catch(err){handleError(err);}}
for(const id of ['uiLanguage','tvMode','hoverPreviews'])$(id).addEventListener('change',saveDiscoveryPrefs);
$('reduceAnimations').addEventListener('change',async()=>{try{me=await api('/api/settings',{profile_id:me.active_profile,reduce_motion:$('reduceAnimations').checked});setProfiles();}catch(err){handleError(err);}});
function askConfirm(mode,title,text){confirmMode=mode;closeSettings();setMenu(false);$('confirmTitle').textContent=title;$('confirmText').textContent=text;$('confirmDialog').showModal();}
$('clearHistory').addEventListener('click',()=>askConfirm('history','Clear watch history?','This removes only playback progress for the active fictional profile; saved titles remain.'));
async function signOutNow(){try{await closePlayer();await stream?.clearAll();await api('/api/logout',{});signedOut();loginError('Signed out. You can sign in again or explore as a guest.');}catch(err){handleError(err);}}
$('logout').addEventListener('click',()=>{if(me?.guest)askConfirm('reset','Sign out guest workspace?','Your guest workspace expires. Local downloads will be cleared.');else signOutNow();});
$('confirmCancel').addEventListener('click',()=>{confirmMode='';$('confirmDialog').close();});
$('confirmApply').addEventListener('click',async()=>{const m=confirmMode;confirmMode='';$('confirmDialog').close();try{if(playing)await closePlayer();if(m==='history'){await api('/api/history/clear',{profile_id:me.active_profile});notice('Current profile watch history cleared.');await refresh();}else if(m==='reset'){await signOutNow();}}catch(err){handleError(err);}});

$('filterToggle').addEventListener('click',()=>{const box=$('advancedFilters');box.hidden=!box.hidden;$('filterToggle').setAttribute('aria-expanded',String(!box.hidden));});
for(const id of [...Object.keys(selectFilters),...Object.keys(activityFilters),'filterSort'])$(id).addEventListener('change',()=>{mode='browse';if(id==='filterGenre')genre=$('filterGenre').value;sectionCount=4;document.querySelectorAll('.nav').forEach(b=>b.classList.toggle('active',b.dataset.mode==='browse'));refresh();});
$('clearFilters').addEventListener('click',()=>{clearFilterInputs();query='';mode='browse';sectionCount=4;$('search').value='';closeSuggestions();document.querySelectorAll('.nav').forEach(b=>b.classList.toggle('active',b.dataset.mode==='browse'));refresh();});
$('search').addEventListener('focus',()=>{showSuggestions();});
$('search').addEventListener('keydown',ev=>{if(ev.key==='Enter'){ev.preventDefault();commitSearch($('search').value);}if(ev.key==='Escape')closeSuggestions();if(ev.key==='ArrowDown'&&!$('searchSuggestions').hidden){const b=$('searchSuggestions').querySelector('button');if(b){ev.preventDefault();b.focus();}}});
$('searchSuggestions').addEventListener('keydown',ev=>{if(ev.key==='Escape'){ev.preventDefault();closeSuggestions();$('search').focus();return}if(!['ArrowUp','ArrowDown'].includes(ev.key))return;const items=[...$('searchSuggestions').querySelectorAll('button')],i=items.indexOf(document.activeElement);if(i>=0){ev.preventDefault();ev.stopPropagation();if(ev.key==='ArrowUp'&&i===0)$('search').focus();else items[Math.min(items.length-1,Math.max(0,i+(ev.key==='ArrowDown'?1:-1)))].focus();}}); 
document.addEventListener('pointerdown',ev=>{if(!ev.target.closest?.('.search-wrap'))closeSuggestions();});
if(typeof window.addEventListener==='function'){
 hoverController=Discovery.setupHover({asset,canPreview:()=>!!me&&!reduced()&&active()?.hover_preview!==false&&!$('playerDialog').open&&!$('detailDialog').open,getTitle:id=>{const t=all.get(id);return t?.playable===true&&t.available!==false&&t.kind!=='series'&&typeof t.clip==='string'&&/^clips\/[a-z0-9-]+\.mp4$/.test(t.clip)?t:null;}});
 document.addEventListener('visibilitychange',()=>{if(document.hidden){stopHero();hoverController?.stop();}else scheduleHero();});
 $('hero').addEventListener('pointerenter',()=>{heroHover=true;stopHero();});$('hero').addEventListener('pointerleave',()=>{heroHover=false;scheduleHero();});
 document.addEventListener('keydown',ev=>{if(!active()?.tv_mode||!['ArrowLeft','ArrowRight','ArrowUp','ArrowDown'].includes(ev.key)||/^(INPUT|SELECT|TEXTAREA|VIDEO)$/.test(ev.target.tagName))return;const dialog=document.querySelector('dialog[open]');const area=dialog||$('appScreen'),nodes=[...area.querySelectorAll('button:not([disabled]),a[href]')].filter(n=>n.getClientRects().length&&getComputedStyle(n).visibility!=='hidden');const target=Discovery.spatialTarget(nodes,document.activeElement,ev.key);if(target){ev.preventDefault();target.focus();target.scrollIntoView({block:'nearest',inline:'nearest',behavior:reduced()?'auto':'smooth'});}});
}
$('search').addEventListener('input',()=>{query=$('search').value.trim();mode='browse';genre='';sectionCount=4;suggestionMatches=[];suggestionResolved=false;showSuggestions();requestSuggestions(query);document.querySelectorAll('.nav').forEach(b=>b.classList.toggle('active',b.dataset.mode==='browse'));clearTimeout(searchTimer);searchTimer=setTimeout(refresh,200);});
$('login').addEventListener('submit',async ev=>{
 ev.preventDefault();loginError('');const btn=$('login').querySelector('button');btn.disabled=true;btn.textContent='Starting isolated session…';
 try{me=await api('/api/guest',{});showApp(true);}
 catch(err){loginError(err.message);}finally{btn.disabled=false;btn.textContent='Explore as guest →';}
});
function showApp(firstLogin=false){getSearchHistory();$('loginScreen').hidden=true;$('appScreen').hidden=false;setProfiles();setMenu(false);notice('');selectMode('browse');if(firstLogin)playIntro();}
(async()=>{try{me=await api('/api/me');showApp();}catch(err){if(err.status===401)signedOut();else loginError('Local API unavailable. Run python master_server.py, then refresh.');}})();
})();
