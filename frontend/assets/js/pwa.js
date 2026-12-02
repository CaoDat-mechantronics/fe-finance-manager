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
let registration; let reloadRequested = false;
function showUpdate() { $('pwa-update').classList.remove('hidden'); }
function notice(text) { const n = document.createElement('div'); n.className = 'toast'; n.textContent = text; $('toast-root').append(n); setTimeout(() => n.remove(), 4000); }
function watch(worker) { worker?.addEventListener('statechange', () => { if (worker.state === 'installed' && navigator.serviceWorker.controller) showUpdate(); }); }
async function checkUpdate(manual = false) {
  if (!registration || !navigator.onLine) { if (manual) notice('Chưa thể kiểm tra cập nhật. Hãy kiểm tra kết nối.'); return; }
  try { await registration.update(); if (registration.waiting) showUpdate(); else if (manual) notice('Đã kiểm tra. Nếu có bản mới, ứng dụng sẽ thông báo.'); }
  catch { if (manual) notice('Không thể kiểm tra cập nhật. Vui lòng thử lại.'); }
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
    document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'visible') checkUpdate(); });
    window.addEventListener('online', () => checkUpdate());
    setInterval(() => { if (document.visibilityState === 'visible') checkUpdate(); }, 30 * 60 * 1000);
  }).catch(() => { /* Normal web access works even if SW registration fails. */ });
}
