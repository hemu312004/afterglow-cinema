/* Browser-only data adapter. No network API, credentials, cookies or server claims. */
(function(global){
'use strict';
const aliases=['Alex','Riley','Guest','Avery','Sky','Nova','Quinn','River','Morgan','Jordan','Sam','Junior'].sort();
const colors=['violet','cyan','amber','red','blue','green','rainbow'].sort();
const KEY='afterglow-browser-v23';
const LEGACY_KEYS=['afterglow-discovery-advanced-v1','afterglow-browser-v21'];
const Discovery=typeof module==='object'&&module.exports?require('./discovery.js'):global.AfterglowDiscovery;
function error(status,code,message){const e=new Error(message);e.status=status;e.code=code;throw e;}
const LIMITS={backup:256*1024,events:100,rankEvents:256,searches:8,searchStats:32,profiles:5};
const SCHEMA='netflix-clone-browser-workspace',PROFILE_SCHEMA='netflix-clone-browser-profile';
const NOTICE_KINDS=new Set(['saved','removed','liked','unliked','started','completed','profile_created','profile_updated','profile_selected']);
const PROFILE_KINDS=new Set(['profile_created','profile_updated','profile_selected']);
const langs=['en','ja','hi','te','es','ko','fr','de'];
const blockedKeys=new Set(['__proto__','constructor','prototype']);
const now=()=>Math.floor(Date.now()/1000);
const own=(o,k)=>Object.prototype.hasOwnProperty.call(o,k);
const isobj=o=>o!==null&&typeof o==='object'&&!Array.isArray(o);
function invalid(message='Invalid or unsupported workspace backup.'){error(422,'backup_validation',message);}
function size(text){return typeof TextEncoder!=='undefined'?new TextEncoder().encode(text).length:Buffer.byteLength(text,'utf8');}
// JSON.parse alone silently accepts duplicate keys. Scan syntax/depth first and
// reject prototype keys, ambiguous object members and excessive structure.
function strictParse(text){
 if(typeof text!=='string'||size(text)>LIMITS.backup)invalid('Backup exceeds 256 KiB or is not text.');
 let i=0,count=0;
 const ws=()=>{while(i<text.length&&/[ \t\n\r]/.test(text[i]))i++;};
 function string(){const start=i++;while(i<text.length){const c=text[i++];if(c==='"')return JSON.parse(text.slice(start,i));if(c==='\\'){if(i>=text.length)break;i++;}else if(c.charCodeAt(0)<32)throw Error();}throw Error();}
 function value(depth){
  if(++count>30000||depth>16)throw Error();ws();const c=text[i];
  if(c==='"'){string();return;}
  if(c==='{'){i++;ws();const seen=new Set();if(text[i]==='}'){i++;return;}while(i<text.length){ws();if(text[i]!=='"')throw Error();const key=string();if(seen.has(key)||blockedKeys.has(key))throw Error();seen.add(key);ws();if(text[i++]!==':')throw Error();value(depth+1);ws();if(text[i]==='}'){i++;return;}if(text[i++]!==',')throw Error();}throw Error();}
  if(c==='['){i++;ws();if(text[i]===']'){i++;return;}while(i<text.length){value(depth+1);ws();if(text[i]===']'){i++;return;}if(text[i++]!==',')throw Error();}throw Error();}
  const m=text.slice(i).match(/^(?:true|false|null|-?(?:0|[1-9]\d*)(?:\.\d+)?(?:[eE][+-]?\d+)?)/);if(!m)throw Error();i+=m[0].length;
 }
 try{value(0);ws();if(i!==text.length)throw Error();return JSON.parse(text);}catch{invalid('Malformed, ambiguous or unsafe JSON backup.');}
}
function keys(o,required,optional=[]){if(!isobj(o)||!required.every(k=>own(o,k))||Object.keys(o).some(k=>!required.includes(k)&&!optional.includes(k)))invalid('Unsupported or missing data fields.');}
function int(v,min,max,msg='Invalid integer.'){if(!Number.isSafeInteger(v)||v<min||v>max)invalid(msg);return v;}
function bool(v){if(typeof v!=='boolean')invalid('Invalid boolean preference.');return v;}
function stamp(v){return int(v,0,now()+300,'Invalid activity timestamp.');}
function queryText(v){if(typeof v!=='string'||v.length<1||v.length>80||v!==v.trim()||/[\u0000-\u001f\u007f]/.test(v))invalid('Invalid search history.');return v;}
function emptyActivity(){return {saved:{},progress:{},likes:{},events:[],hidden:{},searches:[],search_stats:[],notices:[],next_notice_id:1,progress_marks:{}};}
function normalizeWorkspace(input,titles){
 keys(input,['version','active_profile','profiles','activity']);
 if(input.version!==1)invalid('Unsupported workspace version.');
 if(!Array.isArray(input.profiles)||input.profiles.length<1||input.profiles.length>LIMITS.profiles)invalid('Invalid profile count.');
 const known=new Map(titles.map(t=>[t.id,t])),ids=new Set(),names=new Set();
 const profiles=input.profiles.map(p=>{
  keys(p,['id','name','color'],['reduce_motion','ui_language','tv_mode','hover_preview']);
  const id=int(p.id,1,1e9,'Invalid profile ID.');
  if(ids.has(id)||names.has(p.name)||!aliases.includes(p.name)||!colors.includes(p.color))invalid('Duplicate or invalid profile.');
  ids.add(id);names.add(p.name);if(own(p,'ui_language')&&!langs.includes(p.ui_language))invalid('Invalid language preference.');
  return {id,name:p.name,color:p.color,reduce_motion:own(p,'reduce_motion')?bool(p.reduce_motion):false,ui_language:p.ui_language??'en',tv_mode:own(p,'tv_mode')?bool(p.tv_mode):false,hover_preview:own(p,'hover_preview')?bool(p.hover_preview):true};
 });
 if(!ids.has(input.active_profile)||!isobj(input.activity)||Object.keys(input.activity).some(k=>!ids.has(Number(k))||String(Number(k))!==k))invalid('Unknown active profile or activity owner.');
 const activity={};
 const title=id=>{if(typeof id!=='string'||!known.has(id))invalid('Unknown catalogue ID.');return known.get(id);};
 function flagMap(v){if(!isobj(v)||Object.keys(v).length>titles.length)invalid('Invalid saved data.');const out={};for(const [id,flag] of Object.entries(v)){title(id);if(flag!==true)invalid('Invalid title flag.');out[id]=true;}return out;}
 for(const p of profiles){
  const raw=own(input.activity,p.id)?input.activity[p.id]:{};keys(raw,[],['saved','progress','likes','events','hidden','searches','search_stats','notices','next_notice_id','progress_marks']);
  const a=emptyActivity();for(const f of ['saved','likes','hidden'])if(own(raw,f))a[f]=flagMap(raw[f]);
  if(own(raw,'progress')){
   if(!isobj(raw.progress)||Object.keys(raw.progress).length>titles.length)invalid('Invalid playback data.');
   for(const [id,v] of Object.entries(raw.progress)){const t=title(id);keys(v,['position_ms','completed','updated']);const duration=Math.min(8000,Math.round(Number(t.duration)*1000));const pos=int(v.position_ms,0,duration,'Progress outside preview duration.');const completed=bool(v.completed);if(completed&&pos<duration-300)invalid('Completion outside preview ending.');a.progress[id]={position_ms:pos,completed,updated:stamp(v.updated)};}
  }
  if(own(raw,'events')){
   if(!Array.isArray(raw.events)||raw.events.length>LIMITS.rankEvents)invalid('Invalid recommendation history.');
   a.events=raw.events.map(e=>{keys(e,['id','at','kind']);title(e.id);if(!['progress','watchlist','like'].includes(e.kind))invalid('Invalid recommendation event.');return {id:e.id,at:stamp(e.at),kind:e.kind};});
  }
  if(own(raw,'searches')){
   if(!Array.isArray(raw.searches)||raw.searches.length>LIMITS.searches)invalid('Invalid recent searches.');a.searches=raw.searches.map(queryText);if(new Set(a.searches).size!==a.searches.length)invalid('Duplicate search history.');
  }
  if(own(raw,'search_stats')){
   if(!Array.isArray(raw.search_stats)||raw.search_stats.length>LIMITS.searchStats)invalid('Invalid search activity.');const seen=new Set();
   a.search_stats=raw.search_stats.map(item=>{keys(item,['query','count','last_at']);const query=queryText(item.query);const normalized=query.normalize('NFKC').toLowerCase();if(seen.has(normalized))invalid('Duplicate search activity.');seen.add(normalized);return {query,count:int(item.count,1,10000),last_at:stamp(item.last_at)};});
  }
  if(own(raw,'notices')){
   if(!Array.isArray(raw.notices)||raw.notices.length>LIMITS.events)invalid('Invalid Activity Centre rows.');let last=0;
   a.notices=raw.notices.map(ev=>{keys(ev,['id','kind','at','read','title_id','profile_name']);const id=int(ev.id,1,1e9);if(id<=last||!NOTICE_KINDS.has(ev.kind))invalid('Invalid or duplicate activity event.');last=id;
    if(PROFILE_KINDS.has(ev.kind)){if(ev.title_id!==null||!aliases.includes(ev.profile_name))invalid('Invalid profile event.');}
    else{title(ev.title_id);if(ev.profile_name!==null)invalid('Invalid title event.');}
    return {id,kind:ev.kind,at:stamp(ev.at),read:bool(ev.read),title_id:ev.title_id,profile_name:ev.profile_name};});
   a.next_notice_id=int(raw.next_notice_id??last+1,last+1,1e9+1,'Invalid activity sequence.');
  }else if(own(raw,'next_notice_id'))a.next_notice_id=int(raw.next_notice_id,1,1e9+1);
  if(own(raw,'progress_marks')){
   if(!isobj(raw.progress_marks)||Object.keys(raw.progress_marks).length>titles.length)invalid('Invalid playback event flags.');
   for(const [id,v] of Object.entries(raw.progress_marks)){title(id);keys(v,['started','completed']);if(!own(a.progress,id)||(v.completed&&!v.started)||(a.progress[id].position_ms>0&&!v.started)||(a.progress[id].completed&&!v.completed))invalid('Invalid playback event flags.');a.progress_marks[id]={started:bool(v.started),completed:bool(v.completed)};}
  }
  // Migration backfills only dedup markers from real progress; never invents notices.
  for(const [id,v] of Object.entries(a.progress))if(!own(a.progress_marks,id))a.progress_marks[id]={started:v.position_ms>0||v.completed,completed:v.completed};
  activity[p.id]=a;
 }
 return {version:1,active_profile:input.active_profile,profiles,activity};
}
function parseWorkspaceBackup(raw,titles){const doc=strictParse(raw);keys(doc,['schema','version','exported_at','workspace']);if(doc.schema!==SCHEMA||doc.version!==1)invalid('Unsupported workspace backup version or type.');stamp(doc.exported_at);return normalizeWorkspace(doc.workspace,titles);}
function create(storage,load){
 let dataPromise;
 const data=()=>{if(dataPromise)return dataPromise;const p=Promise.all([Promise.resolve().then(()=>load('catalog.json')),Promise.resolve().then(()=>load('references.json'))]);dataPromise=p.then(result=>{if(!Array.isArray(result[0])||!isobj(result[1])||!Array.isArray(result[1].titles))error(400,'asset','Invalid bundled catalogue. Retry loading.');return result;}).catch(err=>{dataPromise=null;throw err;});return dataPromise;};
 const fresh=()=>({version:1,active_profile:1,profiles:[['Alex','blue'],['Riley','amber'],['Guest','red'],['Junior','rainbow']].map(([name,color],i)=>({id:i+1,name,color,reduce_motion:false,ui_language:'en',tv_mode:false,hover_preview:true})),activity:{}});
 const read=titles=>{try{let raw=storage.getItem(KEY),legacy=null;if(raw==null){for(const k of LEGACY_KEYS){raw=storage.getItem(k);if(raw!=null){legacy=k;break;}}}if(raw==null)return null;const s=normalizeWorkspace(strictParse(raw),titles);if(legacy)storage.setItem(KEY,JSON.stringify(s));return s;}catch{error(400,'storage','Browser workspace could not be read. Existing data was kept. Restore a valid backup or confirm a reset.');}};
 const write=s=>{try{const raw=JSON.stringify(s);if(size(raw)>LIMITS.backup)error(400,'storage','Workspace exceeds the local data limit.');storage.setItem(KEY,raw);}catch{error(400,'storage','Browser storage unavailable. Existing data was kept.');}};
 const me=s=>({username:'browser-demo',profiles:s.profiles,active_profile:s.active_profile,demo:true,alias_options:aliases,avatar_colors:colors,max_profiles:5});
 const activity=s=>s.activity[s.active_profile]??=emptyActivity();
 function log(a,kind,title_id=null,profile_name=null){
  if(a.next_notice_id>1e9)error(409,'activity_limit','Activity ID limit reached; export workspace and reset if needed.');
  a.notices.push({id:a.next_notice_id++,kind,at:now(),read:false,title_id,profile_name});a.notices=a.notices.slice(-LIMITS.events);
 }
 function inbox(a){const events=[...a.notices].reverse();return {events,unread:events.filter(x=>!x.read).length,total:events.length,limit:LIMITS.events};}
 function getTitle(titles,id){const t=titles.find(t=>t.id===id);if(!t)error(404,'title','Title not found.');return t;}
 function show(s,t){const a=activity(s);return {...t,recently_added:Number.isFinite(t.added_at)&&t.added_at>=now()-7*86400&&t.added_at<=now(),has_watched:!!a.progress_marks[t.id]?.started,in_watchlist:!!a.saved[t.id],liked:!!a.likes[t.id],recommendation_hidden:!!a.hidden[t.id],progress:a.progress[t.id]||null};}
 function validateProfile(name,color){if(!aliases.includes(name)||!colors.includes(color))error(422,'profile','Choose a fictional alias and available color.');}
 function active(s,body){if(!isobj(body)||body.profile_id!==s.active_profile)error(409,'profile_changed','Profile changed. Refresh before saving.');}
 async function request(path,body){
 const url=new URL(path,'https://browser.invalid'),route=url.pathname;
 
 if(route==='/api/logout'){try{storage.removeItem(KEY);for(const key of LEGACY_KEYS)storage.removeItem(key);}catch{error(400,'storage','Could not reset local data.');}return {ok:true};}
 const [titles,refs]=await data();
 if(route==='/api/workspace/import/validate'||route==='/api/workspace/import'){
  const importing=route.endsWith('/import');if(!isobj(body)||Object.keys(body).some(k=>!['json','confirm'].includes(k))||!own(body,'json')||(importing&&body.confirm!==true))error(422,'backup_confirmation','A valid backup and explicit confirmation are required.');
  const replacement=parseWorkspaceBackup(body.json,titles);
  if(!importing)return {ok:true,profile_count:replacement.profiles.length,active_profile:replacement.active_profile,event_count:Object.values(replacement.activity).reduce((sum,a)=>sum+a.notices.length,0)};
  write(replacement);return me(replacement);
 }
 if(route==='/api/login'){
  const existing=read(titles);if(existing)return me(existing);const s=normalizeWorkspace(fresh(),titles);write(s);return me(s);
 }
 const s=read(titles);if(!s)error(401,'login_required','Open a browser demo workspace first.');
 if(route==='/api/me')return me(s);
 if(route==='/api/workspace/export')return {schema:SCHEMA,version:1,exported_at:now(),workspace:s};
 if(route==='/api/profile/export')return {schema:PROFILE_SCHEMA,version:1,exported_at:now(),profile:s.profiles.find(p=>p.id===s.active_profile),activity:activity(s)};
 if(route==='/api/activity')return inbox(activity(s));
 if(route==='/api/activity/read'||route==='/api/activity/read-all'||route==='/api/activity/clear'){
  active(s,body);const a=activity(s);
  if(route.endsWith('/read')){const event=a.notices.find(e=>e.id===body.event_id);if(!event)error(404,'activity','Activity event not found.');event.read=true;}
  else if(route.endsWith('/read-all'))a.notices.forEach(e=>e.read=true);
  else{if(body.confirm!==true)error(422,'confirmation','Confirm clearing Activity Centre history.');a.notices=[];}
  write(s);return inbox(a);
 }
 if(route==='/api/discovery/settings'){
 active(s,body);if(!langs.includes(body.ui_language)||typeof body.tv_mode!=='boolean'||typeof body.hover_preview!=='boolean')error(422,'settings','Invalid discovery preference.');
 const p=s.profiles.find(p=>p.id===s.active_profile);Object.assign(p,{ui_language:body.ui_language,tv_mode:body.tv_mode,hover_preview:body.hover_preview});write(s);return me(s);
 }
 if(route==='/api/settings'){
 active(s,body);if(typeof body.reduce_motion!=='boolean')error(422,'settings','Invalid motion preference.');s.profiles.find(p=>p.id===s.active_profile).reduce_motion=body.reduce_motion;write(s);return me(s);
 }
 if(route==='/api/history/clear'){
 active(s,body);const a=activity(s);a.progress={};a.progress_marks={};a.events=a.events.filter(x=>x.kind!=='progress');a.notices=a.notices.filter(e=>e.kind!=='started'&&e.kind!=='completed');write(s);return {ok:true};
 }
 if(route==='/api/profiles/select'){const p=s.profiles.find(p=>p.id===body.profile_id);if(!p)error(404,'profile','Profile not found.');if(s.active_profile!==p.id){s.active_profile=p.id;log(activity(s),'profile_selected',null,p.name);write(s);}return me(s);}
 if(route==='/api/profiles/create'||route==='/api/profiles/update'){
 validateProfile(body.name,body.color);const adding=route.endsWith('create'),p=adding?null:s.profiles.find(x=>x.id===body.profile_id);
 if(!adding&&!p)error(404,'profile','Profile not found.');
 if(s.profiles.some(x=>x.name===body.name&&x.id!==p?.id))error(409,'profile_name_taken','Alias already in use.');
 if(adding&&s.profiles.length>=5)error(409,'profile_limit','Five profiles is the maximum.');
 if(adding){const id=Math.max(...s.profiles.map(x=>x.id))+1;if(id>1e9)error(409,'profile_limit','Profile ID limit reached.');s.profiles.push({id,name:body.name,color:body.color,reduce_motion:false,ui_language:'en',tv_mode:false,hover_preview:true});s.activity[id]=emptyActivity();log(activity(s),'profile_created',null,body.name);}
 else if(p.name!==body.name||p.color!==body.color){Object.assign(p,{name:body.name,color:body.color});log(activity(s),'profile_updated',null,body.name);}
 write(s);return me(s);
 }
 const a=activity(s),sorted=[...titles].sort((x,y)=>Number(y.featured)-Number(x.featured)||y.year-x.year||x.title.localeCompare(y.title));
 if(route==='/api/discover'){
 const ranks=Discovery.rank(titles,a);for(const key in ranks){if(Array.isArray(ranks[key]))ranks[key]=ranks[key].map(t=>show(s,t));}
 return ranks;
 }
 if(route==='/api/search/trending')return {searches:a.search_stats.filter(x=>x.count>=2&&x.last_at>=now()-7*86400).sort((x,y)=>y.count-x.count||y.last_at-x.last_at).slice(0,8).map(x=>x.query)};
 if(route==='/api/search/history'){
 if(!body)return {searches:a.searches};
 active(s,body);if(typeof body.query!=='string')error(422,'query','Enter a search.');const q=body.query.trim().slice(0,80);if(!q||/[\u0000-\u001f\u007f]/.test(q))error(422,'query','Enter a valid search.');
 a.searches=[q,...a.searches.filter(x=>x!==q)].slice(0,LIMITS.searches);const normalized=q.normalize('NFKC').toLowerCase();const prior=a.search_stats.find(x=>x.query.normalize('NFKC').toLowerCase()===normalized);
 a.search_stats=[{query:q,count:Math.min(10000,(prior&&prior.last_at>=now()-7*86400?prior.count:0)+1),last_at:now()},...a.search_stats.filter(x=>x!==prior)].slice(0,LIMITS.searchStats);write(s);return {searches:a.searches};
 }
 if(route==='/api/search/history/clear'){active(s,body);a.searches=[];a.search_stats=[];write(s);return {searches:[]};}
 if(route==='/api/recommendation/feedback'){active(s,body);const t=getTitle(titles,body.title_id);if(typeof body.enabled!=='boolean')error(422,'feedback','Invalid feedback.');if(body.enabled)a.hidden[t.id]=true;else delete a.hidden[t.id];write(s);return {ok:true};}
 if(route==='/api/progress/remove'){active(s,body);getTitle(titles,body.title_id);delete a.progress[body.title_id];delete a.progress_marks[body.title_id];a.events=a.events.filter(x=>!(x.kind==='progress'&&x.id===body.title_id));a.notices=a.notices.filter(e=>!(e.title_id===body.title_id&&(e.kind==='started'||e.kind==='completed')));write(s);return {ok:true};}
 if(route==='/api/references')return {...refs,titles:refs.titles.map(t=>({...t,playable:false,playback:'unavailable in this demonstration'}))};
 if(route==='/api/catalog'){
 const f=Object.fromEntries(url.searchParams),counts={};for(const e of a.events)counts[e.id]=(counts[e.id]||0)+1;
 let filtered=Discovery.filter(sorted,f,counts);
 if(f.batch==='photo')filtered=filtered.filter(t=>t.media_kind==='Silent photographic motion preview');
 const state=f.state;
 if(state==='saved')filtered=filtered.filter(t=>a.saved[t.id]);
 if(state==='liked')filtered=filtered.filter(t=>a.likes[t.id]);
 if(state==='watched')filtered=filtered.filter(t=>a.progress_marks[t.id]?.started||a.progress[t.id]?.position_ms>0);
 if(state==='unwatched')filtered=filtered.filter(t=>!a.progress_marks[t.id]?.started&&!(a.progress[t.id]?.position_ms>0));
 if(state==='recommended'){const ids=new Set(Discovery.rank(titles,a).top10.map(t=>t.id));filtered=filtered.filter(t=>ids.has(t.id));}
 if(state==='recent'||f.recent==='1')filtered=filtered.filter(t=>Number.isFinite(t.added_at)&&t.added_at>=now()-7*86400&&t.added_at<=now());
 let offset=Math.max(0,Math.min(500,Number(f.offset)||0)),limit=Math.max(1,Math.min(100,Number(f.limit)||100));
 return {genres:[...new Set(titles.map(t=>t.genre))].sort(),titles:filtered.slice(offset,offset+limit).map(t=>show(s,t)),total:filtered.length};
 }
 if(route.startsWith('/api/titles/'))return show(s,getTitle(titles,decodeURIComponent(route.slice(12))));
 if(route==='/api/library')return {watchlist:sorted.filter(t=>a.saved[t.id]).map(t=>show(s,t)),continue:sorted.filter(t=>a.progress[t.id]?.position_ms>0&&!a.progress[t.id]?.completed).map(t=>show(s,t)),completed:sorted.filter(t=>a.progress[t.id]?.completed).map(t=>show(s,t))};
 if(route==='/api/recommendations'){
 const scores={};for(const t of titles){const p=a.progress[t.id];scores[t.genre]=(scores[t.genre]||0)+(a.saved[t.id]?2:0)+(a.likes[t.id]?2:0)+(p?.position_ms>0?(p.completed?2:1):0);}
 const candidates=sorted.filter(t=>!a.progress[t.id]?.completed&&!a.hidden[t.id]),matching=candidates.filter(t=>scores[t.genre]>0).sort((x,y)=>scores[y.genre]-scores[x.genre]||y.year-x.year||x.title.localeCompare(y.title));
 const chosen=(matching.length?matching:candidates).slice(0,6);return {personalized:matching.length>0,reason:matching.length?'Based on genres in your actual saved and viewed demo studies.':'Editorial selection: no matching activity yet.',genres:[...new Set(matching.slice(0,6).map(t=>t.genre))].sort(),titles:chosen.map(t=>show(s,t))};
 }
 if(route==='/api/watchlist'||route==='/api/progress'||route==='/api/like'){
 active(s,body);const t=getTitle(titles,body.title_id);
 const wasLiked=!!a.likes[t.id],wasSaved=!!a.saved[t.id],old=a.progress[t.id];
 let rankEvent=false;
 if(route.endsWith('like')){if(typeof body.enabled!=='boolean')error(422,'like','Invalid like status.');if(body.enabled)a.likes[t.id]=true;else delete a.likes[t.id];if(body.enabled!==wasLiked){log(a,body.enabled?'liked':'unliked',t.id);rankEvent=body.enabled;}}
 else if(route.endsWith('watchlist')){if(typeof body.enabled!=='boolean')error(422,'watchlist','Invalid list status.');if(body.enabled)a.saved[t.id]=true;else delete a.saved[t.id];if(body.enabled!==wasSaved){log(a,body.enabled?'saved':'removed',t.id);rankEvent=body.enabled;}}
 else{const {position_ms,completed}=body,duration=Math.min(8000,Math.round(t.duration*1000));if(!Number.isInteger(position_ms)||position_ms<0||position_ms>duration||typeof completed!=='boolean'||(completed&&position_ms<duration-300))error(422,'progress','Invalid playback progress.');a.progress[t.id]={position_ms,completed,updated:now()};
 const marks=a.progress_marks[t.id]??={started:!!old?.position_ms||!!old?.completed,completed:!!old?.completed};
 if((position_ms>0||completed)&&!marks.started){log(a,'started',t.id);marks.started=true;rankEvent=true;}
 if(completed&&!marks.completed){log(a,'completed',t.id);marks.completed=true;rankEvent=true;}
 }
 if(rankEvent){a.events.push({id:t.id,at:now(),kind:route.split('/').pop()});a.events=a.events.slice(-LIMITS.rankEvents);}
 write(s);return show(s,t);
 }
 error(404,'route','Unknown browser demo action.');
 }
 return {request};
}
if(typeof module==='object'&&module.exports)module.exports={create};
else global.BrowserCinema=create(global.localStorage,async path=>{const r=await fetch('./'+path+'?v=final25');if(!r.ok)error(400,'asset','Could not load bundled catalog.');return r.json();});
})(typeof window==='undefined'?globalThis:window);
