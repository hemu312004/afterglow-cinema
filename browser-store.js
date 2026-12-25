/* Browser-only data adapter. No network API, credentials, cookies or server claims. */
(function(global){
'use strict';
const aliases=['Alex','Riley','Guest','Avery','Sky','Nova','Quinn','River','Morgan','Jordan','Sam','Junior'].sort();
const colors=['violet','cyan','amber','red','blue','green','rainbow'].sort();
const KEY='afterglow-browser-v23';
const LEGACY_KEYS=['afterglow-discovery-advanced-v1','afterglow-browser-v21'];
const Discovery=typeof module==='object'&&module.exports?require('./discovery.js'):global.AfterglowDiscovery;
function error(status,code,message){const e=new Error(message);e.status=status;e.code=code;throw e;}
function create(storage,load){
 let dataPromise;
 const data=()=>dataPromise??=Promise.all([load('catalog.json'),load('references.json')]);
 const fresh=()=>({version:1,active_profile:1,profiles:[['Alex','blue'],['Riley','amber'],['Guest','red'],['Junior','rainbow']].map(([name,color],i)=>({id:i+1,name,color,reduce_motion:false})),activity:{}});
 const read=()=>{try{let raw=storage.getItem(KEY),legacy=null;if(!raw){for(const k of LEGACY_KEYS){raw=storage.getItem(k);if(raw){legacy=k;break;}}}if(!raw)return null;const s=JSON.parse(raw);if(s.version!==1||!Array.isArray(s.profiles)||s.profiles.length<1||s.profiles.length>5||!s.activity||typeof s.activity!=='object'||!s.profiles.every(p=>Number.isInteger(p.id)&&aliases.includes(p.name)&&colors.includes(p.color))||!s.profiles.some(p=>p.id===s.active_profile))throw new Error();if(legacy)storage.setItem(KEY,JSON.stringify(s));return s;}catch{error(400,'storage','Browser workspace could not be read; clear this site’s stored demo data.');}};
 const write=s=>{try{storage.setItem(KEY,JSON.stringify(s));}catch{error(400,'storage','Browser storage unavailable. Enable local storage for this demo.');}};
 const me=s=>({username:'browser-demo',profiles:s.profiles,active_profile:s.active_profile,demo:true,alias_options:aliases,avatar_colors:colors,max_profiles:5});
 const activity=s=>{const a=s.activity[s.active_profile]??={saved:{},progress:{},likes:{}};a.likes??={};a.events??=[];a.hidden??={};a.searches??=[];return a;};
 function getTitle(titles,id){const t=titles.find(t=>t.id===id);if(!t)error(404,'title','Title not found.');return t;}
 function show(s,t){const a=activity(s);return {...t,recently_added:Number.isFinite(t.added_at)&&t.added_at>=Math.floor(Date.now()/1000)-7*86400,in_watchlist:!!a.saved[t.id],liked:!!a.likes[t.id],recommendation_hidden:!!a.hidden[t.id],progress:a.progress[t.id]||null};}
 function validateProfile(name,color){if(!aliases.includes(name)||!colors.includes(color))error(422,'profile','Choose a fictional alias and available color.');}
 function active(s,body){if(body.profile_id!==s.active_profile)error(409,'profile_changed','Profile changed. Refresh before saving.');}
 async function request(path,body){
 const url=new URL(path,'https://browser.invalid'),route=url.pathname;
 if(route==='/api/login'){const s=fresh();write(s);return me(s);}
 if(route==='/api/logout'){try{storage.removeItem(KEY);for(const key of LEGACY_KEYS)storage.removeItem(key);}catch{error(400,'storage','Could not reset local data.');}return {ok:true};}
 const [titles,refs]=await data();
 const s=read();if(!s)error(401,'login_required','Open a browser demo workspace first.');
 if(route==='/api/me')return me(s);
 if(route==='/api/discovery/settings'){
 active(s,body);if(!['en','ja','hi','te'].includes(body.ui_language)||typeof body.tv_mode!=='boolean'||typeof body.hover_preview!=='boolean')error(422,'settings','Invalid discovery preference.');
 const p=s.profiles.find(p=>p.id===s.active_profile);Object.assign(p,{ui_language:body.ui_language,tv_mode:body.tv_mode,hover_preview:body.hover_preview});write(s);return me(s);
 }
 if(route==='/api/settings'){
 active(s,body);if(typeof body.reduce_motion!=='boolean')error(422,'settings','Invalid motion preference.');s.profiles.find(p=>p.id===s.active_profile).reduce_motion=body.reduce_motion;write(s);return me(s);
 }
 if(route==='/api/history/clear'){
 active(s,body);const a=activity(s);a.progress={};a.events=a.events.filter(x=>x.kind!=='progress');write(s);return {ok:true};
 }
 if(route==='/api/profiles/select'){if(!s.profiles.some(p=>p.id===body.profile_id))error(404,'profile','Profile not found.');s.active_profile=body.profile_id;write(s);return me(s);}
 if(route==='/api/profiles/create'||route==='/api/profiles/update'){
 validateProfile(body.name,body.color);const adding=route.endsWith('create'),p=adding?null:s.profiles.find(x=>x.id===body.profile_id);
 if(!adding&&!p)error(404,'profile','Profile not found.');
 if(s.profiles.some(x=>x.name===body.name&&x.id!==p?.id))error(409,'profile_name_taken','Alias already in use.');
 if(adding&&s.profiles.length>=5)error(409,'profile_limit','Five profiles is the maximum.');
 if(adding)s.profiles.push({id:Math.max(...s.profiles.map(x=>x.id))+1,name:body.name,color:body.color,reduce_motion:false});
 else Object.assign(p,{name:body.name,color:body.color});
 write(s);return me(s);
 }
 const a=activity(s),sorted=[...titles].sort((x,y)=>Number(y.featured)-Number(x.featured)||y.year-x.year||x.title.localeCompare(y.title));
 if(route==='/api/discover'){
 const ranks=Discovery.rank(titles,a);for(const key in ranks){if(Array.isArray(ranks[key]))ranks[key]=ranks[key].map(t=>show(s,t));}
 return ranks;
 }
 if(route==='/api/search/trending')return {searches:[]};
 if(route==='/api/search/history'){
 if(!body)return {searches:a.searches};
 active(s,body);const q=String(body.query||'').trim().slice(0,80);if(!q)error(422,'query','Enter a search.');
 a.searches=[q,...a.searches.filter(x=>x!==q)].slice(0,8);write(s);return {searches:a.searches};
 }
 if(route==='/api/search/history/clear'){active(s,body);a.searches=[];write(s);return {searches:[]};}
 if(route==='/api/recommendation/feedback'){active(s,body);const t=getTitle(titles,body.title_id);if(typeof body.enabled!=='boolean')error(422,'feedback','Invalid feedback.');if(body.enabled)a.hidden[t.id]=true;else delete a.hidden[t.id];write(s);return {ok:true};}
 if(route==='/api/progress/remove'){active(s,body);getTitle(titles,body.title_id);delete a.progress[body.title_id];a.events=a.events.filter(x=>!(x.kind==='progress'&&x.id===body.title_id));write(s);return {ok:true};}
 if(route==='/api/references')return {...refs,titles:refs.titles.map(t=>({...t,playable:false,playback:'unavailable in this demonstration'}))};
 if(route==='/api/catalog'){
 const f=Object.fromEntries(url.searchParams),counts={};for(const e of a.events)counts[e.id]=(counts[e.id]||0)+1;
 const filtered=Discovery.filter(sorted,f,counts);let offset=Math.max(0,Math.min(500,Number(f.offset)||0)),limit=Math.max(1,Math.min(100,Number(f.limit)||100));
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
 if(route.endsWith('like')){if(typeof body.enabled!=='boolean')error(422,'like','Invalid like status.');if(body.enabled)a.likes[t.id]=true;else delete a.likes[t.id];}
 else if(route.endsWith('watchlist')){if(typeof body.enabled!=='boolean')error(422,'watchlist','Invalid list status.');if(body.enabled)a.saved[t.id]=true;else delete a.saved[t.id];}
 else{const {position_ms,completed}=body;if(!Number.isInteger(position_ms)||position_ms<0||position_ms>t.duration*1000||typeof completed!=='boolean'||(completed&&position_ms<t.duration*1000-300))error(422,'progress','Invalid playback progress.');a.progress[t.id]={position_ms,completed,updated:Math.floor(Date.now()/1000)};}
 if((route.endsWith('like')&&body.enabled&&!wasLiked)||(route.endsWith('watchlist')&&body.enabled&&!wasSaved)||(route.endsWith('progress')&&((body.position_ms>0&&!old?.position_ms)||(body.completed&&!old?.completed)))){a.events.push({id:t.id,at:Math.floor(Date.now()/1000),kind:route.split('/').pop()});a.events=a.events.slice(-256);}
 write(s);return show(s,t);
 }
 error(404,'route','Unknown browser demo action.');
 }
 return {request};
}
if(typeof module==='object'&&module.exports)module.exports={create};
else global.BrowserCinema=create(global.localStorage,async path=>{const r=await fetch('./'+path+'?v=audit24');if(!r.ok)error(400,'asset','Could not load bundled catalog.');return r.json();});
})(typeof window==='undefined'?globalThis:window);
