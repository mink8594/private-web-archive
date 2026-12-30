#!/usr/bin/env node
// Live browser verification of every indexed WACZ, all URLs in two representative
// snapshots, dependency-aware replay, HTTP Range delivery and the comparison UI.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { chromium } = require("playwright");

const base = (process.env.ARCHIVE_SITE_URL || "https://mink8594.github.io/private-web-archive/").replace(/\/?$/, "/");
const output = process.env.ARCHIVE_SCREENSHOT_DIR || process.env.RUNNER_TEMP || "/tmp";
const requests = [];
const deliveryChecks = [];
const results = [];

function preferredUrl(snapshot) {
  const pages = snapshot.pages || [];
  for (const suffix of ["/grafik.htm", "/stronaglowna.htm", "/"]) {
    const found = pages.find(u => {
      try { return new URL(u).pathname.toLowerCase().endsWith(suffix); } catch { return false; }
    });
    if (found) return found;
  }
  return pages[0] || "https://taniecerotycznygdansk.pl/grafik.htm";
}

async function visibleFrameData(page) {
  const rows = [];
  for (const frame of page.frames()) {
    if (frame === page.mainFrame()) continue;
    const data = await frame.evaluate(() => ({
      text: (document.body?.innerText || "").trim(),
      images: [...(document.images || [])].filter(img => img.complete && img.naturalWidth > 0).length,
      title: document.title
    })).catch(() => null);
    const geometry = await frame.frameElement().then(el => el.evaluate(node => {
      const r=node.getBoundingClientRect(),s=getComputedStyle(node);
      return {width:r.width,height:r.height,display:s.display,visibility:s.visibility};
    })).catch(() => ({width:0,height:0,display:"unavailable",visibility:"unavailable"}));
    if (data) rows.push({ url: frame.url(), textLength: data.text.length, imageCount: data.images, title: data.title, sample: data.text.slice(0, 120), geometry });
  }
  return rows;
}

async function waitForReplayContent(page, label) {
  const deadline = Date.now() + 45000;
  let frames = [];
  while (Date.now() < deadline) {
    frames = await visibleFrameData(page);
    if (frames.some(x => x.textLength > 20 || x.imageCount > 0)) return frames;
    await page.waitForTimeout(1000);
  }
  throw new Error(label + ": brak widocznej treści ReplayWeb.page po 45 s; frames=" + JSON.stringify(frames));
}

