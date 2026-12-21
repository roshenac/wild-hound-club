/* Wild Hound Club service worker — network first, cached copy when offline. */
const SHELL = "whc-shell-v2";
const API = "whc-api-v1";
const PRECACHE = ["/", "/manifest.webmanifest", "/api/brand/logo-192.png", "/api/brand/logo-512.png"];

self.addEventListener("install", (event) => {
  self.skipWaiting();
  event.waitUntil(caches.open(SHELL).then((c) => c.addAll(PRECACHE)).catch(() => undefined));
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) => Promise.all(keys.filter((k) => ![SHELL, API].includes(k)).map((k) => caches.delete(k))))
      .then(() => self.clients.claim()),
  );
});

function offlineJson() {
  return new Response(JSON.stringify({ detail: "You're offline. This will be available once you're back online." }), {
    status: 503,
    headers: { "Content-Type": "application/json" },
  });
}

async function networkFirst(request, cacheName, fallbackKey) {
  try {
    const res = await fetch(request);
    if (res.ok && res.type === "basic") {
      const copy = res.clone();
      caches.open(cacheName).then((c) => c.put(fallbackKey || request, copy)).catch(() => undefined);
    }
    return res;
  } catch (err) {
    const hit = await caches.match(fallbackKey || request, { ignoreVary: true });
    if (hit) return hit;
    if (request.mode === "navigate") {
      const shell = await caches.match("/", { ignoreVary: true });
      if (shell) return shell;
    }
    if (new URL(request.url).pathname.startsWith("/api/")) return offlineJson();
    throw err;
  }
}

self.addEventListener("fetch", (event) => {
  const { request } = event;
  if (request.method !== "GET") return;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;
  const p = url.pathname;
  // Sign-in traffic, large media and downloads always go straight to the network.
  if (p.startsWith("/api/__clerk") || p.startsWith("/api/clerk") || p.includes("/media/") || p.endsWith(".csv") || p.endsWith("/certificate") || p === "/api/guide/download" || p === "/api/me/export") return;
  if (p.startsWith("/api/brand/")) {
    event.respondWith(networkFirst(request, SHELL));
    return;
  }
  if (p.startsWith("/api/")) {
    event.respondWith(networkFirst(request, API));
    return;
  }
  if (request.mode === "navigate") {
    event.respondWith(networkFirst(request, SHELL, "/"));
    return;
  }
  event.respondWith(networkFirst(request, SHELL));
});
