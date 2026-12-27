// The service worker (design D9). VERSION is a content hash of the precached
// files, written by `mise run shop:version`; tests/app/test_shop_files.py
// checks it and that PRECACHE names exactly the folder's files, plus
// config.js, minus sw.js and vendor/README.md. Never edit VERSION by hand.
const VERSION = "252a5ad76f35";
const PRECACHE = [
  "adds.js",
  "amazon-mark.png",
  "app.js",
  "auth.js",
  "cache.js",
  "candidates.js",
  "cart.js",
  "cover.js",
  "creators.js",
  "edit.js",
  "entry-form.js",
  "entry.js",
  "i18n.js",
  "icon-180.png",
  "icon-192.png",
  "icon-512.png",
  "icon-maskable-512.png",
  "idb.js",
  "index.html",
  "isbn.js",
  "kana.js",
  "lists.js",
  "manifest.json",
  "photo.js",
  "press.js",
  "purchase-rows.js",
  "purchases.js",
  "receipt.js",
  "scan.js",
  "search.js",
  "shop.css",
  "sync.js",
  "triage.js",
  "vendor/barcode-detector.iife.js",
  "vendor/supabase.js",
  "vendor/zxing_reader.wasm",
  "config.js"
];

const CACHE = `shop-${VERSION}`;

// A response that followed a redirect can't answer a navigation (Safari:
// "Response served by service worker has redirections"), and euterpe's `ts`
// serves index.html as a 301 to the folder (#260). So the copy stored is a
// fresh response with the same body and headers, without the redirect.
async function unredirected(response) {
  if (!response.redirected) return response;
  return new Response(await response.blob(), {
    status: response.status,
    statusText: response.statusText,
    headers: response.headers,
  });
}

// A failed fetch fails the install, and the worker already active stays. Its
// cache is never deleted here: VERSION hashes the precached files but not this
// one, so a change to sw.js alone installs into the active worker's cache name,
// replacing each file in place.
async function precache() {
  const cache = await caches.open(CACHE);
  await Promise.all(
    PRECACHE.map(async (url) => {
      // cache: "reload" bypasses the HTTP cache, so a new VERSION never
      // stores a stale file the browser kept from the old one.
      const request = new Request(url, { cache: "reload" });
      const response = await fetch(request);
      if (!response.ok) throw new TypeError(`${url}: HTTP ${response.status}`);
      await cache.put(request, await unredirected(response));
    }),
  );
}

self.addEventListener("install", (event) => {
  event.waitUntil(precache().then(() => self.skipWaiting()));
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
