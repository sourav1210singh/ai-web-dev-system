/**
 * The browser engine every tool in this system drives.
 *
 * It speaks the Chrome DevTools Protocol to the Chrome or Edge that is already
 * installed on the machine. No npm package, no downloaded browser build, no
 * Playwright: `node` and a browser the person already has are the whole
 * requirement.
 *
 * Why it exists. Every QA tool here used to `require("playwright")`, which
 * meant a global npm package plus a 1.9 GB folder of browser builds on every
 * machine the system was copied to, and a plugin that could not run until
 * someone ran an install command nobody reads. Playwright was removed from
 * this workspace, so the tools had to drive a browser some other way. CDP is
 * that way: it is the protocol DevTools itself uses, Chrome ships it, and
 * perf.js was already sending raw CDP commands through Playwright anyway.
 *
 * The surface below is deliberately the subset the tools already called, with
 * the same shapes, so each tool changed by one line:
 *
 *   const { launch } = require("../_browser/chrome.js");
 *
 * What it does NOT do, and will not pretend to: Firefox and WebKit. CDP is
 * Chromium's protocol. Cross-engine checking left with Playwright and
 * responsive-qa/SKILL.md now says so in words instead.
 */
const { spawn, execFileSync } = require("child_process");
const fs = require("fs");
const net = require("net");
const os = require("os");
const path = require("path");

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

/** Kill a process and everything it started. Windows only has taskkill for
 *  this; elsewhere the process group does it. Best effort either way: a
 *  process that is already gone is the outcome we wanted. */
function killTree(pid) {
  if (!pid) return;
  try {
    if (process.platform === "win32") {
      require("child_process").execFileSync(
        "taskkill", ["/T", "/F", "/PID", String(pid)],
        { stdio: "ignore", timeout: 10000 });
    } else {
      process.kill(-pid, "SIGKILL");
    }
  } catch { /* already gone, or no permission to ask again */ }
}

/** Remove profile directories an earlier run could not delete.
 *
 *  Windows can hold a handle on the profile for longer than any sane wait,
 *  so close() stops trying and this clears the leftovers at the next launch.
 *  Only directories older than ten minutes, because another run of these
 *  tools may be using a fresh one right now. */
function sweepOldProfiles() {
  const dir = os.tmpdir();
  // Ten minutes, so a browser another run started a moment ago is left
  // alone. The tests set it to 0 to prove the sweep without waiting.
  const age = Number(process.env.AI_SYSTEM_PROFILE_SWEEP_MS);
  const cutoff = Date.now() - (Number.isFinite(age) ? age : 10 * 60 * 1000);
  let names = [];
  try { names = fs.readdirSync(dir); } catch { return; }
  for (const n of names) {
    if (!n.startsWith("ai-system-browser-")) continue;
    const full = path.join(dir, n);
    try {
      if (fs.statSync(full).mtimeMs > cutoff) continue;
      fs.rmSync(full, { recursive: true, force: true });
    } catch { /* still locked, or gone already: try again next time */ }
  }
}

// --------------------------------------------------------------- the browser
/**
 * Where a real Chrome or Edge lives. Checked in this order so an explicit
 * choice always wins and Chrome beats Edge when both are installed.
 */
function candidates() {
  const out = [];
  if (process.env.AI_SYSTEM_BROWSER) out.push(process.env.AI_SYSTEM_BROWSER);
  const pf = process.env["ProgramFiles"] || "C:\\Program Files";
  const pf86 = process.env["ProgramFiles(x86)"] || "C:\\Program Files (x86)";
  const lad = process.env.LOCALAPPDATA || "";
  if (process.platform === "win32") {
    out.push(
      path.join(pf, "Google/Chrome/Application/chrome.exe"),
      path.join(pf86, "Google/Chrome/Application/chrome.exe"),
      path.join(lad, "Google/Chrome/Application/chrome.exe"),
      path.join(pf, "Microsoft/Edge/Application/msedge.exe"),
      path.join(pf86, "Microsoft/Edge/Application/msedge.exe"),
      path.join(pf, "Chromium/Application/chrome.exe"),
    );
  } else if (process.platform === "darwin") {
    out.push(
      "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
      "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
      "/Applications/Chromium.app/Contents/MacOS/Chromium",
    );
  } else {
    out.push("/usr/bin/google-chrome", "/usr/bin/google-chrome-stable",
             "/usr/bin/chromium", "/usr/bin/chromium-browser",
             "/usr/bin/microsoft-edge", "/snap/bin/chromium");
  }
  return out;
}

