#!/usr/bin/env node
// Live end-to-end smoke test for standalone WACZ and MultiWACZ dependency replay on Ubuntu 24.04.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { chromium } = require("playwright");

const base = (process.env.ARCHIVE_SITE_URL || "https://mink8594.github.io/private-web-archive/").replace(/\/?$/, "/");
const output = process.env.ARCHIVE_SCREENSHOT_DIR || process.env.RUNNER_TEMP || "/tmp";
const requests = [];

async function verifyReplay(browser, file, archivedUrl, label) {
  const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
  page.on("response", response => {
    const u = response.url();
    if (/\.wacz(?:$|\?)/i.test(u)) requests.push({ label, url: u, status: response.status() });
  });
  const errors = [];
  page.on("pageerror", error => errors.push(error.message));
  const target = new URL("replay.html", base);
  target.searchParams.set("file", file);
  target.hash = new URLSearchParams({ url: archivedUrl }).toString();
  await page.goto(target.toString(), { waitUntil: "domcontentloaded", timeout: 60000 });
  await page.waitForFunction(() => {
    const el = document.querySelector("replay-web-page");
    return !!(el && el.getAttribute("source") && el.shadowRoot);
  }, { timeout: 60000 });
  await page.waitForTimeout(18000);
  const component = await page.locator("replay-web-page").evaluate(el => ({
    source: el.getAttribute("source"),
    url: el.getAttribute("url"),
    shadowText: (el.shadowRoot?.textContent || "").slice(0, 1000)
  }));
  assert.ok(component.source, label + ": brak źródła replay");
  if (label === "multiwacz-with-dependency") assert.ok(component.source.includes("/archives/replay-manifests/"), "Migawka zależna nie używa manifestu MultiWACZ: " + component.source);
  assert.ok(component.url === archivedUrl, label + ": nie ustawiono żądanego adresu");
  const frameData = [];
  for (const frame of page.frames()) {
    if (frame === page.mainFrame()) continue;
    const body = await frame.locator("body").innerText().catch(() => "");
    const imageCount = await frame.locator("img").count().catch(() => 0);
    frameData.push({ url: frame.url(), textLength: body.trim().length, imageCount, sample: body.trim().slice(0, 160) });
  }
  const visible = frameData.some(x => x.textLength > 20 || x.imageCount > 0);
  assert.ok(visible, label + ": ReplayWeb.page nie wyświetlił treści strony; frames=" + JSON.stringify(frameData));
  assert.deepEqual(errors, [], label + ": błędy JavaScript");
  const safe = label.replace(/[^a-z0-9-]/gi, "-");
  await page.screenshot({ path: path.join(output, safe + ".png"), fullPage: true });
  console.log(JSON.stringify({ label, source: component.source, archivedUrl, frameData }, null, 2));
  await page.close();
}

(async () => {
  fs.mkdirSync(output, { recursive: true });
  const browser = await chromium.launch({ headless: true, args: ["--no-sandbox"] });
  try {
    await verifyReplay(browser, "taniecerotycznygdansk-2026-12-30-51.wacz",
      "https://taniecerotycznygdansk.pl/grafik.htm", "standalone-latest");
    await verifyReplay(browser, "taniecerotycznygdansk-2026-12-29.wacz",
      "https://taniecerotycznygdansk.pl/stronaglowna.htm", "multiwacz-with-dependency");
    const statuses = requests.map(x => x.status);
    assert.ok(statuses.includes(206), "Brak odpowiedzi HTTP 206 dla żądań Range WACZ: " + JSON.stringify(requests));
    console.log("WACZ range requests:", JSON.stringify(requests));
  } finally {
    await browser.close();
  }
})().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
