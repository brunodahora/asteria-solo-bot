/* Gerado no build — não edite. */
const CACHE = 'asteria-7eaa8b5a9d7e'
const ASSETS = ["./","./assets/index-Db9Xt67u.js","./assets/index-D8eRPUqc.css","./assets/logo-BRjQai-t.webp","./assets/manual_solo_v2-xTfOh_2f.pdf","./assets/orbitron-latin-700-normal-BwsN7IPU.woff2","./assets/rajdhani-latin-500-normal-Bo6qrzeI.woff2","./assets/rajdhani-latin-600-normal-BvlozVXR.woff2","./assets/rajdhani-latin-700-normal-fdDyYGpp.woff2","./index.html","./favicon.png","./apple-touch-icon.png","./icon-192.png","./icon-512.png","./manifest.webmanifest"]

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE).then((c) => c.addAll(ASSETS)).then(() => self.skipWaiting()),
  )
})

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) =>
        Promise.all(
          keys.filter((k) => k.startsWith('asteria-') && k !== CACHE).map((k) => caches.delete(k)),
        ),
      )
      .then(() => self.clients.claim()),
  )
})

self.addEventListener('fetch', (event) => {
  const req = event.request
  if (req.method !== 'GET' || new URL(req.url).origin !== self.location.origin) return
  if (req.mode === 'navigate') {
    // Rede primeiro para pegar versões novas; cache quando estiver offline.
    event.respondWith(fetch(req).catch(() => caches.match('./', { ignoreVary: true })))
    return
  }
  // ignoreVary: o servidor pode mandar "Vary: Origin" e os scripts type=module
  // pedem com Origin, o que faria o cache não bater.
  event.respondWith(caches.match(req, { ignoreVary: true }).then((hit) => hit || fetch(req)))
})
