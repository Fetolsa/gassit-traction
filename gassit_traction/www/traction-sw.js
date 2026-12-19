/* The Gassit Way service worker: offline shell + web push. Served from /traction-sw.js with scope /traction */
const CACHE = 'gassit-traction-v4'
self.addEventListener('install', e => { self.skipWaiting() })
self.addEventListener('activate', e => { e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k !== CACHE).map(k => caches.delete(k)))).then(() => self.clients.claim())) })
self.addEventListener('fetch', e => {
  const u = new URL(e.request.url)
  if (e.request.method !== 'GET') return
  // App shell and built assets: network first, cache fallback so the app opens on poor signal
  if (u.pathname.startsWith('/traction') || u.pathname.startsWith('/assets/gassit_traction/frontend/')) {
    // The page itself is always fetched fresh (never from the browser cache), so a new release shows at once
    const req = e.request.mode === 'navigate' ? new Request(e.request.url, { cache: 'no-store', credentials: 'include' }) : e.request
    e.respondWith(fetch(req).then(r => { const c = r.clone(); caches.open(CACHE).then(x => x.put(e.request, c)); return r })
      .catch(() => caches.match(e.request).then(r => r || caches.match('/traction'))))
  }
})
self.addEventListener('push', e => {
  let d = {}
  try { d = e.data ? e.data.json() : {} } catch (_) { d = { title: 'Gassit', body: e.data && e.data.text() } }
  e.waitUntil(Promise.all([
    self.registration.showNotification(d.title || 'Gassit', {
      body: d.body || '', icon: '/assets/gassit_traction/frontend/icon-192.png', badge: '/assets/gassit_traction/frontend/badge-96.png',
      data: { url: d.url || '/traction' }, tag: 'gassit-' + Date.now(), renotify: true, silent: false,
      vibrate: [180, 80, 180, 80, 260], requireInteraction: false,
    }),
    // If the app is open, it plays the Gassit chime and refreshes
    self.clients.matchAll({ type: 'window' }).then(cs => cs.forEach(c => c.postMessage({ type: 'gassit-push', arrived: true }))),
  ]))
})
self.addEventListener('notificationclick', e => {
  e.notification.close()
  e.waitUntil(self.clients.matchAll({ type: 'window' }).then(cs => {
    for (const c of cs) if (c.url.includes('/traction')) { c.focus(); c.postMessage({ type: 'gassit-push', url: e.notification.data.url || '' }); return }
    return self.clients.openWindow(e.notification.data.url || '/traction')
  }))
})
