import { createHash } from 'node:crypto'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'
import type { Plugin } from 'vite'

/** Arquivos de public/ que também entram no cache offline. */
const PUBLIC_FILES = [
  'favicon.png',
  'apple-touch-icon.png',
  'icon-192.png',
  'icon-512.png',
  'manifest.webmanifest',
]

/**
 * Gera dist/sw.js com a lista de todos os arquivos do build, para que o app
 * funcione sem internet depois da primeira visita.
 */
function offlineServiceWorker(): Plugin {
  return {
    name: 'asteria-offline-sw',
    apply: 'build',
    enforce: 'post',
    generateBundle(_options, bundle) {
      const files = Object.keys(bundle).filter((f) => !f.endsWith('.map'))
      const assets = ['./', ...[...files, ...PUBLIC_FILES].map((f) => `./${f}`)]
      const version = createHash('sha256').update(assets.join('\n')).digest('hex').slice(0, 12)
      const source = `/* Gerado no build — não edite. */
const CACHE = 'asteria-${version}'
const ASSETS = ${JSON.stringify(assets)}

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
`
      this.emitFile({ type: 'asset', fileName: 'sw.js', source })
    },
  }
}

// https://vite.dev/config/
export default defineConfig({
  base: '/asteria-solo-bot/',
  devtools: {
    // Remove this `apply` property to enable devtools for build as well
    apply: 'serve',
  },
  plugins: [react(), offlineServiceWorker()],
})
