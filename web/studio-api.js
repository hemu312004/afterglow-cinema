export class ApiError extends Error {
  constructor(message,status=0,code='network'){super(message);this.name='ApiError';this.status=status;this.code=code}
}
export const session={me:null,csrf:null};
const publicWrites=new Set(['/api/login','/api/signup','/api/guest','/api/password/recover']);
export async function api(path,{method='GET',body,signal}={}){
  if(!path.startsWith('/api/')||path.startsWith('//'))throw new ApiError('Invalid API route');
  const headers={'Accept':'application/json'};
  if(body!==undefined)headers['Content-Type']='application/json';
  if(!['GET','HEAD'].includes(method)&&!publicWrites.has(path)&&session.csrf)headers['X-CSRF-Token']=session.csrf;
  let response;
  try{response=await fetch(path,{method,headers,credentials:'same-origin',body:body===undefined?undefined:JSON.stringify(body),signal,cache:'no-store'})}catch(err){if(err.name==='AbortError')throw err;throw new ApiError('Cannot reach the local application. Check that the local server is running.')}
  let result={};try{result=await response.json()}catch{if(response.ok&&response.status!==204)throw new ApiError('Invalid response from the local application',response.status)}
  if(!response.ok)throw new ApiError(result.error?.message || result.message || ('Request failed ('+response.status+')'),response.status,result.error?.code || 'request_failed');
  return result;
}
export function saveSession(value){
  const me=value?.me || value;
  if(me&&Array.isArray(me.profiles)){session.me={...me};delete session.me.recovery_code;session.csrf=me.csrf_token||null;}
  return session.me;
}
export function clearSession(){session.me=null;session.csrf=null}
export async function refreshSession(){return saveSession(await api('/api/me'))}
export function post(path,body={}){return api(path,{method:'POST',body})}
export function node(tag,text,cls){const x=document.createElement(tag);if(text!==undefined&&text!==null)x.textContent=String(text);if(cls)x.className=cls;return x}
export function button(text,handler,cls='button secondary compact'){const x=node('button',text,cls);x.type='button';x.addEventListener('click',handler);return x}
export function notice(id,message='',kind=''){const box=document.getElementById(id);box.textContent=message;box.className='notice'+(kind?' '+kind:'');box.hidden=!message}
export function formData(form){return Object.fromEntries(new FormData(form).entries())}
export async function busy(target,action){if(target.disabled)return;target.disabled=true;try{return await action()}finally{target.disabled=false}}

export async function clearSampleCaches(profileId=null){
  if(!('caches' in window))return;
  try{const prefix='afterglow-authorized-sample-v1:';const names=await caches.keys();
    for(const name of names){if(profileId===null?name.startsWith(prefix):name===prefix+String(profileId))await caches.delete(name);}
  }catch(_){/* browser may disable CacheStorage; authenticated media stays protected */}
}
