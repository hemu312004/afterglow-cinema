import {api,post,refreshSession,clearSession,clearSampleCaches,session,node,button,notice,formData,busy} from './studio-api.js';
const $=id=>document.getElementById(id);
const tabs=['profiles','account','preferences','devices','membership','privacy'];
const languages={en:'English',ja:'Japanese',hi:'Hindi',te:'Telugu',es:'Spanish',fr:'French',de:'German',ko:'Korean',zh:'Chinese',original:'Original audio',auto:'Automatic',off:'Off'};
const localeOptions=['en','ja','hi','te','es','fr','de','ko','zh'];
let bundle=null,activeTab='profiles',loadEpoch=0;
const isKids=()=>session.me?.profiles?.some(p=>p.id===session.me.active_profile&&p.kids)===true;
const isAccount=()=>!!session.me&&!session.me.guest&&!isKids();
const date=v=>{if(v==null)return '—';const d=new Date(typeof v==='number'&&v<1e12?v*1000:v);return Number.isNaN(d.getTime())?'—':d.toLocaleString(bundle?.account?.locale||undefined,{dateStyle:'medium',timeStyle:'short'})};
const planName=(id,membership)=>membership?.plans?.find(x=>x.id===id)?.name||String(id||'—');
function option(value,label){const x=node('option',label||value);x.value=String(value);return x}
function fillSelect(select,items,value){select.replaceChildren(...items.map(x=>typeof x==='string'?option(x,languages[x]||x):option(x.value,x.label)));if(value!==undefined&&value!==null)select.value=String(value)}
function message(txt,kind='success'){notice('message',txt,kind)}
async function sessionReset(){await clearSampleCaches();clearSession();location.assign('/account.html')}
function toggleTab(key){
 if(!tabs.includes(key))return;
 if(!isAccount()&&!['profiles','preferences'].includes(key))key='profiles';
 activeTab=key;
 document.querySelectorAll('[data-setting-tab]').forEach(b=>{const on=b.dataset.settingTab===key;b.classList.toggle('active',on);b.setAttribute('aria-current',on?'page':'false')});
 document.querySelectorAll('[data-setting-page]').forEach(page=>page.hidden=page.dataset.settingPage!==key);
}
document.querySelectorAll('[data-setting-tab]').forEach(b=>b.onclick=()=>{toggleTab(b.dataset.settingTab);if(isAccount()&&activeTab!=='profiles')loadAccount()});
function blockRestricted(){
 const restricted=!isAccount();document.querySelectorAll('[data-setting-tab]').forEach(b=>{b.hidden=restricted&&!['profiles','preferences'].includes(b.dataset.settingTab)});
 $('parental-panel').hidden=restricted;$('notification-panel').hidden=restricted;
 $('viewing-preferences-form').querySelector('[type=submit]').disabled=isKids();
 if(restricted&&!['profiles','preferences'].includes(activeTab))toggleTab('profiles');
}
function renderProfilesPrefs(){
 const me=session.me;if(!me)return;const f=$('viewing-preferences-form');
 const selected=me.profiles.find(p=>p.id===me.active_profile)||me.profiles[0];
 fillSelect(f.elements.profile_id,selected?[{value:selected.id,label:selected.name+' (active)'}]:[],selected?.id);
 if(selected){fillSelect(f.elements.audio_language,me.audio_language_options||['original'],selected.audio_language);fillSelect(f.elements.subtitles,me.subtitle_options||['off'],selected.subtitles);f.elements.autoplay_next.checked=!!selected.autoplay_next;f.elements.reduce_motion.checked=!!selected.reduce_motion}
}
async function loadAccount(){
 if(!isAccount())return;const version=++loadEpoch;
 try{const out=await api('/api/account');if(version!==loadEpoch||!isAccount())return;bundle=out;renderAccount()}
 catch(err){if(version===loadEpoch&&isAccount())message(err.message,'error')}
}
function accountPayload(changes={}){const a=bundle?.account;if(!a)throw Error('Account details are still loading.');return {display_name:a.display_name||'',email:a.email||'',locale:a.locale||'en',notifications:{news:!!a.notifications?.news,security:!!a.notifications?.security},history_enabled:!!a.history_enabled,...changes}}
async function updateAccount(changes){const out=await post('/api/account/update',accountPayload(changes));bundle=out;renderAccount();message('Account settings saved.')}
function checkLabel(name,label,value){const l=node('label',null,'check');const input=node('input');input.type='checkbox';input.name=name;input.checked=!!value;l.append(input,node('span',label));return l}
function renderAccount(){
 if(!bundle?.account)return;
 const a=bundle.account,f=$('personal-details-form');f.elements.display_name.value=a.display_name||'';f.elements.email.value=a.email||'';
 const n=$('notification-options');n.replaceChildren();
 const langLabel=node('label','Interface language preference');const lang=node('select');lang.name='locale';fillSelect(lang,localeOptions,a.locale||'en');langLabel.append(lang);
 n.append(langLabel,node('p','Your selected language is saved. Translation coverage depends on available interface translations.','fine'),checkLabel('news','Content and membership updates',a.notifications?.news),checkLabel('security','Security activity notices',a.notifications?.security),node('p','Preferences are stored locally; no external notification service is connected.','fine'));
 $('notification-panel').hidden=false;$('history-enabled').checked=!!a.history_enabled;
 $('parental-panel').hidden=false;$('pin-status').replaceChildren(node('span',a.profile_pin_enabled?'Parental PIN is enabled.':'Parental PIN is not configured.','badge '+(a.profile_pin_enabled?'live':'')));$('clear-pin').hidden=!a.profile_pin_enabled;
 $('delete-account').hidden=a.role==='admin';
 renderDevices();renderMembership();
}
function item(title,detail,controls=[]){const row=node('article',null,'setting-item');const text=node('div');text.append(node('strong',title),node('p',detail,'fine'));row.append(text);if(controls.length){const actions=node('div',null,'actions');actions.append(...controls);row.append(actions)}return row}
function renderDevices(){
 const sessions=$('session-list'),devices=$('device-list'),activity=$('login-activity');sessions.replaceChildren();devices.replaceChildren();activity.replaceChildren();
 for(const s of bundle.sessions||[]){const controls=[];if(!s.current)controls.push(button('Revoke',()=>confirmOperation({title:'Sign out session?',text:'This browser session will lose access.',action:async()=>{bundle=await post('/api/account/sessions/revoke',{session_id:s.id});renderAccount();message('Session signed out.')}}),'button danger compact'));sessions.append(item((s.device_label||'Browser')+(s.current?' · Current session':''),'Signed in '+date(s.created)+' · Expires '+date(s.expires),controls))}
 for(const d of bundle.devices||[]){const controls=[];if(!d.revoked&&!d.current)controls.push(button('Revoke device',()=>confirmOperation({title:'Revoke device?',text:'All active sessions from this device will be signed out.',action:async()=>{bundle=await post('/api/account/devices/revoke',{device_id:d.id});renderAccount();message('Device revoked.')}}),'button danger compact'));devices.append(item((d.label||'Browser')+(d.current?' · Current device':'')+(d.revoked?' · Revoked':''),'First seen '+date(d.first_seen)+' · Last seen '+date(d.last_seen)+' · '+(d.active_sessions||0)+' active session(s)',controls))}
 for(const a of bundle.login_activity||[]){activity.append(item(String(a.event).replaceAll('_',' '),date(a.at)+' · '+(a.device_label||'Browser')))}
 for(const [el,txt] of [[sessions,'No active sessions.'],[devices,'No registered devices.'],[activity,'No recorded login activity.']])if(!el.children.length)el.append(node('p',txt,'fine'));
 $('logout-others').disabled=!(bundle.sessions||[]).some(s=>!s.current);
}
function price(v){return Number.isFinite(Number(v))?(Number(v)/100).toLocaleString(undefined,{minimumFractionDigits:2,maximumFractionDigits:2})+' USD demo':'—'}
function renderMembership(){
 const m=bundle.membership;if(!m)return;
 const current=$('membership-current');current.replaceChildren();
 const box=node('div',null,'membership-state');const label=planName(m.plan,m);box.append(node('strong',label+' · '+m.cycle),node('span',String(m.status)+(m.cancel_at_period_end?' · Cancels at period end':'')+' · Renewal '+date(m.renewal_at),'fine'));
 if(m.entitlements)box.append(node('p','Quality '+m.entitlements.max_quality+'p · '+m.entitlements.max_devices+' device(s) · '+(m.entitlements.offline?'Offline entitlement':'No offline entitlement'),'fine'));current.append(box);
 const actions=$('membership-actions');actions.replaceChildren();
 if(m.status==='active'&&!m.cancel_at_period_end)actions.append(button('Cancel at period end',()=>confirmOperation({title:'Cancel membership?',text:'This is a simulated membership. Your plan stays available according to the displayed renewal date; there are no charges.',action:async()=>{bundle=await post('/api/membership/cancel',{});renderAccount();message('Simulated membership cancellation recorded.')}}),'button danger compact'));
 actions.append(button('Renew simulated membership',()=>confirmOperation({title:'Renew demo membership?',text:'This updates the simulated renewal date only. No money will be charged.',action:async()=>{bundle=await post('/api/membership/renew',{});renderAccount();message('Simulated membership renewed.')}}),'button secondary compact'));
 const plans=$('plan-grid');plans.replaceChildren();for(const p of m.plans||[]){const card=node('article',null,'plan'+(m.plan===p.id?' current':''));card.append(node('h3',p.name),node('p',price(p.monthly_demo_minor)+' / month','plan-price'),node('p',price(p.annual_demo_minor)+' / year','fine'),node('p','Maximum quality: '+p.max_quality+'p','plan-feature'),node('p','Up to '+p.max_devices+' devices','plan-feature'),node('p',p.offline?'Offline entitlement':'No offline entitlement','plan-feature'));const label=node('label','Billing cycle');const select=node('select');fillSelect(select,[{value:'monthly',label:'Monthly simulation'},{value:'annual',label:'Annual simulation'}],m.plan===p.id?m.cycle:'monthly');label.append(select);const choose=button(m.plan===p.id?'Update plan':'Choose plan',()=>confirmOperation({title:'Change simulated plan?',text:'Select '+p.name+' on a '+select.value+' cycle. This is not a real subscription charge.',action:async()=>{bundle=await post('/api/membership/change',{plan:p.id,cycle:select.value});renderAccount();message('Demo membership updated.')}}),'button primary');const checkCurrent=()=>{choose.disabled=m.plan===p.id&&select.value===m.cycle&&m.status==='active'&&!m.cancel_at_period_end;choose.textContent=choose.disabled?'Current plan':m.plan===p.id?'Update plan':'Choose plan'};select.addEventListener('change',checkCurrent);checkCurrent();card.append(label,choose);plans.append(card)}
 const history=$('membership-history');history.replaceChildren();for(const h of m.history||[]){history.append(item(String(h.event).replaceAll('_',' '),planName(h.plan,m)+' · '+h.cycle+' · '+date(h.at)+' · Renewal '+date(h.renewal_at)))}if(!history.children.length)history.append(node('p','No membership history yet.','fine'));
}
function confirmOperation({title,text,fields=[],action,buttonLabel='Confirm'}){
 const d=$('settings-confirm-dialog'),f=$('settings-confirm-form'),host=$('settings-confirm-fields');
 $('settings-confirm-title').textContent=title;$('settings-confirm-text').textContent=text;$('settings-confirm-submit').textContent=buttonLabel;host.replaceChildren();notice('settings-confirm-error');
 for(const field of fields){const l=node('label',field.label),input=node('input');input.name=field.name;input.type=field.type||'text';input.required=true;input.autocomplete=field.name==='current_password'?'current-password':'off';if(field.pattern)input.pattern=field.pattern;if(field.maxlength)input.maxLength=field.maxlength;if(field.inputmode)input.inputMode=field.inputmode;l.append(input);host.append(l)}
 const close=()=>{f.reset();host.replaceChildren();d.close();f.onsubmit=null};
 $('settings-confirm-cancel').onclick=close;d.oncancel=e=>{e.preventDefault();close()};
 f.onsubmit=e=>{e.preventDefault();busy($('settings-confirm-submit'),async()=>{try{await action(formData(f));close()}catch(err){notice('settings-confirm-error',err.message,'error')}})};
 d.showModal();
}
const passField={name:'current_password',label:'Current password',type:'password',maxlength:128};
$('personal-details-form').onsubmit=e=>{e.preventDefault();const f=e.currentTarget;busy(f.querySelector('[type=submit]'),async()=>{try{await updateAccount(formData(f))}catch(err){message(err.message,'error')}})};
$('notification-form').onsubmit=e=>{e.preventDefault();const f=e.currentTarget;busy(f.querySelector('[type=submit]'),async()=>{try{await updateAccount({locale:f.elements.locale.value,notifications:{news:f.elements.news.checked,security:f.elements.security.checked}})}catch(err){message(err.message,'error')}})};
$('viewing-preferences-form').onsubmit=e=>{e.preventDefault();const f=e.currentTarget;busy(f.querySelector('[type=submit]'),async()=>{try{await post('/api/settings',{profile_id:Number(f.elements.profile_id.value),reduce_motion:f.elements.reduce_motion.checked,subtitles:f.elements.subtitles.value,audio_language:f.elements.audio_language.value,autoplay_next:f.elements.autoplay_next.checked});await refreshSession();renderProfilesPrefs();message('Viewing preferences saved.')}catch(err){message(err.message,'error')}})};
$('save-history').onclick=e=>busy(e.currentTarget,async()=>{try{await updateAccount({history_enabled:$('history-enabled').checked})}catch(err){message(err.message,'error')}});
$('set-pin').onclick=()=>confirmOperation({title:'Configure parental PIN',text:'A six-digit PIN will protect switching from Kids mode to an adult profile.',fields:[passField,{name:'pin',label:'New six-digit PIN',type:'password',pattern:'[0-9]{6}',maxlength:6,inputmode:'numeric'},{name:'confirm_pin',label:'Confirm PIN',type:'password',pattern:'[0-9]{6}',maxlength:6,inputmode:'numeric'}],action:async d=>{if(d.pin!==d.confirm_pin)throw Error('The PINs do not match.');bundle=await post('/api/account/pin',{current_password:d.current_password,pin:d.pin});renderAccount();message('Parental PIN saved.')}});
$('clear-pin').onclick=()=>confirmOperation({title:'Clear parental PIN?',text:'This removes the parental PIN requirement for switching profiles.',fields:[passField],action:async d=>{bundle=await post('/api/account/pin',{current_password:d.current_password,pin:null});renderAccount();message('Parental PIN removed.')}});
$('logout-others').onclick=()=>confirmOperation({title:'Sign out other sessions?',text:'Your current session will stay signed in.',action:async()=>{await post('/api/account/sessions/signout',{scope:'others'});await loadAccount();message('Other sessions signed out.')}});
$('logout-all').onclick=()=>confirmOperation({title:'Sign out everywhere?',text:'Every active session including this browser will be signed out.',action:async()=>{await post('/api/account/sessions/signout',{scope:'all'});await sessionReset()}});
$('export-data').onclick=e=>busy(e.currentTarget,async()=>{try{const data=await api('/api/account/export');const file=new Blob([JSON.stringify(data,null,2)+'\n'],{type:'application/json'});const url=URL.createObjectURL(file);const a=node('a');a.href=url;a.download='afterglow-account-export.json';document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);message('Personal data export created.')}catch(err){message(err.message,'error')}});
$('delete-account').onclick=()=>confirmOperation({title:'Permanently delete account?',text:'All account details, profiles and associated history will be removed. Enter the exact confirmation phrase.',fields:[passField,{name:'confirmation',label:'Type DELETE MY ACCOUNT',maxlength:17}],buttonLabel:'Delete account',action:async d=>{if(d.confirmation!=='DELETE MY ACCOUNT')throw Error('Type DELETE MY ACCOUNT exactly.');await post('/api/account/delete',d);await sessionReset()}});
document.addEventListener('afterglow:session',e=>{if(!e.detail){bundle=null;loadEpoch++;activeTab='profiles';return}renderProfilesPrefs();blockRestricted();toggleTab(activeTab);if(isAccount())loadAccount();else{loadEpoch++;bundle=null}});
if(session.me){renderProfilesPrefs();blockRestricted();if(isAccount())loadAccount()}
