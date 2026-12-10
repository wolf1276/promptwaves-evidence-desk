/* Judge workflow and accessibility checks against the built local preview. */
import assert from "node:assert/strict";
import { mkdir, readFile } from "node:fs/promises";
import { createRequire } from "node:module";
const require = createRequire(import.meta.url);
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || "playwright");
const base = process.argv[2] || "http://127.0.0.1:8017";
const screenshots = process.argv[3] || "exports/ui-screenshots";
await mkdir(screenshots, { recursive: true });
const browser = await chromium.launch();
try {
  const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
  const errors = [];
  page.on("pageerror", error => errors.push(error.message));
  const status = page.locator("#status");
  const baseline = await (await page.request.get(base + "/api/export")).json();
  const wait = text => page.getByText(text, { exact: false }).first().waitFor();
  const result = page.locator("#result");
  const capture = name => page.screenshot({ path: screenshots + "/" + name + ".png", fullPage: true, style: ".work-content footer{position:static}" });
  await page.goto(base);
  await page.getByRole("heading", { level: 1 }).waitFor();
  await capture("landing-desktop");
  const start = Date.now();
  await page.getByRole("link", { name: "Open the research desk", exact: true }).first().click();
  await wait("Historical daily close");
  const ticker = page.getByRole("textbox", { name: "NSE ticker" }).or(page.getByRole("combobox", { name: "NSE ticker" }));
  await ticker.fill("TCS.NS");
  await ticker.press("Tab");
  await wait("No validated forecast for this ticker.");
  assert.equal(await page.locator("canvas").count(), 1);
  assert.match(await page.locator("#provider").innerText(), /Yahoo Finance/);
  assert.match(await page.locator("#observation").innerText(), /2026-12-09.*IST/);
  await page.goBack();
  await wait("Historical daily close");
  await page.waitForFunction(symbol => document.getElementById("symbol").value === symbol, baseline.symbol);
  await capture("research-desktop");
  await page.locator("canvas").focus();
  const tip = page.locator(".chart-tooltip");
  await tip.waitFor();
  const latest = await tip.innerText();
  await page.keyboard.press("ArrowLeft");
  assert.notEqual(await tip.innerText(), latest);
  await page.getByLabel("Date range").selectOption("20");
  await wait("20 common sessions");
  await page.getByRole("link", { name: "Methodology", exact: true }).click();
  assert.equal(await page.locator("#methodology").evaluate(details => details.open), true);
  await page.getByRole("button", { name: "Run research" }).click();
  await wait("Historical daily close");
  const citation = page.getByRole("button", { name: /INFY-Q2-REVENUE/ }).first();
  await citation.focus();
  await page.keyboard.press("Enter");
  await page.getByRole("dialog").waitFor();
  assert.match(await page.getByRole("dialog").innerText(), /Original passage.*\n.*5,145/s);
  assert.match(await page.getByRole("link", { name: "Open original source" }).getAttribute("href"), /^https:\/\/www\.infosys\.com/);
  await page.keyboard.press("Escape");
  await page.getByRole("dialog").waitFor({ state: "hidden" });
  assert.equal(await citation.evaluate(button => button === document.activeElement), true);
  await page.getByRole("link", { name: "Judge Mode", exact: true }).click();
  const claim = page.getByLabel("Headline or passage");
  await claim.fill("   ");
  await page.getByRole("button", { name: "Review & rerun" }).click();
  await result.getByText(/non-empty/).waitFor();
  await claim.fill("Infosys says profit will double next quarter <b>unverified</b>");
  await page.getByRole("button", { name: "Review & rerun" }).click();
  await result.getByText("Unverified · Excluded").waitFor();
  assert.match(await result.innerText(), /Forecast · 50% → 50%.*Paper exposure · 0% → 0%/s);
  assert.match(await result.innerText(), /Frozen baseline unchanged/);
  assert.deepEqual(await (await page.request.get(base + "/api/export")).json(), baseline);
  await capture("judge-desktop");
  await page.getByRole("link", { name: "Portfolio", exact: true }).click();
  await wait("No positions met the promotion gate");
  await wait("At hypothetical 10% exposure");
  const [download] = await Promise.all([
    page.waitForEvent("download"),
    page.getByRole("button", { name: "Download forecast + portfolio JSON" }).click(),
  ]);
  const exportData = JSON.parse(await readFile(await download.path(), "utf8"));
  assert.deepEqual(exportData.baseline, baseline);
  assert.equal(exportData.symbol, baseline.symbol);
  assert.equal(exportData.scenario.source_id, "RBI-MPC-2026-12-04");
  assert.equal(exportData.scenario.scenarios.length, 3);
  console.log("Judge flow including ticker switch, citation, pasted claim and export:", Math.round((Date.now() - start) / 1000), "seconds (automated)");
  await capture("portfolio-desktop");
  await page.goto(base + "/desk?view=judge");
  await page.getByRole("button", { name: "Try a cited filing" }).click();
  await result.getByText("Matched issuer evidence").waitFor();
  await page.getByRole("button", { name: "Try an altered claim" }).click();
  await result.getByText("Unverified · Excluded").waitFor();
  await page.getByRole("button", { name: "Replay cited rate decision" }).click();
  await result.getByText("Verified historical RBI replay").waitFor();
  assert.match(await result.innerText(), /Illustrative stress only/);
  assert.equal((await page.request.post(base + "/api/review", { data: { text: "" } })).status(), 400);
  assert.equal((await page.request.post(base + "/api/review", { data: { text: "claim", source_id: [] } })).status(), 400);
  assert.equal((await page.request.get(base + "/api/index?__route=live-quote&symbol=INVALID.NS")).status(), 404);
  await page.goto(base + "/desk?symbol=INVALID.NS");
  await wait("Unsupported ticker");
  await page.goto(base + "/desk?symbol=HDFCBANK.NS");
  await wait("No evidence available");
  await page.route("**/api/live-quote?*", route => route.abort());
  await page.goto(base + "/desk");
  await wait("Quote unavailable");
  await wait("Chart data unavailable");
  await page.unroute("**/api/live-quote?*");
  await page.route("**/api/export", route => route.fulfill({ status: 503, json: { error: "Research snapshot not configured." } }));
  await page.goto(base + "/desk");
  await wait("Research snapshot not configured.");
  await page.unroute("**/api/export");
  for (const [name, overrides] of [
    ["Delayed", { market_hours_open: true, is_delayed: true }],
    ["Market closed", { market_hours_open: false, is_delayed: true }],
    ["Cached", { cached: true }],
  ]) {
    await page.route("**/api/live-quote?*", route => route.fulfill({ json: {
      source: "Browser test fixture", delay_status: name, symbol: "INFY.NS",
      symbol_quote: { symbol: "INFY.NS", last_price: 100, quote_timestamp_ist: "2026-12-09T14:55:00+05:30" },
      ...overrides,
    } }));
    await page.goto(base + "/desk");
    await wait("₹100.00");
    assert.equal(await status.innerText(), name);
    assert.match(await page.locator("#observation").innerText(), /9 Dec 2026.*IST/);
    await page.unroute("**/api/live-quote?*");
  }
  await page.setViewportSize({ width: 390, height: 844 });
  for (const [name, path, ready] of [
    ["landing", "/", "Open the demo"],
    ["research", "/desk", "Historical daily close"],
    ["judge", "/desk?view=judge", "Try a cited filing"],
    ["portfolio", "/desk?view=portfolio", "At hypothetical 10% exposure"],
  ]) {
    await page.goto(base + path);
    await wait(ready);
    if (name === "judge") {
      await page.getByRole("button", { name: "Try an altered claim" }).click();
      await result.getByText("Unverified · Excluded").waitFor();
    }
    assert.equal(await page.locator("h1").count(), 1, name);
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true, name);
    if (name !== "landing") assert.equal(await page.locator("nav a").count(), 4, name);
    await capture(name + "-mobile");
  }
  await page.goto(base + "/desk");
  await page.getByRole("button", { name: /INFY-Q2-REVENUE/ }).first().click();
  const box = await page.getByRole("dialog").boundingBox();
  assert.ok(box.y > 0 && Math.abs(box.y + box.height - 844) < 3);
  await page.screenshot({ path: screenshots + "/evidence-mobile.png" });
  assert.deepEqual(errors, []);
  console.log("PASS: navigation, citation keyboard focus, review presets, rejected baseline, invalid input, export, quote states, four mobile layouts.");
} finally {
  await browser.close();
}
