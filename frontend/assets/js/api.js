import { API_URL } from './config.js';
// Access token is memory-only. Persistent refresh is opt-in; never store passwords.
const KEY = 'fm8_session', LEGACY = 'expense_manager_token';
localStorage.removeItem(LEGACY);
let access = null, generation = 0, pending = null;
const stored = () => { try { return JSON.parse(sessionStorage.getItem(KEY) || localStorage.getItem(KEY) || 'null'); } catch { return null; } };
const write = (value, remember) => {
  const target = remember ? localStorage : sessionStorage, other = remember ? sessionStorage : localStorage;
  other.removeItem(KEY); target.setItem(KEY, JSON.stringify(value));
};
export const authStore = {
  get token(){return access;},
  get session(){return stored();},
  accept(result, {fresh=true}={}) {
    if (!result?.refresh_token || !result?.session_id || !result?.access_token) throw Error('Backend chưa được nâng cấp lên v1.0.8.');
    const previous=stored();
    write({refresh:result.refresh_token,id:result.session_id,remember:result.remember,expires:result.expires_at,
      idle: Math.min(300,Math.max(30,(result.idle_seconds||360)-60)),
      last:fresh?Date.now():(previous?.last||Date.now())},result.remember);
    access=result.access_token;
    return result.user;
  },
  touch(){const s=stored(); if(s){s.last=Date.now();write(s,s.remember);}},
  clear(){generation++;access=null;sessionStorage.removeItem(KEY);localStorage.removeItem(KEY);},
};
function inactive(s){return !s || Date.now()-s.last>=s.idle*1000 || Date.now()>=s.expires*1000;}
function tokenExpires(){try { const payload=access.split('.')[1].replace(/-/g,'+').replace(/_/g,'/'); return JSON.parse(atob(payload)).exp*1000; }catch{return 0;}}
async function request(path, options={}, token=null){
  const headers={ 'Content-Type':'application/json', ...(options.headers||{}) }; if(token)headers.Authorization=`Bearer ${token}`;
  let response;
  try{response=await fetch(`${API_URL}${path}`,{...options,headers, cache: "no-store"});}
  catch(error){throw new Error(navigator.onLine?'Không thể kết nối máy chủ. Vui lòng thử lại.':'Mất kết nối Internet. Chưa thể xác nhận thao tác; kiểm tra lại dữ liệu khi có mạng.',{cause:error});}
  const data=response.status===204?null:await response.json().catch(()=>({}));
  if(!response.ok){const e=new Error(typeof data?.detail==='string'?data.detail:'Yêu cầu không hợp lệ hoặc máy chủ gặp lỗi');e.status=response.status;throw e;}
  return data;
}
const publicPath = path => ['/api/auth/login','/api/auth/register','/api/security/passkeys/login/options','/api/security/passkeys/login/verify'].includes(path);
const lockedRequest = fn => navigator.locks?.request ? navigator.locks.request('fm8-refresh',fn) : fn();
export async function restore(){
  if(pending)return pending;
  const before=generation;
  pending=lockedRequest(async()=>{
    const s=stored();
    if(inactive(s)){if(s)await endSession();throw Object.assign(Error('Phiên đã khóa. Hãy đăng nhập lại.'),{status:401});}
    if(before!==generation)throw Object.assign(Error('Phiên đã đóng'),{status:401});
    if(access&&tokenExpires()>Date.now()+30000)return null;
    try{
      const result=await request('/api/security/refresh',{method:'POST',body:JSON.stringify({refresh_token:s.refresh})});
      if(before!==generation || stored()?.id!==s.id){
        request('/api/security/logout',{method:'POST',body:JSON.stringify({refresh_token:result.refresh_token}),keepalive:true}).catch(()=>{});
        throw Object.assign(Error('Phiên đã đóng'),{status:401});
      }
      return authStore.accept(result,{fresh:false});
    }catch(e){if(e.status===401&&before===generation){authStore.clear();window.dispatchEvent(new CustomEvent('auth:expired'));}throw e;}
  }).finally(()=>{pending=null;});
  return pending;
}
export async function endSession(){
  const s=stored();authStore.clear();
  if(s)request('/api/security/logout',{method:'POST',body:JSON.stringify({refresh_token:s.refresh}),keepalive:true}).catch(()=>{});
}
export async function api(path,options={}){
  if(publicPath(path))return request(path,options);
  if(inactive(stored())){endSession();window.dispatchEvent(new CustomEvent('auth:expired'));throw Error('Phiên đã khóa. Hãy đăng nhập lại.');}
  if(!access||tokenExpires()<=Date.now()+30000)await restore();
  const before=generation;
  try{return await request(path,options,access);}
  catch(e){if(e.status===401&&before===generation){access=null;try{await restore();}catch{throw e;} // no replay of financial mutations after failure
      if(!options.method||options.method==='GET')return request(path,options,access);
      throw Error('Phiên đã được làm mới. Hãy kiểm tra dữ liệu trước khi thực hiện lại thao tác.');}throw e;}
}
export const get=path=>api(path);
export const post=(path,body)=>api(path,{method:'POST',body:JSON.stringify(body)});
export const patch=(path,body)=>api(path,{method:'PATCH',body:body===undefined?undefined:JSON.stringify(body)});
export const del=path=>api(path,{method:'DELETE'});
