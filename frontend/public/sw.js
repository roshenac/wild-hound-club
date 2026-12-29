/* Wild Hound Club service worker — network first, cached copy when offline. */
const SHELL = "whc-shell-v3";
const API = "whc-api-v3";
const PRECACHE = ["/", "/manifest.webmanifest", "/api/brand/logo-192.png", "/api/brand/logo-512.png"];

self.addEventListener("install", (event) => {
  self.skipWaiting();
  event.waitUntil(caches.open(SHELL).then((c) => c.addAll(PRECACHE)).catch(() => undefined));
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) => Promise.all(keys.filter((k) => k.startsWith("whc-") && ![SHELL, API].includes(k)).map((k) => caches.delete(k))))
      .then(() => self.clients.claim()),
  );
});

self.addEventListener("push", (event) => {
  let payload = {};
  try { payload = event.data ? event.data.json() : {}; } catch { payload = {}; }
  const target = new URL(payload.url || "/admin", self.location.origin);
  if (target.origin !== self.location.origin) target.href = new URL("/admin", self.location.origin).href;
  event.waitUntil(self.registration.showNotification(payload.title || "Wild Hound Club", {
    body: payload.body || "You have a new update.",
    icon: "/api/brand/logo-192.png",
    badge: "/api/brand/logo-192.png",
    data: { url: target.href },
  }));
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const target = new URL(event.notification.data?.url || "/admin", self.location.origin);
  if (target.origin !== self.location.origin) target.href = new URL("/admin", self.location.origin).href;
  event.waitUntil((async () => {
    const windows = await self.clients.matchAll({ type: "window", includeUncontrolled: true });
    const existing = windows.find((client) => new URL(client.url).origin === self.location.origin);
    if (existing) {
      await existing.navigate(target.href);
      return existing.focus();
    }
    return self.clients.openWindow(target.href);
  })());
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
    if (res.ok && !res.redirected && res.type === "basic") {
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
  // Cache only non-personal, explicitly named resources. Do not persist account
  // responses, admin HTML, signed URLs, checkout redirects or exports.
  if (p.startsWith("/api/")) {
    if (!url.search && (p === "/api/config" || p.startsWith("/api/brand/"))) {
      event.respondWith(networkFirst(request, API));
    }
    return;
  }
  if (url.search || p.startsWith("/django-admin") || p.startsWith("/payment/")) return;
  if (request.mode === "navigate") {
    event.respondWith(networkFirst(request, SHELL, "/"));
    return;
  }
  if (["script", "style", "font", "image", "manifest"].includes(request.destination)) {
    event.respondWith(networkFirst(request, SHELL));
  }
});