function findBrowser() {
  for (const p of candidates()) {
    try { if (p && fs.statSync(p).isFile()) return p; } catch { /* next */ }
  }
  // Linux and macOS often have it only on PATH.
  for (const name of ["google-chrome", "chromium", "microsoft-edge", "chrome"]) {
    try {
      const which = process.platform === "win32" ? "where" : "which";
      const hit = execFileSync(which, [name], { encoding: "utf8" })
        .split(/\r?\n/)[0].trim();
      if (hit && fs.existsSync(hit)) return hit;
    } catch { /* next */ }
  }
  return null;
}

function freePort() {
  return new Promise((res, rej) => {
    const s = net.createServer();
    s.listen(0, "127.0.0.1", () => {
      const p = s.address().port;
      s.close(() => res(p));
    });
    s.on("error", rej);
  });
}

const NO_BROWSER =
  "No Chrome or Edge found. This system drives the browser that is already\n" +
  "installed; it does not download one. Install Google Chrome or Microsoft\n" +
  "Edge, or point AI_SYSTEM_BROWSER at the executable.\n" +
  "Checked:\n  " + candidates().filter(Boolean).join("\n  ");

/**
 * Start a browser and connect to it.
 *
 *   launch({ headful: false, timeout: 30000, args: [] })
 */
async function launch(opts = {}) {
  const exe = opts.executablePath || findBrowser();
  if (!exe) {
    const e = new Error(NO_BROWSER);
    e.code = "NO_BROWSER";
    throw e;
  }
  const port = await freePort();
  sweepOldProfiles();
  const profile = fs.mkdtempSync(path.join(os.tmpdir(), "ai-system-browser-"));
  const args = [
    "--remote-debugging-port=" + port,
    "--user-data-dir=" + profile,
    "--no-first-run",
    "--no-default-browser-check",
    "--disable-gpu",
    "--hide-scrollbars",
    "--mute-audio",
    "--disable-dev-shm-usage",
    "--disable-background-networking",
    "--disable-client-side-phishing-detection",
    "--disable-sync",
    "--metrics-recording-only",
    "--no-service-autorun",
    "--password-store=basic",
    // Chrome 111+ refuses a WebSocket whose Origin it does not recognise, and
    // Node sends one. Without this the connect hangs with no error at all.
    "--remote-allow-origins=*",
    ...(opts.args || []),
  ];
  if (!opts.headful) args.unshift("--headless=new");

  const child = spawn(exe, args, { stdio: ["ignore", "pipe", "pipe"] });
  let stderr = "";
  child.stderr.on("data", (d) => { stderr += String(d).slice(0, 2000); });
  child.on("error", (e) => { stderr += "\nspawn: " + e.message; });

  const deadline = Date.now() + (opts.timeout || 30000);
  let version = null;
  while (Date.now() < deadline) {
    try {
      const r = await fetch(`http://127.0.0.1:${port}/json/version`);
      version = await r.json();
      break;
    } catch { await sleep(150); }
  }
  if (!version) {
    try { child.kill(); } catch { /* already gone */ }
    throw new Error("The browser started but never opened its debugging port.\n" +
                    exe + "\n" + stderr.slice(0, 600));
  }

  const conn = await connect(version.webSocketDebuggerUrl);
  return new Browser(conn, child, profile, exe, version.Browser);
}

/** One websocket, many sessions: id-keyed replies, method-keyed events. */
async function connect(wsUrl) {
  const ws = new WebSocket(wsUrl);
  await new Promise((res, rej) => {
    ws.onopen = () => res();
    ws.onerror = () => rej(new Error("could not connect to the browser"));
  });
  const pending = new Map();
  const handlers = new Set();
  let nextId = 0;
  let closed = false;

  ws.onmessage = (ev) => {
    let msg;
    try { msg = JSON.parse(ev.data); } catch { return; }
    if (msg.id !== undefined && pending.has(msg.id)) {
      const { res, rej } = pending.get(msg.id);
      pending.delete(msg.id);
      if (msg.error) rej(new Error(msg.error.message || "CDP error"));
      else res(msg.result || {});
      return;
    }
    if (msg.method) for (const h of handlers) { try { h(msg); } catch { /* a listener threw */ } }
  };
  ws.onclose = () => {
    closed = true;
    for (const { rej } of pending.values()) rej(new Error("browser connection closed"));
    pending.clear();
  };

  return {
    send(method, params, sessionId) {
      if (closed) return Promise.reject(new Error("browser connection closed"));
      const id = ++nextId;
      return new Promise((res, rej) => {
        pending.set(id, { res, rej });
        try {
          ws.send(JSON.stringify({ id, method, params: params || {},
                                   ...(sessionId ? { sessionId } : {}) }));
        } catch (e) { pending.delete(id); rej(e); }
      });
    },
    on(fn) { handlers.add(fn); return () => handlers.delete(fn); },
    close() { try { ws.close(); } catch { /* already closed */ } },
    get closed() { return closed; },
  };
}

