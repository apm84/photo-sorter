// Photo Sorter service worker. Caches the page shell (pages, scripts, styles, icons) only.
// /api/, thumbnails, previews, full images, faces and videos are never cached by the worker.
// Everything handled here is network first, so updates show straight away; the cache is an offline fallback.
const CACHE = "ps-shell-v1";
const SHELL = ["/", "/static/style.css", "/static/common.js", "/manifest.webmanifest", "/static/icons/icon-192.png"];
const NEVER = ["/api/", "/thumb/", "/preview/", "/full/", "/face/", "/video"];

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(SHELL)).then(() => self.skipWaiting()));
});
self.addEventListener("activate", (e) => {
  e.waitUntil(caches.keys().then((keys) => Promise.all(keys.filter((k) => k.startsWith("ps-shell-") && k !== CACHE)
    .map((k) => caches.delete(k)))).then(() => self.clients.claim()));
});
self.addEventListener("fetch", (e) => {
  const req = e.request;
  const url = new URL(req.url);
  if (req.method !== "GET" || url.origin !== self.location.origin) return;
  if (NEVER.some((p) => url.pathname.startsWith(p))) return;
  const isShell = req.mode === "navigate" || url.pathname.startsWith("/static/") || url.pathname === "/manifest.webmanifest";
  if (!isShell || url.pathname === "/sw.js") return;
  e.respondWith(fetch(req).then((res) => {
    if (res.ok && res.type === "basic") { const copy = res.clone(); caches.open(CACHE).then((c) => c.put(req, copy)); }
    return res;
  }).catch(async () => (await caches.match(req)) || (req.mode === "navigate" ? await caches.match("/") : undefined) || Response.error()));
});
