'use strict';
const assert=require('node:assert/strict'),test=require('node:test'),fs=require('node:fs'),{create}=require('./browser-store.js');
const KEY='afterglow-browser-v23',OLD='afterglow-browser-v21';
const catalog=JSON.parse(fs.readFileSync('catalog.json','utf8'));
const id=catalog[0].id,id2=catalog[1].id;
function fixture(initial={}){
 const map=new Map(Object.entries(initial));let fail=false;const storage={getItem:key=>map.has(key)?map.get(key):null,setItem(key,value){if(fail)throw Error('quota');map.set(key,value)},removeItem:key=>map.delete(key)};
 const load=async p=>JSON.parse(fs.readFileSync(p,'utf8'));return {map,storage,load,adapter:create(storage,load),reload:()=>create(storage,load),fail:flag=>{fail=flag}};
}
async function start(f){return f.adapter.request('/api/login',{});}
async function req(f,path,body){return f.adapter.request(path,body)}
const action=(profile_id,title_id,enabled)=>({profile_id,title_id,enabled});
const progress=(profile_id,title_id,position_ms,completed)=>({profile_id,title_id,position_ms,completed});
const kinds=b=>b.events.map(e=>e.kind);
test('persistent scoped activity actual changes, duplicate writes and read states',async()=>{
 const f=fixture();await start(f);
 await req(f,'/api/watchlist',action(1,id,true));await req(f,'/api/watchlist',action(1,id,true));
 await req(f,'/api/like',action(1,id,true));await req(f,'/api/like',action(1,id,true));
 await req(f,'/api/progress',progress(1,id,1000,false));await req(f,'/api/progress',progress(1,id,1500,false));
 await req(f,'/api/progress',progress(1,id,0,false));await req(f,'/api/progress',progress(1,id,800,false));
 await req(f,'/api/progress',progress(1,id,8000,true));await req(f,'/api/progress',progress(1,id,8000,true));
 await req(f,'/api/like',action(1,id,false));await req(f,'/api/watchlist',action(1,id,false));
 let a=await req(f,'/api/activity');assert.deepEqual(kinds(a),['removed','unliked','completed','started','liked','saved']);assert.equal(a.unread,6);
 assert.ok(a.events.every(e=>Number.isInteger(e.at)&&e.title_id===id&&e.read===false));
 await f.adapter.request('/api/activity/read',{profile_id:1,event_id:a.events[0].id});
 const refreshed=f.reload();a=await refreshed.request('/api/activity');assert.equal(a.unread,5);assert.equal(a.events[0].read,true);
 await refreshed.request('/api/activity/read-all',{profile_id:1});assert.equal((await refreshed.request('/api/activity')).unread,0);
 const state=await refreshed.request('/api/library');assert.equal(state.completed[0].id,id);
 await assert.rejects(refreshed.request('/api/activity/clear',{profile_id:1}),{status:422});
 await refreshed.request('/api/activity/clear',{profile_id:1,confirm:true});assert.deepEqual((await refreshed.request('/api/activity')).events,[]);
 assert.equal((await refreshed.request('/api/library')).completed[0].id,id);
});
test('profile activity, profile switch isolation, stale profile mutation denied',async()=>{
 const f=fixture();await start(f);
 await req(f,'/api/watchlist',action(1,id,true));let a=await req(f,'/api/activity');
 const savedId=a.events[0].id;
 await req(f,'/api/profiles/create',{name:'Nova',color:'green'});a=await req(f,'/api/activity');assert.equal(a.events[0].kind,'profile_created');assert.equal(a.events[0].profile_name,'Nova');
 await req(f,'/api/profiles/update',{profile_id:5,name:'Quinn',color:'cyan'});assert.equal((await req(f,'/api/activity')).events[0].kind,'profile_updated');
 await req(f,'/api/profiles/select',{profile_id:2});a=await req(f,'/api/activity');assert.deepEqual(kinds(a),['profile_selected']);
 await assert.rejects(req(f,'/api/activity/read',{profile_id:1,event_id:savedId}),{status:409});
 await assert.rejects(req(f,'/api/watchlist',action(1,id2,true)),{status:409});
 await req(f,'/api/like',action(2,id2,true));assert.equal((await req(f,'/api/activity')).events[0].title_id,id2);
 await req(f,'/api/profiles/select',{profile_id:1});a=await req(f,'/api/activity');assert.ok(!a.events.some(e=>e.title_id===id2));assert.ok(a.events.some(e=>e.title_id===id));
});
test('migration retains existing state without inventing events; bad state is untouched',async()=>{
 const old={version:1,active_profile:4,profiles:[{id:4,name:'Alex',color:'blue',reduce_motion:true,ui_language:'ja',hover_preview:false}],activity:{4:{saved:{[id]:true},likes:{[id]:true},progress:{[id]:{position_ms:3000,completed:false,updated:1}},searches:['demo'],events:[{id,at:1,kind:'progress'}]}}};
 const f=fixture({[OLD]:JSON.stringify(old),'private-sentinel':'keep'});
 const me=await req(f,'/api/me');assert.equal(me.active_profile,4);assert.equal(me.profiles[0].reduce_motion,true);assert.equal(me.profiles[0].ui_language,'ja');
 assert.equal((await req(f,'/api/activity')).events.length,0);assert.equal((await req(f,'/api/library')).continue[0].id,id);assert.ok(f.map.has(KEY));assert.equal(f.map.get('private-sentinel'),'keep');
 await req(f,'/api/progress',progress(4,id,4000,false));assert.equal((await req(f,'/api/activity')).events.length,0); // no duplicate started after upgrade
 const bad=fixture({[KEY]:'', [OLD]:JSON.stringify(old)});await assert.rejects(req(bad,'/api/me'),{status:400});assert.equal(bad.map.get(KEY),'');
 const corrupt=fixture({[KEY]:'not json'});await assert.rejects(req(corrupt,'/api/me'),{status:400});assert.equal(corrupt.map.get(KEY),'not json');
});
test('workspace and selected profile export; atomic confirmed import',async()=>{
 const f=fixture();await start(f);await req(f,'/api/watchlist',action(1,id,true));await req(f,'/api/discovery/settings',{profile_id:1,ui_language:'fr',tv_mode:true,hover_preview:false});
 const backup=await req(f,'/api/workspace/export');assert.equal(backup.schema,'netflix-clone-browser-workspace');assert.equal(backup.version,1);assert.ok(backup.workspace.activity[1].saved[id]);
 const profile=await req(f,'/api/profile/export');assert.equal(profile.schema,'netflix-clone-browser-profile');assert.equal(profile.profile.ui_language,'fr');assert.ok(profile.activity.saved[id]);assert.equal(profile.workspace,undefined);
 for(const key of ['password','cookie','credential','token','csrf'])assert.ok(!JSON.stringify(backup).includes('"'+key+'"'));
 const g=fixture();await start(g);await req(g,'/api/like',action(1,id2,true));const before=g.map.get(KEY),raw=JSON.stringify(backup);
 const validated=await req(g,'/api/workspace/import/validate',{json:raw});assert.equal(validated.profile_count,4);assert.equal(g.map.get(KEY),before);
 await assert.rejects(req(g,'/api/workspace/import',{json:raw,confirm:false}),{status:422});assert.equal(g.map.get(KEY),before);
 g.fail(true);await assert.rejects(req(g,'/api/workspace/import',{json:raw,confirm:true}),{status:400});assert.equal(g.map.get(KEY),before);g.fail(false);
 const me=await req(g,'/api/workspace/import',{json:raw,confirm:true});assert.equal(me.profiles[0].ui_language,'fr');assert.equal((await req(g,'/api/library')).watchlist[0].id,id);
 assert.deepEqual((await req(g,'/api/activity')).events,(await req(f,'/api/activity')).events);
 await req(g,'/api/login',{});assert.equal((await req(g,'/api/library')).watchlist[0].id,id); // login no accidental reset
});
test('reject malformed, unsafe, unsupported or invalid backups; preserve data',async()=>{
 const f=fixture();await start(f);const b=await req(f,'/api/workspace/export'),prior=f.map.get(KEY);
 const invalids=['not json','{"schema":"x","schema":"y"}','{"__proto__":{"polluted":true}}','x'.repeat(270000)];
 for(const change of [
  x=>x.version=2,x=>x.workspace.version=2,x=>x.workspace.active_profile=99,
  x=>x.workspace.profiles[0].name='Real Person',x=>x.workspace.profiles[0].color='bad',
  x=>x.workspace.profiles[0].ui_language='ru',x=>x.workspace.profiles[0].password='secret',
  x=>x.workspace.activity[1].saved['invalid-title']=true,x=>x.workspace.activity[1].likes[id]=false,
  x=>x.workspace.activity[99]={},x=>x.workspace.activity[1]=null,
  x=>x.workspace.activity[1].progress[id]={position_ms:8001,completed:false,updated:1},
  x=>x.workspace.activity[1].progress[id]={position_ms:100,completed:true,updated:1},
  x=>x.workspace.activity[1].progress[id]={position_ms:100,completed:false,updated:9999999999},
  x=>x.workspace.activity[1].notices=[{id:1,kind:'saved',at:1,read:false,title_id:'bad',profile_name:null}],
  x=>x.workspace.activity[1].events=[{id:'bad',at:1,kind:'progress'}],
  x=>x.workspace.activity[1].searches=['bad\u0001query'],x=>x.workspace.activity[1].notices=Array.from({length:101},(_,i)=>({id:i+1,kind:'liked',at:1,read:false,title_id:id,profile_name:null}))
 ]){const x=JSON.parse(JSON.stringify(b));change(x);invalids.push(JSON.stringify(x))}
 invalids.push(JSON.stringify(await req(f,'/api/profile/export')));
 for(const json of invalids){await assert.rejects(req(f,'/api/workspace/import',{json,confirm:true}),{status:422});assert.equal(f.map.get(KEY),prior)}
 const corrupt=fixture({[KEY]:'corrupt'});await req(corrupt,'/api/workspace/import',{json:JSON.stringify(b),confirm:true});assert.equal((await req(corrupt,'/api/me')).active_profile,1);
});
test('bounded activity and repeated genuine search counts, expanded locales, combined filters',async()=>{
 const f=fixture();await start(f);
 for(let i=0;i<110;i++)await req(f,'/api/watchlist',action(1,id,i%2===0));
 let a=await req(f,'/api/activity');assert.equal(a.total,100);assert.equal(a.events[0].id,110);assert.equal(a.events.at(-1).id,11);
 await req(f,'/api/search/history',{profile_id:1,query:'Mile'});assert.deepEqual((await req(f,'/api/search/trending')).searches,[]);
 await req(f,'/api/search/history',{profile_id:1,query:'mile'});assert.deepEqual((await req(f,'/api/search/trending')).searches,['mile']);
 await req(f,'/api/profiles/select',{profile_id:2});assert.deepEqual((await req(f,'/api/search/trending')).searches,[]);
 await req(f,'/api/profiles/select',{profile_id:1});await req(f,'/api/search/history/clear',{profile_id:1});assert.deepEqual((await req(f,'/api/search/trending')).searches,[]);
 for(const language of ['es','ko','fr','de']){const me=await req(f,'/api/discovery/settings',{profile_id:1,ui_language:language,tv_mode:true,hover_preview:false});assert.equal(me.profiles[0].ui_language,language)}
 const photo=catalog.find(t=>t.media_kind==='Silent photographic motion preview');assert.ok(photo);
 await req(f,'/api/watchlist',action(1,photo.id,true));const found=await req(f,'/api/catalog?batch=photo&state=saved&genre='+encodeURIComponent(photo.genre)+'&year='+photo.year+'&kind='+encodeURIComponent(photo.format));assert.ok(found.titles.some(t=>t.id===photo.id));assert.ok(found.titles.every(t=>t.media_kind==='Silent photographic motion preview'&&t.in_watchlist&&t.genre===photo.genre&&t.year===photo.year&&t.format===photo.format));
 assert.equal((await req(f,'/api/catalog')).titles.length,24);
});
test('failed catalog load is retryable, no mutation on failure',async()=>{
 const f=fixture();let calls=0;const a=create(f.storage,async path=>{calls++;if(calls===1)throw Error('first fetch failed');return f.load(path)});
 await assert.rejects(a.request('/api/login',{}));assert.ok(!f.map.has(KEY));await a.request('/api/login',{});assert.equal((await a.request('/api/catalog')).titles.length,24);
});

test('watch-history removal clears viewing markers/notices without removing likes or My List',async()=>{
 const f=fixture();await start(f);
 await req(f,'/api/watchlist',action(1,id,true));await req(f,'/api/like',action(1,id,true));
 await req(f,'/api/progress',progress(1,id,8000,true));await req(f,'/api/progress',progress(1,id2,1500,false));
 await req(f,'/api/progress/remove',{profile_id:1,title_id:id});
 let a=await req(f,'/api/activity');assert.ok(!a.events.some(e=>e.title_id===id&&['started','completed'].includes(e.kind)));assert.ok(a.events.some(e=>e.title_id===id&&e.kind==='saved'));assert.ok(a.events.some(e=>e.title_id===id2&&e.kind==='started'));
 await req(f,'/api/history/clear',{profile_id:1});a=await req(f,'/api/activity');assert.deepEqual(kinds(a),['liked','saved']);
 assert.equal((await req(f,'/api/library')).watchlist[0].id,id);assert.equal((await req(f,'/api/library')).continue.length,0);
});
