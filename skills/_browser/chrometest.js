#!/usr/bin/env node
/**
 * Tests for the browser engine.
 *
 * Half of these drive a real Chrome against a page this file serves itself, on
 * a port of its own. That is deliberate: the engine replaced Playwright for
 * every QA tool in this system, so a suite that only checked its pure helpers
 * would pass with the browser half completely broken, which is the failure
 * this workspace has already paid for more than once.
 *
 *   node chrometest.js
 */
const http = require("http");
const fs = require("fs");
const os = require("os");
const path = require("path");

const C = require("./chrome.js");

const RESULTS = [];
function ok(what, cond, detail) {
  RESULTS.push(!!cond);
  console.log(`${cond ? "  ok  " : "  FAIL"} ${what}${!cond && detail ? "  -> " + detail : ""}`);
}

/** PNG size straight out of the IHDR chunk: bytes 16-23, big endian. */
function pngSize(buf) {
  if (buf.length < 24 || buf.readUInt32BE(0) !== 0x89504e47) return null;
  return { width: buf.readUInt32BE(16), height: buf.readUInt32BE(20) };
}

const PAGE = `<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>engine fixture</title>
<link rel="stylesheet" href="/s.css">
</head><body>
<style>#hov{width:200px;height:60px;background:rgb(10,20,30)}
#hov:hover{background:rgb(200,100,50)}</style>
<h1>Fixture</h1>
<div id="hov">hover me</div>
<button id="go">Accept all cookies</button>
<div style="height:3000px">tall</div>
<script>
  document.cookie = "fixture=1; path=/; samesite=lax";
  window.__clicked = false;
  document.getElementById("go").addEventListener("click", () => { window.__clicked = true; });
  console.error("fixture console error");
  setTimeout(() => { throw new Error("fixture page error"); }, 10);
</script>
</body></html>`;

function serve() {
  const server = http.createServer((req, res) => {
    if (req.url === "/s.css") {
      res.writeHead(200, { "content-type": "text/css" });
      return res.end("body{margin:0;font-family:system-ui}");
    }
    if (req.url === "/nocontent") {
      // A navigation Chrome refuses outright: 204 aborts and nothing commits.
      res.writeHead(204);
      return res.end();
    }
    if (req.url === "/framed") {
      res.writeHead(200, { "content-type": "text/html" });
      return res.end("<!doctype html><title>outer</title><iframe src='/landed'></iframe>");
    }
    if (req.url === "/landed") {
      res.writeHead(200, { "content-type": "text/html" });
      return res.end("<!doctype html><title>landed</title><h1>landed</h1>");
    }
    if (req.url === "/bounce") {
      // The first document is replaced before it finishes: the shape that made
      // three live sites unreadable here until an aborted document request
      // stopped counting as a failed page.
      res.writeHead(200, { "content-type": "text/html" });
      return res.end("<!doctype html><title>bounce</title>"
        + "<script>location.replace('/landed')</script>");
    }
    if (req.url === "/missing") {
      res.writeHead(404, { "content-type": "text/html" });
      return res.end("<h1>no</h1>");
    }
    res.writeHead(200, { "content-type": "text/html; charset=utf-8",
                         "set-cookie": "server=yes; HttpOnly; Path=/; SameSite=Strict" });
    res.end(PAGE);
  });
  return new Promise((r) => server.listen(0, "127.0.0.1", () => r(server)));
}

