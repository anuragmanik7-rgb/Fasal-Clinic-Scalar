// Fasal Clinic service worker: makes the site installable as an app and keeps the app shell
// available when the network drops. Prices, weather and answers always come live from the
// server (never from this cache): /api requests are not touched.
const SHELL = "fasal-shell-v1";
const SHELL_URLS = ["/", "/manifest.webmanifest", "/static/icons/icon192.png", "/static/icons/icon512.png"];

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(SHELL).then((c) => c.addAll(SHELL_URLS)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (e) => {
  e.waitUntil(
    caches.keys().then((keys) => Promise.all(keys.filter((k) => k !== SHELL).map((k) => caches.delete(k))))
      .then(() => self.clients.claim()),
  );
});

self.addEventListener("fetch", (e) => {
  const req = e.request;
  if (req.method !== "GET") return;
  const url = new URL(req.url);
  if (url.origin !== location.origin || url.pathname.startsWith("/api")) return;
  if (req.mode === "navigate") {
    // Network first, so a new version is picked up at once; the saved shell only when offline.
    e.respondWith(
      fetch(req).then((res) => {
        const copy = res.clone();
        caches.open(SHELL).then((c) => c.put("/", copy));
        return res;
      }).catch(() => caches.match("/")),
    );
  }
});