// ------------------------------------------------------------------ wrappers
/** CDP resource types are capitalised; the tools ask in lower case. */
function resourceType(cdpType) {
  const t = String(cdpType || "Other");
  if (t === "XHR") return "xhr";
  if (t === "CSPViolationReport") return "other";
  return t.charAt(0).toLowerCase() + t.slice(1);
}

/** CDP header names keep their original case; the tools read them lowercase. */
function lowerKeys(h) {
  const out = {};
  for (const k of Object.keys(h || {})) out[String(k).toLowerCase()] = h[k];
  return out;
}

class Browser {
  constructor(conn, child, profile, exe, version) {
    this._conn = conn;
    this._child = child;
    this._profile = profile;
    this.executablePath = exe;
    this.version = version || "";
    this._contexts = new Set();
  }

  async newContext(opts = {}) {
    const { browserContextId } =
      await this._conn.send("Target.createBrowserContext", { disposeOnDetach: false });
    const ctx = new BrowserContext(this, browserContextId, opts);
    this._contexts.add(ctx);
    return ctx;
  }

  async newPage(opts = {}) {
    const ctx = await this.newContext(opts);
    return ctx.newPage();
  }

  async close() {
    for (const c of [...this._contexts]) { try { await c.close(); } catch { /* going away */ } }
    try { await this._conn.send("Browser.close"); } catch { /* it may already be gone */ }
    this._conn.close();
    // Windows keeps the profile directory locked until the process is really
    // gone, and "really gone" is later than kill() returning: under a parallel
    // test run a 1.5 second budget was not enough and left ~40 MB behind each
    // time. Wait for the exit, then keep trying for a few seconds.
    const waitExit = (ms) => new Promise((res) => {
      if (this._child.exitCode !== null || this._child.signalCode) return res();
      const done = () => res();
      this._child.once("exit", done);
      setTimeout(done, ms);
    });
    await waitExit(5000);
    // kill() reaches the browser it started, not the children that browser
    // started. On Windows the crashpad handler outlives its parent and keeps
    // a handle on the profile, so the parent can be gone while the directory
    // still cannot be removed. Kill the tree, then retry.
    if (this._child.exitCode === null && !this._child.signalCode) {
      killTree(this._child.pid);
      // Wait again, so close() does not return while node still believes the
      // process is running. Without this the caller sees exitCode null on a
      // browser that taskkill has already ended, which is a lie in the other
      // direction.
      await waitExit(3000);
    }
    for (let i = 0; i < 40; i++) {
      try { if (this._child.exitCode === null) this._child.kill(); } catch { /* fine */ }
      try { fs.rmSync(this._profile, { recursive: true, force: true }); break; }
      catch { await sleep(250); }
    }
    // Whatever is still locked here is swept the next time a browser starts.
    // A directory that cannot be deleted now is a slow handle, not a leak,
    // and a check that waits long enough for a loaded machine is a check
    // that is too slow to run before a push.
  }
}

class BrowserContext {
  constructor(browser, id, opts) {
    this._browser = browser;
    this._conn = browser._conn;
    this._id = id;
    this._opts = opts || {};
    this._pages = new Set();
    this.request = new APIRequest(this._opts);
  }

  async newPage() {
    const { targetId } = await this._conn.send("Target.createTarget", {
      url: "about:blank",
      browserContextId: this._id,
    });
    const { sessionId } =
      await this._conn.send("Target.attachToTarget", { targetId, flatten: true });
    const page = new Page(this, targetId, sessionId);
    await page._init();
    this._pages.add(page);
    return page;
  }

  /** name, value, domain, path, expires, httpOnly, secure, sameSite. */
  async cookies() {
    const r = await this._conn.send("Storage.getCookies", { browserContextId: this._id });
    return (r.cookies || []).map((c) => ({
      name: c.name, value: c.value, domain: c.domain, path: c.path,
      expires: c.expires, httpOnly: !!c.httpOnly, secure: !!c.secure,
      sameSite: c.sameSite || "None",
    }));
  }

  /** perf.js throttles the network itself; this hands it the raw channel. */
  async newCDPSession(page) {
    return {
      send: (method, params) => this._conn.send(method, params, page._sessionId),
      detach: async () => {},
    };
  }

