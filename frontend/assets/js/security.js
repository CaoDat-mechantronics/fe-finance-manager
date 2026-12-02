import { authStore, api, get, post, del, endSession } from './api.js';
const $=id=>document.getElementById(id);
const supports=()=>window.isSecureContext && !!window.PublicKeyCredential && !!navigator.credentials;
const deviceLabel=()=>`${/iPhone|iPad/.test(navigator.userAgent)?'Apple':/Android/.test(navigator.userAgent)?'Android':'Máy tính'} · ${navigator.standalone||matchMedia('(display-mode: standalone)').matches?'PWA':'Web'}`;
export const loginOptions=()=>({remember:$('remember-session').checked,device_label:deviceLabel()});
const decode=s=>Uint8Array.from(atob(s.replace(/-/g,'+').replace(/_/g,'/')),c=>c.charCodeAt(0));
const encode=b=>b==null?null:btoa(String.fromCharCode(...new Uint8Array(b))).replace(/\+/g,'-').replace(/\//g,'_').replace(/=+$/,'');
export function parseOptions(o,registration){
  const pk=structuredClone(o);pk.challenge=decode(pk.challenge);
  if(registration)pk.user.id=decode(pk.user.id);
  for(const key of ['allowCredentials','excludeCredentials'])if(pk[key])pk[key]=pk[key].map(c=>({...c,id:decode(c.id)}));
  return pk;
}
export function serializeCredential(c){
  if(!c)throw Error('Đã hủy xác thực.');
  const r=c.response,response={clientDataJSON:encode(r.clientDataJSON)};
  if(r.attestationObject){response.attestationObject=encode(r.attestationObject);if(r.getTransports)response.transports=r.getTransports();}
  else {response.authenticatorData=encode(r.authenticatorData);response.signature=encode(r.signature);response.userHandle=encode(r.userHandle);}
  return {id:c.id,rawId:encode(c.rawId),type:c.type,response,clientExtensionResults:c.getClientExtensionResults(),authenticatorAttachment:c.authenticatorAttachment};
}
async function ceremony(kind,password,label){
  if(!supports())throw Error('Thiết bị/trình duyệt chưa hỗ trợ Passkey hoặc trang chưa dùng HTTPS.');
  const reg=kind==='register',root=`/api/security/passkeys/${kind}`;
  const options=await post(`${root}/options`,reg?{password,label}:{});
  const publicKey=parseOptions(options.publicKey,reg);
  const credential=await (reg?navigator.credentials.create({publicKey}):navigator.credentials.get({publicKey}));
  return post(`${root}/verify`,{challenge_id:options.challenge_id,credential:serializeCredential(credential),label:label||'Passkey',...loginOptions()});
}
function renderAvatar(image){
  const safe=typeof image==='string'&&/^data:image\/jpeg;base64,[A-Za-z0-9+/=]+$/.test(image);
  for(const id of ['security-avatar-preview','user-avatar']){
    const node=$(id);if(!node)continue;
    if(!safe){if(id==='security-avatar-preview'){node.removeAttribute('src');node.classList.add('hidden');}else{node.style.backgroundImage='';node.textContent=$('user-name').textContent.trim()[0]||'A';}continue;}
    if(id==='security-avatar-preview'){node.src=image;node.classList.remove('hidden');}
    else{node.style.backgroundImage=`url("${image}")`;node.style.backgroundSize='cover';node.style.backgroundPosition='center';node.textContent='';}
  }
}
export async function loadAvatar(){const a=await get('/api/security/avatar');renderAvatar(a.image);}
async function imageToJpeg(file){
  if(!file||file.size>12*1024*1024)throw Error('Chọn ảnh nhỏ hơn 12 MB.');
  const url=URL.createObjectURL(file);
  try{const img=new Image();img.src=url;await img.decode();const scale=Math.min(1,512/Math.max(img.width,img.height));
    const c=document.createElement('canvas');c.width=Math.max(1,Math.round(img.width*scale));c.height=Math.max(1,Math.round(img.height*scale));
    const ctx=c.getContext('2d');ctx.fillStyle='#fff';ctx.fillRect(0,0,c.width,c.height);ctx.drawImage(img,0,0,c.width,c.height);return c.toDataURL('image/jpeg',.82);
  }finally{URL.revokeObjectURL(url);}
}
const date=t=>t?new Date(t*1000).toLocaleString('vi-VN'):'Chưa sử dụng';
function item(label,detail,action,fn){const row=document.createElement('div');row.className='security-row';const info=document.createElement('div');const b=document.createElement('b');b.textContent=label;const small=document.createElement('small');small.textContent=detail;info.append(b,small);const button=document.createElement('button');button.type='button';button.className='btn btn--danger btn--small';button.textContent=action;button.addEventListener('click',fn);row.append(info,button);return row;}
let callbacks;
async function guarded(fn){try{await fn();}catch(e){callbacks.fail(e);}}
export async function loadSecurity(){
  const [keys,sessions]=await Promise.all([get('/api/security/passkeys'),get('/api/security/sessions')]);
  const kl=$('passkey-list'),sl=$('session-list');kl.replaceChildren();sl.replaceChildren();
  if(!keys.length)kl.textContent='Chưa có Passkey.';
  for(const k of keys)kl.append(item(k.label,`Tạo ${date(k.created)} · Lần dùng ${date(k.last_used)}`,'Xóa',()=>guarded(async()=>{
    $('remove-key-id').value=k.id;$('remove-key-password').value='';$('remove-key-dialog').showModal();
  })));
  for(const s of sessions)sl.append(item(s.label+(s.current?' (hiện tại)':''),`Hoạt động: ${date(s.last_seen)} · Hạn: ${date(s.expires)}`,'Thu hồi',()=>guarded(async()=>{
    if(!confirm('Thu hồi phiên đăng nhập này?'))return;await del('/api/security/sessions/'+encodeURIComponent(s.id));
    if(s.current)callbacks.logout();else await loadSecurity();
  })));
  await loadAvatar();
}
let lastTouch=0,lastPing=0,hasActivity=false,pinging=false;
function checkIdle(){const s=authStore.session;if(s&&Date.now()-s.last>=s.idle*1000){callbacks.logout(true);return true;}return false;}
export function setupSecurity(opts){callbacks=opts;
  $('passkey-login').disabled=!supports();$('passkey-enroll').disabled=!supports();
  $('passkey-login').addEventListener('click',()=>guarded(async()=>{const btn=$('passkey-login');btn.disabled=true;try{const result=await ceremony('login');authStore.accept(result);await opts.enterApp(result.user);}finally{btn.disabled=!supports();}}));
  $('passkey-enroll').addEventListener('click',()=>{$('enroll-form').reset();$('enroll-dialog').showModal();});
  $('enroll-form').addEventListener('submit',e=>{e.preventDefault();guarded(async()=>{const form=e.currentTarget,button=form.querySelector('[type=submit]');button.disabled=true;try{const pwd=$('enroll-password').value,label=$('enroll-label').value.trim()||deviceLabel();$('enroll-password').value='';await ceremony('register',pwd,label);$('enroll-dialog').close();await loadSecurity();opts.toast('Đã đăng ký Passkey');}finally{button.disabled=false;}});});
  $('remove-key-form').addEventListener('submit',e=>{e.preventDefault();guarded(async()=>{const pwd=$('remove-key-password').value;$('remove-key-password').value='';await post('/api/security/passkeys/'+encodeURIComponent($('remove-key-id').value)+'/remove',{password:pwd});$('remove-key-dialog').close();opts.logout();});});
  for(const id of ['avatar-file','avatar-camera'])$(id).addEventListener('change',e=>guarded(async()=>{const file=e.target.files[0];e.target.value='';if(!file)return;const image=await imageToJpeg(file);const a=await api('/api/security/avatar',{method:'PUT',body:JSON.stringify({image})});renderAvatar(a.image);opts.toast('Đã lưu ảnh đại diện');}));
  $('avatar-remove').addEventListener('click',()=>guarded(async()=>{if(!confirm('Xóa ảnh đại diện?'))return;await api('/api/security/avatar',{method:'PUT',body:JSON.stringify({image:''})});renderAvatar('');}));
  $('lock-app').addEventListener('click',()=>opts.logout(true));
  for(const id of ['enroll-cancel','remove-key-cancel'])$(id).addEventListener('click',()=>{const d=$(id==='enroll-cancel'?'enroll-dialog':'remove-key-dialog');d.querySelector('form').reset();d.close();});
  for(const id of ['enroll-dialog','remove-key-dialog'])$(id).addEventListener('close',()=>$(id).querySelector('form').reset());
  for(const ev of ['pointerdown','keydown','touchstart','wheel'])window.addEventListener(ev,event=>{
    if(!event.isTrusted||!authStore.session||document.hidden||checkIdle())return;hasActivity=true;
    if(Date.now()-lastTouch>1500){authStore.touch();lastTouch=Date.now();}
  },{passive:true,capture:true});
  setInterval(async()=>{if(!authStore.session||checkIdle()||document.hidden||!hasActivity||pinging||Date.now()-lastPing<45000)return;
    pinging=true;hasActivity=false;try{await post('/api/security/activity',{});lastPing=Date.now();}catch(e){if(e.status===401)opts.logout(true);}finally{pinging=false;}
  },5000);
  document.addEventListener('visibilitychange',()=>{document.documentElement.classList.toggle('fm-privacy',document.hidden);if(!document.hidden)checkIdle();});
  window.addEventListener('pageshow',()=>checkIdle());
  // Reload other open tabs when persistent session disappears or switches accounts.
  window.addEventListener('storage',e=>{if(e.key!=='fm8_session' || !authStore.token)return;let a,b;try{a=JSON.parse(e.oldValue);b=JSON.parse(e.newValue);}catch{}if(a?.id!==b?.id&&!sessionStorage.getItem('fm8_session')){document.getElementById('app-shell').classList.add('hidden');location.reload();}});
}
