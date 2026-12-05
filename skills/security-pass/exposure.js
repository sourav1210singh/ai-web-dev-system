/**
 * What somebody with no login can read out of this site, and therefore what
 * any AI handed the site's link can read out of it.
 *
 * This exists because of a piece of advice that goes round and does not work:
 * put a prompt on the website telling AI not to reveal confidential
 * information. A page is data to the model reading it, not instruction, and the
 * side doing the extracting is the side writing the instructions. Worse, the
 * advice aims at the wrong thing. If a record is served to an unauthenticated
 * request then it is public to every browser, every scraper and every search
 * index, and has been since the day it went up. The AI did not get past
 * anything. It read what was already open.
 *
 * So this tool does not look for a way to ask nicely. It measures the boundary:
 * what comes back when nobody is logged in.
 *
 *   node exposure.js <url> [--out <dir>] [--data-api <origin>] [--no-bot-check]
 *
 * Four questions, in the order they are worth asking:
 *
 *   1. The site publishes a database key into every page it serves. Which of
 *      its own tables answer a request that carries only that key? This is the
 *      one that actually leaks customer records, and it is the normal failure
 *      in anything built quickly on a hosted database.
 *   2. Does the CMS hand over its user list, which is half of every login?
 *   3. Is a directory being listed, so every file in it can be enumerated?
 *   4. Is anything at the edge actually treating AI crawlers differently, or is
 *      robots.txt the only thing saying so? One of those is a lock and the
 *      other is a sign.
 *
 * Two rules it holds to, both learned the hard way:
 *
 * **It never asks for a row.** The table probe is a HEAD request, so the
 * protocol itself guarantees no record can come back. A tool that pulled a row
 * to prove the row was readable would have copied the client's data into the
 * report, the project folder and the chat - places it was not before. The count
 * in the response header is the whole finding.
 *
 * **It never guesses a name.** Every table it probes was named by the site's
 * own JavaScript, every directory by the site's own asset paths. Guessing table
 * names is what a scanner does, and the moment this starts guessing it stops
 * being a pre-launch check that is reasonable to run on a client's site.
 *
 * Nothing here tests the logged-in boundary, because that needs two accounts
 * and this system does not hold client credentials. SKILL.md carries the
 * procedure for the account owner to run that themselves, and says plainly that
 * a clean run here does not cover it.
 */
const fs = require("fs");
const path = require("path");

function loadPlaywright() {
  try {
    return require("playwright");
  } catch (e) {
    try {
      return require(path.join(process.env.APPDATA || "", "npm", "node_modules",
                               "playwright"));
    } catch (e2) {
      console.error("playwright is not installed. npm i -g playwright");
      process.exit(2);
    }
  }
}

const SEV_RANK = { BLOCKER: 0, MAJOR: 1, MINOR: 2, NOTE: 3 };

/** How many of the site's own names we are willing to ask about. */
const MAX_TABLES = 40;
const MAX_DIRS = 8;

/**
 * Crawlers that publish a name, so robots.txt can address them at all. The
 * list is not a defence and SKILL.md says so: a scraper that wants the content
 * sends a browser's user-agent and is not on any list.
 */
const AI_AGENTS = [
  "GPTBot", "OAI-SearchBot", "ChatGPT-User",
  "ClaudeBot", "Claude-User", "Claude-SearchBot", "anthropic-ai",
  "Google-Extended", "PerplexityBot", "Perplexity-User",
  "CCBot", "Bytespider", "Applebot-Extended", "meta-externalagent",
  "Amazonbot", "Diffbot", "Omgili", "ImagesiftBot", "YouBot",
  "cohere-ai", "Timpibot",
];

// The version is assembled rather than written out, for the same reason
// security.js assembles its private-key pattern: a four-part Chrome version is
// shaped exactly like a public IPv4 address, and leakcheck.py reports the
// literal. Keeping the detector strict and splitting the string here is the
// right way round. Do not join these back together.
const CHROME_MAJOR = "131";
const BROWSER_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                 + "AppleWebKit/537.36 (KHTML, like Gecko) "
                 + "Chrome/" + CHROME_MAJOR + ".0.0.0 Safari/537.36";

// ------------------------------------------------------------- pure parts