  async close() {
    for (const p of [...this._pages]) { try { await p.close(); } catch { /* going away */ } }
    try { await this._conn.send("Target.disposeBrowserContext", { browserContextId: this._id }); }
    catch { /* already disposed */ }
    this._browser._contexts.delete(this);
  }
}

/**
 * The request API that exposure.js uses for its probes, done
 * with node's own fetch. These calls never needed a browser: they are HTTP
 * requests whose status and headers are the whole answer.
 */
const MAX_BODY = 20 * 1024 * 1024;

class APIRequest {
  constructor(opts) { this._opts = opts || {}; }

  async _do(method, url, opts = {}) {
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), opts.timeout || 30000);
    try {
      const res = await fetch(url, {
        method,
        headers: { "User-Agent": this._opts.userAgent || DEFAULT_UA, ...(opts.headers || {}) },
        redirect: opts.maxRedirects === 0 ? "manual" : "follow",
        signal: ctrl.signal,
        ...(opts.data !== undefined ? { body: opts.data } : {}),
      });
      const headers = {};
      res.headers.forEach((v, k) => { headers[k.toLowerCase()] = v; });
      // Read here, not when somebody asks. A body left unread on a server that
      // closes the connection to end it (python -m http.server does) brings
      // the whole process down with ERR_ASSERTION inside node, which is how
      // seo.js and exposure.js wrote nothing at all for a local static build.
      // Capped, because a probe can land on somebody's backup archive.
      let body = "", failed = null;
      try {
        const reader = res.body && res.body.getReader();
        const dec = new TextDecoder();
        let n = 0;
        while (reader) {
          const { done, value } = await reader.read();
          if (done) break;
          body += dec.decode(value, { stream: true });
          n += value.length;
          if (n > MAX_BODY) { await reader.cancel().catch(() => {}); break; }
        }
        body += dec.decode();
      } catch (e) { failed = e; }
      const text = async () => { if (failed) throw failed; return body; };
      return {
        status: () => res.status,
        headers: () => headers,
        url: () => res.url || url,
        ok: () => res.ok,
        text,
        json: async () => JSON.parse(await text()),
      };
    } finally { clearTimeout(timer); }
  }

  get(url, opts) { return this._do("GET", url, opts); }
  head(url, opts) { return this._do("HEAD", url, opts); }
  post(url, opts) { return this._do("POST", url, opts); }
}

// How long a navigation may sit aborted before we call it dead. A replaced
// request commits its replacement in milliseconds; a 204 or a refused
// navigation never commits at all.
const ABORT_GRACE_MS = 2500;

const DEFAULT_UA =
  "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 " +
  "(KHTML, like Gecko) Chrome/159.0.0.0 Safari/537.36";

class Page {
  constructor(ctx, targetId, sessionId) {
    this._ctx = ctx;
    this._conn = ctx._conn;
    this._targetId = targetId;
    this._sessionId = sessionId;
    this._listeners = { request: [], response: [], console: [], pageerror: [],
                        browserlog: [], requestfailed: [] };
    this._inflight = new Set();
    // Every frame's JavaScript context, keyed by the id the protocol gives
    // it. A consent dialog usually sits in an iframe, and a page measured
    // from behind a consent wall is a measurement of the wall.
    this._jsContexts = new Map();
    this._lastActivity = Date.now();
    this._initScripts = [];
    this._failures = [];      // main-frame load failures, for goto's error
    this._mainRequestId = null;
    this._responses = new Map();
    this._extraInfo = new Map();
    this._closed = false;
  }

  _send(method, params) { return this._conn.send(method, params, this._sessionId); }

  async _init() {
    this._off = this._conn.on((msg) => {
      if (msg.sessionId !== this._sessionId) return;
      this._event(msg);
    });
    await this._send("Page.enable");
    await this._send("Runtime.enable");
    await this._send("Network.enable");
    await this._send("Log.enable");
    await this._send("Page.setLifecycleEventsEnabled", { enabled: true });

    const o = this._ctx._opts;
    if (o.viewport) await this.setViewportSize(o.viewport);
    if (o.userAgent) await this._send("Emulation.setUserAgentOverride", { userAgent: o.userAgent });
    if (o.hasTouch) {
      await this._send("Emulation.setTouchEmulationEnabled", { enabled: true, maxTouchPoints: 5 });
    }
    const media = [];
    if (o.reducedMotion) media.push({ name: "prefers-reduced-motion",
                                      value: o.reducedMotion === "reduce" ? "reduce" : "no-preference" });
    if (o.colorScheme) media.push({ name: "prefers-color-scheme", value: o.colorScheme });
    if (media.length) await this._send("Emulation.setEmulatedMedia", { features: media });
    if (o.ignoreHTTPSErrors) {
      await this._send("Security.setIgnoreCertificateErrors", { ignore: true });
    }
    if (o.extraHTTPHeaders) {
      await this._send("Network.setExtraHTTPHeaders", { headers: o.extraHTTPHeaders });
    }
  }

