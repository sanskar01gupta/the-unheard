/* The Unheard — minimal offline shell. Never caches API replies or private data. */

const CACHE = "unheard-shell-v36";
const SHELL = [
  "/",
  "/manifest.webmanifest",
  "/static/css/tokens.css?v=36",
  "/static/css/app.css?v=36",
  "/static/js/store.js?v=36",
  "/static/js/api.js?v=36",
  "/static/js/fallback.js?v=36",
  "/static/js/voice.js?v=36",
  "/static/js/app.js?v=36",
  "/static/img/horizon.svg",
  "/static/icons/icon-192.png",
  "/static/icons/icon-512.png",
];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(CACHE).then((cache) => cache.addAll(SHELL)).then(() => self.skipWaiting())
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((key) => key !== CACHE).map((key) => caches.delete(key))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (event) => {
  const request = event.request;
  const url = new URL(request.url);

  // Never touch conversation endpoints.
  if (url.pathname.startsWith("/api/")) return;

  if (request.mode === "navigate") {
    event.respondWith(fetch(request).catch(() => caches.match("/")));
    return;
  }

  // Network first: a new deploy must never be hidden behind an old cached file.
  event.respondWith(
    fetch(request).then((response) => {
      if (response.ok && url.origin === self.location.origin) {
        const copy = response.clone();
        caches.open(CACHE).then((cache) => cache.put(request, copy));
      }
      return response;
    }).catch(() => caches.match(request))
  );
});
