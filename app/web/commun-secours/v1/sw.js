/* Service worker commun des sites (interface commune v1), servi par le kit sous /sw.js.
   Le réseau d'abord : le cache ne sert que hors ligne (une vieille copie ne casse jamais une page).
   Les pages et /api passent toujours par le réseau. */
const VERSION = "commun-v1";
self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (e) => {
  e.waitUntil(caches.keys().then((cles) => Promise.all(cles.filter((k) => k !== VERSION).map((k) => caches.delete(k)))));
  self.clients.claim();
});
self.addEventListener("fetch", (e) => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || url.origin !== location.origin) return;
  if (!url.pathname.startsWith("/commun/") && !url.pathname.startsWith("/static/")) return;
  if (url.pathname.endsWith("/manifeste.json")) return;   // sert à voir qu'une nouvelle interface est là
  e.respondWith(
    fetch(e.request).then((r) => {
      if (r.ok) { const copie = r.clone(); caches.open(VERSION).then((c) => c.put(url.pathname, copie)); }
      return r;
    }).catch(() => caches.match(url.pathname).then((enCache) => enCache || Response.error()))
  );
});
