const assert=require('node:assert/strict'),fs=require('node:fs'),{create}=require('./browser-store.js');
(async()=>{
 const old={version:1,active_profile:1,profiles:[{id:1,name:'Alex',color:'blue',reduce_motion:true}],activity:{1:{saved:{'mile-79':true},progress:{'mile-79':{position_ms:3400,completed:false,updated:1}}}}};
 const m=new Map([['afterglow-browser-v21',JSON.stringify(old)],['afterglow-private-visual-study-v1','PRIVATE-SENTINEL']]);
 const store={getItem:k=>m.get(k)||null,setItem:(k,v)=>m.set(k,v),removeItem:k=>m.delete(k)};
 const a=create(store,async p=>JSON.parse(fs.readFileSync(p,'utf8')));
 const me=await a.request('/api/me');assert.equal(me.profiles[0].name,'Alex');assert.equal(me.profiles[0].reduce_motion,true);
 assert.ok(m.has('afterglow-browser-v23'));const library=await a.request('/api/library');assert.equal(library.watchlist[0].id,'mile-79');assert.equal(library.continue[0].progress.position_ms,3400);
 await a.request('/api/logout',{});assert.ok(!m.has('afterglow-browser-v23')&&!m.has('afterglow-browser-v21'));assert.equal(m.get('afterglow-private-visual-study-v1'),'PRIVATE-SENTINEL');await assert.rejects(a.request('/api/me'),{status:401});
 console.log('PASS: prior public workspace migrated without data loss; explicit reset does not resurrect old state or clear private edition.');
})().catch(err=>{console.error(err);process.exitCode=1;});