  _emit(name, payload) {
    for (const fn of this._listeners[name] || []) { try { fn(payload); } catch { /* a listener threw */ } }
  }

  _event(msg) {
    const p = msg.params || {};
    switch (msg.method) {
      case "Network.requestWillBeSent": {
        this._inflight.add(p.requestId);
        this._lastActivity = Date.now();
        if (p.type === "Document" && !p.redirectResponse && !this._mainRequestId) {
          this._mainRequestId = p.requestId;
        }
        this._emit("request", {
          url: () => p.request.url,
          method: () => p.request.method,
          resourceType: () => resourceType(p.type),
          postData: () => p.request.postData || null,
          headers: () => lowerKeys(p.request.headers),
        });
        break;
      }
      case "Network.responseReceivedExtraInfo": {
        // Chrome strips Set-Cookie (and the original header casing) out of the
        // headers it reports on Network.responseReceived. Measured: a response
        // that really carried six headers arrived with five and no cookie at
        // all, so a cookie-flag check reading resp.headers() would have found
        // nothing to judge and said so as though the server sent nothing. The
        // raw set arrives here instead, usually first, so it is kept and
        // merged when the response itself turns up.
        this._extraInfo.set(p.requestId, lowerKeys(p.headers));
        break;
      }
      case "Network.responseReceived": {
        this._lastActivity = Date.now();
        const r = p.response;
        const extra = this._extraInfo.get(p.requestId);
        if (extra) r.headers = { ...lowerKeys(r.headers), ...extra };
        this._responses.set(p.requestId, r);
        this._emit("response", {
          url: () => r.url,
          status: () => r.status,
          headers: () => lowerKeys(r.headers),
          request: () => ({
            url: () => r.url,
            resourceType: () => resourceType(p.type),
            method: () => (r.requestHeaders ? "GET" : "GET"),
          }),
          text: () => this._body(p.requestId),
        });
        break;
      }
      case "Network.loadingFinished":
        this._inflight.delete(p.requestId);
        this._lastActivity = Date.now();
        break;
      case "Network.loadingFailed":
        this._inflight.delete(p.requestId);
        this._lastActivity = Date.now();
        this._failures.push({ requestId: p.requestId, errorText: p.errorText || "",
                              type: p.type });
        this._emit("requestfailed", { errorText: () => p.errorText || "" });
        break;
        case "Runtime.executionContextCreated": {
          const c = p.context || {};
          const aux = c.auxData || {};
          this._jsContexts.set(c.id, { origin: c.origin || "", name: c.name || "",
                                       frameId: aux.frameId, isDefault: !!aux.isDefault });
          break;
        }
        case "Runtime.executionContextDestroyed":
          this._jsContexts.delete(p.executionContextId);
          break;
        case "Runtime.executionContextsCleared":
          this._jsContexts.clear();
          break;
      case "Page.loadEventFired":
        this._loaded = true;
        break;
      case "Page.domContentEventFired":
        this._domReady = true;
        break;
      case "Runtime.consoleAPICalled": {
        const text = (p.args || [])
          .map((a) => (a.value !== undefined ? String(a.value)
                      : a.description !== undefined ? a.description : a.type))
          .join(" ");
        const type = p.type === "warning" ? "warning" : p.type;
        this._emit("console", { type: () => type, text: () => text,
                                location: () => p.stackTrace || null });
        break;
      }
      case "Runtime.exceptionThrown": {
        const d = p.exceptionDetails || {};
        const text = (d.exception && (d.exception.description || d.exception.value)) ||
                     d.text || "page error";
        this._emit("pageerror", String(text));
        break;
      }
      case "Log.entryAdded": {
        // Mixed content, blocked requests and certificate complaints arrive
        // here and NOT through console.* — a page never prints them itself.
        // The old driver did not surface them at all, which is why the mixed
        // content check in security.js could only ever read the markup.
        const e = p.entry || {};
        this._emit("browserlog", {
          level: () => e.level || "info",
          source: () => e.source || "other",
          text: () => e.text || "",
          url: () => e.url || "",
        });
        break;
      }
      default: break;
    }
  }

