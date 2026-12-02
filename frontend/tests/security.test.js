import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
const storage=()=>{const map=new Map();return {getItem:k=>map.get(k)??null,setItem:(k,v)=>map.set(k,String(v)),removeItem:k=>map.delete(k)}};
globalThis.localStorage=storage();globalThis.sessionStorage=storage();globalThis.window={dispatchEvent(){}};globalThis.CustomEvent=class{};
Object.defineProperty(globalThis,'navigator',{value:{onLine:true,locks:{request:(_name,fn)=>fn()}},configurable:true});
const {authStore,restore,endSession,api}=await import('../assets/js/api.js');
const {parseOptions,serializeCredential}=await import('../assets/js/security.js');
const token=()=>`x.${Buffer.from(JSON.stringify({exp:Math.floor(Date.now()/1000)+600})).toString('base64url')}.x`;
const result=(remember=true)=>({access_token:token(),refresh_token:'secret-token',session_id:'test-session',remember,expires_at:Math.floor(Date.now()/1000)+10000,idle_seconds:360,user:{id:1}});
test('WebAuthn JSON conversion preserves credential binary data',()=>{
  const parsed=parseOptions({challenge:'AQID',user:{id:'MTIz'},excludeCredentials:[{id:'_w',type:'public-key'}]},true);
  assert.deepEqual([...parsed.challenge],[1,2,3]);assert.deepEqual([...parsed.user.id],[49,50,51]);assert.deepEqual([...parsed.excludeCredentials[0].id],[255]);
  const data=Uint8Array.from([255,0,1]).buffer;const c={id:'_wAB',rawId:data,type:'public-key',response:{clientDataJSON:data,authenticatorData:data,signature:data,userHandle:null},getClientExtensionResults:()=>({})};
  assert.equal(serializeCredential(c).rawId,'_wAB');assert.equal(serializeCredential(c).response.userHandle,null);
});
test('access token is memory-only and remember storage is opt-in',async()=>{
  authStore.accept(result(false));assert.equal(localStorage.getItem('fm8_session'),null);assert.ok(sessionStorage.getItem('fm8_session'));assert.ok(!sessionStorage.getItem('fm8_session').includes(authStore.token));
  authStore.accept(result(true));assert.equal(sessionStorage.getItem('fm8_session'),null);assert.ok(localStorage.getItem('fm8_session'));assert.equal(authStore.session.idle,300);authStore.clear();
});
test('expired local inactivity fails closed and revokes session',async()=>{
  authStore.accept(result());const s=authStore.session;s.last=Date.now()-301000;localStorage.setItem('fm8_session',JSON.stringify(s));let path;
  globalThis.fetch=async url=>{path=url;return new Response('{}',{status:200})};
  await assert.rejects(restore(),/khóa/);assert.equal(authStore.session,null);assert.match(path,/security\/logout$/);
});
test('authentication errors do not silently retry financial mutation',async()=>{
  authStore.accept(result());const calls=[];globalThis.fetch=async(url)=>{calls.push(url);if(url.endsWith('/refresh'))return new Response(JSON.stringify({...result(),refresh_token:'rotated'}),{status:200});return new Response(JSON.stringify({detail:'expired'}),{status:401})};
  await assert.rejects(api('/api/transactions',{method:'POST',body:'{}'}),/kiểm tra dữ liệu/);assert.equal(calls.filter(s=>s.endsWith('/api/transactions')).length,1);assert.equal(authStore.session.refresh,'rotated');authStore.clear();
});
test('release metadata and security markup are included',()=>{
  const read=p=>readFileSync(new URL('../'+p,import.meta.url),'utf8');const h=read('index.html');for(const id of ['passkey-login','passkey-enroll','avatar-camera','lock-app','session-list','release-notes'])assert.match(h,new RegExp(`id="${id}"`));assert.equal(JSON.parse(read('version.json')).version,'1.0.8');assert.match(read('_headers'),/Content-Security-Policy/);assert.match(read('assets/js/pwa.js'),/CURRENT_REVISION/);
});
