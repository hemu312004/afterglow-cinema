'use strict';
(() => {
const $=id=>document.getElementById(id),e=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const asset=p=>'./assets/'+String(p).split('/').map(encodeURIComponent).join('/')+(/\.jpe?g$/i.test(String(p))?'?v=final25':'');
let me=null,mode='browse',genre='',query='',gen=0,detailGen=0,searchTimer=null,currentDetail=null,playing=null,saveChain=Promise.resolve(),lastSaved=-1,playerDone=false,closingPlayer=false,introTimer=null,editingProfile=null,managingProfiles=false;
const Discovery=window.AfterglowDiscovery;const all=new Map();let refs=null,locale='en',moreSections=[],sectionCount=4,loadObserver=null;let activityState={events:[],unread:0};let activityGen=0;
let uiLocale='en',fullCatalog=[],searchHistory=[],suggestionMatches=[],trendingSearches=[],filters={},heroItems=[],heroIndex=0,heroTimer=null,heroPaused=false,heroHover=false,hoverController=null;
const tr=k=>Discovery.tr(uiLocale,k);
function updateInterface(){uiLocale=active()?.ui_language||'en';if(typeof document.documentElement?.setAttribute==='function')document.documentElement.setAttribute('lang',uiLocale);document.querySelectorAll('[data-i18n]').forEach(n=>n.textContent=tr(n.dataset.i18n));$('search').setAttribute('placeholder',tr('search'));$('search').setAttribute('aria-label',tr('search'));$('notificationButton').setAttribute('aria-label','Activity Centre');}
const filterFields={filterYear:'year',filterGenre:'genre',filterLanguage:'language',filterKind:'kind',filterBatch:'batch',filterState:'state',filterSort:'sort'};
function filterParams(){const f={};for(const [id,key] of Object.entries(filterFields)){const value=$(id).value;if(value&&!(key==='sort'&&value==='featured'))f[key]=value;}return f;}
function clearFilterInputs(){for(const id of Object.keys(filterFields))$(id).value=id==='filterSort'?'featured':'';filters={};}
function populateFilterOptions(items){const year=$('filterYear').value,g=$('filterGenre').value,l=$('filterLanguage').value;$('filterYear').innerHTML='<option value="">'+e(tr('all'))+'</option>'+[...new Set(items.map(t=>t.year))].sort((a,b)=>b-a).map(y=>'<option value="'+y+'">'+y+'</option>').join('');$('filterYear').value=year;$('filterGenre').innerHTML='<option value="">'+e(tr('all'))+'</option>'+[...new Set(items.map(t=>t.genre))].sort().map(x=>'<option value="'+e(x)+'">'+e(x)+'</option>').join('');$('filterGenre').value=g;const langs=['en',...new Set(items.flatMap(t=>Object.keys(t.localizations||{})))];$('filterLanguage').innerHTML='<option value="">'+e(tr('all'))+'</option>'+langs.map(code=>'<option value="'+e(code)+'">'+e(Discovery.languageNames[code]||code)+'</option>').join('');$('filterLanguage').value=langs.includes(l)?l:'';}
function showSuggestions(){const q=$('search').value.trim();const results=q?Discovery.filter(fullCatalog,{q,sort:'relevance'}).slice(0,5):[];const entries=results.length?results.map(t=>'<button type="button" data-query="'+e(t.title)+'">'+e(t.localizations?.[uiLocale]?.title||t.title)+'</button>').join(''):'';
 const history=searchHistory.length?'<h4>'+e(tr('searchHistory'))+'</h4>'+searchHistory.map(x=>'<button type="button" data-query="'+e(x)+'">'+e(x)+'</button>').join('')+'<button type="button" class="clear-search" data-clear-search="true">'+e(tr('clearSearchHistory'))+'</button>':'';
 const trending=trendingSearches.length?'<h4>Repeated searches on this profile</h4>'+trendingSearches.map(x=>typeof x==='string'?x:x.query).filter(Boolean).map(x=>'<button type="button" data-query="'+e(x)+'">'+e(x)+'</button>').join(''):'';
 $('searchSuggestions').innerHTML=(entries?'<h4>'+e(tr('suggestions'))+'</h4>'+entries:'')+(!q?history+trending:'');$('searchSuggestions').hidden=!(entries||(!q&&(history||trending)));$('search').setAttribute('aria-expanded',String(!$('searchSuggestions').hidden));}
function closeSuggestions(){$('searchSuggestions').hidden=true;$('search').setAttribute('aria-expanded','false');}
let searchHistoryGen=0;
async function getSearchHistory(){if(!me)return;const id=me.active_profile,seq=++searchHistoryGen;try{const [h,t]=await Promise.all([api('/api/search/history'),api('/api/search/trending')]);if(me?.active_profile!==id||seq!==searchHistoryGen)return;searchHistory=Array.isArray(h.searches)?h.searches:[];trendingSearches=Array.isArray(t.searches)?t.searches.slice(0,8):[];if(document.activeElement===$('search'))showSuggestions();}catch{if(me?.active_profile===id&&seq===searchHistoryGen){searchHistory=[];trendingSearches=[];}}}
async function commitSearch(q){if(!me)return;const profile=me.active_profile;q=String(q||'').trim().slice(0,80);if(!q)return;$('search').value=q;query=q;mode='browse';closeSuggestions();clearTimeout(searchTimer);try{const h=await api('/api/search/history',{query:q,profile_id:me.active_profile});if(me?.active_profile!==profile)return;searchHistory=h.searches||[];await getSearchHistory();}catch{}await refresh();}
function stopHero(){clearTimeout(heroTimer);heroTimer=null;}
function heroControls(){return '<div class="feature-controls"><button data-hero="prev" aria-label="'+e(tr('previous'))+'">‹</button><button data-hero="pause" aria-label="'+e(heroPaused?tr('rotate'):tr('pause'))+'">'+(heroPaused?'▶':'Ⅱ')+'</button><button data-hero="next" aria-label="'+e(tr('next'))+'">›</button><span>'+String(heroIndex+1)+' / '+String(heroItems.length)+'</span></div>'}
function reduced(){return !!active()?.reduce_motion||(typeof window.matchMedia==='function'&&window.matchMedia('(prefers-reduced-motion: reduce)').matches);}
function showCurrentHero(){stopHero();const t=heroItems[heroIndex];setHero(t||null);if(!t)return;$('heroContent').innerHTML+=heroControls();scheduleHero();}
function scheduleHero(){stopHero();if(heroItems.length<2||heroPaused||heroHover||reduced()||typeof window.addEventListener!=='function'||document.hidden||$('hero').hidden)return;heroTimer=setTimeout(()=>{if(heroPaused||heroHover||reduced())return;if(document.hidden||$('hero').contains?.(document.activeElement)){scheduleHero();return;}heroIndex=(heroIndex+1)%heroItems.length;showCurrentHero();},8000);}
function configureHero(items){const candidates=items.filter(t=>t.clip&&t.available!==false&&t.playable!==false);const desired=[...candidates.filter(t=>t.featured),...candidates.filter(t=>!t.featured)].slice(0,4);const id=heroItems[heroIndex]?.id;heroItems=desired;heroIndex=Math.max(0,desired.findIndex(t=>t.id===id));showCurrentHero();}
function heroAction(action){if(action==='pause'){heroPaused=!heroPaused;showCurrentHero();}else if(heroItems.length){heroIndex=(heroIndex+(action==='next'?1:-1)+heroItems.length)%heroItems.length;showCurrentHero();}}
function disableHero(){stopHero();heroItems=[];setHero(null);}
function skeleton(){return '<div class="skeleton-shelf" aria-hidden="true"><div></div><div></div><div></div><div></div><div></div></div><p class="muted loading-label">'+e(tr('loading'))+'</p>';}
function notice(text='',err=false){const n=$('notice');n.hidden=!text;n.textContent=text;n.classList.toggle('error',err);if(text&&me)refreshActivity();}
const activityLabels={saved:'Added to My List',removed:'Removed from My List',liked:'Liked',unliked:'Removed like',started:'Started preview',completed:'Completed preview',profile_created:'Profile created',profile_updated:'Profile updated',profile_selected:'Profile selected'};
function renderNotifications(){const list=activityState.events||[];$('notificationEvents').innerHTML=list.length?list.map(x=>{const t=all.get(x.title_id)||fullCatalog.find(t=>t.id===x.title_id),name=t?.title||x.profile_name||'';return '<div class="notification-item '+(x.read?'read':'unread')+'"><strong>'+e(activityLabels[x.kind]||'Activity')+(name?' · '+e(name):'')+'</strong><time>'+e(new Date(x.at*1000).toLocaleString())+'</time>'+(!x.read?'<button class="chip" data-activity-read="'+e(x.id)+'">Mark read</button>':'')+'</div>';}).join(''):'<p>No activity yet for this profile.</p>';$('notificationCount').hidden=!activityState.unread;$('notificationCount').textContent=String(activityState.unread||0);$('activityReadAll').disabled=!activityState.unread;$('activityClear').disabled=!list.length;}
async function refreshActivity(){if(!me)return;const token=++activityGen,id=me.active_profile;try{const result=await api('/api/activity');if(me?.active_profile===id&&token===activityGen){activityState=result;renderNotifications();}}catch(err){if(token===activityGen&&me?.active_profile===id){$('notificationEvents').textContent='Activity unavailable. Close and reopen to retry.';}}}
async function changeActivity(path,fields={}){if(!me)return;const token=++activityGen,id=me.active_profile;try{const result=await api(path,{profile_id:id,...fields});if(me?.active_profile===id&&token===activityGen){activityState=result;renderNotifications();}}catch(err){handleError(err);}}
function wireNotifications(){const el=$('notificationPanel');el.hidden=!el.hidden;$('notificationButton').setAttribute('aria-expanded',String(!el.hidden));if(!el.hidden){setMenu(false);refreshActivity();}}
function localized(t){return mode==='languages'&&locale!=='en'&&t.localizations?.[locale]?{...t,...t.localizations[locale]}:t;}
function languageUI(){const options=['en',...new Set(fullCatalog.flatMap(t=>Object.keys(t.localizations||{})))].map(code=>[code,Discovery.languageNames[code]||code]);$('languageFilters').hidden=mode!=='languages';$('languageFilters').innerHTML=options.map(([id,label])=>'<button class="chip '+(id===locale?'active':'')+'" data-locale="'+id+'" aria-pressed="'+(id===locale)+'">'+label+'</button>').join('');}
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
async function api(path,body){return window.BrowserCinema.request(path,body);}
function active(){return me?.profiles.find(p=>p.id===me.active_profile);}
function signedOut(){
 ++playRequest;
 activityState={events:[],unread:0};activityGen++;searchHistoryGen++;clearTimeout(searchTimer);searchTimer=null;locale='en';searchHistory=[];fullCatalog=[];stopHero();hoverController?.stop();moreSections=[];sectionCount=4;gen++;detailGen++;me=null;all.clear();mode='browse';query='';genre='';$('search').value='';$('appScreen').hidden=true;$('loginScreen').hidden=false;currentDetail=null;
 if($('detailDialog').open)$('detailDialog').close();
 if($('profileDialog').open)$('profileDialog').close();
 if($('introDialog').open)$('introDialog').close();if($('editProfileDialog').open)$('editProfileDialog').close();clearTimeout(introTimer);introTimer=null;editingProfile=null;managingProfiles=false;
 if($('playerDialog').open)$('playerDialog').close();
 playing=null;playerDone=false;lastSaved=-1;video.pause();video.removeAttribute('src');video.load();
}
function handleError(err){if(err.status===401){signedOut();loginError(err.message);return;}notice(err.message,true);}
function setProfiles(){
 const p=active();if(!p)return;
 $('appScreen').classList.toggle('reduce-motion',!!p.reduce_motion);if(reduced()){stopHero();hoverController?.stop();}activityState={events:[],unread:0};renderNotifications();refreshActivity();updateInterface();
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
 if(t.available===false||t.playable===false||!t.clip)return '<article class="card preview-unavailable"><button class="poster-button" data-open="'+e(t.id)+'"><img loading="lazy" src="'+e(asset(t.backdrop))+'" alt="'+e(t.title)+'" width="1200" height="675"><span class="thumbnail-mark">'+e(t.available_from?tr('coming'):'Not available')+'</span><span class="thumbnail-title">'+e(t.title)+'</span></button></article>';

 return '<article class="card"><button class="poster-button" type="button" data-open="'+e(t.id)+'" aria-label="Details for '+e(t.title)+'"><img loading="lazy" src="'+e(asset(t.backdrop))+'" alt="Licensed photographic concept illustration for '+e(t.title)+'" width="1200" height="675"><span class="thumbnail-mark">'+(t.recently_added?'NEW · 8s PREVIEW':'8s PREVIEW')+'</span><span class="thumbnail-title">'+e(t.title)+'</span>'+(saved?'<span class="list-badge">✓ SAVED</span>':'')+(t.progress&&t.progress.position_ms>0?'<span class="thumbnail-progress" aria-hidden="true"><span style="width:'+Math.min(100,Math.max(0,t.progress.position_ms/(t.duration*1000)*100))+'%"></span></span>':'')+'<span class="play-overlay" aria-hidden="true">▶</span></button><div class="card-body"><div class="card-title" title="'+e(t.title)+'">'+e(t.title)+'</div><div class="card-meta"><span>'+e(t.recommendation_score?'Affinity '+t.recommendation_score+' pts · '+t.genre:t.genre)+' · '+e(t.format||'Preview')+'</span><span>8s demo</span></div>'+(t.progress&&t.progress.position_ms>0?'<div class="progressbar" aria-label="'+Math.round(t.progress.position_ms/(t.duration*1000)*100)+'% watched"><span style="width:'+Math.min(100,Math.max(0,t.progress.position_ms/(t.duration*1000)*100))+'%"></span></div>':'')+'<div class="card-actions"><button class="mini play" data-play="'+e(t.id)+'">'+(t.progress&&!t.progress.completed&&t.progress.position_ms>0?'Resume':'▶ Play')+'</button><button class="mini '+(saved?'saved':'')+'" data-save="'+e(t.id)+'" data-enabled="'+(!saved)+'" aria-label="'+(saved?'Remove from My List':'Add to My List')+': '+e(t.title)+'">'+(saved?'✓ Saved':'＋ List')+'</button><button class="mini like-mini" data-like="'+e(t.id)+'" data-enabled="'+(!t.liked)+'" aria-label="'+(t.liked?'Remove like':'Like')+': '+e(t.title)+'">'+(t.liked?'♥':'♡')+'</button><button class="mini detail-mini" data-open="'+e(t.id)+'" aria-label="More info for '+e(t.title)+'">⌄</button></div></div></article>';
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
 $('heroContent').innerHTML='<span class="flag">ORIGINAL · 8s PREVIEW</span><h1>'+e(t.title)+'</h1><div class="hero-meta"><span>'+e(t.year)+'</span><span class="bullet">·</span><span>'+e(t.genre)+'</span><span class="bullet">·</span><span>'+e(t.duration)+'-second silent study</span></div><p>'+e(t.description)+'</p><div class="hero-buttons"><button class="primary" data-play="'+e(t.id)+'">▶ &nbsp; Play</button><button class="secondary" data-open="'+e(t.id)+'">ⓘ &nbsp; More Info</button><button class="secondary" data-save="'+e(t.id)+'" data-enabled="'+(!t.in_watchlist)+'">'+(t.in_watchlist?'✓ Saved':'＋ My List')+'</button></div>';
}
function genreChips(genres){
 $('genreFilters').innerHTML=['',...genres].map(g=>'<button class="chip '+(genre===g?'active':'')+'" data-genre="'+e(g)+'" aria-pressed="'+(genre===g)+'">'+e(g||'All genres')+'</button>').join('');
 $('genreFilters').hidden=mode!=='browse'&&mode!=='collections';
}
async function refresh(){
 hoverController?.stop();if(!me)return;
 const n=++gen;
 try{
  const params=new URLSearchParams(filterParams());if(query)params.set('q',query);if(genre)params.set('genre',genre);const filtered=!!query||!!genre||Object.keys(filterParams()).length>0;if(!$('shelves').innerHTML||$('shelves').innerHTML.includes('loader'))$('shelves').innerHTML=skeleton();$('shelves').setAttribute('aria-busy','true');
  const [catalog,library,referenceData,recommendations,discover]=await Promise.all([api('/api/catalog?'+params.toString()),api('/api/library'),api('/api/references').catch(()=>null),api('/api/recommendations'),(!filtered&&['browse','new'].includes(mode)?api('/api/discover').catch(err=>{if(err.status===404)return null;throw err;}):Promise.resolve(null))]);
  if(n!==gen||!me)return;refs=referenceData;if(!filtered){fullCatalog=catalog.titles;populateFilterOptions(fullCatalog);}if(query)suggestionMatches=catalog.titles;else suggestionMatches=[];if(query&&typeof document.activeElement!=='undefined'&&document.activeElement===$('search'))showSuggestions();
  remember(catalog.titles);refreshActivity();remember(recommendations.titles);remember(library.watchlist);remember(library.continue);remember(library.completed);
  genreChips(catalog.genres);languageUI();moreSections=[];$('loadMoreWrap').hidden=true;
  $('personalLinks').hidden=!['personal','watchlist','continue'].includes(mode);
  if(mode==='browse'||mode==='collections'){
   const isFiltered=filtered||mode==='collections';
   $('collectionLabel').textContent=isFiltered?'Explore original studies':'ORIGINAL PREVIEWS';
   $('heading').textContent=query?tr('searchResults'):genre?genre+' collection':mode==='collections'?'Collections':tr('discover');
   $('subheading').textContent=isFiltered?catalog.titles.length+' matching '+(catalog.titles.length===1?'preview':'previews')+(query?' for “'+query+'”':''):'Fictional concepts · licensed photographic artwork · original silent motion studies.';
   if(!isFiltered)configureHero(catalog.titles);else disableHero();
   if(!isFiltered){
    const t=catalog.titles;
    const sections=[
     
     shelf('Continue Watching for '+active().name,library.continue),
     shelf(tr('coming'),discover?.coming_soon||[]),
     shelf(tr('leaving'),discover?.leaving_soon||[]),
     shelf('My List',library.watchlist),
     shelf('Original collection',t.filter(x=>x.media_kind==='Original animated motion study')),
     shelf('New photographic previews',t.filter(x=>x.media_kind==='Silent photographic motion preview')),
     shelf('From your saved and viewed genres',recommendations.personalized?recommendations.titles:[]),
     shelf(tr('today')+' · local activity',discover?.trending_today||[]),
     shelf(tr('week')+' · local activity',discover?.trending_week||[]),
     shelf(tr('topPicks'),discover?.top10||[],'rail',discover?.recommendation_reason||''),
     shelf(tr('watchAgain'),discover?.because_watched||[]),
     shelf(tr('gems'),discover?.hidden_gems||[]),
     shelf('Series concepts',t.filter(x=>x.format==='Series concept')),
     shelf('Film concepts',t.filter(x=>x.format==='Film concept')),
     shelf('Thriller & Mystery',t.filter(x=>['Thriller','Mystery'].includes(x.genre))),
     shelf('Science Fiction',t.filter(x=>x.genre==='Sci-Fi')),
     shelf('Drama',t.filter(x=>x.genre==='Drama')),
     shelf('Adventure',t.filter(x=>x.genre==='Adventure')),
     shelf('Japanese metadata · 日本語',t.filter(x=>x.localizations?.ja)),
     shelf('Hindi metadata · हिन्दी',t.filter(x=>x.localizations?.hi))];
    renderShelfSections(sections);
   }else $('shelves').innerHTML=shelf(query?'Matching stories':genre?genre:'All preview concepts',catalog.titles,'grid')||empty('No matching titles','Try another search or change the filters. Profile activity filters require actual saved, liked or viewing activity.');
  }else if(['shows','movies','new','languages','personal','references'].includes(mode)){
   disableHero();$('genreFilters').hidden=true;
   $('collectionLabel').textContent='PORTFOLIO DEMO';
   let result='',heading='',subtitle='';
   if(mode==='shows'||mode==='movies'){
    const isShows=mode==='shows',name=isShows?'Series concept':'Film concept',items=catalog.titles.filter(t=>t.format===name);
    heading=isShows?tr('shows'):tr('movies');subtitle='Explore '+(isShows?'series':'film')+' concepts through original silent previews.';
    result=shelf(isShows?'Series concepts':'Film concepts',items)+shelf('Thriller & Mystery',items.filter(t=>['Thriller','Mystery'].includes(t.genre)))+shelf('Drama & Adventure',items.filter(t=>['Drama','Adventure'].includes(t.genre)))+shelf('Sci-Fi',items.filter(t=>t.genre==='Sci-Fi'));
   }else if(mode==='new'){
    heading=tr('new');subtitle='Recently created original preview concepts.';
    result=shelf('Recently added previews',discover?.recently_added||[])+shelf('2026 preview concepts',catalog.titles.filter(t=>t.year===2026))+shelf('New motion previews',catalog.titles.filter(t=>t.media_kind==='Silent photographic motion preview'))+shelf('Trending today · local activity',discover?.trending_today||[])+shelf('Trending this week · local activity',discover?.trending_week||[]);
   }else if(mode==='languages'){
    heading=tr('languages');subtitle='Choose catalog text. Preview clips are silent.';
    const items=catalog.titles.filter(t=>locale==='en'||!!t.localizations?.[locale]);
    result=shelf(locale==='ja'?'日本語の作品情報':locale==='hi'?'हिन्दी में शीर्षक और विवरण':(Discovery.languageNames[locale]||locale)+' metadata',items)+shelf('Series concepts',items.filter(t=>t.format==='Series concept'))+shelf('Film concepts',items.filter(t=>t.format==='Film concept'));
   }else if(mode==='references'){heading='Reference catalog';subtitle='Real title metadata only. No cover art, trailers or playback.';result=referenceRail('Movie')+referenceRail('Show');
   }else{
    heading=tr('library');subtitle='Your fictional profile’s activity in this unofficial portfolio demo.';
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
 clearTimeout(searchTimer);searchTimer=null;mode=next;sectionCount=4;moreSections=[];locale='en';clearFilterInputs();closeSuggestions();query='';genre='';$('search').value='';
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
  if(t.available===false||t.playable===false||!t.clip){$('detailBody').innerHTML='<div class="detail-art rich-detail" style="background-image:url(&quot;'+e(asset(t.backdrop))+'&quot;)"><div class="detail-art-content"><h2>'+e(t.title)+'</h2></div></div><div class="detail-info"><p>'+e(t.description)+'</p><p>'+e(t.available_from?'Available from '+new Date(t.available_from*1000).toLocaleDateString():'Not available for playback')+'</p></div>';if(!$('detailDialog').open)$('detailDialog').showModal();return;}
  const related=[...all.values()].filter(x=>x.id!==t.id&&x.genre===t.genre).slice(0,6);
  $('detailBody').innerHTML='<div class="detail-art rich-detail" style="background-image:url(&quot;'+e(asset(t.backdrop))+'&quot;)"><div class="detail-art-content"><h2>'+e(item.title)+'</h2><div class="hero-buttons"><button class="primary" data-play="'+e(t.id)+'">▶ '+(t.progress&&!t.progress.completed&&progress>0?'Resume clip':'Play clip')+'</button><button class="secondary" data-save="'+e(t.id)+'" data-enabled="'+(!t.in_watchlist)+'">'+(t.in_watchlist?'✓ My List':'＋ My List')+'</button><button class="secondary like-action" data-like="'+e(t.id)+'" data-enabled="'+(!t.liked)+'">'+(t.liked?'♥ Liked':'♡ Like')+'</button><button class="secondary" data-feedback="'+e(t.id)+'" data-enabled="'+(!t.recommendation_hidden)+'">'+(t.recommendation_hidden?'Restore recommendations':'Not for me')+'</button></div>'+(progress?'<div class="progressbar" aria-label="Playback progress"><span style="width:'+Math.min(100,progress/(t.duration*1000)*100)+'%"></span></div>':'')+'</div></div><div class="detail-info"><div class="detail-columns"><div><div class="hero-meta"><span>'+e(t.year)+'</span><span>'+e(t.duration)+'s silent preview</span></div><p class="description">'+e(item.description)+'</p></div><div class="detail-facts"><p><strong>Genre:</strong> '+e(t.genre)+'</p><p><strong>Format:</strong> '+e(t.format||'Preview concept')+'</p><p><strong>Media:</strong> '+e(t.media_kind||'Original silent study')+'</p></div></div>'+shelf('More like this',related,'grid')+(progress&&!t.progress?.completed?'<button class="secondary" data-remove-progress="'+e(t.id)+'">Remove from Continue Watching</button>':'')+'<p class="muted">8-second silent preview · licensed photo illustration · no feature-length movie or episode.</p></div>';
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
let customPlayer=null;try{if(window.AfterglowPlayer&&video.tagName==='VIDEO')customPlayer=window.AfterglowPlayer.mount(video,{});}catch{video.controls=true;}
function queueProgress(force=false,completed=false){
 if(!playing||!Number.isFinite(video.currentTime)||!playing.ready)return Promise.resolve();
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
 closingPlayer=true;customPlayer?.cancelCountdown?.();
 closePromise=(async()=>{
  video.pause();
  if(!playerDone)await queueProgress(true,false);else await saveChain;
  playing=null;lastSaved=-1;playerDone=false;video.removeAttribute('src');video.load();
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
  const t=await api('/api/titles/'+encodeURIComponent(id));if(!valid())return;if(t.available===false||t.playable===false||!t.clip){notice('This title is not available for playback.',true);return;}customPlayer?.setContext({title:t.title,episode:null,episodes:[],autoplay:false,hasAudio:false,descriptionTracks:[]});
  if($('detailDialog').open)$('detailDialog').close();
  playing=current={id:t.id,duration:t.duration,profile_id:me.active_profile,resume:t.progress&&!t.progress.completed?t.progress.position_ms/1000:0,ready:false};
  lastSaved=-1;playerDone=false;
  $('playerTitle').textContent=t.title;$('playerStatus').textContent='Loading original silent clip…';video.src=asset(t.clip);$('playerDialog').showModal();video.load();
  // Actual browser media controls remain available if autoplay is blocked.
  video.play().catch(()=>{if(valid()&&playing===current)$('playerStatus').textContent='Press play to start the original silent clip.';});
 }catch(err){if(valid()){if(current&&playing===current)await closePlayer(false);if(valid())handleError(err);}}
}
video.addEventListener('loadedmetadata',()=>{if(!playing)return;const r=Math.min(playing.resume,Math.max(0,video.duration-.15));if(Number.isFinite(r)&&r>0)video.currentTime=r;playing.ready=true;$('playerStatus').textContent=r>0?'Resuming saved position':'Ready · original silent motion study';});
video.addEventListener('timeupdate',()=>{if(playing&&!playerDone&&!closingPlayer)queueProgress();});
video.addEventListener('pause',()=>{if(playing&&!playerDone&&!closingPlayer)queueProgress(true);});
video.addEventListener('ended',()=>{if(playing&&!playerDone){playerDone=true;queueProgress(true,true);}});
video.addEventListener('play',()=>{if(playerDone){playerDone=false;lastSaved=-1;}});
video.addEventListener('error',()=>{if(playing)$('playerStatus').textContent='Clip could not load. Check your connection and the bundled media files.';});
$('closePlayer').addEventListener('click',closePlayer);
$('playerDialog').addEventListener('cancel',ev=>{ev.preventDefault();closePlayer();});
$('closeDetail').addEventListener('click',()=>{$('detailDialog').close();currentDetail=null;});
$('detailDialog').addEventListener('close',()=>{currentDetail=null;detailGen++;});
document.addEventListener('click',ev=>{
 const b=ev.target.closest('button');if(!b||!me)return;
 if(b.dataset.query!==undefined){commitSearch(b.dataset.query);}
 else if(b.dataset.activityRead){changeActivity('/api/activity/read',{event_id:Number(b.dataset.activityRead)});}
 else if(b.dataset.clearSearch){api('/api/search/history/clear',{profile_id:me.active_profile}).then(()=>{searchHistory=[];trendingSearches=[];showSuggestions();}).catch(handleError);}
 else if(b.dataset.hero)heroAction(b.dataset.hero);
 else if(b.dataset.retry)refresh();
 else if(b.dataset.open)openDetail(b.dataset.open);
 else if(b.dataset.reference)openReference(b.dataset.reference);
 else if(b.dataset.play)play(b.dataset.play);
 else if(b.dataset.feedback){api('/api/recommendation/feedback',{title_id:b.dataset.feedback,profile_id:me.active_profile,enabled:b.dataset.enabled==='true'}).then(async()=>{notice(b.dataset.enabled==='true'?'Removed from recommendations.':'Recommendations restored.');await refresh();if(currentDetail===b.dataset.feedback)await openDetail(b.dataset.feedback);}).catch(handleError);}
 else if(b.dataset.removeProgress){pendingRemove=b.dataset.removeProgress;askConfirm('remove','Remove from Continue Watching?','Playback position for this title will be cleared.');}
 else if(b.dataset.like){b.disabled=true;toggleLike(b.dataset.like,b.dataset.enabled==='true').finally(()=>{b.disabled=false;});}
 else if(b.dataset.save){b.disabled=true;toggleSaved(b.dataset.save,b.dataset.enabled==='true').finally(()=>{b.disabled=false;});}
 else if(b.dataset.mode)selectMode(b.dataset.mode);
 else if(b.dataset.scroll){const shell=b.closest('.rail-shell'),rail=shell?.querySelector('.rail');if(rail){rail.scrollBy({left:(b.dataset.scroll==='right'?1:-1)*Math.max(1,rail.clientWidth*.78),behavior:active()?.reduce_motion?'auto':'smooth'});afterRails();}}
 else if(b.dataset.locale){locale=b.dataset.locale;refresh();}
 else if(b.dataset.genre!==undefined){genre=b.dataset.genre;$('filterGenre').value=genre;sectionCount=4;refresh();}
 else if(b.dataset.addProfile)openProfileEdit("new");
 else if(b.dataset.editProfile)openProfileEdit(Number(b.dataset.editProfile));
 else if(b.dataset.profile){managingProfiles=false;setMenu(false);if($('profileDialog').open)$('profileDialog').close();(async()=>{try{await closePlayer();const oldId=me.active_profile;searchHistoryGen++;me=await api('/api/profiles/select',{profile_id:Number(b.dataset.profile)});all.clear();fullCatalog=[];searchHistory=[];trendingSearches=[];clearFilterInputs();query='';genre='';$('search').value='';heroPaused=false;setProfiles();getSearchHistory();if(oldId!==me.active_profile)notice('Switched to '+active().name+' profile.');await refresh();}catch(err){handleError(err);}})();}
});
$('notificationButton').addEventListener('click',wireNotifications);$('activityReadAll').addEventListener('click',()=>changeActivity('/api/activity/read-all'));$('activityClear').addEventListener('click',()=>{if(me)askConfirm('activity','Clear activity for this profile?','This clears only Activity Centre entries; saved titles and viewing progress remain.');});$('loadMore').addEventListener('click',loadMoreSections);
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

let confirmMode='',pendingRemove=null,pendingBackup=null;
function closeSettings(){if($('settingsDialog').open)$('settingsDialog').close();}
$('openSettings').addEventListener('click',()=>{setMenu(false);$('settingsAlias').textContent='Current fictional profile: '+active().name;$('reduceAnimations').checked=!!active().reduce_motion;$('uiLanguage').value=active().ui_language||'en';$('tvMode').checked=!!active().tv_mode;$('hoverPreviews').checked=active().hover_preview!==false;$('settingsDialog').showModal();});
$('settingsClose').addEventListener('click',closeSettings);
function backupStatus(text){$('backupStatus').textContent=text;}
async function downloadBackup(path,name){try{const data=await api(path);const url=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}));const anchor=document.createElement('a');anchor.href=url;anchor.download=name;anchor.click();setTimeout(()=>URL.revokeObjectURL(url),1000);backupStatus('Backup downloaded.');}catch(err){backupStatus(err.message);}}
$('exportWorkspace').addEventListener('click',()=>downloadBackup('/api/workspace/export','netflix-clone-workspace.json'));
$('exportProfile').addEventListener('click',()=>downloadBackup('/api/profile/export','netflix-clone-profile.json'));
$('importWorkspace').addEventListener('change',async ev=>{const file=ev.target.files?.[0];if(!file)return;try{if(file.size>256*1024)throw Error('Workspace backup must be 256 KiB or smaller.');const json=await file.text();const validated=await api('/api/workspace/import/validate',{json});pendingBackup=json;askConfirm('import','Replace this browser workspace?',`Validated backup has ${validated.profile_count} profiles and ${validated.event_count} activity records. Import replaces the current workspace.`);}catch(err){pendingBackup=null;backupStatus(err.message);}finally{ev.target.value='';}});

$('settingsEdit').addEventListener('click',()=>{closeSettings();managingProfiles=true;openProfileEdit(active().id);});
async function saveDiscoveryPrefs(){try{me=await api('/api/discovery/settings',{profile_id:me.active_profile,ui_language:$('uiLanguage').value,tv_mode:$('tvMode').checked,hover_preview:$('hoverPreviews').checked});setProfiles();if(active().hover_preview===false||reduced())hoverController?.stop();refresh();}catch(err){handleError(err);}}
for(const id of ['uiLanguage','tvMode','hoverPreviews'])$(id).addEventListener('change',saveDiscoveryPrefs);
$('reduceAnimations').addEventListener('change',async()=>{try{me=await api('/api/settings',{profile_id:me.active_profile,reduce_motion:$('reduceAnimations').checked});setProfiles();}catch(err){handleError(err);}});
function askConfirm(mode,title,text){confirmMode=mode;closeSettings();setMenu(false);$('confirmTitle').textContent=title;$('confirmText').textContent=text;$('confirmDialog').showModal();}
$('clearHistory').addEventListener('click',()=>askConfirm('history','Clear watch history?','This removes only playback progress for the active fictional profile; saved titles remain.'));
$('logout').addEventListener('click',()=>askConfirm('reset','Reset demo workspace?','This clears all fictional profiles, watchlists, preferences and playback activity stored in this browser.'));
$('confirmCancel').addEventListener('click',()=>{confirmMode='';pendingBackup=null;$('confirmDialog').close();});
$('confirmDialog').addEventListener('cancel',()=>{confirmMode='';pendingBackup=null;pendingRemove=null;});
$('confirmApply').addEventListener('click',async()=>{const m=confirmMode;confirmMode='';$('confirmDialog').close();try{await closePlayer();if(m==='import'&&pendingBackup){const json=pendingBackup;pendingBackup=null;me=await api('/api/workspace/import',{json,confirm:true});all.clear();fullCatalog=[];searchHistory=[];setProfiles();await getSearchHistory();selectMode('browse');notice('Workspace imported.');}else if(m==='activity'){await changeActivity('/api/activity/clear',{confirm:true});}else if(m==='remove'&&pendingRemove){const id=pendingRemove;pendingRemove=null;await api('/api/progress/remove',{title_id:id,profile_id:me.active_profile});notice('Playback position cleared.');await refresh();if(currentDetail===id)await openDetail(id);}else if(m==='history'){await api('/api/history/clear',{profile_id:me.active_profile});notice('Current profile watch history cleared.');await refresh();}else if(m==='reset'){await api('/api/logout',{});signedOut();loginError('Browser demo reset. Open a new fictional workspace.');}}catch(err){handleError(err);}});

$('filterToggle').addEventListener('click',()=>{const box=$('advancedFilters');box.hidden=!box.hidden;$('filterToggle').setAttribute('aria-expanded',String(!box.hidden));});
for(const id of Object.keys(filterFields))$(id).addEventListener('change',()=>{mode='browse';genre='';sectionCount=4;document.querySelectorAll('.nav').forEach(b=>b.classList.toggle('active',b.dataset.mode==='browse'));refresh();});
$('clearFilters').addEventListener('click',()=>{clearFilterInputs();query='';genre='';mode='browse';$('search').value='';closeSuggestions();clearTimeout(searchTimer);sectionCount=4;refresh();});
$('search').addEventListener('focus',()=>{showSuggestions();});
$('search').addEventListener('keydown',ev=>{if(ev.key==='Enter'){ev.preventDefault();commitSearch($('search').value);}if(ev.key==='Escape')closeSuggestions();if(ev.key==='ArrowDown'&&!$('searchSuggestions').hidden){const first=$('searchSuggestions').querySelector('button');if(first?.focus){ev.preventDefault();first.focus();}}});
$('searchSuggestions').addEventListener('keydown',ev=>{const nodes=[...$('searchSuggestions').querySelectorAll('button')];const index=nodes.indexOf(ev.target);if(ev.key==='ArrowDown'||ev.key==='ArrowUp'){ev.preventDefault();const next=index+(ev.key==='ArrowDown'?1:-1);if(next<0)$('search').focus();else nodes[Math.min(next,nodes.length-1)]?.focus();}if(ev.key==='Escape'){closeSuggestions();$('search').focus();}});
document.addEventListener('pointerdown',ev=>{if(!ev.target.closest?.('.search-wrap'))closeSuggestions();if(!ev.target.closest?.('.notification-wrap')){$('notificationPanel').hidden=true;$('notificationButton').setAttribute('aria-expanded','false');}if(!ev.target.closest?.('.profile-wrap'))setMenu(false);});document.addEventListener('keydown',ev=>{if(ev.key==='Escape'){closeSuggestions();$('notificationPanel').hidden=true;$('notificationButton').setAttribute('aria-expanded','false');setMenu(false);}});
if(typeof window.addEventListener==='function'){
 hoverController=Discovery.setupHover({asset,canPreview:()=>!!me&&!reduced()&&active()?.hover_preview!==false&&!$('playerDialog').open&&!$('detailDialog').open,getTitle:id=>all.get(id)});
 document.addEventListener('visibilitychange',()=>{if(document.hidden){stopHero();hoverController?.stop();}else scheduleHero();});
 $('hero').addEventListener('pointerenter',()=>{heroHover=true;stopHero();});$('hero').addEventListener('pointerleave',()=>{heroHover=false;scheduleHero();});
 document.addEventListener('keydown',ev=>{if(!active()?.tv_mode||!['ArrowLeft','ArrowRight','ArrowUp','ArrowDown'].includes(ev.key)||/^(INPUT|SELECT|TEXTAREA|VIDEO)$/.test(ev.target.tagName))return;const dialog=document.querySelector('dialog[open]');const area=dialog||$('appScreen'),nodes=[...area.querySelectorAll('button:not([disabled]),a[href]')].filter(n=>n.getClientRects().length&&getComputedStyle(n).visibility!=='hidden');const target=Discovery.spatialTarget(nodes,document.activeElement,ev.key);if(target){ev.preventDefault();target.focus();target.scrollIntoView({block:'nearest',inline:'nearest',behavior:reduced()?'auto':'smooth'});}});
}
$('search').addEventListener('input',()=>{query=$('search').value.trim();mode='browse';sectionCount=4;suggestionMatches=[];showSuggestions();document.querySelectorAll('.nav').forEach(b=>b.classList.toggle('active',b.dataset.mode==='browse'));clearTimeout(searchTimer);searchTimer=setTimeout(refresh,70);});
$('login').addEventListener('submit',async ev=>{
 ev.preventDefault();loginError('');const btn=$('login').querySelector('button');btn.disabled=true;btn.textContent='Opening browser workspace…';
 try{me=await api('/api/login',{});showApp(true);}
 catch(err){loginError(err.message);}finally{btn.disabled=false;btn.textContent='Enter screening room →';}
});
function showApp(firstLogin=false){getSearchHistory();$('loginScreen').hidden=true;$('appScreen').hidden=false;setProfiles();setMenu(false);notice('');selectMode('browse');if(firstLogin)playIntro();}
(async()=>{try{me=await api('/api/me');showApp();}catch(err){if(err.status!==401)loginError('Browser demo unavailable. Check local storage and refresh.');}})();
})();
