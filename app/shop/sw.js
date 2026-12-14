// The service worker (design D9). VERSION is a content hash of the precached
// files, written by `mise run shop:version`; tests/app/test_shop_files.py
// checks it and that PRECACHE names exactly the folder's files, plus
// config.js, minus sw.js and vendor/README.md. Never edit VERSION by hand.
const VERSION = "ebce555b1b94";
const PRECACHE = [
  "adds.js",
  "app.js",
  "auth.js",
  "cache.js",
  "cart.js",
  "i18n.js",
  "icon-192.png",
  "icon-512.png",
  "idb.js",
  "index.html",
  "isbn.js",
  "lists.js",
  "manifest.json",
  "scan.js",
  "search.js",
  "shop.css",
  "sync.js",
  "vendor/barcode-detector.iife.js",
  "vendor/supabase.js",
  "vendor/zxing_reader.wasm",
  "config.js"
];

const CACHE = `shop-${VERSION}`;

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches
      .open(CACHE)
      // cache: "reload" bypasses the HTTP cache, so a new VERSION never
      // stores a stale file the browser kept from the old one.
      .then((cache) =>
        cache.addAll(PRECACHE.map((url) => new Request(url, { cache: "reload" }))),
      )
      .then(() => self.skipWaiting()),
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) =>
        Promise.all(
          keys
            .filter((key) => key.startsWith("shop-") && key !== CACHE)
            .map((key) => caches.delete(key)),
        ),
      )
      .then(() => self.clients.claim()),
  );
});

// Cache-first for the app's own files under /shop/; /rest, /auth and /storage
// pass straight to the network. The scope's root is index.html.
self.addEventListener("fetch", (event) => {
  const url = new URL(event.request.url);
  const scope = new URL(self.registration.scope);
  if (event.request.method !== "GET" || url.origin !== scope.origin) return;
  if (!url.pathname.startsWith(scope.pathname)) return;
  const path = url.pathname === scope.pathname ? "index.html" : url.pathname;
  event.respondWith(
    caches
      .open(CACHE)
      .then((cache) => cache.match(new URL(path, scope), { ignoreSearch: true }))
      .then((cached) => cached ?? fetch(event.request)),
  );
});
