// Cache only the explicit offline notice; never cache market prices, AI or API responses.
const CACHE = "daily-basket-offline-v1";
const OFFLINE = "/offline.html";

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(CACHE).then((cache) => cache.add(OFFLINE)));
  self.skipWaiting();
});
self.addEventListener("activate", (event) => {
  event.waitUntil((async () => {
    const names = await caches.keys();
    await Promise.all(names.filter((name) => name.startsWith("daily-basket-offline-") && name !== CACHE).map((name) => caches.delete(name)));
    await self.clients.claim();
  })());
});
self.addEventListener("fetch", (event) => {
  const req = event.request;
  if (req.method !== "GET" || req.mode !== "navigate" || new URL(req.url).origin !== self.location.origin) return;
  // A live 4xx/5xx remains visible, and only a transport failure gets the offline page.
  event.respondWith(fetch(req).catch(async () => {
    const cached = await caches.match(OFFLINE, {cacheName: CACHE});
    return cached || new Response("Offline. Reconnect to view current prices.", {
      status: 503, headers: {"Content-Type": "text/plain; charset=utf-8"}
    });
  }));
});
