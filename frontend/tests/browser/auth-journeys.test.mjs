import assert from "node:assert/strict";
import { createRequire } from "node:module";
import test from "node:test";

const require = createRequire(import.meta.url);
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || "playwright");
const baseUrl = process.env.BROWSER_TEST_BASE_URL || "http://127.0.0.1:8080";

test("a new member can submit a registration request and sees the review timeframe", async () => {
  const browser = await chromium.launch({ headless: true });
  try {
    const page = await browser.newPage();
    let submitted;
    await page.route("**/api/signup-status", (route) => route.fulfill({ json: { open: true } }));
    await page.route("**/api/auth/csrf**", (route) => route.fulfill({ json: { csrfToken: "browser-test-token" } }));
    await page.route("**/api/auth/register**", async (route) => {
      submitted = route.request().postDataJSON();
      await route.fulfill({ status: 202, json: { request_pending: true, already_pending: false } });
    });

    await page.goto(`${baseUrl}/sign-up`);
    await page.getByLabel("First name").fill("Molly");
    await page.getByLabel("Last name").fill("Example");
    await page.getByLabel("Email").fill("molly@example.test");
    const response = page.waitForResponse((candidate) => candidate.url().includes("/api/auth/register") && candidate.request().method() === "POST");
    await page.getByRole("button", { name: "Send registration request" }).click();
    assert.equal((await response).status(), 202);
    await page.getByRole("heading", { name: "Request sent" }).waitFor();
    await page.getByText("Please allow up to 48 hours for review").waitFor();
    assert.deepEqual(submitted, { email: "molly@example.test", first_name: "Molly", last_name: "Example" });
  } finally {
    await browser.close();
  }
});

test("the sign-in form sends the keep-me-signed-in choice to the login endpoint", async () => {
  const browser = await chromium.launch({ headless: true });
  try {
    const page = await browser.newPage();
    await page.route("**/api/signup-status", (route) => route.fulfill({ json: { open: true } }));
    await page.route("**/api/auth/login?**", (route) => route.fulfill({
      status: 200,
      contentType: "text/html",
      body: "<!doctype html><title>Login handoff</title>",
    }));

    await page.goto(`${baseUrl}/sign-in`);
    await page.getByLabel("Email").fill("molly@example.test");
    await page.getByTestId("remember-me-checkbox").check();
    await page.getByRole("button", { name: "Log in" }).click();
    await page.waitForURL(/\/api\/auth\/login\?/);
    assert.equal(new URL(page.url()).searchParams.get("remember"), "1");
  } finally {
    await browser.close();
  }
});
