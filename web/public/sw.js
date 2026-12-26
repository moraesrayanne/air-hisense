// Keeps only the app's own files, so it opens fast. Answers from the API are never stored.
const CACHE = 'air-v1'

async function install() {
  const cache = await caches.open(CACHE)
  const response = await fetch('/', { cache: 'no-cache' })
  if (!response.ok) throw new Error('no page')
  const html = await response.clone().text()
  await cache.put('/', response)
  await cache.addAll([...new Set(html.match(/\/assets\/[\w.-]+/g))])
  await self.skipWaiting()
}
self.addEventListener('install', (event) => event.waitUntil(install()))

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((key) => key !== CACHE).map((key) => caches.delete(key))))
      .then(() => self.clients.claim()),
  )
})

async function page(request) {
  const cache = await caches.open(CACHE)
  try {
    const response = await fetch(request)
    if (response.ok) {
      await cache.put('/', response.clone())
      await dropOldAssets(cache, await response.clone().text())
    }
    return response
  } catch (error) {
    return (await cache.match('/')) ?? Promise.reject(error)
  }
}

async function dropOldAssets(cache, html) {
  // The page names its script and style; older versions of those two can go.
  for (const request of await cache.keys()) {
    const { pathname } = new URL(request.url)
    if (/^\/assets\/index-.*\.(js|css)$/.test(pathname) && !html.includes(pathname)) await cache.delete(request)
  }
}

async function asset(request) {
  const cache = await caches.open(CACHE)
  const saved = await cache.match(request)
  if (saved) return saved
  const response = await fetch(request)
  if (response.ok) await cache.put(request, response.clone())
  return response
}

self.addEventListener('fetch', (event) => {
  const { request } = event
  const url = new URL(request.url)
  if (request.method !== 'GET' || url.origin !== location.origin || url.pathname.startsWith('/api/')) return
  if (request.mode === 'navigate') event.respondWith(page(request))
  else if (url.pathname.startsWith('/assets/')) event.respondWith(asset(request))
})
