// Install and update lifecycle. No financial data or credentials are stored here.
const $ = (id) => document.getElementById(id);
const installButtons = [...document.querySelectorAll('[data-pwa-install]')];
const standalone = matchMedia('(display-mode: standalone)');
const isInstalled = () => standalone.matches || navigator.standalone === true;
let installPrompt = null;
function refreshInstall() { installButtons.forEach(b => b.classList.toggle('hidden', isInstalled())); }
refreshInstall(); standalone.addEventListener('change', refreshInstall);
window.addEventListener('beforeinstallprompt', event => { event.preventDefault(); installPrompt = event; refreshInstall(); });
window.addEventListener('appinstalled', () => { installPrompt = null; installButtons.forEach(b => b.classList.add('hidden')); });
for (const button of installButtons) button.addEventListener('click', async () => {
  if (isInstalled()) return;
  if (installPrompt) {
    const prompt = installPrompt; installPrompt = null;
    try { await prompt.prompt(); await prompt.userChoice; return; } catch { /* manual instructions below */ }
  }
  const ios = /iPad|iPhone|iPod/.test(navigator.userAgent) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
  const android = /Android/i.test(navigator.userAgent);
  $('pwa-install-help').textContent = ios ? 'Mở trang này bằng Safari → Chia sẻ → Thêm vào màn hình chính → bật Mở dưới dạng ứng dụng web nếu có → Thêm.' : android ? 'Mở trang này bằng Chrome → menu ⋮ → Cài đặt ứng dụng hoặc Thêm vào màn hình chính → Cài đặt.' : 'Mở trang bằng Chrome hoặc Edge và chọn biểu tượng Cài đặt trên thanh địa chỉ hoặc mục Cài đặt ứng dụng trong menu trình duyệt.';
  $('pwa-install-dialog').showModal();
});
function syncNetwork() { $('pwa-network').classList.toggle('hidden', navigator.onLine); }
window.addEventListener('offline', syncNetwork); window.addEventListener('online', syncNetwork); syncNetwork();
const CURRENT_VERSION='1.0.8', CURRENT_REVISION='__BUILD_REVISION__';
let registration; let reloadRequested = false; let latest=null;
function showUpdate() {
  $('update-version').textContent=latest ? `Phiên bản mới nhất: v${latest.version}` : 'Có bản build mới';
  $('update-notes').textContent=latest?.notes?.length ? latest.notes.slice(0,6).join(' · ') : 'Lưu các thay đổi trước khi tải lại.';
  $('pwa-update').classList.remove('hidden');
}
async function fetchRelease(){
  const res=await fetch('/version.json',{cache:'no-store'}); if(!res.ok)throw Error('Không đọc được phiên bản');
  const release=await res.json();if(typeof release.version!=='string'||typeof release.revision!=='string'||!Array.isArray(release.notes))throw Error('Thông tin phiên bản không hợp lệ');
  latest=release;const changed=release.version!==CURRENT_VERSION||release.revision!==CURRENT_REVISION;
  $('release-status').textContent=`Hiện tại: v${CURRENT_VERSION} · Mới nhất: v${release.version}`;
  $('release-notes').textContent=release.notes.filter(n=>typeof n==='string').slice(0,6).join(' · ');
  if(changed)showUpdate();return changed;
}
function notice(text) { const n = document.createElement('div'); n.className = 'toast'; n.textContent = text; $('toast-root').append(n); setTimeout(() => n.remove(), 4000); }
function watch(worker) { worker?.addEventListener('statechange', () => { if (worker.state === 'installed' && navigator.serviceWorker.controller) showUpdate(); }); }
async function checkUpdate(manual = false) {
  if (!navigator.onLine) { if (manual) notice('Chưa thể kiểm tra cập nhật. Hãy kiểm tra kết nối.'); return; }
  let changed=false, success=false;
  try { changed=await fetchRelease();success=true; } catch { /* old deploy or offline */ }
  try { if(registration){await registration.update();success=true;if(registration.waiting){showUpdate();changed=true;}} } catch { /* metadata can still indicate new version */ }
  if(manual&&!changed)notice(success?'Đã kiểm tra. Nếu có bản mới, ứng dụng sẽ thông báo.':'Không thể kiểm tra cập nhật. Vui lòng thử lại.');
}
$('pwa-check-update').addEventListener('click', () => checkUpdate(true));
$('pwa-update-dismiss').addEventListener('click', () => $('pwa-update').classList.add('hidden'));
$('pwa-update-btn').addEventListener('click', () => {
  if (document.querySelector('dialog[open]')) { notice('Hãy hoàn tất hoặc đóng biểu mẫu trước khi cập nhật.'); return; }
  if (!confirm('Đã lưu mọi thay đổi chưa? Tải lại ứng dụng để cập nhật phiên bản mới.')) return;
  if (registration?.waiting) { reloadRequested = true; registration.waiting.postMessage({ type: 'ACTIVATE_UPDATE' }); }
  else location.reload();
});
if ('serviceWorker' in navigator && window.isSecureContext) {
  navigator.serviceWorker.addEventListener('controllerchange', () => { if (reloadRequested) { reloadRequested = false; location.reload(); } });
  navigator.serviceWorker.register('/sw.js', { scope: '/', updateViaCache: 'none' }).then(reg => {
    registration = reg; if (reg.waiting && navigator.serviceWorker.controller) showUpdate(); watch(reg.installing);
    reg.addEventListener('updatefound', () => watch(reg.installing));
    checkUpdate();
  }).catch(() => { /* Normal web access works even if SW registration fails. */ });
}

checkUpdate();
document.addEventListener('visibilitychange',()=>{if(!document.hidden)checkUpdate();});
window.addEventListener('online',()=>checkUpdate());
setInterval(()=>{if(!document.hidden)checkUpdate();},30*60*1000);
