(function(root){
"use strict";
const clamp=(v,min,max)=>Math.max(min,Math.min(max,v));
const formatTime=s=>{s=Math.max(0,Math.floor(Number(s)||0));const hrs=Math.floor(s/3600),min=Math.floor(s%3600/60),sec=s%60;return (hrs?hrs+":"+String(min).padStart(2,"0"):min)+":"+String(sec).padStart(2,"0")};
const validRange=(r,d)=>!!r&&Number.isFinite(r.start)&&Number.isFinite(r.end)&&r.start>=0&&r.end>r.start&&r.end<=d;
const episodeNeighbours=(episodes,id)=>{const list=Array.isArray(episodes)?episodes.filter(x=>x&&typeof x.id==="string"&&typeof x.title==="string"):[];const idx=list.findIndex(x=>x.id===id);return idx<0?{previous:null,next:null}:{previous:list[idx-1]||null,next:list[idx+1]||null}};
function mount(video,options={}){
 if(!video||video.tagName!=="VIDEO")throw new TypeError("A video element is required");
 if(video.closest(".ag-player"))throw new Error("Player already mounted");
 let context={},pending=false,destroyed=false,tracked=[],listeners=[],countdownTimer=null;
 const node=(tag,cls,text)=>{let n=document.createElement(tag);if(cls)n.className=cls;if(text!==undefined)n.textContent=text;return n};
 const wrapper=node("section","ag-player");wrapper.setAttribute("aria-label","NETFLIX CLONE playback controls");wrapper.tabIndex=0;
 const stage=node("div","ag-stage");video.parentNode.insertBefore(wrapper,video);wrapper.append(stage);stage.append(video);video.controls=false;
 const overlay=node("div","ag-overlay"),stamp=node("div","ag-kicker","NETFLIX CLONE / PREVIEW"),title=node("div","ag-title","Screening"),sub=node("div","ag-description","Silent visual study");
 overlay.append(stamp,title,sub);
 const countdown=node("div","ag-countdown");countdown.hidden=true;const countdownMessage=node("span","ag-countdown-message");const cancelNext=node("button","ag-button","Cancel");cancelNext.type="button";cancelNext.setAttribute("aria-label","Cancel next episode");countdown.append(countdownMessage,cancelNext);stage.append(countdown);
 const feedback=node("div","ag-feedback");feedback.setAttribute("role","status");feedback.setAttribute("aria-live","polite");
 const center=node("button","ag-center","▶");center.type="button";center.setAttribute("aria-label","Play");stage.append(overlay,center,feedback);
 const panel=node("div","ag-panel"),timeline=node("div","ag-timeline"),elapsed=node("span","ag-time","0:00"),duration=node("span","ag-time","0:00");
 const seek=node("input","ag-seek");seek.type="range";seek.min="0";seek.max="0";seek.step=".05";seek.value="0";seek.disabled=true;seek.setAttribute("aria-label","Seek playback position");
 timeline.append(elapsed,seek,duration);panel.append(timeline);
 const toolbar=node("div","ag-toolbar"),left=node("div","ag-group"),right=node("div","ag-group");
 toolbar.append(left,right);panel.append(toolbar);
 const button=(parent,txt,label,fn)=>{const b=node("button","ag-button",txt);b.type="button";b.setAttribute("aria-label",label);b.title=label;b.addEventListener("click",fn);parent.append(b);return b};
 function status(msg){feedback.textContent=msg||"";feedback.hidden=!msg;}
 const ready=()=>Number.isFinite(video.duration)&&video.duration>0&&video.readyState>=1;
 function seekTo(seconds){if(!ready())return;video.currentTime=clamp(seconds,0,video.duration);update();}
 function toggle(){if(!ready())return; if(video.paused||video.ended){if(video.ended)seekTo(0);video.play().catch(()=>status("Playback could not start. Press play to try again."));}else video.pause();}
 const play=button(left,"▶","Play",toggle);
 const back=button(left,"↶ 10","Back 10 seconds",()=>seekTo(video.currentTime-10));
 const forward=button(left,"10 ↷","Forward 10 seconds",()=>seekTo(video.currentTime+10));
 const previous=button(left,"⏮","Previous episode",()=>changeEpisode("previous"));
 const next=button(left,"⏭","Next episode",()=>changeEpisode("next"));
 const skip=button(left,"Skip intro","Skip configured intro",()=>{if(validRange(context.intro,video.duration))seekTo(context.intro.end)});
 const recap=button(left,"Skip recap","Skip configured recap",()=>{if(validRange(context.recap,video.duration))seekTo(context.recap.end)});
 const credits=button(left,"Skip credits","Skip configured credits",()=>{if(validRange(context.credits,video.duration))seekTo(context.credits.end)});
 const end=button(left,"Next episode →","Skip configured ending and go to next episode",()=>changeEpisode("next"));
 const speedLabel=node("label","ag-label","Speed"),speed=node("select","ag-select");
 speed.setAttribute("aria-label","Playback speed");
 [0.5,0.75,1,1.25,1.5,2].forEach(rate=>{let opt=node("option",null,rate+"×");opt.value=String(rate);speed.append(opt)});speed.value="1";speedLabel.append(speed);right.append(speedLabel);
 speed.addEventListener("change",()=>{video.playbackRate=Number(speed.value)});
 const audio=button(right,"🔊","Mute audio",()=>{video.muted=!video.muted});
 const volume=node("input","ag-volume");volume.type="range";volume.min="0";volume.max="1";volume.step=".05";volume.value=String(video.volume);volume.setAttribute("aria-label","Audio volume");volume.addEventListener("input",()=>{video.volume=Number(volume.value);video.muted=video.volume===0});right.append(volume);
 const silent=node("span","ag-silent","Silent by design");right.append(silent);
 const captionsLabel=node("label","ag-label","Captions"),captions=node("select","ag-select");captions.setAttribute("aria-label","Caption track");captionsLabel.append(captions);right.append(captionsLabel);
 const selectCaptions=()=>{for(let i=0;i<video.textTracks.length;i++)video.textTracks[i].mode=captions.value===String(i)?"showing":"disabled"};
 captions.addEventListener("change",selectCaptions);
 const pip=button(right,"▣","Picture in picture",async()=>{try{if(document.pictureInPictureElement===video)await document.exitPictureInPicture();else await video.requestPictureInPicture()}catch(_){status("Picture-in-picture is unavailable for this clip.")}});
 const fullscreen=button(right,"⛶","Enter fullscreen",async()=>{try{if(document.fullscreenElement===wrapper)await document.exitFullscreen();else await wrapper.requestFullscreen()}catch(_){status("Fullscreen is unavailable here.")}});
 const native=button(right,"Native","Use native video controls",()=>{video.controls=true;wrapper.classList.add("ag-native");center.hidden=true;panel.hidden=true;nativeReturn.hidden=false});
 const nativeReturn=button(wrapper,"Restore custom controls","Restore custom controls",()=>{video.controls=false;wrapper.classList.remove("ag-native");panel.hidden=false;nativeReturn.hidden=true;update()});nativeReturn.hidden=true;
 wrapper.insertBefore(panel,nativeReturn);
 const autoplayLabel=node("label","ag-autoplay","Autoplay next "),autoplay=node("input");autoplay.type="checkbox";autoplayLabel.prepend(autoplay);panel.append(autoplayLabel);
 autoplay.addEventListener("change",()=>{context.autoplay=autoplay.checked;if(!context.autoplay)clearCountdown();if(options.onAutoplayChange)options.onAutoplayChange(autoplay.checked)});
 function on(target,type,fn){target.addEventListener(type,fn);listeners.push([target,type,fn])}
 function setContext(nextContext){
  clearCountdown();context={...nextContext};pending=false;title.textContent=context.title||"Screening";sub.textContent=[context.episode?.title,context.hasAudio===true?"":"Silent visual study"].filter(Boolean).join(" · ");
  autoplay.checked=!!context.autoplay;
  tracked.forEach(t=>t.remove());tracked=[];
  for(const t of Array.isArray(context.descriptionTracks)?context.descriptionTracks:[]){
   if(!t||typeof t.src!=="string"||typeof t.label!=="string")continue;
   const track=node("track");track.kind="captions";track.label=t.label;track.srclang=t.lang||"en";track.src=t.src;video.append(track);tracked.push(track);
  }
  refreshCaptions();status("");update();
 }
 function refreshCaptions(){
  const old=captions.value;captions.replaceChildren();const off=node("option",null,"Off");off.value="-1";captions.append(off);
  for(let i=0;i<video.textTracks.length;i++){const track=video.textTracks[i];if(track.kind!=="captions"&&track.kind!=="subtitles")continue;let opt=node("option",null,track.label||track.language||"Track "+(i+1));opt.value=String(i);captions.append(opt)}
  captionsLabel.hidden=captions.options.length<=1;captions.value=Array.from(captions.options).some(o=>o.value===old)?old:"-1";selectCaptions();
 }
 function clearCountdown(){if(countdownTimer!==null)clearInterval(countdownTimer);countdownTimer=null;countdown.hidden=true;}
 function scheduleNext(){clearCountdown();const initial=context;let seconds=Math.max(1,Math.min(15,Number(context.autoplayCountdown)||5));countdown.hidden=false;countdownMessage.textContent="Next episode in "+seconds+"s";countdownTimer=setInterval(()=>{if(context!==initial||!video.ended||!context.autoplay){clearCountdown();return;}seconds--;countdownMessage.textContent="Next episode in "+seconds+"s";if(seconds<=0){clearCountdown();changeEpisode("next");}},1000);}
 on(cancelNext,"click",clearCountdown);
 async function changeEpisode(direction){
  clearCountdown();
  const item=episodeNeighbours(context.episodes,context.episode?.id)[direction];
  if(!item||typeof options.onEpisodeChange!=="function"||pending||destroyed)return;
  pending=true;update();
  try{await options.onEpisodeChange(item,{direction,autoplay:context.autoplay===true})}
  catch(_){status("Could not open the selected episode.");}
  finally{pending=false;update();}
 }
 function update(){
  const available=ready(),d=available?video.duration:0,t=available?clamp(video.currentTime,0,d):0;
  seek.max=String(d);seek.value=String(t);seek.disabled=!available;seek.setAttribute("aria-valuetext",formatTime(t)+" of "+formatTime(d));
  seek.style.setProperty("--ag-played",d?String(t/d*100)+"%":"0%");elapsed.textContent=formatTime(t);duration.textContent=formatTime(d);
  play.disabled=back.disabled=forward.disabled=speed.disabled=!available;
  back.disabled=back.disabled||t<=0;forward.disabled=forward.disabled||t>=d-.02;
  const paused=video.paused||video.ended;
  play.textContent=paused&&!video.ended?"▶":video.ended?"↻":"Ⅱ";
  play.setAttribute("aria-label",video.ended?"Replay":paused?"Play":"Pause");play.title=play.getAttribute("aria-label");
  center.textContent=video.ended?"↻":"▶";center.setAttribute("aria-label",video.ended?"Replay":"Play");
  center.hidden=!available||!paused||wrapper.classList.contains("ag-native");
  wrapper.classList.toggle("ag-playing",!paused);
  const neighbours=episodeNeighbours(context.episodes,context.episode?.id),navigation=typeof options.onEpisodeChange==="function";
  previous.hidden=!navigation||!neighbours.previous;next.hidden=!navigation||!neighbours.next;
  previous.disabled=next.disabled=pending;
  autoplayLabel.hidden=!navigation||!neighbours.next;
  skip.hidden=!available||!validRange(context.intro,d)||t<context.intro.start||t>=context.intro.end;
  recap.hidden=!available||!validRange(context.recap,d)||t<context.recap.start||t>=context.recap.end;
  credits.hidden=!available||!validRange(context.credits,d)||t<context.credits.start||t>=context.credits.end;
  end.hidden=!available||!navigation||!neighbours.next||!validRange(context.end,d)||t<context.end.start||t>=context.end.end;
  audio.hidden=volume.hidden=context.hasAudio!==true;silent.hidden=context.hasAudio===true;
  audio.textContent=video.muted?"🔇":"🔊";audio.setAttribute("aria-label",video.muted?"Unmute audio":"Mute audio");volume.value=String(video.volume);
  speed.value=String(video.playbackRate);
  fullscreen.hidden=!(document.fullscreenEnabled&&typeof wrapper.requestFullscreen==="function");
  fullscreen.setAttribute("aria-label",document.fullscreenElement===wrapper?"Exit fullscreen":"Enter fullscreen");
  pip.hidden=!(document.pictureInPictureEnabled&&typeof video.requestPictureInPicture==="function");pip.disabled=!available;
 }
 on(center,"click",toggle);on(video,"click",()=>{if(!video.controls)toggle()});
 on(seek,"input",()=>seekTo(Number(seek.value)));
 on(wrapper,"keydown",ev=>{
  if(ev.target!==wrapper&&ev.target!==video)return;
  const key=ev.key.toLowerCase();
  if(key===" "||key==="k"){ev.preventDefault();toggle()}
  else if(key==="arrowleft"){ev.preventDefault();seekTo(video.currentTime-10)}
  else if(key==="arrowright"){ev.preventDefault();seekTo(video.currentTime+10)}
  else if(key==="f"&&!fullscreen.hidden){ev.preventDefault();fullscreen.click()}
  else if(key==="m"&&context.hasAudio===true){ev.preventDefault();audio.click()}
 });
 ["loadedmetadata","timeupdate","durationchange","play","pause","ended","seeking","seeked","ratechange","volumechange","emptied","canplay"].forEach(type=>on(video,type,update));
 on(video,"loadstart",()=>status("Loading…"));on(video,"waiting",()=>status("Buffering…"));on(video,"playing",()=>status(""));on(video,"canplay",()=>status(""));
 on(video,"error",()=>{status("Clip could not load. Try reopening the title.");update()});
 on(video,"ended",()=>{status("Screening complete");const endedContext=context;queueMicrotask(()=>{if(context===endedContext&&video.ended&&context.autoplay&&episodeNeighbours(context.episodes,context.episode?.id).next)scheduleNext()})});on(video,"play",clearCountdown);on(video,"emptied",clearCountdown);
 on(document,"fullscreenchange",update);on(video,"enterpictureinpicture",update);on(video,"leavepictureinpicture",update);
 if(video.textTracks&&typeof video.textTracks.addEventListener==="function"){on(video.textTracks,"addtrack",refreshCaptions);on(video.textTracks,"removetrack",refreshCaptions)}
 setContext({});
 return {setContext,seekTo,toggle,refresh:update,cancelCountdown:clearCountdown,destroy(){destroyed=true;clearCountdown();listeners.forEach(([target,type,fn])=>target.removeEventListener(type,fn));tracked.forEach(t=>t.remove());wrapper.parentNode.insertBefore(video,wrapper);wrapper.remove();video.controls=true;}};
}
const api={mount,clamp,formatTime,validRange,episodeNeighbours};if(typeof module!=="undefined"&&module.exports)module.exports=api;else root.AfterglowPlayer=api;
})(typeof globalThis!=="undefined"?globalThis:this);
