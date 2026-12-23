import assert from "node:assert/strict";
import test from "node:test";
import { notificationDestination } from "../src/lib/notificationDestination.ts";

for (const source of ["bell", "list"]) {
  test(source + " distinguishes paid membership from first sign-in", () => {
    const text = "Welcome to Wild Hound Club membership — every skill is now unlocked for your dogs.";
    assert.equal(notificationDestination({ text, link: "/skills" }, source), "/skills");
    assert.equal(notificationDestination({ text }, source), "/skills");
    assert.equal(notificationDestination({ text: "Welcome to Wild Hound Club! Add your dog." }, source), "/welcome");
    assert.equal(notificationDestination({ text: "Another update", link: "/shop" }, source),
      source === "bell" ? "/notifications" : "/shop");
  });
}