(async () => {
  // ---------------------------------------------------------------- helpers
  ok("CDP resource types are translated into the words the tools ask with",
     C.resourceType("Stylesheet") === "stylesheet" && C.resourceType("XHR") === "xhr" &&
     C.resourceType("Script") === "script" && C.resourceType("Document") === "document",
     [C.resourceType("Stylesheet"), C.resourceType("XHR")].join(","));
  ok("an unknown resource type still comes back as a usable word",
     C.resourceType(undefined) === "other", C.resourceType(undefined));
  ok("header names are lowercased, because every tool reads them that way",
     C.lowerKeys({ "Content-Type": "text/html", "X-Frame-Options": "DENY" })["content-type"]
       === "text/html", "");
  ok("the missing-browser message names what to install and never Playwright",
     /Chrome or Edge/.test(C.NO_BROWSER) && !/playwright/i.test(C.NO_BROWSER),
     C.NO_BROWSER.split("\n")[0]);
  ok("an explicit AI_SYSTEM_BROWSER is checked before anything else", (() => {
       const before = process.env.AI_SYSTEM_BROWSER;
       process.env.AI_SYSTEM_BROWSER = "C:/nope/chrome.exe";
       const first = C.candidates()[0];
       if (before === undefined) delete process.env.AI_SYSTEM_BROWSER;
       else process.env.AI_SYSTEM_BROWSER = before;
       return first === "C:/nope/chrome.exe";
     })());

  const exe = C.findBrowser();
  ok("a real browser is found on this machine", !!exe && fs.existsSync(exe), String(exe));
  if (!exe) {
    console.log("\nNo browser: the live half cannot run, and is not reported as passing.");
    const bad = RESULTS.filter((r) => !r).length;

    console.log(`\n${RESULTS.length - bad}/${RESULTS.length} checks passed`);
    process.exit(1);
  }

  // ------------------------------------------------------------------- live
  const server = await serve();
  const base = "http://127.0.0.1:" + server.address().port;
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "chrometest-"));
  let browser = null;
  try {
    browser = await C.launch();
    ok("the browser reports its own version over the protocol",
       /Chrome|Edg/i.test(browser.version), browser.version);

    const ctx = await browser.newContext({
      viewport: { width: 390, height: 844 },
      deviceScaleFactor: 2, isMobile: true, hasTouch: true,
      userAgent: "Mozilla/5.0 (Linux; Android 13) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Mobile Safari/537.36",
    });
    const page = await ctx.newPage();

    const consoleErrors = [];
    const pageErrors = [];
    const requests = [];
    const responses = [];
    page.on("console", (m) => { if (m.type() === "error") consoleErrors.push(m.text()); });
    page.on("pageerror", (e) => pageErrors.push(String(e)));
    page.on("request", (r) => requests.push({ url: r.url(), type: r.resourceType() }));
    page.on("response", (r) => responses.push({ url: r.url(), status: r.status(),
                                                headers: r.headers() }));
    await page.addInitScript(() => { window.__initRan = true; });

    const resp = await page.goto(base + "/", { waitUntil: "networkidle", timeout: 30000 });
    ok("goto returns the real HTTP status of the document",
       resp && resp.status() === 200, resp ? String(resp.status()) : "no response");
    ok("and its response headers, lowercased",
       resp && /text\/html/.test(resp.headers()["content-type"] || ""),
       resp ? JSON.stringify(resp.headers()["content-type"]) : "");
    ok("and its body, so a tool can read the markup it was served",
       /<h1>Fixture<\/h1>/.test(await resp.text()), "");

    const seen = await page.evaluate(() => ({
      vw: document.documentElement.clientWidth,
      ua: navigator.userAgent,
      touch: navigator.maxTouchPoints,
      dpr: window.devicePixelRatio,
      init: window.__initRan === true,
      title: document.title,
    }));
    ok("the viewport is the width the context asked for, not the window's",
       seen.vw === 390, String(seen.vw));
    ok("the user agent override reaches the page",
       /Android/.test(seen.ua), seen.ua.slice(0, 50));
    ok("touch emulation reaches the page, so tap targets are judged on a phone",
       seen.touch >= 1, String(seen.touch));
    ok("the device pixel ratio is the one a phone reports",
       seen.dpr === 2, String(seen.dpr));
    ok("an init script runs before the page's own scripts", seen.init === true);

    ok("console errors the page prints are captured",
       consoleErrors.some((t) => /fixture console error/.test(t)),
       consoleErrors.join(" | ").slice(0, 80));
    ok("an uncaught page error is captured separately from console output",
       pageErrors.some((t) => /fixture page error/.test(t)),
       pageErrors.join(" | ").slice(0, 80));
    ok("the stylesheet is seen as a request, with its type",
       requests.some((r) => /s\.css$/.test(r.url) && r.type === "stylesheet"),
       JSON.stringify(requests.slice(0, 4)));
    ok("responses carry the headers a security pass reads",
       responses.some((r) => (r.headers["set-cookie"] || "").includes("HttpOnly")),
       JSON.stringify(responses.map((r) => Object.keys(r.headers).length)));

    const cookies = await ctx.cookies();
    const httpOnly = cookies.find((c) => c.name === "server");
    ok("cookies come back with the flags a security pass judges",
       !!httpOnly && httpOnly.httpOnly === true && httpOnly.sameSite === "Strict",
       JSON.stringify(cookies.map((c) => c.name + ":" + c.sameSite)));

    const shotPath = path.join(tmp, "viewport.png");
    await page.screenshot({ path: shotPath });
    const vp = pngSize(fs.readFileSync(shotPath));
    ok("a screenshot is written to disk as a real PNG of the viewport",
       vp && vp.width === 780 && vp.height === 1688, JSON.stringify(vp));

    const fullBuf = await page.screenshot({ path: path.join(tmp, "full.png"), fullPage: true });
    const full = pngSize(fullBuf);
    ok("a full-page screenshot is taller than the viewport one",
       full && full.height > vp.height, JSON.stringify(full));

    await page.locator("button:has-text('Accept')").first().click();
    ok("a locator with :has-text finds the consent button and really clicks it",
       (await page.evaluate(() => window.__clicked)) === true);

    await page.goto(base + "/", { waitUntil: "load" });
    const hoverBox = await page.evaluate(() => {
      const r = document.getElementById("hov").getBoundingClientRect();
      return { x: r.x + r.width / 2, y: r.y + r.height / 2 };
    });
    await page.mouse.move(hoverBox.x, hoverBox.y);
    await page.waitForTimeout(150);
    ok("the mouse really moves, so a :hover style can be measured",
       (await page.evaluate(() =>
          getComputedStyle(document.getElementById("hov")).backgroundColor))
         === "rgb(200, 100, 50)",
       await page.evaluate(() =>
          getComputedStyle(document.getElementById("hov")).backgroundColor));

    await page.mouse.wheel(0, 900);
    await page.waitForTimeout(250);
    ok("the wheel scrolls the page, which is how lazy content is triggered",
       (await page.evaluate(() => window.scrollY)) > 100,
       String(await page.evaluate(() => window.scrollY)));

    const rctx = await browser.newContext({ reducedMotion: "reduce" });
    const rpage = await rctx.newPage();
    await rpage.goto(base + "/", { waitUntil: "load" });
    ok("prefers-reduced-motion can be emulated, which the motion pass depends on",
       (await rpage.evaluate(() =>
          matchMedia("(prefers-reduced-motion: reduce)").matches)) === true);
    await rctx.close();

    const cdp = await ctx.newCDPSession(page);
    let cdpOk = true;
    try { await cdp.send("Network.setCacheDisabled", { cacheDisabled: true }); }
    catch (e) { cdpOk = e.message; }
    ok("a raw CDP session is available, which is how the perf pass throttles",
       cdpOk === true, String(cdpOk));

    const r404 = await page.goto(base + "/missing", { waitUntil: "load" });
    ok("a 404 is reported as 404 rather than as a failure to load",
       r404 && r404.status() === 404, r404 ? String(r404.status()) : "none");

    let threw = "";
    try { await page.evaluate(() => { throw new Error("from the page"); }); }
    catch (e) { threw = e.message; }
    ok("an exception inside the page surfaces as a rejected evaluate",
       /from the page/.test(threw), threw.slice(0, 60));

    let gotoErr = "";
    try { await page.goto("http://127.0.0.1:1/", { waitUntil: "load", timeout: 8000 }); }
    catch (e) { gotoErr = e.message; }
    ok("a page that cannot be reached rejects, so a tool never reports it clean",
       /ERR_|Timeout/i.test(gotoErr), gotoErr.slice(0, 70));

      // --- a navigation that is replaced, and one that is refused ----------------
      {
        const navPage = await ctx.newPage();
        let landed = "", threw = "";
        try {
          await navPage.goto(base + "/bounce", { waitUntil: "load", timeout: 15000 });
          landed = await navPage.evaluate("location.pathname + ' ' + document.title");
        } catch (e) { landed = "threw: " + e.message; }
        ok("a document request that is replaced does not fail the page",
           landed.indexOf("/landed") === 0, landed);
        const t0 = Date.now();
        try {
          await navPage.goto(base + "/nocontent", { waitUntil: "load", timeout: 20000 });
          threw = "resolved";
        } catch (e) { threw = e.message; }
        const took = Date.now() - t0;
        await navPage.goto(base + "/framed", { waitUntil: "load", timeout: 15000 });
      await navPage.waitForTimeout(400);
      const titles = await navPage.evaluateInFrames("document.title");
      ok("every frame of a page can be asked a question, not just the main one",
         titles.length >= 2 && titles.some((r) => r.value === "landed")
           && titles.some((r) => r.value === "outer"),
         JSON.stringify(titles.map((r) => r.value)));
      ok("and the main document is the one it answers first",
         titles.length > 0 && titles[0].isDefault === true && titles[0].value === "outer",
         JSON.stringify(titles[0] || null));

      ok("a navigation that never commits still fails, and fails fast",
           threw.indexOf("net::ERR_ABORTED") > -1 && took < 9000, threw + " in " + took + "ms");
        await navPage.close();
      }

    await ctx.close();
  } catch (e) {
    ok("the live half ran without an unexpected error", false, String(e && e.message).slice(0, 200));
  } finally {
    if (browser) {
      const profile = browser._profile;
      const child = browser._child;
      await browser.close();
      // Ask the operating system, not node's bookkeeping. The tree is killed
      // with taskkill on Windows, so `killed` can be false and `exitCode`
      // still null on a process that is already gone: this assertion failed
      // on a browser that had genuinely ended.
      const alive = (pid) => {
        try { process.kill(pid, 0); return true; } catch { return false; }
      };
      ok("close() ends the browser process it started",
         !alive(child.pid) || child.killed || child.exitCode !== null,
         "pid=" + child.pid + " killed=" + child.killed +
         " exit=" + child.exitCode);
      // The contract is that nothing accumulates, not that the delete wins a
      // race. Windows can hold the profile open past any sane wait: this
      // check used to fail roughly one parallel run in five, which is worse
      // than a slow check, because a flaky one gets ignored and then skipped.
      let gone = !fs.existsSync(profile);
      if (!gone) {
        process.env.AI_SYSTEM_PROFILE_SWEEP_MS = "0";
        const second = await C.launch({ headless: true });
        await second.close();
        delete process.env.AI_SYSTEM_PROFILE_SWEEP_MS;
        gone = !fs.existsSync(profile);
      }
      ok("no profile directory survives the next browser start", gone, profile);

      // And the sweep itself, without waiting for a real leftover: a
      // directory of the right name, planted, is gone after a launch.
      const decoy = path.join(os.tmpdir(), "ai-system-browser-decoy-test");
      fs.mkdirSync(decoy, { recursive: true });
      fs.writeFileSync(path.join(decoy, "Local State"), "{}");
      process.env.AI_SYSTEM_PROFILE_SWEEP_MS = "0";
      const sweeper = await C.launch({ headless: true });
      await sweeper.close();
      delete process.env.AI_SYSTEM_PROFILE_SWEEP_MS;
      ok("a profile left behind by an earlier run is swept at the next launch",
         !fs.existsSync(decoy), decoy);
    }

    // A server that ends a body by closing the connection, answered by a
    // caller that only wants the status. It has to run in its own process:
    // the failure is a crash inside node, not something a try can catch.
    {
      const { spawnSync } = require("child_process");
      const script = `
        const net = require("net");
        const C = require(${JSON.stringify(path.join(__dirname, "chrome.js"))});
        const s = net.createServer((k) => { k.on("error", () => {});
          k.once("data", () => { k.write("HTTP/1.0 404 no\\r\\nContent-Type: text/html\\r\\n\\r\\n");
            k.write("x".repeat(300000)); setTimeout(() => k.end("END"), 60); }); });
        s.listen(0, "127.0.0.1", async () => {
          const b = await C.launch({ headless: true });
          const c = await b.newContext();
          const u = "http://127.0.0.1:" + s.address().port + "/";
          const st = [];
          for (let i = 0; i < 6; i++) st.push((await c.request.get(u)).status());
          await new Promise((r) => setTimeout(r, 400));
          const t = await (await c.request.get(u)).text();
          console.log(st.every((x) => x === 404) && t.length === 300003 && t.endsWith("END") ? "SURVIVED" : "WRONG");
          await b.close(); process.exit(0);
        });`;
      const r = spawnSync(process.execPath, ["-e", script], { encoding: "utf8", timeout: 60000 });
      ok("a server that closes to end its body does not bring the tool down",
         /SURVIVED/.test(r.stdout), (r.stdout + r.stderr).slice(-160));
    }

    server.close();
    try { fs.rmSync(tmp, { recursive: true, force: true }); } catch { /* windows lock */ }
  }

  const bad = RESULTS.filter((r) => !r).length;
  console.log(`\n${RESULTS.length - bad}/${RESULTS.length} checks passed`);
  process.exit(bad ? 1 : 0);
})();