  async _body(requestId) {
    try {
      const r = await this._send("Network.getResponseBody", { requestId });
      return r.base64Encoded ? Buffer.from(r.body, "base64").toString("utf8") : r.body;
    } catch { return ""; }
  }

  on(name, fn) {
    if (!this._listeners[name]) this._listeners[name] = [];
    this._listeners[name].push(fn);
    return this;
  }

  async setViewportSize({ width, height }) {
    const o = this._ctx._opts;
    await this._send("Emulation.setDeviceMetricsOverride", {
      width, height,
      deviceScaleFactor: o.deviceScaleFactor || 1,
      mobile: !!o.isMobile,
    });
  }

  async addInitScript(fnOrSource) {
    const source = typeof fnOrSource === "function"
      ? "(" + fnOrSource.toString() + ")()"
      : String(fnOrSource);
    this._initScripts.push(source);
    await this._send("Page.addScriptToEvaluateOnNewDocument", { source });
  }

  async addScriptTag({ content, url }) {
    if (url) {
      return this.evaluate(async (u) => {
        await new Promise((res, rej) => {
          const s = document.createElement("script");
          s.src = u; s.onload = res; s.onerror = () => rej(new Error("script failed: " + u));
          document.head.appendChild(s);
        });
      }, url);
    }
    // Evaluated rather than appended as a <script> node: for a library such as
    // axe-core the effect on `window` is identical, and a 500 KB string does
    // not have to survive a trip through the page's own HTML parser.
    const r = await this._send("Runtime.evaluate",
                               { expression: String(content), returnByValue: false });
    if (r.exceptionDetails) throw new Error(describeException(r.exceptionDetails));
    return null;
  }

    /**
     * Run one expression in every frame of the page, the main document first,
     * and return what each answered. For the things that live in an iframe: a
     * consent dialog, an embedded form, a chat widget. A frame that has gone
     * away, or that throws, is skipped rather than failing the whole call.
     */
    async evaluateInFrames(expression) {
      const out = [];
      const ids = [...this._jsContexts.entries()]
        .sort((a, b) => (b[1].isDefault ? 1 : 0) - (a[1].isDefault ? 1 : 0));
      for (const [id, info] of ids) {
        let r;
        try {
          r = await this._send("Runtime.evaluate", {
            expression, contextId: id, returnByValue: true, awaitPromise: true });
        } catch (e) { continue; }
        if (r.exceptionDetails) continue;
        out.push({ origin: info.origin, isDefault: info.isDefault,
                   value: r.result ? r.result.value : undefined });
      }
      return out;
    }


  /**
   * waitUntil: "load" | "domcontentloaded" | "networkidle"
   * Resolves to a response object, or throws the way the tools expect so their
   * existing certificate and timeout branches still fire.
   */
  async goto(url, opts = {}) {
    const waitUntil = opts.waitUntil || "load";
    const timeout = opts.timeout || 30000;
    this._loaded = false;
    this._domReady = false;
    this._failures = [];
    this._mainRequestId = null;
    this._responses.clear();
    this._extraInfo.clear();
    this._inflight.clear();
    this._lastActivity = Date.now();

    const nav = await this._send("Page.navigate", { url });
    // Chrome answers net::ERR_ABORTED for navigations it then goes on to commit
    // perfectly well: a redirect that replaces the first request, a client-side
    // redirect fired before load, a prerender swap. Measured on 21 Dec 2026:
    // three live sites all answered this way and all loaded, while a JavaScript
    // navigation to the same URL worked. So that one error is not a verdict.
    // Let the lifecycle decide instead, and keep every other error fatal here,
    // where the message still says which step failed.
    const softAbort = nav.errorText === "net::ERR_ABORTED";
    let abortedAt = softAbort ? Date.now() : 0;
    if (nav.errorText && !softAbort) throw new Error(nav.errorText + " at " + url);

    const deadline = Date.now() + timeout;
    const ready = () => {
      if (waitUntil === "domcontentloaded") return this._domReady;
      if (waitUntil === "networkidle") {
        return this._loaded && this._inflight.size === 0 &&
               Date.now() - this._lastActivity > 500;
      }
      return this._loaded;
    };
    while (!ready()) {
      // An aborted document request is not a failed page: it is the request
      // that got replaced, by a redirect or by the next navigation, and a
      // second one commits moments later. Treating it as fatal is what made
      // three live sites unreadable here while they opened fine in a browser.
      const mainFailure = this._failures.find((f) => f.type === "Document" &&
        f.errorText !== "net::ERR_ABORTED");
      if (mainFailure) throw new Error(mainFailure.errorText + " at " + url);
      // If nothing has committed a short wait after the abort AND nothing is
      // in flight, nothing is coming: a 204, a download, a refused navigation.
      // Fail with the real reason rather than sitting there until the timeout.
      // The in-flight test is what keeps a slow replacement alive: the first
      // version of this check used the clock alone and dropped a real site
      // whose second request simply took longer than the grace window.
      const aborted = softAbort ||
        this._failures.some((f) => f.type === "Document" && f.errorText === "net::ERR_ABORTED");
      if (aborted && !abortedAt) abortedAt = Date.now();
      if (abortedAt && !this._domReady && !this._loaded && this._inflight.size === 0 &&
          Date.now() - abortedAt > ABORT_GRACE_MS) {
        throw new Error("net::ERR_ABORTED at " + url);
      }
      if (Date.now() > deadline) {
        const e = new Error(`Timeout ${timeout}ms exceeded waiting for ${waitUntil} at ${url}` +
          (abortedAt ? " (a request reported net::ERR_ABORTED and nothing committed after it)" : ""));
        e.name = "TimeoutError";
        throw e;
      }
      await sleep(50);
    }

    const main = this._mainRequestId ? this._responses.get(this._mainRequestId) : null;
    const last = main || [...this._responses.values()].find((r) => r.url === url) ||
                 [...this._responses.values()][0] || null;
    if (!last) return null;
    const id = this._mainRequestId;
    return {
      status: () => last.status,
      headers: () => lowerKeys(last.headers),
      url: () => last.url,
      ok: () => last.status >= 200 && last.status < 300,
      text: () => (id ? this._body(id) : this.content()),
    };
  }

