import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";

test("offline cache drops old data and bypasses private URLs", async () => {
  const listeners = {}, removed = [];
  const origin = "https://wildhound.club";
  vm.runInNewContext(readFileSync(new URL("../public/sw.js", import.meta.url), "utf8"), {
    URL, self: { location: {origin}, clients: {claim() {}}, addEventListener(name, handler) { listeners[name] = handler; } },
    caches: { keys: async () => ["whc-shell-v2", "whc-api-v2", "other"], delete: key => removed.push(key) },
    fetch: async () => ({ok: false}),
  });
  let done;
  listeners.activate({waitUntil(p) { done = p; }});
  await done;
  assert.deepEqual(removed, ["whc-shell-v2", "whc-api-v2"]);
  function handles(path) {
    let handled = false;
    listeners.fetch({request: {url: origin + path, method: "GET", mode: "navigate"}, respondWith() {handled = true;}});
    return handled;
  }
  for (const path of ["/api/me", "/api/me/export", "/api/guide/medical-card/1", "/api/guide/emergency-plan", "/django-admin/", "/?code=test", "/api/brand/logo.png?token=test"]) assert.equal(handles(path), false, path);
  assert.equal(handles("/api/brand/logo.png"), true);
});
