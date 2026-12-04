const CACHE = "ritual-shell-v3"

self.addEventListener("install", () => {
  self.skipWaiting()
})

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) => Promise.all(keys.filter((key) => key !== CACHE).map((key) => caches.delete(key))))
      .then(() => self.clients.claim()),
  )
})

function fromNetwork(request) {
  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), 12000)
  return fetch(request, { signal: controller.signal }).finally(() => clearTimeout(timer))
}

self.addEventListener("fetch", (event) => {
  const url = new URL(event.request.url)
  if (url.origin !== self.location.origin || event.request.method !== "GET") return
  if (event.request.mode === "navigate" || url.pathname.startsWith("/api/") || !url.pathname.startsWith("/assets/")) return
  event.respondWith(
    fromNetwork(event.request)
      .then((response) => {
        if (response.ok) {
          const copy = response.clone()
          caches.open(CACHE).then((cache) => cache.put(event.request, copy)).catch(() => undefined)
        }
        return response
      })
      .catch(async () => (await caches.match(event.request)) || new Response("", { status: 504 })),
  )
})