  async evaluate(fnOrExpr, arg) {
    const expression = typeof fnOrExpr === "function"
      ? `(${fnOrExpr.toString()})(${arg === undefined ? "undefined" : JSON.stringify(arg)})`
      : String(fnOrExpr);
    const r = await this._send("Runtime.evaluate", {
      expression, awaitPromise: true, returnByValue: true,
      userGesture: true,
    });
    if (r.exceptionDetails) throw new Error(describeException(r.exceptionDetails));
    return r.result ? r.result.value : undefined;
  }

  /**
   * study.js wants a handle so it can hover the real element. A handle here is
   * the element's box, and hover() moves the real mouse to the middle of it:
   * a dispatched mouseover event does not trigger a :hover rule, and getting
   * that wrong is the reason the hover measurements existed in the first place.
   */
  async evaluateHandle(fnOrExpr, arg) {
    const page = this;
    const expression = typeof fnOrExpr === "function"
      ? `(${fnOrExpr.toString()})(${arg === undefined ? "undefined" : JSON.stringify(arg)})`
      : String(fnOrExpr);
    const r = await this._send("Runtime.evaluate",
                               { expression, awaitPromise: true, returnByValue: false });
    if (r.exceptionDetails) throw new Error(describeException(r.exceptionDetails));
    const objectId = r.result && r.result.objectId;
    const element = {
      async boundingBox() {
        if (!objectId) return null;
        try {
          const m = await page._send("DOM.getBoxModel", { objectId });
          const q = m.model.content;
          return { x: q[0], y: q[1], width: m.model.width, height: m.model.height };
        } catch { return null; }
      },
      async hover() {
        const b = await element.boundingBox();
        if (!b) throw new Error("element has no box to hover");
        const x = Math.round(b.x + b.width / 2), y = Math.round(b.y + b.height / 2);
        await page._send("Input.dispatchMouseEvent", { type: "mouseMoved", x, y, button: "none" });
      },
      async click() {
        const b = await element.boundingBox();
        if (!b) throw new Error("element has no box to click");
        await page._clickAt(Math.round(b.x + b.width / 2), Math.round(b.y + b.height / 2));
      },
      async dispose() { if (objectId) await page._send("Runtime.releaseObject", { objectId }).catch(() => {}); },
    };
    return { asElement: () => element, dispose: element.dispose };
  }

