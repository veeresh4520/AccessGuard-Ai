import { test, expect } from "@playwright/test";
import path from "path";
import fs from "fs";

const SHOT_DIR = path.join(__dirname, "screenshots");
const API_BASE = process.env.E2E_API_URL || "http://localhost:8000";

test.beforeAll(() => {
  fs.mkdirSync(SHOT_DIR, { recursive: true });
});

test("AccessGuard AI core UI & Phase 7.1 flow screenshots", async ({ page, request }, testInfo) => {
  const isMobile = testInfo.project.name.includes("mobile");
  const tag = isMobile ? "mobile" : "desktop";
  const consoleErrors: string[] = [];
  page.on("console", (msg) => {
    if (msg.type() === "error") consoleErrors.push(msg.text());
  });

  // 1. Landing page (warm cream & green design check)
  await page.goto("/");
  await expect(page.getByText(/Find what breaks before your users do/i)).toBeVisible();
  await page.screenshot({ path: path.join(SHOT_DIR, `landing-${tag}.png`), fullPage: false });

  // 2. Register a fresh synthetic user via real FastAPI backend, then sign in via real UI
  const uniq = `${Date.now()}_${Math.floor(Math.random() * 10000)}`;
  const email = `pw_${uniq}@example.com`;
  const username = `pw_${uniq}`.slice(0, 24);
  const password = "StrongPwTest!2026";

  const reg = await request.post(`${API_BASE}/api/v1/auth/register`, {
    data: { email, username, password },
  });
  expect(reg.status()).toBe(201);

  await page.goto("/login");
  await page.getByLabel(/email/i).fill(email);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByRole("button", { name: /^sign in$/i }).click();
  await page.waitForURL(/\/dashboard|\/projects/, { timeout: 15_000 });

  // 3. Dashboard screenshot (real backend connection status & HttpOnly cookie session)
  await page.goto("/dashboard");
  await page.waitForLoadState("networkidle");
  await page.screenshot({ path: path.join(SHOT_DIR, `dashboard-${tag}.png`), fullPage: false });

  // 4. Issue Explorer & Monaco Diff Fixes screenshots
  await page.goto("/issues");
  await page.waitForLoadState("networkidle");
  await page.screenshot({ path: path.join(SHOT_DIR, `issues-${tag}.png`), fullPage: false });

  await page.goto("/fixes");
  await page.waitForLoadState("networkidle");
  await page.screenshot({ path: path.join(SHOT_DIR, `fixes-${tag}.png`), fullPage: false });

  const unexpected = consoleErrors.filter((e) => !e.includes("401"));
  expect(unexpected).toEqual([]);
});