async function verifyReplay(browser, snapshot, archivedUrl, label, expectedNames) {
  const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
  const errors = [];
  const before = requests.length;
  page.on("response", response => {
    const u = response.url();
    if (/\.wacz(?:$|\?)/i.test(u)) requests.push({ label, url: u.split("?")[0], status: response.status() });
  });
  page.on("pageerror", error => errors.push(error.message));
  const target = new URL("replay.html", base);
  target.searchParams.set("file", snapshot.name);
  target.searchParams.set("url", archivedUrl);
  await page.goto(target.toString(), { waitUntil: "domcontentloaded", timeout: 60000 });
  await page.waitForFunction(() => {
    const el = document.querySelector("replay-web-page");
    return !!(el && el.getAttribute("source") && el.shadowRoot);
  }, { timeout: 60000 });
  const component = await page.locator("replay-web-page").evaluate(el => ({
    source: el.getAttribute("source"),
    url: el.getAttribute("url")
  }));
  assert.ok(component.source, label + ": brak źródła replay");
  assert.equal(component.url, archivedUrl, label + ": nie ustawiono żądanego adresu");
  const expectedSource = new URL(snapshot.replaySource || ("./archives/" + encodeURIComponent(snapshot.name)), base).href;
  assert.equal(component.source, expectedSource, label + ": odtwarzacz wybrał niewłaściwe źródło");
  const frames = await waitForReplayContent(page, label);
  if (label === "snapshot-01") {
    assert.equal(await page.locator("#viewerRetry").isVisible(), true, "Odtwarzacz nie udostępnia ponowienia ładowania");
    await page.locator("#viewerRetry").click();
    await page.waitForFunction(expected => {
      const el = document.querySelector("replay-web-page");
      return !!(el && el.getAttribute("source") && el.getAttribute("url") === expected);
    }, archivedUrl, { timeout: 60000 });
    await waitForReplayContent(page, label + " retry");
    const unsafePage = await browser.newPage();
    const unsafeTarget = new URL(target);
    unsafeTarget.searchParams.set("url", "https://example.com/outside-archive");
    await unsafePage.goto(unsafeTarget.toString(), { waitUntil: "domcontentloaded", timeout: 60000 });
    await unsafePage.waitForFunction(() => document.querySelector("replay-web-page")?.getAttribute("url") === "https://taniecerotycznygdansk.pl/grafik.htm", { timeout: 60000 });
    const safeUrl = await unsafePage.locator("replay-web-page").getAttribute("url");
    assert.equal(safeUrl, "https://taniecerotycznygdansk.pl/grafik.htm", "Odtwarzacz przepuścił adres spoza archiwizowanej domeny");
    await unsafePage.close();

    const missingPage = await browser.newPage();
    const missingTarget = new URL(target);
    missingTarget.searchParams.set("url", "https://taniecerotycznygdansk.pl/not-captured-by-archive-test.htm");
    await missingPage.goto(missingTarget.toString(), { waitUntil: "domcontentloaded", timeout: 60000 });
    await missingPage.waitForFunction(() => document.getElementById("viewerStatusText")?.innerText.includes("nie występuje"), { timeout: 60000 });
    assert.equal(await missingPage.locator("#viewerFallback").isVisible(), true, "Brak podstrony nie udostępnia powrotu do /grafik.htm");
    await missingPage.locator("#viewerFallback").click();
    await missingPage.waitForFunction(() => document.querySelector("replay-web-page")?.getAttribute("url") === "https://taniecerotycznygdansk.pl/grafik.htm", { timeout: 60000 });
    await missingPage.close();
  }
  assert.deepEqual(errors, [], label + ": błędy JavaScript");
  const seen = requests.slice(before);
  // ReplayWeb.page may legitimately reuse its own browser cache between WACZ
  // views, so verify byte-range delivery independently for every exact file.
  for (const name of expectedNames) {
    const expectedUrl = new URL("./archives/" + encodeURIComponent(name), base).href;
    const range = await page.request.get(expectedUrl, { headers: { Range: "bytes=0-1023" }, timeout: 60000 });
    const contentRange = range.headers()["content-range"] || "";
    assert.equal(range.status(), 206, label + ": serwer nie obsługuje HTTP Range dla " + name + " (status " + range.status() + ")");
    assert.ok(contentRange.startsWith("bytes 0-1023/"), label + ": nieprawidłowy Content-Range dla " + name + ": " + contentRange);
    deliveryChecks.push({ label, name, status: range.status(), contentRange });
    await range.body();
  }
  const safe = label.replace(/[^a-z0-9-]/gi, "-");
  await page.screenshot({ path: path.join(output, safe + ".png"), fullPage: true });
  const result = { label, archive: snapshot.name, source: component.source, archivedUrl, frameData: frames, waczRequests: seen };
  results.push(result);
  console.log(JSON.stringify(result, null, 2));
  await page.close();
}

