import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, existsSync } from 'node:fs';
import vm from 'node:vm';
const read = path => readFileSync(new URL('../'+path,import.meta.url),'utf8');
const html = read('index.html');
test('manifest standalone and icon dimensions',()=>{
  const m=JSON.parse(read('manifest.webmanifest')); assert.equal(m.display,'standalone'); assert.equal(m.start_url,'/'); assert.equal(m.scope,'/');
  for(const i of [...m.icons,{src:'/assets/icons/apple-touch-icon.png',sizes:'180x180'}]) {const file=readFileSync(new URL('..'+i.src,import.meta.url)); const [w,h]=i.sizes.split('x').map(Number);assert.equal(file.readUInt32BE(16),w);assert.equal(file.readUInt32BE(20),h);}
  assert.match(html,/rel="manifest"/);assert.match(html,/rel="apple-touch-icon"/);
});
test('mobile navigation delegates to existing app, desktop nav retained',()=>{
  for(const v of ['manage','reports','goals','settings']){assert.match(html,new RegExp(`data-mobile-view="${v}"`));assert.match(html,new RegExp(`data-view="${v}"`));}
  assert.match(read('assets/js/app.js'),/await openTransactionModal\(null, todayISO\(\)\)/);
  assert.match(read('assets/css/mobile.css'),/\.mobile-nav,\.daily-mobile,\.mobile-day-detail\{display:none\}/);
  assert.match(read('assets/css/mobile.css'),/safe-area-inset-bottom/);assert.match(read('assets/css/mobile.css'),/prefers-reduced-motion/);
});
test('service worker ignores API, authenticated, external, mutation and asset requests; offline navigation only',async()=>{
  const events={};const offline=new Response('offline');let saved=[];let claimed=false;let activated=false;
  const cache={add:async req=>saved.push(req.url),match:async()=>offline};
  const ctx={URL,Response,Request:class{constructor(url){this.url=url;}},fetch:async()=>{throw Error('offline')},caches:{open:async()=>cache,keys:async()=>['other-app','family-money-offline-old'],delete:async key=>{assert.equal(key,'family-money-offline-old');}},self:{location:{origin:'https://family.test'},addEventListener:(name,fn)=>events[name]=fn,clients:{claim:async()=>{claimed=true;}},skipWaiting:async()=>{activated=true;}}};
  vm.runInNewContext(read('sw.js'),ctx);let promise;events.install({waitUntil:p=>promise=p});await promise;assert.deepEqual(saved,['/offline.html']);
  events.activate({waitUntil:p=>promise=p});await promise;assert.equal(claimed,true);
  const req=(url,method='GET',mode='navigate',auth=false)=>({url,method,mode,headers:new Headers(auth?{Authorization:'Bearer test'}:{})});
  for(const request of [req('https://api.test/anything'),req('https://family.test/api/auth/me'),req('https://family.test/api'),req('https://family.test/','POST'),req('https://family.test/','GET','navigate',true),req('https://family.test/assets/js/app.js','GET','cors')]){let intercepted=false;events.fetch({request,respondWith:()=>intercepted=true});assert.equal(intercepted,false);}
  events.fetch({request:req('https://family.test/'),respondWith:p=>promise=p});assert.equal(await (await promise).text(),'offline');
  events.message({data:{type:'ACTIVATE_UPDATE'},waitUntil:p=>promise=p});await promise;assert.equal(activated,true);
});
test('API fetch disables HTTP cache and update waits for confirmation',()=>{assert.match(read('assets/js/api.js'),/cache: "no-store"/);const pwa=read('assets/js/pwa.js');assert.match(pwa,/dialog\[open\]/);assert.match(pwa,/confirm\(/);assert.match(pwa,/registration\.update\(\)/);assert.match(pwa,/visibilitychange/);});
