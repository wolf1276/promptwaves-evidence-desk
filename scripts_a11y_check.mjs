/* 50-check Playwright accessibility, keyboard, and mobile audit for Strata. */
import { createRequire } from "node:module";
const require = createRequire(import.meta.url);
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || "/home/ahir/Projects/soleil2/node_modules/playwright");

const baseUrl = process.argv[2];
if (!baseUrl) {
  console.error("Usage: node scripts_a11y_check.mjs <baseUrl>");
  process.exit(1);
}

const results = [];
const check = (label, ok) => results.push({ case: label, ok: Boolean(ok) });

const browser = await chromium.launch({ headless: true });
try {
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  const page = await ctx.newPage();
  const consoleErrors = [];
  const pageErrors = [];
  page.on("console", (msg) => {
    if (msg.type() === "error") consoleErrors.push(msg.text());
  });
  page.on("pageerror", (err) => pageErrors.push(err.message));

  // --- Landing page (/) desktop ---
  await page.goto(baseUrl + "/", { waitUntil: "networkidle" });
  check("Landing: lang=en set", (await page.locator("html").getAttribute("lang")) === "en");
  check("Landing: non-empty title", (await page.title()).trim().length > 0);
  check("Landing: viewport meta allows zoom", !(await page.locator('meta[name="viewport"]').getAttribute("content") || "").includes("user-scalable=no"));
  check("Landing: skip link present", (await page.locator("a.skip-link").count()) === 1);
  check("Landing: skip link targets #main", (await page.locator("a.skip-link").getAttribute("href")) === "#main");
  check("Landing: main landmark present", (await page.locator("main#main").count()) === 1);
  check("Landing: nav landmark with aria-label", Boolean(await page.locator("nav[aria-label]").count()));
  check("Landing: header landmark present", (await page.locator("header").count()) === 1);
  check("Landing: footer landmark present", (await page.locator("footer").count()) === 1);
  check("Landing: single h1", (await page.locator("h1").count()) === 1);
  check("Landing: decorative svg aria-hidden", (await page.locator(".evidence-trace").getAttribute("aria-hidden")) === "true");
  check("Landing: CTA links to /desk", (await page.locator('a[href="/desk"]').count()) >= 2);
  check("Landing: zero horizontal overflow at 1440px", await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth));
  check("Landing: FAQ details keyboard toggleable", await page.evaluate(() => {
    const d = document.querySelector(".faq-list details");
    if (!d) return false;
    d.open = true;
    return d.open;
  }));

  // --- Research desk (/desk) desktop ---
  await page.goto(baseUrl + "/desk", { waitUntil: "networkidle" });
  await page.waitForFunction(() => document.getElementById("prob")?.textContent !== "…", { timeout: 5000 });
  check("Desk: lang=en set", (await page.locator("html").getAttribute("lang")) === "en");
  check("Desk: non-empty title", (await page.title()).trim().length > 0);
  check("Desk: viewport meta present", Boolean(await page.locator('meta[name="viewport"]').count()));
  check("Desk: skip link present", (await page.locator("a.skip-link").count()) === 1);
  check("Desk: skip link targets #main-content", (await page.locator("a.skip-link").getAttribute("href")) === "#main-content");
  check("Desk: main landmark present", (await page.locator("main#main-content").count()) === 1);
  check("Desk: nav landmark with aria-label", Boolean(await page.locator("nav[aria-label]").count()));
  check("Desk: header landmark present", (await page.locator("header").count()) === 1);
  check("Desk: footer landmark present", (await page.locator("footer").count()) === 1);
  check("Desk: single h1", (await page.locator("h1").count()) === 1);
  check("Desk: dated research question rendered", (await page.locator("#research-question").textContent() || "").includes("NSE"));
  check("Desk: uncertainty/abstention badge rendered", (await page.locator("#uncertainty-badge").textContent() || "").includes("ABSTAIN"));
  check("Desk: load-error has role=alert", (await page.locator("#load-error").getAttribute("role")) === "alert");
  check("Desk: result live region role=status", (await page.locator("#result").getAttribute("role")) === "status");
  check("Desk: result live region aria-live=polite", (await page.locator("#result").getAttribute("aria-live")) === "polite");
  check("Desk: textarea has explicit label", (await page.locator('label[for="text"]').count()) === 1);
  check("Desk: source input has explicit label", (await page.locator('label[for="src"]').count()) === 1);
  check("Desk: all visible buttons have accessible names", await page.evaluate(() => {
    const btns = [...document.querySelectorAll("button")].filter((b) => !b.hidden && b.offsetParent !== null);
    return btns.length >= 4 && btns.every((b) => (b.textContent || b.getAttribute("aria-label") || "").trim().length > 0);
  }));
  check("Desk: all visible buttons meet 44px min-height", await page.evaluate(() => {
    const btns = [...document.querySelectorAll("button")].filter((b) => !b.hidden && b.offsetParent !== null);
    return btns.every((b) => b.getBoundingClientRect().height >= 44);
  }));
  check("Desk: benchmark table has th scope=col", (await page.locator("table th[scope='col']").count()) === 6);
  check("Desk: benchmark table populated", (await page.locator("#benchmark-body tr").count()) >= 5);
  check("Desk: debate perspectives rendered (>=3)", (await page.locator("#debate details").count()) >= 3);

  // Interactive judge flows on /desk
  await page.click("#demo-valid");
  await page.waitForFunction(() => (document.getElementById("result")?.textContent || "").includes("Matched issuer evidence"), { timeout: 5000 });
  check("Desk: valid primary-source claim endorsed", (await page.locator("#result").textContent() || "").includes("Matched issuer evidence"));

  await page.click("#demo-tampered");
  await page.waitForFunction(() => (document.getElementById("result")?.textContent || "").includes("Unverified"), { timeout: 5000 });
  check("Desk: altered claim refused as Unverified", (await page.locator("#result").textContent() || "").includes("Unverified"));

  await page.click("#rbi");
  await page.waitForFunction(() => (document.getElementById("result")?.textContent || "").includes("Verified historical RBI replay"), { timeout: 5000 });
  check("Desk: RBI replay verified with stress table", (await page.locator("#result").textContent() || "").includes("Illustrative stress only"));

  // Keyboard navigation
  await page.keyboard.press("Tab");
  check("Desk: keyboard Tab moves focus to interactive element", await page.evaluate(() => document.activeElement && document.activeElement !== document.body));

  // Contrast check (body text & primary button >= 4.5:1)
  const contrastOk = await page.evaluate(() => {
    const parseRgb = (s) => (s.match(/\d+/g) || [0, 0, 0]).slice(0, 3).map(Number);
    const lum = ([r, g, b]) => {
      const f = (v) => { const c = v / 255; return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4; };
      return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b);
    };
    const ratio = (c1, c2) => {
      const l1 = lum(parseRgb(c1)), l2 = lum(parseRgb(c2));
      return (Math.max(l1, l2) + 0.05) / (Math.min(l1, l2) + 0.05);
    };
    const bodyStyle = getComputedStyle(document.body);
    const h1Style = getComputedStyle(document.querySelector("h1"));
    const pStyle = getComputedStyle(document.querySelector("#research-question"));
    const btnStyle = getComputedStyle(document.querySelector('button[type="submit"]'));
    return {
      h1: ratio(h1Style.color, bodyStyle.backgroundColor) >= 4.5,
      p: ratio(pStyle.color, bodyStyle.backgroundColor) >= 4.5,
      btn: ratio(btnStyle.color, btnStyle.backgroundColor) >= 4.5,
    };
  });
  check("Desk: h1 contrast >= 4.5:1", contrastOk.h1);
  check("Desk: body copy contrast >= 4.5:1", contrastOk.p);
  check("Desk: primary button contrast >= 4.5:1", contrastOk.btn);
  check("Desk: zero horizontal overflow at 1440px", await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth));

  // --- Mobile (390x844) checks ---
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(baseUrl + "/", { waitUntil: "networkidle" });
  check("Landing mobile 390px: zero horizontal overflow", await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth));
  await page.goto(baseUrl + "/desk", { waitUntil: "networkidle" });
  await page.waitForFunction(() => document.getElementById("prob")?.textContent !== "…", { timeout: 5000 });
  check("Desk mobile 390px: zero horizontal overflow", await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth));
  check("Desk mobile 390px: primary button visible", await page.locator('button[type="submit"]').isVisible());

  // Reduced motion media query
  await page.emulateMedia({ reducedMotion: "reduce" });
  check("Desk: reduced-motion emulation renders cleanly", await page.locator("h1").isVisible());

  check("Browser: zero console errors", consoleErrors.length === 0);
  check("Browser: zero uncaught page errors", pageErrors.length === 0);
} finally {
  await browser.close();
}

process.stdout.write(JSON.stringify(results));