async function verifyComparison(browser, leftSnapshot, rightSnapshot, archivedUrl) {
  const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
  const errors = [];
  page.on("pageerror", error => errors.push(error.message));
  const target = new URL("compare.html", base);
  target.searchParams.set("left", leftSnapshot.name);
  target.searchParams.set("right", rightSnapshot.name);
  target.searchParams.set("url", archivedUrl);
  await page.goto(target.toString(), { waitUntil: "domcontentloaded", timeout: 60000 });
  await page.waitForFunction(() => {
    const el = document.getElementById("changeSummary");
    return !!el && el.innerText.includes("Zmiana tekstu stron");
  }, { timeout: 60000 });
  const data = await page.evaluate(() => ({
    status: document.getElementById("status")?.innerText || "",
    audit: document.getElementById("auditInfo")?.innerText || "",
    summary: document.getElementById("changeSummary")?.innerText || "",
    leftSource: document.getElementById("leftViewer")?.getAttribute("source"),
    rightSource: document.getElementById("rightViewer")?.getAttribute("source"),
    leftRect: document.getElementById("leftViewer")?.getBoundingClientRect().toJSON(),
    rightRect: document.getElementById("rightViewer")?.getBoundingClientRect().toJSON()
  }));
  assert.ok(data.summary.includes("zmiana bajtowej zawartości zasobów"), "Porównywarka nie pokazała porównania zasobów: " + data.summary);
  const expectedRemoved = Object.keys(leftSnapshot.resourceHashes || {}).filter(u => !Object.prototype.hasOwnProperty.call(rightSnapshot.resourceHashes || {}, u)).length;
  assert.ok(data.summary.includes("usunięte zasoby: " + expectedRemoved), "Liczba usuniętych zasobów nie zgadza się z efektywnymi hashami: expected=" + expectedRemoved + "; " + data.summary);
  assert.ok(data.leftSource && data.rightSource, "Porównywarka nie podpięła obu źródeł WACZ");
  assert.ok(data.leftRect?.width > 300 && data.leftRect?.height > 300 && data.rightRect?.width > 300 && data.rightRect?.height > 300, "Panele porównania nie wypełniają dostępnej przestrzeni: " + JSON.stringify({left:data.leftRect,right:data.rightRect}));
  const deadline = Date.now() + 60000;
  let visibleFrames = [];
  while (Date.now() < deadline) {
    visibleFrames = (await visibleFrameData(page)).filter(x => (x.textLength > 20 || x.imageCount > 0) && x.geometry.width > 300 && x.geometry.height > 300);
    if (visibleFrames.length >= 2) break;
    await page.waitForTimeout(1000);
  }
  assert.ok(visibleFrames.length >= 2, "Porównywarka nie odtworzyła obu stron jednocześnie; widoczne ramki=" + JSON.stringify(visibleFrames));
  assert.deepEqual(errors, [], "Porównywarka zgłosiła błędy JavaScript");
  await page.screenshot({ path: path.join(output, "historical-comparison.png"), fullPage: true });

  // An external URL must never be passed through to ReplayWeb.page.
  await page.locator("#url").fill("https://example.com/outside-archive");
  await page.locator("#go").click();
  const invalidUrlStatus = await page.locator("#status").innerText();
  assert.ok(invalidUrlStatus.includes("Nieprawidłowy adres podstrony"), "Porównywarka nie odrzuciła adresu spoza archiwizowanej domeny: " + invalidUrlStatus);

  // The comparison layout must remain within the viewport on a narrow phone.
  const mobile = await browser.newPage({ viewport: { width: 390, height: 844 } });
  await mobile.goto(target.toString(), { waitUntil: "domcontentloaded", timeout: 60000 });
  await mobile.waitForFunction(() => !!document.getElementById("leftViewer")?.getAttribute("source") && !!document.getElementById("rightViewer")?.getAttribute("source"), { timeout: 60000 });
  const mobileGeometry = await mobile.evaluate(() => {
    const main = document.getElementById("compareMain").getBoundingClientRect();
    const left = document.getElementById("leftPane").getBoundingClientRect();
    const right = document.getElementById("rightPane").getBoundingClientRect();
    return { viewport: { width: innerWidth, height: innerHeight }, main: { top: main.top, bottom: main.bottom, width: main.width, height: main.height }, left: { top: left.top, bottom: left.bottom, width: left.width, height: left.height }, right: { top: right.top, bottom: right.bottom, width: right.width, height: right.height } };
  });
  assert.ok(mobileGeometry.main.width <= 390 && mobileGeometry.main.bottom <= 845, "Porównywarka wychodzi poza ekran telefonu: " + JSON.stringify(mobileGeometry));
  assert.ok(mobileGeometry.left.height > 150 && mobileGeometry.right.height > 150, "Panele porównania są zbyt niskie na telefonie: " + JSON.stringify(mobileGeometry));
  await mobile.screenshot({ path: path.join(output, "comparison-mobile.png"), fullPage: true });
  await mobile.close();
  console.log(JSON.stringify({ label: "historical-comparison", ...data, visibleFrames, invalidUrlStatus, mobileGeometry }, null, 2));
  await page.close();
}

