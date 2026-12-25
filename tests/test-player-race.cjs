"use strict";
const vm=require('node:vm'),fs=require('node:fs'),assert=require('node:assert/strict');
const path=process.argv[2],kind=process.argv[3];
const src=fs.readFileSync(path,'utf8'); const cut=src.slice(src.indexOf("const video=$('player');"),src.indexOf("$('closeDetail').addEventListener"));
function deferred(){let resolve,reject;const p=new Promise((a,b)=>{resolve=a;reject=b});return{p,resolve,reject}}
function create(){
 const requests=[],errors=[],played=[],elements=new Map();let source=null;
 class El{constructor(){this.open=false;this.duration=8;this.currentTime=0;this.ended=false;this.listeners={};this.textContent='';this.tagName='VIDEO';this.controls=true;}addEventListener(n,f){this.listeners[n]=f;}showModal(){this.open=true}close(){this.open=false}load(){}pause(){this.listeners.pause?.()}play(){played.push(this.src);this.listeners.play?.();return Promise.resolve()}removeAttribute(n){if(n==='src')this.src=null}}
 const $=id=>{if(!elements.has(id))elements.set(id,new El());return elements.get(id)};
 const api=async route=>{if(route.startsWith('/api/titles/')||route.startsWith('/api/stream/')){const d=deferred();requests.push({route,d});return d.p;}return {}};
 const window={AfterglowPlayer:{mount(){return{setContext(){}}}},AfterglowStreaming:{mount(){return{isSwitching:()=>false,reset(){},configure(){}}}}};
 const ctx={window,$,api,asset:x=>x,hoverController:null,me:{active_profile:1},all:new Map(),playing:null,lastSaved:-1,playerDone:false,closingPlayer:false,saveChain:Promise.resolve(),refresh:async()=>{},handleError:e=>errors.push(e.message),notice:()=>{},active:()=>({autoplay_next:false}),performance:{now:()=>0},console,playRequest:0};
 vm.runInNewContext(cut+'\nglobalThis.qaPlay=play;globalThis.qaClose=closePlayer;globalThis.qaPlaying=()=>playing;',ctx);
 return{ctx,requests,errors,played,$,title:id=>({id,title:id,duration:8,clip:'clips/'+id+'.mp4',playable:true,available:true})};
}
const tick=()=>new Promise(r=>setImmediate(r));
(async()=>{
 let x=create();
 const first=x.ctx.qaPlay('first');await tick();
 const second=x.ctx.qaPlay('second');await tick();
 // Newest selection resolves first; older slow request must not overwrite it.
 x.requests.find(v=>v.route==='/api/titles/second').d.resolve(x.title('second'));await tick();
 if(kind==='master'){x.requests.find(v=>v.route==='/api/stream/second').d.resolve(null);await tick();}
 x.requests.find(v=>v.route==='/api/titles/first').d.resolve(x.title('first'));await tick();
 if(kind==='master'){x.requests.find(v=>v.route==='/api/stream/first')?.d.resolve(null);await tick();}
 await Promise.all([first,second]);const winner=x.ctx.qaPlaying()?.id;
 console.log('Rapid open winner:',winner);
 if(kind==='master'){
  let y=create();const action=y.ctx.qaPlay('clip');await tick();y.requests.find(v=>v.route==='/api/titles/clip').d.resolve(y.title('clip'));await tick();
  assert(y.$('playerDialog').open,'player dialog open while stream grant delayed');
  await y.ctx.qaClose();y.requests.find(v=>v.route==='/api/stream/clip').d.resolve({master:'clip/master.m3u8',variants:[]});await action;
  console.log('Close during delayed grant errors:',JSON.stringify(y.errors));
  assert.equal(y.errors.length,0,'close while requesting grant must not emit stale player error');
 }
 assert.equal(winner,'second','newest selection must win over slower stale request');
 let z=create();const waiting=z.ctx.qaPlay('late');await tick();
 await z.ctx.qaClose();z.requests.find(v=>v.route==='/api/titles/late').d.resolve(z.title('late'));await tick();
 if(kind==='master'){z.requests.find(v=>v.route==='/api/stream/late')?.d.resolve(null);await tick();}
 await waiting;
 assert.equal(z.ctx.qaPlaying(),null,'cancel before title response must not open stale playback');
 assert.equal(z.$('playerDialog').open,false);
 console.log('Pending title cancellation: pass');
})().catch(e=>{console.error(e.message);process.exitCode=1})
