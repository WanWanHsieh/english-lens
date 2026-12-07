// english-lens 離線快取：讓加到主畫面的 App 沒網路也打得開畫面（辨識、翻譯仍要連線）。
// - 頁面（index.html）：先抓網路，新版下次打開就生效；沒網路才用快取
// - /assets/：Vite 產生的檔名帶雜湊、內容不會變，有快取就直接用
// - /api/ 和其他網域：一律不碰，交給瀏覽器
const CACHE = 'english-lens-v1'
const SHELL = [
  '/',
  '/manifest.webmanifest',
  '/favicon.svg',
  '/icons/icon-192.png',
  '/icons/icon-512.png',
]
// 每次部署都會多一批帶雜湊的檔案，舊的超過這個數量就刪掉
const MAX_ASSETS = 60

self.addEventListener('install', (event) => {
  const fresh = SHELL.map((url) => new Request(url, { cache: 'reload' }))
  event.waitUntil(
    caches
      .open(CACHE)
      .then((cache) => cache.addAll(fresh))
      .then(() => self.skipWaiting()),
  )
})

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) =>
        Promise.all(keys.filter((key) => key !== CACHE).map((key) => caches.delete(key))),
      )
      .then(() => self.clients.claim()),
  )
})

async function trimAssets(cache) {
  const keys = (await cache.keys()).filter((req) =>
    new URL(req.url).pathname.startsWith('/assets/'),
  )
  const extra = keys.length - MAX_ASSETS
  for (let i = 0; i < extra; i += 1) await cache.delete(keys[i])
}

// 存快取失敗（例如空間不足）不影響這次回應
async function save(cache, key, response) {
  try {
    await cache.put(key, response)
    return true
  } catch {
    return false
  }
}

async function cacheFirst(request) {
  const cache = await caches.open(CACHE)
  const hit = await cache.match(request)
  if (hit) return hit
  const response = await fetch(request)
  if (response.ok && (await save(cache, request, response.clone()))) await trimAssets(cache)
  return response
}

async function networkFirst(request) {
  const cache = await caches.open(CACHE)
  try {
    // 換頁的 request 不能帶參數重送，所以用網址重新抓
    const target = request.mode === 'navigate' ? request.url : request
    const response = await fetch(target, { cache: 'no-cache' })
    if (request.mode === 'navigate') {
      // 轉址過的回應不能直接交給換頁，要讓瀏覽器自己轉過去
      if (response.redirected) return Response.redirect(response.url)
      // 換頁存成 '/'：SPA 每個網址都是同一份 index.html；直接開圖示或 JSON 時不能蓋掉它
      const type = response.headers.get('content-type') ?? ''
      if (response.ok && type.includes('text/html')) await save(cache, '/', response.clone())
    } else if (response.ok) {
      await save(cache, request, response.clone())
    }
    return response
  } catch (error) {
    const hit = await cache.match(request.mode === 'navigate' ? '/' : request, {
      ignoreSearch: true,
    })
    if (hit) return hit
    throw error
  }
}

self.addEventListener('fetch', (event) => {
  const { request } = event
  if (request.method !== 'GET') return
  const url = new URL(request.url)
  if (url.origin !== self.location.origin) return
  if (url.pathname.startsWith('/api/')) return
  if (url.pathname.startsWith('/assets/')) {
    event.respondWith(cacheFirst(request))
    return
  }
  event.respondWith(networkFirst(request))
})