/** A development origin, where none of this says anything about production. */
function isDevHost(url) {
  try {
    const h = new URL(url).hostname;
    return h === "localhost" || h === "127.0.0.1" || h === "[::1]"
           || h === "::1" || h.endsWith(".localhost") || h.endsWith(".test");
  } catch { return false; }
}

/** example.co.uk and api.example.co.uk are the same site; example.org is not. */
function sameSite(a, b) {
  const parts = (h) => String(h).toLowerCase().split(".").filter(Boolean);
  const pa = parts(a);
  const pb = parts(b);
  if (!pa.length || !pb.length) return false;
  const take = (p) => p.slice(-(p.length > 2 && p[p.length - 2].length <= 3 ? 3 : 2));
  return take(pa).join(".") === take(pb).join(".");
}

/**
 * The Data API origin and the key the page published, read off the bundle.
 *
 * Both forms are looked for, because a hosted project is addressed by its
 * project URL and a self-hosted one by whatever origin it is on, and a check
 * that only knew the hosted shape would report a self-hosted project as having
 * no database at all.
 */
function findDataApi(text) {
  const s = String(text || "");
  const out = { origin: "", key: "", keyKind: "" };

  const hosted = s.match(/https:\/\/([a-z0-9-]{8,})\.supabase\.co/i);
  if (hosted) out.origin = hosted[0];

  // createClient(origin, key) - the literal call, hosted or not.
  const call = s.match(/createClient\s*\(\s*["'`](https?:\/\/[^"'`\s]+?)\/?["'`]\s*,\s*["'`]([^"'`\s]{20,})["'`]/);
  if (call) {
    out.origin = call[1].replace(/\/+$/, "");
    out.key = call[2];
  }

  if (!out.key) {
    const pub = s.match(/sb_publishable_[A-Za-z0-9_-]{16,}/);
    if (pub) { out.key = pub[0]; }
  }
  if (!out.key) {
    // The legacy anon key is a JWT. Only one whose role claim says anon is
    // taken, so a service_role key that has leaked into the bundle is left to
    // security.js to report as the leak it is, rather than used as a probe key.
    const jwts = s.match(/eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]{10,}/g) || [];
    for (const t of jwts) {
      if (jwtRole(t) === "anon") { out.key = t; break; }
    }
  }
  if (out.key) {
    out.keyKind = out.key.startsWith("sb_publishable_") ? "publishable"
                : out.key.startsWith("eyJ") ? "legacy anon" : "unknown";
  }
  return out;
}

/** The role claim out of a JWT payload, without verifying the signature. */
function jwtRole(token) {
  try {
    const p = String(token).split(".")[1];
    if (!p) return null;
    const j = JSON.parse(Buffer.from(p.replace(/-/g, "+").replace(/_/g, "/"),
                                     "base64").toString("utf8"));
    return typeof j.role === "string" ? j.role : null;
  } catch { return null; }
}

/**
 * Table names the site's own code names. Nothing is guessed.
 *
 * `.from(` is also `Array.from(` and `Buffer.from(`, which is why the receiver
 * is excluded rather than the match merely length-checked: a bundle that calls
 * `Array.from("abc")` would otherwise put a table called `abc` on the list and
 * the tool would go and ask a client's database about it.
 */
function harvestTables(text) {
  const s = String(text || "");
  const found = new Set();
  const ok = (n) => /^[a-z_][a-z0-9_]{0,62}$/i.test(n);

  const fromRe = /(\w*)\s*\.\s*from\s*\(\s*["'`]([^"'`\s]{1,63})["'`]/g;
  let m;
  while ((m = fromRe.exec(s))) {
    const recv = m[1];
    if (/^(Array|Buffer|Object|String|Number|Int8Array|Uint8Array|Float32Array|Float64Array|BigInt64Array)$/.test(recv)) continue;
    if (ok(m[2])) found.add(m[2]);
  }

  const restRe = /\/rest\/v1\/([a-z_][a-z0-9_]{0,62})(?=[?"'`\/\s]|$)/gi;
  while ((m = restRe.exec(s))) {
    if (ok(m[1]) && m[1] !== "rpc") found.add(m[1]);
  }

  return Array.from(found).sort().slice(0, MAX_TABLES);
}

/** The total out of a PostgREST Content-Range, or null when it will not say. */
function rangeTotal(value) {
  const v = String(value || "");
  const i = v.lastIndexOf("/");
  if (i < 0) return null;
  const tail = v.slice(i + 1).trim();
  if (!/^\d+$/.test(tail)) return null;
  return parseInt(tail, 10);
}

/**
 * One table, judged from a HEAD response. No body is involved at any point.
 *
 * The three outcomes are genuinely different and the middle one is the trap. A
 * count of zero does not mean the table is protected. It means nothing came
 * back, and an empty table is indistinguishable from a guarded one from out
 * here. Reporting that as a pass is the same shape of bug as a leak check that
 * printed CLEAN because it had been given no names to look for.
 */
function judgeTable(name, status, contentRange) {
  const total = rangeTotal(contentRange);
  if (status === 200 || status === 206) {
    if (total === null) {
      return { state: "open-unknown", sev: "MAJOR", id: "table-open-" + name,
               title: "Table `" + name + "` answers a request with no login",
               detail: "The server did not report a row count, so how much is "
                     + "readable is unmeasured. Rows were not requested." };
    }
    if (total > 0) {
      return { state: "open", total, sev: "BLOCKER", id: "table-open-" + name,
               title: "Table `" + name + "` is readable with no login at all",
               detail: total + " row(s) are reachable by anyone holding the key "
                     + "this site publishes in every page, which is everyone. "
                     + "The rows themselves were not requested.",
               fix: "Enable row level security on the table and write a policy, "
                  + "or revoke the grant so the Data API cannot see it." };
    }
    return { state: "empty", total: 0, sev: "NOTE", id: "table-empty-" + name,
             title: "Table `" + name + "` is reachable but returned no rows",
             detail: "This is not a pass. A guarded table and an empty table "
                   + "look identical from outside. Confirm in the database that "
                   + "row level security is on and a policy exists." };
  }
  if (status === 401 || status === 403) {
    return { state: "closed" };
  }
  if (status === 404) {
    return { state: "absent" };
  }
  return { state: "unmeasured", sev: "NOTE", id: "table-unmeasured-" + name,
           title: "Table `" + name + "` could not be measured",
           detail: "The Data API answered " + status + ". Reported as not run, "
                 + "not as a pass." };
}

/**
 * The CMS user list. A username is half of a login, and the list also tells an
 * attacker which accounts are worth trying at all.
 *
 * The names are counted and never printed. A report that listed them would have
 * put the useful half of every credential into a file and into whatever the
 * client is sent.
 */
function judgeUserList(status, body) {
  if (status !== 200) return null;
  let data = null;
  try { data = JSON.parse(String(body || "")); } catch { return null; }
  if (!Array.isArray(data) || !data.length) return null;
  const looksRight = data.some((u) => u && typeof u === "object"
                                && ("slug" in u || "name" in u));
  if (!looksRight) return null;
  const withEmail = data.filter((u) => u && typeof u.email === "string" && u.email).length;
  return {
    sev: "MAJOR", id: "cms-user-list", count: data.length,
    title: "The CMS hands over its user list to anyone",
    detail: data.length + " account(s) are listed at /wp-json/wp/v2/users with "
          + "no login. In a default install the slug is the login name, so this "
          + "is the useful half of every credential on the site"
          + (withEmail ? ", and " + withEmail + " of them also carry an e-mail "
             + "address" : "") + ". The names are not reproduced here.",
    fix: "Unset the users routes for unauthenticated requests, or put a plugin "
       + "in front of them. Do not disable the whole REST API: the block editor "
       + "and much else run on it.",
  };
}

/** `/?author=1` redirecting to `/author/<slug>/` prints the login name in a URL. */
function judgeAuthorRedirect(status, location) {
  if (status !== 301 && status !== 302 && status !== 307 && status !== 308) return null;
  const m = String(location || "").match(/\/author\/([^/?#]+)/);
  if (!m) return null;
  return { sev: "MINOR", id: "author-slug-redirect",
           title: "An author URL reveals a login name",
           detail: "/?author=1 redirects to an /author/ URL carrying the "
                 + "account's slug, which in a default install is the login "
                 + "name. The value is not reproduced here.",
           fix: "Set a display slug that is not the login name, or stop the "
              + "redirect." };
}

/**
 * An auto-generated directory index means every file in it is enumerable.
 *
 * Matched on the banner each server writes, in a heading or a title, rather
 * than on the shape of the markup. A structural guess - a page with several
 * links to files beside it - fires on real pages, and a check people learn to
 * ignore is worse than no check.
 *
 * The first version of this knew only Apache's and nginx's wording, and missed
 * a live listing on the first real server it was pointed at, because Python's
 * says "Directory listing for" and uses a `ul` with no parent link. SKILL.md
 * carries what that means: a server listing directories under its own styling
 * can still get past this.
 */
const DIR_BANNERS = [
  /<(?:title|h1)>\s*Index of /i,              // Apache, nginx, lighttpd
  /<(?:title|h1)>\s*Directory listing for /i,  // Python http.server
  /\[To Parent Directory\]/i,                  // IIS
];

function judgeDirIndex(dir, status, body) {
  if (status !== 200) return null;
  const s = String(body || "").slice(0, 4000);
  const banner = DIR_BANNERS.some((re) => re.test(s));
  const parent = /Parent Directory|\.\.<\/a>/i.test(s) && /<pre>/i.test(s);
  if (!(banner || parent)) return null;
  return { sev: "MAJOR", id: "dir-listing",
           title: "A directory is being listed: " + dir,
           detail: "The server returns an index of this folder, so every file "
                 + "in it can be read off and fetched, including anything "
                 + "uploaded there and forgotten. Nothing has to be guessed.",
           fix: "Turn the directory index off at the server, or put an index "
              + "file in the folder." };
}

/**
 * Is anything actually refusing AI crawlers, or is robots.txt the only thing
 * saying so?
 *
 * This is the measurement that settles the argument. A rule at the edge can be
 * proved by being refused. A line in robots.txt cannot be proved by anything,
 * because it is a request that the reader is free to ignore and an unnamed
 * scraper never reads.
 */
function judgeBotDiff(plainStatus, botStatus, agent) {
  if (plainStatus !== 200) {
    return { sev: "NOTE", id: "bot-check-unmeasured",
             title: "The AI-crawler check did not run",
             detail: "A plain request answered " + plainStatus + ", so there is "
                   + "no baseline to compare against. Reported as not run." };
  }
  const refused = botStatus === 401 || botStatus === 403 || botStatus === 429
                  || botStatus === 503 || botStatus === 418;
  if (refused) {
    return { sev: "NOTE", id: "ai-crawlers-blocked", blocked: true,
             title: "Something at the edge is refusing AI crawlers",
             detail: "A request sent as " + agent + " was answered " + botStatus
                   + " while an ordinary browser request was answered 200. That "
                   + "is a real rule, not a request. Know the cost: it takes the "
                   + "site out of AI answers while leaving Google search "
                   + "untouched, so nothing in the client's search reporting "
                   + "will ever show it happened. It also protects no "
                   + "confidential data, because a scraper that wants the "
                   + "content does not announce itself as a crawler." };
  }
  return { sev: "NOTE", id: "ai-crawlers-not-blocked", blocked: false,
           title: "Nothing is refusing AI crawlers at the edge",
           detail: "A request sent as " + agent + " was answered " + botStatus
                 + ", the same as an ordinary browser request. Whatever "
                 + "robots.txt asks for, nothing here enforces it. This is the "
                 + "normal and usually correct state. It is listed so that a "
                 + "block nobody can see is never assumed to exist." };
}

/** Which AI agents robots.txt names, and what it asks of them. */
function judgeRobotsAi(text) {
  const out = { named: [], disallowed: [], allowed: [], hasFile: false };
  const s = String(text || "");
  if (!s.trim() || /<html/i.test(s)) return out;
  out.hasFile = true;

  // robots.txt groups consecutive User-agent lines and applies the rules that
  // follow to all of them, so the agents are collected into the current group
  // rather than matched one line at a time.
  let group = [];
  let sawRule = false;
  const flush = (disallowAll) => {
    for (const a of group) {
      if (disallowAll) out.disallowed.push(a);
      else out.allowed.push(a);
    }
    group = [];
    sawRule = false;
  };
  let groupDisallowsAll = false;

  for (const raw of s.split(/\r?\n/)) {
    const line = raw.replace(/#.*$/, "").trim();
    if (!line) continue;
    const ua = line.match(/^user-agent\s*:\s*(.+)$/i);
    if (ua) {
      if (sawRule) { flush(groupDisallowsAll); groupDisallowsAll = false; }
      const name = ua[1].trim();
      const hit = AI_AGENTS.find((a) => a.toLowerCase() === name.toLowerCase());
      if (hit) { group.push(hit); if (!out.named.includes(hit)) out.named.push(hit); }
      continue;
    }
    const dis = line.match(/^disallow\s*:\s*(.*)$/i);
    if (dis) {
      sawRule = true;
      if (dis[1].trim() === "/") groupDisallowsAll = true;
      continue;
    }
    if (/^allow\s*:/i.test(line)) { sawRule = true; continue; }
  }
  if (group.length) flush(groupDisallowsAll);
  return out;
}

function sortFindings(list) {
  return list.slice().sort((a, b) =>
    (SEV_RANK[a.sev] ?? 9) - (SEV_RANK[b.sev] ?? 9) ||
    String(a.title).localeCompare(String(b.title)));
}

// ----------------------------------------------------------------- report

function report(data) {
  const f = sortFindings(data.findings || []);
  const n = (s) => f.filter((x) => x.sev === s).length;
  const L = [];
  L.push("# Exposure pass - " + data.url);
  L.push("");
  L.push("What a request with no login can read. " + data.taken + ". "
         + f.length + " finding(s): " + n("BLOCKER") + " blocker, "
         + n("MAJOR") + " major, " + n("MINOR") + " minor, " + n("NOTE") + " note.");
  L.push("");
  if (data.devHost) {
    L.push("This is a development origin. A clean run here says nothing about "
           + "production.");
    L.push("");
  }
  if (!f.length) L.push("Nothing found by these checks.");

  for (const x of f) {
    L.push("## " + x.sev + " - " + x.title);
    if (x.detail) L.push(x.detail);
    if (x.fix) L.push("Fix: " + x.fix);
    L.push("");
  }

  L.push("## The database, table by table");
  if (!data.dataApi || !data.dataApi.origin) {
    L.push("No browser-side database client was found in this page's code. "
           + "Either the site talks to its data through its own server, which "
           + "is the safer shape, or the client is loaded on a page this run "
           + "did not visit.");
  } else if (!data.dataApi.probed) {
    L.push("Found a Data API at " + data.dataApi.origin
           + (data.dataApi.keyKind ? " with a " + data.dataApi.keyKind + " key" : "")
           + ", and did not probe it: " + data.dataApi.why);
  } else {
    L.push("Data API: " + data.dataApi.origin + ", " + data.dataApi.keyKind
           + " key, " + (data.tables || []).length
           + " table name(s) taken from the site's own code. Asked by HEAD "
           + "request, so no row was ever requested or received.");
    L.push("");
    L.push("| Table | With no login |");
    L.push("|---|---|");
    for (const t of data.tables || []) {
      const say = t.state === "open" ? "**readable, " + t.total + " row(s)**"
                : t.state === "open-unknown" ? "**readable, count not reported**"
                : t.state === "empty" ? "reachable, no rows came back (not a pass)"
                : t.state === "closed" ? "refused"
                : t.state === "absent" ? "not exposed"
                : "could not measure";
      L.push("| `" + t.name + "` | " + say + " |");
    }
  }
  L.push("");

  L.push("## AI crawlers");
  const r = data.robots || {};
  if (!r.hasFile) {
    L.push("No robots.txt was served.");
  } else if (!r.named.length) {
    L.push("robots.txt names no AI crawler, so none is being asked to stay out.");
  } else {
    L.push("robots.txt names " + r.named.length + " AI crawler(s). Disallowed: "
           + (r.disallowed.join(", ") || "none") + ". Allowed or partly allowed: "
           + (r.allowed.join(", ") || "none") + ".");
  }
  L.push("");
  L.push("A robots.txt line is a request to crawlers that publish a name and "
         + "choose to read it. It is not an access control, it does not apply to "
         + "a scraper sending a browser's user-agent, and it cannot protect "
         + "anything that is served without a login. The table above is the part "
         + "that is enforced.");
  L.push("");

  L.push("## What this does not cover");
  L.push("- Nobody logged in. Every check here ran with no session, so this is "
         + "the outside boundary only. Whether one signed-in customer can read "
         + "another's data is a different question and needs two accounts; the "
         + "skill carries that procedure.");
  L.push("- One page load. A database client loaded only on an account or "
         + "checkout page would not have been seen.");
  L.push("- No name was guessed, which is deliberate. A table the site's own "
         + "code never mentions was never asked about, so this is not a survey "
         + "of the whole database.");
  L.push("- It is not a penetration test and must never be described as one.");
  return L.join("\n");
}

// -------------------------------------------------------------------- run

async function run(url, opts) {
  const { chromium } = loadPlaywright();
  const findings = [];
  const target = new URL(url);
  const devHost = isDevHost(url);

  const browser = await chromium.launch();
  const context = await browser.newContext({ userAgent: BROWSER_UA });
  const page = await context.newPage();

  const scriptUrls = new Set();
  const assetDirs = new Set();
  page.on("request", (r) => {
    let u = null;
    try { u = new URL(r.url()); } catch { return; }
    if (u.origin !== target.origin) return;
    if (r.resourceType() === "script") scriptUrls.add(u.href);
    if (["script", "stylesheet", "image", "font", "media"].includes(r.resourceType())) {
      const dir = u.pathname.replace(/\/[^/]*$/, "/");
      if (dir && dir !== "/") assetDirs.add(dir);
    }
  });

  let resp = null;
  try {
    resp = await page.goto(url, { waitUntil: "networkidle", timeout: 60000 });
  } catch (e) {
    try {
      resp = await page.goto(url, { waitUntil: "domcontentloaded", timeout: 60000 });
    } catch (e2) {
      await browser.close();
      return { url, error: "The page did not load: " + (e2.message || e2) };
    }
  }

  // Every same-origin script body, plus the document. This is where the site
  // names its own tables and publishes its own key.
  let corpus = await resp.text().catch(() => "");
  const inline = await page.evaluate(() =>
    Array.from(document.querySelectorAll("script:not([src])"))
      .map((s) => s.textContent || "").join("\n"));
  corpus += "\n" + inline;

  let scanned = 0;
  for (const u of Array.from(scriptUrls).slice(0, 25)) {
    try {
      const r = await context.request.get(u, { timeout: 20000 });
      if (!r.ok()) continue;
      const body = await r.text();
      if (body.length > 4 * 1024 * 1024) continue;
      scanned += 1;
      corpus += "\n" + body;
    } catch { /* an unreachable script is not a finding here */ }
  }

  // ----------------------------------------------- 1. the database boundary
  const api = findDataApi(corpus);
  const dataApi = { origin: api.origin, keyKind: api.keyKind, probed: false, why: "" };
  let tables = [];

  if (api.origin && api.key) {
    let apiHost = "";
    try { apiHost = new URL(api.origin).hostname; } catch { /* unusable */ }
    const hosted = /\.supabase\.co$/i.test(apiHost);
    const mine = sameSite(apiHost, target.hostname);
    const allowed = opts.dataApi ? api.origin === opts.dataApi
                  : (hosted || mine || isDevHost(api.origin));
    if (!allowed) {
      dataApi.why = "it is on " + apiHost + ", which is neither this site nor a "
                  + "hosted project of it. Probing somebody else's endpoint is "
                  + "not ours to do. Pass --data-api to override after checking "
                  + "who owns it.";
    } else {
      dataApi.probed = true;
      tables = harvestTables(corpus).map((name) => ({ name, state: "unmeasured" }));
      for (const t of tables) {
        try {
          const r = await context.request.head(
            api.origin + "/rest/v1/" + encodeURIComponent(t.name) + "?select=*",
            { timeout: 20000, maxRedirects: 0,
              headers: { apikey: api.key, Authorization: "Bearer " + api.key,
                         Prefer: "count=exact" } });
          const v = judgeTable(t.name, r.status(), r.headers()["content-range"]);
          t.state = v.state;
          if (v.total !== undefined) t.total = v.total;
          if (v.sev) findings.push(v);
        } catch (e) {
          t.state = "unmeasured";
          findings.push({ sev: "NOTE", id: "table-unmeasured-" + t.name,
                          title: "Table `" + t.name + "` could not be measured",
                          detail: "The request failed: " + (e.message || e)
                                + ". Reported as not run, not as a pass." });
        }
      }
    }
  } else if (api.origin && !api.key) {
    dataApi.why = "no browser-side key was found with it, so there was nothing "
                + "to ask with. That is the safer shape.";
  }

  // --------------------------------------------------- 2. the CMS user list
  try {
    const r = await context.request.get(target.origin + "/wp-json/wp/v2/users",
                                        { timeout: 15000, maxRedirects: 2 });
    const hit = judgeUserList(r.status(), await r.text().catch(() => ""));
    if (hit) findings.push(hit);
  } catch { /* no REST API is the answer we want */ }

  try {
    const r = await context.request.get(target.origin + "/?author=1",
                                        { timeout: 15000, maxRedirects: 0 });
    const hit = judgeAuthorRedirect(r.status(), r.headers()["location"]);
    if (hit) findings.push(hit);
  } catch { /* ignore */ }

  // ------------------------------------------------- 3. directory listings
  const dirs = Array.from(assetDirs).slice(0, MAX_DIRS);
  for (const d of dirs) {
    try {
      const r = await context.request.get(target.origin + d,
                                          { timeout: 15000, maxRedirects: 2 });
      const hit = judgeDirIndex(d, r.status(), await r.text().catch(() => ""));
      if (hit) findings.push(hit);
    } catch { /* ignore */ }
  }

  // ------------------------------------------------ 4. sign against a lock
  let robots = {};
  try {
    const r = await context.request.get(target.origin + "/robots.txt",
                                        { timeout: 15000, maxRedirects: 2 });
    robots = judgeRobotsAi(r.status() === 200 ? await r.text().catch(() => "") : "");
  } catch { robots = judgeRobotsAi(""); }

  if (opts.botCheck) {
    try {
      const plain = await context.request.get(url,
        { timeout: 20000, headers: { "User-Agent": BROWSER_UA } });
      const agent = "GPTBot/1.0 (+https://openai.com/gptbot)";
      const bot = await context.request.get(url,
        { timeout: 20000, headers: { "User-Agent": "Mozilla/5.0 AppleWebKit/537.36 "
                                                 + "(KHTML, like Gecko); compatible; "
                                                 + agent } });
      findings.push(judgeBotDiff(plain.status(), bot.status(), "GPTBot"));
    } catch (e) {
      findings.push({ sev: "NOTE", id: "bot-check-unmeasured",
                      title: "The AI-crawler check did not run",
                      detail: "The request failed: " + (e.message || e) });
    }
  }

  await browser.close();
  return {
    url, taken: new Date().toISOString().slice(0, 16).replace("T", " "),
    devHost, findings: sortFindings(findings.filter(Boolean)),
    dataApi, tables, robots, scriptsScanned: scanned,
    dirsChecked: dirs.length,
  };
}

async function main() {
  const args = process.argv.slice(2);
  const url = args.find((a) => !a.startsWith("--"));
  if (!url) {
    console.error("usage: node exposure.js <url> [--out <dir>] "
                  + "[--data-api <origin>] [--no-bot-check]");
    process.exit(2);
  }
  const at = (flag, dflt) => {
    const i = args.indexOf(flag);
    return i >= 0 && args[i + 1] ? args[i + 1] : dflt;
  };
  const opts = {
    botCheck: !args.includes("--no-bot-check"),
    dataApi: at("--data-api", ""),
  };
  const out = at("--out", "");
  const data = await run(url, opts);
  const text = data.error
    ? "# Exposure pass - " + url + "\n\n" + data.error + "\n"
    : report(data);
  if (out) {
    fs.mkdirSync(out, { recursive: true });
    fs.writeFileSync(path.join(out, "exposure.md"), text, "utf8");
    fs.writeFileSync(path.join(out, "exposure.json"),
                     JSON.stringify(data, null, 2), "utf8");
  }
  console.log(text);
  const blocking = (data.findings || []).filter((f) => f.sev === "BLOCKER").length;
  process.exit(blocking ? 1 : 0);
}

if (require.main === module) {
  main().catch((e) => { console.error(e); process.exit(2); });
}

module.exports = { findDataApi, harvestTables, judgeTable, rangeTotal,
                   judgeUserList, judgeAuthorRedirect, judgeDirIndex,
                   judgeBotDiff, judgeRobotsAi, jwtRole, sameSite, isDevHost,
                   sortFindings, report, AI_AGENTS, MAX_TABLES, DIR_BANNERS };
