(function(root){
"use strict";
const MAX_OFFLINE=20*1024*1024;
const cachePrefix="afterglow-authorized-sample-v1:";
const safeURL=(path,base)=>{const url=new URL(path,base||location.href);if(url.origin!==location.origin||!["http:","https:"].includes(url.protocol))throw Error("Only same-origin media is allowed.");return url.href};
const cacheName=profile=>{if(!/^[A-Za-z0-9_.-]{1,80}$/.test(String(profile)))throw Error("A valid demo profile ID is required.");return cachePrefix+profile};
const secs=v=>Number.isFinite(v)?v.toFixed(1):"—";
function mount(video,options={}){
 const wrapper=video.closest(".ag-player");if(!wrapper)throw Error("Mount advanced streaming after AfterglowPlayer.");
 let title=null,profile=null,baseURL="",hls=null,blob=null,mode="",switching=false,activeToken=0,contextToken=0,activeQuality="auto",disposed=false,downloadController=null,seekResume=null,playResume=false,switchTimer=null;
 const node=(tag,cls,t)=>{const n=document.createElement(tag);if(cls)n.className=cls;if(t!==undefined)n.textContent=t;return n};
 const bar=node("section","ag-stream-addons");
 const qualityLabel=node("label","ag-label","Quality"),quality=node("select","ag-select");quality.setAttribute("aria-label","Video quality");qualityLabel.append(quality);
 const theater=node("button","ag-button","Theatre");theater.type="button";theater.setAttribute("aria-pressed","false");
 const diagnosticsButton=node("button","ag-button","Playback info");diagnosticsButton.type="button";diagnosticsButton.setAttribute("aria-expanded","false");
 const download=node("button","ag-button","Save sample offline"),playOffline=node("button","ag-button","Play saved sample"),remove=node("button","ag-button","Delete saved sample");
 for(const b of [download,playOffline,remove])b.type="button";
 const status=node("span","ag-stream-status");status.setAttribute("role","status");status.setAttribute("aria-live","polite");
 const info=node("div","ag-stream-diagnostics");info.hidden=true;
 const actions=node("div","ag-stream-actions");actions.append(qualityLabel,theater,diagnosticsButton,download,playOffline,remove);bar.append(actions,status,info);wrapper.append(bar);
 const on=(type,fn)=>video.addEventListener(type,fn);
 const signal=msg=>{status.textContent=msg};
 function cleanupTransport(){if(hls){hls.destroy();hls=null;}if(blob){URL.revokeObjectURL(blob);blob=null;}}
 function variant(height){return title?.variants?.find(x=>x.height===Number(height));}
 const lastVariant=()=>title?.variants?.[title.variants.length-1];
 function metrics(){
   let buffered=0;
   for(let i=0;i<video.buffered.length;i++)if(video.currentTime>=video.buffered.start(i)&&video.currentTime<=video.buffered.end(i)){buffered=video.buffered.end(i)-video.currentTime;break;}
   const v=video.getVideoPlaybackQuality?.();const level=hls&&hls.currentLevel>=0?hls.levels[hls.currentLevel]:null;
   const details=[["Transport",mode||"—"],["Resolution",video.videoWidth?video.videoWidth+"×"+video.videoHeight:"—"],["Position",secs(video.currentTime)+" / "+secs(video.duration)+"s"],["Buffered ahead",secs(buffered)+"s"],["Playback",video.paused?"Paused":video.readyState<3?"Buffering":"Playing"],["Dropped frames",v?String(v.droppedVideoFrames):"Unavailable"],["HLS estimate",hls&&Number.isFinite(hls.bandwidthEstimate)?Math.round(hls.bandwidthEstimate/1000)+" kbps":"Unavailable"],["Active rendition",level?.height?level.height+"p":video.videoHeight?(title?.variants?.find(v=>Math.abs(v.height-video.videoHeight)<=2)?.height||video.videoHeight)+"p":"—"]];
   info.replaceChildren();for(const [label,value] of details){const d=node("div","ag-metric");d.append(node("small",null,label),node("strong",null,value));info.append(d);}
 }
 function beginSwitch(position,autoplay){
   activeToken++;if(switchTimer!==null)clearTimeout(switchTimer);switching=true;quality.disabled=true;seekResume=Math.max(0,Number(position)||0);playResume=!!autoplay;
   if(options.onSwitching)options.onSwitching(true);
   video.pause();cleanupTransport();signal("Loading selected rendition…");const token=activeToken;switchTimer=setTimeout(()=>{if(token!==activeToken||!switching)return;if(mode.includes("HLS")&&lastVariant()){activeQuality=String(lastVariant().height);quality.value=activeQuality;mp4(lastVariant(),seekResume,playResume);}else{switching=false;quality.disabled=false;if(options.onSwitching)options.onSwitching(false);signal("Media is taking too long. Choose another quality or reopen the clip.");}},15000);return activeToken;
 }
 function finish(){
   if(!switching||!Number.isFinite(video.duration)||video.duration<=0)return;
   const token=activeToken,target=Math.min(seekResume||0,Math.max(0,video.duration-.08));
   // Keep switching true through all host metadata listeners, then release.
   if(Math.abs(video.currentTime-target)>.025)video.currentTime=target;
   queueMicrotask(()=>{if(token!==activeToken||disposed)return;switching=false;quality.disabled=false;if(switchTimer!==null)clearTimeout(switchTimer);switchTimer=null;seekResume=null;if(options.onSwitching)options.onSwitching(false);signal(mode+" · ready");if(playResume)video.play().catch(()=>signal("Press play to resume."));metrics();});
 }
 on("loadedmetadata",finish);on("error",()=>{if(mode==="Native adaptive HLS"&&lastVariant()){const p=seekResume!==null?seekResume:video.currentTime,was=seekResume!==null?playResume:!video.paused;activeQuality=String(lastVariant().height);quality.value=activeQuality;mp4(lastVariant(),p,was);return;}if(switching){switching=false;quality.disabled=false;if(switchTimer!==null)clearTimeout(switchTimer);if(options.onSwitching)options.onSwitching(false)}signal("Media could not load. Select another available quality.");});
 on("waiting",()=>signal(mode+" · buffering…"));on("playing",()=>{signal(mode+" · playing");metrics()});on("canplay",()=>{if(!switching)signal(mode+" · ready")});on("timeupdate",()=>{if(!info.hidden)metrics()});on("progress",()=>{if(!info.hidden)metrics()});
 function mp4(v,position,autoplay){if(!v)return;beginSwitch(position,autoplay);mode=v.height+"p MP4";video.src=safeURL(v.mp4,baseURL);video.load();metrics()}
 function startAuto(position,autoplay){
   if(!title?.master)return mp4(lastVariant(),position,autoplay);
   const native=video.canPlayType("application/vnd.apple.mpegurl");
   const H=root.Hls;
   if(native){beginSwitch(position,autoplay);mode="Native adaptive HLS";video.src=safeURL(title.master,baseURL);video.load();return}
   if(H&&H.isSupported()){
      const token=beginSwitch(position,autoplay);mode="Adaptive HLS";
      const instance=new H({enableWorker:false,startLevel:-1,capLevelToPlayerSize:true});
      hls=instance;
      instance.on(H.Events.MEDIA_ATTACHED,()=>{if(token===activeToken)instance.loadSource(safeURL(title.master,baseURL))});
      instance.on(H.Events.LEVEL_SWITCHED,()=>{if(token===activeToken){metrics();if(!switching)signal("Adaptive HLS · "+(instance.levels[instance.currentLevel]?.height||"auto")+"p")}});
      instance.on(H.Events.ERROR,(_,data)=>{if(token!==activeToken||!data.fatal)return;const fallbackPosition=seekResume!==null?seekResume:video.currentTime, fallbackPlay=seekResume!==null?playResume:!video.paused;signal("HLS unavailable; using MP4.");activeQuality=String(lastVariant().height);quality.value=activeQuality;mp4(lastVariant(),fallbackPosition,fallbackPlay);});
      instance.attachMedia(video);return
   }
   activeQuality=String(lastVariant().height);quality.value=activeQuality;mp4(lastVariant(),position,autoplay);signal("Adaptive HLS unsupported; using MP4.");
 }
 function switchQuality(value){
   if(!title||switching||value===activeQuality)return;
   const pos=video.currentTime,autoplay=!video.paused&&!video.ended;activeQuality=value;
   if(value==="auto")startAuto(pos,autoplay);
   else if(variant(value))mp4(variant(value),pos,autoplay);
 }
 quality.addEventListener("change",()=>{try{switchQuality(quality.value)}catch(e){signal(e.message)}});
 theater.addEventListener("click",()=>{const next=theater.getAttribute("aria-pressed")!=="true";theater.setAttribute("aria-pressed",String(next));wrapper.classList.toggle("ag-theatre",next);wrapper.closest("dialog")?.classList.toggle("ag-theatre-dialog",next);theater.textContent=next?"Exit theatre":"Theatre"});
 diagnosticsButton.addEventListener("click",()=>{info.hidden=!info.hidden;diagnosticsButton.setAttribute("aria-expanded",String(!info.hidden));metrics()});
 function offlineAvailable(){return !!(title?.offlineSample===true&&profile&&root.caches&&root.isSecureContext&&lastVariant()&&/^[a-f0-9]{64}$/.test(title.source_sha256||""))}
 const selectedOffline=()=>title?.variants?.[0]; // small real offline rendition
 const offlineKey=()=>new URL("/__afterglow_offline_sample__/"+title.source_sha256+"/"+selectedOffline().height+"p",location.origin).href;
 async function offlineStatus(){
   const token=contextToken;download.hidden=playOffline.hidden=remove.hidden=!offlineAvailable();
   if(!offlineAvailable())return;
   try{const cache=await caches.open(cacheName(profile)),r=await cache.match(offlineKey());if(token!==contextToken)return;playOffline.hidden=remove.hidden=!r;download.hidden=!!r;}
   catch(e){download.hidden=playOffline.hidden=remove.hidden=true;signal("Offline storage unavailable.");}
 }
 download.addEventListener("click",async()=>{
   if(!offlineAvailable()||downloadController)return;
   const token=contextToken, name=cacheName(profile), path=safeURL(selectedOffline().mp4,baseURL), key=offlineKey(), expected=selectedOffline().mp4_bytes;
   if(!Number.isFinite(expected)||expected<=0||expected>MAX_OFFLINE){signal("Sample exceeds offline size limit.");return}
   downloadController=new AbortController();download.disabled=true;
   try{
     const response=await fetch(path,{credentials:"same-origin",signal:downloadController.signal});if(!response.ok||!/^video\//.test(response.headers.get("content-type")||""))throw Error("Video fetch failed");
     if(!response.body)throw Error("Streaming download unavailable");
     const reader=response.body.getReader(),chunks=[];let total=0;
     while(true){const chunk=await reader.read();if(chunk.done)break;total+=chunk.value.byteLength;if(total>MAX_OFFLINE){await reader.cancel();throw Error("Sample exceeds limit")}chunks.push(chunk.value);signal("Saving "+Math.min(100,Math.round(total/expected*100))+"% · "+Math.round(total/1024)+" KB");}
     if(contextToken!==token||total!==expected)throw Error("Download changed or incomplete");
     const cache=await caches.open(name);if(token!==contextToken)throw Error("Download cancelled");await cache.put(key,new Response(new Blob(chunks,{type:"video/mp4"}),{headers:{"Content-Type":"video/mp4"}}));if(token!==contextToken){await cache.delete(key);throw Error("Download cancelled")}if(token===contextToken){signal("Sample saved · "+Math.round(total/1024)+" KB");await offlineStatus()}
   }catch(e){if(token===contextToken)signal("Sample not saved: "+e.message)}
   finally{downloadController=null;download.disabled=false;}
 });
 playOffline.addEventListener("click",async()=>{
   if(!offlineAvailable())return;const token=contextToken;
   try{const r=await (await caches.open(cacheName(profile))).match(offlineKey());if(!r||token!==contextToken)throw Error("Saved sample unavailable");const data=await r.blob();if(token!==contextToken)return;const p=video.currentTime,wasPlaying=!video.paused&&!video.ended;beginSwitch(p,wasPlaying);blob=URL.createObjectURL(data);mode="Saved "+selectedOffline().height+"p MP4";activeQuality="offline";quality.value=String(selectedOffline().height);video.src=blob;video.load();}
   catch(e){signal(e.message)}
 });
 remove.addEventListener("click",async()=>{
   if(!offlineAvailable())return;
   await (await caches.open(cacheName(profile))).delete(offlineKey());signal("Saved sample deleted.");offlineStatus();
 });
 function configure({media,mediaBase,profileId,initialPosition=0,autoplay=false}){
   contextToken++;downloadController?.abort();activeToken++;cleanupTransport();title=media;profile=profileId;baseURL=new URL(mediaBase,location.href).href;
   quality.replaceChildren();if(media?.master){const o=node("option",null,"Auto (Adaptive HLS)");o.value="auto";quality.append(o)}
   for(const v of media?.variants||[]){const o=node("option",null,v.height+"p · MP4");o.value=String(v.height);quality.append(o)}
   qualityLabel.hidden=!title?.variants?.length;activeQuality=media?.master?"auto":String(lastVariant()?.height||"");quality.value=activeQuality;
   offlineStatus();if(title?.variants?.length){if(activeQuality==="auto")startAuto(initialPosition,autoplay);else mp4(lastVariant(),initialPosition,autoplay)}else signal("No alternate stream configured; native source available.");
 }
 async function clearProfile(profileId){if(String(profileId)===String(profile)){contextToken++;downloadController?.abort();profile=null;}if(root.caches)await caches.delete(cacheName(profileId));offlineStatus();}
 async function clearAll(){contextToken++;downloadController?.abort();switching=true;if(options.onSwitching)options.onSwitching(true);video.pause();video.removeAttribute("src");video.load();reset();if(root.caches)for(const name of await caches.keys())if(name.startsWith(cachePrefix))await caches.delete(name);offlineStatus();}
 function reset(){contextToken++;downloadController?.abort();activeToken++;if(switchTimer!==null)clearTimeout(switchTimer);switchTimer=null;cleanupTransport();title=null;profile=null;switching=false;quality.disabled=false;if(switchTimer!==null)clearTimeout(switchTimer);switchTimer=null;seekResume=null;if(options.onSwitching)options.onSwitching(false);signal("");qualityLabel.hidden=download.hidden=playOffline.hidden=remove.hidden=true;}
 return {configure,switchQuality,isSwitching:()=>switching,reset,clearProfile,clearAll};
}
root.AfterglowStreaming={mount,cacheName};
})(globalThis);
