// Fonts only are cached (cache-first, so the font cost is paid once per device). App code and
// index.html are never cached here: a stale bundle after a deploy is a worse failure than a
// re-download. A new build takes over at once (skipWaiting + claim) and every other cache is
// deleted, so an old worker can never keep serving an old file.
const CACHE = 'agroverse-fonts-v1'
self.addEventListener('install', () => self.skipWaiting())
self.addEventListener('activate', (e) =>
  e.waitUntil(
    caches.keys().then((ks) => Promise.all(ks.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim()),
  ),
)
self.addEventListener('fetch', (e) => {
  const req = e.request
  const url = new URL(req.url)
  if (req.method !== 'GET' || url.origin !== location.origin) return
  // Pages (index.html) always come from the network, never from any cache.
  if (req.mode === 'navigate') {
    e.respondWith(fetch(req, { cache: 'no-store' }))
    return
  }
  if (!url.pathname.startsWith('/fonts/')) return
  e.respondWith(
    caches.open(CACHE).then(async (c) => {
      const hit = await c.match(req)
      if (hit) return hit
      const res = await fetch(req)
      if (res.ok) c.put(req, res.clone())
      return res
    }),
  )
})