  get mouse() {
    const page = this;
    return {
      async move(x, y) {
        page._mouseX = x; page._mouseY = y;
        await page._send("Input.dispatchMouseEvent",
                         { type: "mouseMoved", x: Math.round(x), y: Math.round(y), button: "none" });
      },
      async wheel(deltaX, deltaY) {
        // CDP wheels at a point; the page-level call does not carry one, so it
        // uses wherever the mouse was last put, and the middle of the viewport
        // before it has been put anywhere.
        const x = page._mouseX !== undefined ? page._mouseX : 200;
        const y = page._mouseY !== undefined ? page._mouseY : 300;
        await page._send("Input.dispatchMouseEvent", {
          type: "mouseWheel", x: Math.round(x), y: Math.round(y),
          deltaX: deltaX || 0, deltaY: deltaY || 0,
        });
      },
      async click(x, y) { await page._clickAt(Math.round(x), Math.round(y)); },
      async down() { await page._send("Input.dispatchMouseEvent",
        { type: "mousePressed", x: page._mouseX || 0, y: page._mouseY || 0,
          button: "left", clickCount: 1 }); },
      async up() { await page._send("Input.dispatchMouseEvent",
        { type: "mouseReleased", x: page._mouseX || 0, y: page._mouseY || 0,
          button: "left", clickCount: 1 }); },
    };
  }

  async _clickAt(x, y) {
    await this._send("Input.dispatchMouseEvent",
                     { type: "mouseMoved", x, y, button: "none" });
    await this._send("Input.dispatchMouseEvent",
                     { type: "mousePressed", x, y, button: "left", clickCount: 1 });
    await this._send("Input.dispatchMouseEvent",
                     { type: "mouseReleased", x, y, button: "left", clickCount: 1 });
  }

  /**
   * A narrow locator: enough for "click the consent button" and nothing more.
   * The :has-text() form is translated here, because analytics.js uses it
   * and a consent banner is the one thing that stands between a tag check and
   * the tags it is checking.
   */
  locator(selector) {
    const page = this;
    const resolve = `(() => {
      const sel = ${JSON.stringify(selector)};
      const parts = sel.split(",").map(s => s.trim()).filter(Boolean);
      for (const part of parts) {
        const m = part.match(/^(.*?):has-text\\((?:'|")(.*?)(?:'|")\\)$/);
        if (m) {
          const base = m[1] || "*";
          const want = m[2].toLowerCase();
          for (const el of document.querySelectorAll(base)) {
            if ((el.textContent || "").trim().toLowerCase().includes(want)) return el;
          }
          continue;
        }
        const el = document.querySelector(part);
        if (el) return el;
      }
      return null;
    })()`;
    const handleFor = async () => {
      const h = await page.evaluateHandle(resolve);
      return h.asElement();
    };
    const api = {
      first: () => api,
      async isVisible() {
        return page.evaluate(`(() => {
          const el = ${resolve};
          if (!el) return false;
          const s = getComputedStyle(el), r = el.getBoundingClientRect();
          return s.display !== "none" && s.visibility !== "hidden" &&
                 +s.opacity !== 0 && r.width > 0 && r.height > 0;
        })()`);
      },
      async click() {
        const el = await handleFor();
        const box = await el.boundingBox();
        if (!box) throw new Error("locator matched nothing to click: " + selector);
        await el.click();
      },
      async count() {
        return page.evaluate(`(${resolve} ? 1 : 0)`);
      },
    };
    return api;
  }

  async content() {
    return this.evaluate(() => document.documentElement.outerHTML);
  }

  async screenshot(opts = {}) {
    const params = { format: "png", captureBeyondViewport: !!opts.fullPage };
    if (opts.fullPage) {
      const m = await this._send("Page.getLayoutMetrics");
      const size = m.cssContentSize || m.contentSize;
      // Chrome refuses a capture taller than its texture limit and returns an
      // empty string rather than an error, which reads as a written file of
      // zero bytes. Clamp instead, and say so in the report by writing what
      // was actually captured.
      params.clip = { x: 0, y: 0, width: Math.ceil(size.width),
                      height: Math.min(Math.ceil(size.height), 16000), scale: 1 };
    }
    const r = await this._send("Page.captureScreenshot", params);
    if (!r.data) throw new Error("the browser returned an empty screenshot");
    const buf = Buffer.from(r.data, "base64");
    if (opts.path) {
      fs.mkdirSync(path.dirname(path.resolve(opts.path)), { recursive: true });
      fs.writeFileSync(opts.path, buf);
    }
    return buf;
  }

  waitForTimeout(ms) { return sleep(ms); }

  async close() {
    if (this._closed) return;
    this._closed = true;
    if (this._off) this._off();
    try { await this._conn.send("Target.closeTarget", { targetId: this._targetId }); }
    catch { /* already closed */ }
    this._ctx._pages.delete(this);
  }
}

function describeException(d) {
  const ex = d.exception || {};
  return String(ex.description || ex.value || d.text || "page threw").slice(0, 500);
}

module.exports = {
  launch,
  findBrowser,
  resourceType,
  lowerKeys,
  candidates,
  NO_BROWSER,
  DEFAULT_UA,
};