(async () => {
  fs.mkdirSync(output, { recursive: true });
  const response = await fetch(new URL("archives/catalog.json", base), { cache: "no-store" });
  assert.ok(response.ok, "Nie można pobrać publicznego katalogu: HTTP " + response.status);
  const catalog = await response.json();
  const snapshots = catalog.snapshots || [];
  assert.ok(snapshots.length >= 2, "Katalog musi zawierać co najmniej dwie migawki");
  const browser = await chromium.launch({ headless: true, args: ["--no-sandbox"] });
  try {
    const latest = snapshots[0];
    const dependencySnapshot = snapshots.find(x => x.name !== latest.name && (x.replayDependencies || []).length > 0) || null;
    const dependencyName = dependencySnapshot?.replayDependencies?.[0] || null;
    const dependencySource = dependencyName ? snapshots.find(x => x.name === dependencyName) : null;
    if (dependencySnapshot && !dependencySource) {
      throw new Error("Migawka wskazuje nieistniejące źródło revisit: " + dependencyName);
    }
    const standalonePeer = snapshots.find(x => x.name !== latest.name && !(x.replayDependencies || []).length);
    const representative = dependencySnapshot || standalonePeer;
    assert.ok(representative, "Katalog nie zawiera drugiej migawki do weryfikacji");
    const allSnapshots = new Set(snapshots.map(x => x.name));
    if (!dependencySnapshot) console.log("SAFE REPLAY: no verified revisit dependency; testing standalone fallback for all snapshots.");

    // Every indexed WACZ is opened in Chromium. A verified dependency manifest
    // must fetch every exact source; otherwise standalone fallback is tested.
    for (let i = 0; i < snapshots.length; i++) {
      const snapshot = snapshots[i];
      const url = preferredUrl(snapshot);
      const expected = [snapshot.name, ...(snapshot.replayDependencies || [])];
      await verifyReplay(browser, snapshot, url, "snapshot-" + String(i + 1).padStart(2, "0"), expected);
    }

    // Verify every page URL in the newest archive and in a second representative
    // snapshot, whether that snapshot is dependency-aware or standalone.
    const pageReplaySnapshots = [latest, representative];
    for (const snapshot of pageReplaySnapshots) {
      const pages = [...new Set(snapshot.pages || [])];
      for (let i = 0; i < pages.length; i++) {
        const url = pages[i];
        await verifyReplay(browser, snapshot, url,
          "page-" + snapshot.name.replace(/[^a-z0-9-]/gi, "-") + "-" + String(i + 1).padStart(2, "0"),
          [snapshot.name, ...(snapshot.replayDependencies || [])]);
      }
    }

    const comparisonLeft = dependencySource || representative;
    const comparisonUrl = preferredUrl(comparisonLeft);
    const comparisonCandidate = snapshots.find(x =>
      x.name !== comparisonLeft.name && x.name !== dependencySnapshot?.name &&
      x.name !== latest.name && !(x.replayDependencies || []).length &&
      (x.pages || []).includes(comparisonUrl) &&
      (!dependencySnapshot || x.date === dependencySource.date));
    assert.ok(comparisonCandidate, "Brak drugiej niezależnej migawki do porównania historycznego");
    await verifyComparison(browser, comparisonLeft, comparisonCandidate, preferredUrl(comparisonLeft));

    const missing = [...allSnapshots].filter(name => !results.some(x => x.archive === name));
    assert.deepEqual(missing, [], "Nie sprawdzono wszystkich WACZ: " + missing.join(", "));
    const expectedPageRanges = pageReplaySnapshots.reduce((count, snapshot) =>
      count + new Set(snapshot.pages || []).size * (1 + (snapshot.replayDependencies || []).length), 0);
    const expectedSnapshotRanges = snapshots.reduce((count, snapshot) =>
      count + 1 + (snapshot.replayDependencies || []).length, 0);
    const expectedComparisonRanges = 2 + (comparisonLeft.replayDependencies || []).length +
      (comparisonCandidate.replayDependencies || []).length;
    assert.equal(deliveryChecks.length, expectedSnapshotRanges + expectedPageRanges + expectedComparisonRanges,
      "Nie sprawdzono wszystkich plików WACZ przez HTTP Range");
    console.log("REPLAY RUNTIME SUMMARY:", JSON.stringify({
      indexedSnapshots: snapshots.length,
      verifiedSnapshots: new Set(results.map(x => x.archive)).size,
      replaySessions: results.length,
      representativePagesPerSnapshot: pageReplaySnapshots.map(snapshot => ({
        name: snapshot.name, verified: results.filter(x => x.archive === snapshot.name).length
      })),
      dependencySnapshot: dependencySnapshot?.name || null,
      dependencySource: dependencyName,
      replayMode: dependencySnapshot ? "verified-multiwacz" : "standalone-fallback-no-verified-revisit-source",
      rangeResponses: requests.filter(x => x.status === 206).length,
      totalWaczRequests: requests.length,
      verifiedRangeFiles: deliveryChecks.length,
      rangeFiles: deliveryChecks
    }, null, 2));
  } finally {
    await browser.close();
  }
})().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
