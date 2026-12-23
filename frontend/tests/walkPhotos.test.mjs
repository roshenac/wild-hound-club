import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const read = path => readFileSync(new URL(path, import.meta.url));
const walks = JSON.parse(read("../../backend/assets/uk_walks.json"));
const photos = JSON.parse(read("../src/lib/walkPhotos.json"));

test("every catalogue walk has a local JPEG and a linked credit", () => {
  assert.deepEqual(Object.keys(photos).sort(), walks.map(w => w.seed_key).sort());
  for (const {seed_key} of walks) {
    const p = photos[seed_key];
    assert.equal(p.src, "/walks/" + seed_key.slice(5) + ".jpg");
    assert.equal(read("../public" + p.src).readUInt16BE(), 0xffd8);
    assert.ok(p.author && p.title && p.alt);
    assert.equal(new URL(p.source).hostname, "commons.wikimedia.org");
    if (p.licence === "Public domain") continue;
    const [, type, version] = p.licence.split(" ");
    assert.ok(["BY", "BY-SA"].includes(type));
    assert.equal(p.licenceUrl.replace(/\/$/, ""), "https://creativecommons.org/licenses/" + type.toLowerCase() + "/" + version);
  }
});
