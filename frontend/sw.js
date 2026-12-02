// Network-only for app/API requests, offline fallback for same-origin navigation.
// The cloud build replaces the revision with a content hash of all published files.
const CACHE = 'family-money-offline-1.0.8-__BUILD_REVISION__';
const OFFLINE = '/offline.html';
self.addEventListener('install', event => {
  event.waitUntil(caches.open(CACHE).then(cache => cache.add(new Request(OFFLINE, { cache: 'reload' }))));
});
self.addEventListener('activate', event => {
  event.waitUntil((async () => {
    for (const key of await caches.keys()) if (key.startsWith('family-money-offline-') && key !== CACHE) await caches.delete(key);
    await self.clients.claim();
  })());
});
self.addEventListener('message', event => { if (event.data?.type === 'ACTIVATE_UPDATE') event.waitUntil(self.skipWaiting()); });
self.addEventListener('fetch', event => {
  const request = event.request;
  const url = new URL(request.url);
  if (request.method !== 'GET' || url.origin !== self.location.origin || url.pathname === '/api' || url.pathname.startsWith('/api/') || request.headers.has('Authorization')) return;
  if (request.mode !== 'navigate') return;
  event.respondWith(fetch(request).catch(async () => (await (await caches.open(CACHE)).match(OFFLINE)) || Response.error()));
});
