/**
 * Does the exposure pass find what is open, stay quiet about what is closed,
 * and never copy what it found into its own report?
 *
 * Three of these matter more than the rest:
 *
 *   - A table that returns no rows must NOT read as a pass. An empty table and
 *     a guarded one are identical from outside, and a check that rounds that up
 *     is the same bug as a leak check printing CLEAN because it had been given
 *     nothing to look for.
 *   - `Array.from("abc")` must not put a table called `abc` on the list, or the
 *     tool would go and ask a client's database about a name nobody ever had.
 *   - A `service_role` key in the bundle must never be used as the probe key.
 *     It would answer every table and the tool would report the whole database
 *     as open while the real finding, that the secret key is in the page, is
 *     security.js's to make.
 *
 *   node exposuretest.js
 */
const fs = require("fs");
const http = require("http");
const os = require("os");
const path = require("path");
const { spawn } = require("child_process");

const E = require("./exposure.js");

const RESULTS = [];
function ok(name, cond, extra) {
  RESULTS.push(!!cond);
  console.log(`${cond ? "PASS " : "FAIL "} ${name}${extra ? "  [" + extra + "]" : ""}`);
}
const ids = (list) => (list || []).map((f) => f.id);
const has = (list, id) => ids(list).includes(id);
const sevOf = (list, id) => (list || []).find((f) => f.id === id)?.sev;

// ---------------------------------------------------------------- fixtures

const b64 = (o) => Buffer.from(JSON.stringify(o)).toString("base64url");
const JHEAD = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9";
const JSIG = "bm90X2FfcmVhbF9zaWduYXR1cmVfYXRfYWxs";
const jwtFor = (role) => JHEAD + "." + b64({ role, iss: "supabase", iat: 1 }) + "." + JSIG;

const ANON_JWT = jwtFor("anon");
const SERVICE_JWT = jwtFor("service_role");
const PUBLISHABLE = "sb_publishable_" + "A1b2C3d4E5f6G7h8I9j0";

// Planted values that must never appear in a report.
const PLANTED_LOGIN = "zqadmin" + "login";
const PLANTED_EMAIL = "owner@" + "example-planted.test";
const PLANTED_ROW = "Mrs " + "Planted Customer";

// ------------------------------------------------------- findDataApi, keys

ok("a hosted project URL is found",
   E.findDataApi('x="https://abcdefghij.supabase.co";').origin
   === "https://abcdefghij.supabase.co");

{
  const r = E.findDataApi(`createClient("https://abcdefghij.supabase.co","${PUBLISHABLE}")`);
  ok("createClient gives both the origin and the key",
     r.origin === "https://abcdefghij.supabase.co" && r.key === PUBLISHABLE);
  ok("a publishable key is named as publishable", r.keyKind === "publishable");
}

{
  const r = E.findDataApi(`createClient("http://127.0.0.1:9/","${ANON_JWT}")`);
  ok("a self-hosted origin is found too, not only *.supabase.co",
     r.origin === "http://127.0.0.1:9", r.origin);
  ok("a trailing slash is trimmed off the origin", !/\/$/.test(r.origin));
  ok("a legacy anon JWT is named as legacy anon", r.keyKind === "legacy anon");
}

ok("a bare anon JWT is picked up with no createClient call",
   E.findDataApi('var k="' + ANON_JWT + '";').key === ANON_JWT);

ok("a service_role JWT is NEVER taken as the probe key",
   E.findDataApi('var k="' + SERVICE_JWT + '";').key === "",
   "it would answer every table and hide the real finding");

ok("with both keys present only the anon one is used",
   E.findDataApi('a="' + SERVICE_JWT + '";b="' + ANON_JWT + '";').key === ANON_JWT);

ok("no database client means no origin and no key",
   E.findDataApi("const x = 1; export default x;").origin === ""
   && E.findDataApi("const x = 1;").key === "");

ok("jwtRole reads the role claim", E.jwtRole(ANON_JWT) === "anon"
   && E.jwtRole(SERVICE_JWT) === "service_role");
ok("jwtRole survives rubbish", E.jwtRole("not.a.jwt") === null
   && E.jwtRole("") === null);

// ---------------------------------------------------------- harvestTables

{
  const t = E.harvestTables('sb.from("customers").select("*");sb.from(\'orders\')');
  ok("table names come off .from() calls",
     t.includes("customers") && t.includes("orders"), t.join(","));
}

ok("a /rest/v1/ path names a table too",
   E.harvestTables('fetch("/rest/v1/invoices?select=*")').includes("invoices"));

ok("rpc is not treated as a table",
   !E.harvestTables('fetch("/rest/v1/rpc/do_thing")').includes("rpc"));

{
  const t = E.harvestTables('Array.from("abc");Buffer.from("def");Object.from("ghi")');
  ok("Array.from and friends do not invent tables", t.length === 0, t.join(","));
}

ok("a real client call still works when Array.from is beside it",
   E.harvestTables('Array.from("abc");sb.from("leads")').join(",") === "leads");

ok("a .from() with a variable is skipped, because the name is unknown",
   E.harvestTables("sb.from(tableName).select()").length === 0);

ok("names are deduped and sorted",
   E.harvestTables('a.from("b");c.from("b");d.from("a")').join(",") === "a,b");

ok("the harvest is capped so it cannot become a scan",
   E.harvestTables(Array.from({ length: 200 },
     (_, i) => 'sb.from("t' + i + '")').join(";")).length === E.MAX_TABLES,
   "cap " + E.MAX_TABLES);

ok("a name that is not an identifier is rejected",
   E.harvestTables('sb.from("../etc/passwd");sb.from("a b")').length === 0);

// ------------------------------------------------------------- rangeTotal

ok("a total is read off Content-Range", E.rangeTotal("0-24/3573") === 3573);
ok("the star form is read", E.rangeTotal("*/0") === 0);
ok("an unknown total is null, not zero", E.rangeTotal("0-24/*") === null,
   "null and 0 mean different things here");
ok("a missing header is null", E.rangeTotal("") === null
   && E.rangeTotal(undefined) === null);

// -------------------------------------------------------------- judgeTable

{
  const v = E.judgeTable("customers", 200, "*/7");
  ok("rows readable with no login is a blocker", v.sev === "BLOCKER", v.sev);
  ok("the row count is carried", v.total === 7);
  ok("the state says open", v.state === "open");
}

{
  const v = E.judgeTable("posts", 200, "*/0");
  ok("no rows coming back is NOT silence", !!v.sev, "it must still be reported");
  ok("no rows coming back is a note, not a blocker", v.sev === "NOTE", v.sev);
  ok("and the note says in words that it is not a pass",
     /not a pass/i.test(v.detail), "the trap this check exists for");
  ok("the state says empty", v.state === "empty");
}

{
  const v = E.judgeTable("x", 200, "");
  ok("reachable with no count is major, not a pass", v.sev === "MAJOR", v.sev);
  ok("and it says the amount is unmeasured", /unmeasured/i.test(v.detail));
}

ok("401 is closed and silent", E.judgeTable("x", 401).state === "closed"
   && !E.judgeTable("x", 401).sev);
ok("403 is closed and silent", E.judgeTable("x", 403).state === "closed"
   && !E.judgeTable("x", 403).sev);
ok("404 is absent and silent", E.judgeTable("x", 404).state === "absent"
   && !E.judgeTable("x", 404).sev);
{
  const v = E.judgeTable("x", 500);
  ok("a server error is reported as not run", v.state === "unmeasured"
     && /not run/i.test(v.detail), "never rounded up to a pass");
}

ok("a blocker never quotes a row, only a count",
   !/row data|contents/i.test(E.judgeTable("c", 200, "*/7").detail)
   && /not requested/i.test(E.judgeTable("c", 200, "*/7").detail));

// ----------------------------------------------------------- judgeUserList

{
  const body = JSON.stringify([
    { id: 1, name: "Site Owner", slug: PLANTED_LOGIN },
    { id: 2, name: "Editor", slug: "editor2" },
  ]);
  const v = E.judgeUserList(200, body);
  ok("a user list is found", !!v && v.id === "cms-user-list");
  ok("it is major", v.sev === "MAJOR", v && v.sev);
  ok("the count is reported", v.count === 2 && /2 account/.test(v.detail));
  ok("no username is reproduced in the finding",
     !JSON.stringify(v).includes(PLANTED_LOGIN),
     "a username is half of a login");
}

{
  const v = E.judgeUserList(200, JSON.stringify([
    { id: 1, slug: "a", email: PLANTED_EMAIL }]));
  ok("an e-mail on the record is counted", /1 of them also carry/.test(v.detail));
  ok("but the address itself is not printed",
     !JSON.stringify(v).includes(PLANTED_EMAIL));
}

ok("a 403 is no finding", E.judgeUserList(403, "[]") === null);
ok("an empty array is no finding", E.judgeUserList(200, "[]") === null);
ok("the app's own HTML answering 200 is no finding",
   E.judgeUserList(200, "<!doctype html><html><body>home</body></html>") === null,
   "a catch-all route must not read as a user list");
ok("a JSON object that is not a user list is no finding",
   E.judgeUserList(200, JSON.stringify({ code: "rest_no_route" })) === null);
ok("an array of things with no slug or name is no finding",
   E.judgeUserList(200, JSON.stringify([{ id: 1 }, { id: 2 }])) === null);

// ------------------------------------------------------ judgeAuthorRedirect

{
  const v = E.judgeAuthorRedirect(302, "https://x.test/author/" + PLANTED_LOGIN + "/");
  ok("an author redirect is found", !!v && v.id === "author-slug-redirect");
  ok("it is minor", v.sev === "MINOR");
  ok("the slug is not reproduced", !JSON.stringify(v).includes(PLANTED_LOGIN));
}
ok("a 200 is not an author redirect", E.judgeAuthorRedirect(200, "") === null);
ok("a redirect somewhere else is not one either",
   E.judgeAuthorRedirect(302, "https://x.test/home/") === null);
ok("a 301 counts as well", !!E.judgeAuthorRedirect(301, "/author/bob/"));

// ---------------------------------------------------------- judgeDirIndex

ok("an Apache index is found",
   !!E.judgeDirIndex("/uploads/", 200, "<html><head><title>Index of /uploads</title>"
                     + "</head><body><h1>Index of /uploads</h1><pre>"
                     + "<a href='../'>Parent Directory</a></pre>"));
ok("an nginx autoindex is found",
   !!E.judgeDirIndex("/files/", 200, "<html><head><title>Index of /files/</title>"
                     + "</head><body><h1>Index of /files/</h1><hr><pre>"
                     + "<a href='../'>../</a>"));
// Copied from what a live server actually sent. The first version of
// judgeDirIndex returned null for exactly these bytes: it knew Apache's and
// nginx's wording and nothing else, so the first real server this tool was
// pointed at listed a directory and the pass came back clean.
ok("a Python http.server listing is found, which the first version missed",
   !!E.judgeDirIndex("/assets/", 200,
     '<!DOCTYPE HTML>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
     + '<title>Directory listing for /assets/</title>\n</head>\n<body>\n'
     + '<h1>Directory listing for /assets/</h1>\n<hr>\n<ul>\n'
     + '<li><a href="site.css">site.css</a></li>\n'
     + '<li><a href="site.js">site.js</a></li>\n</ul>'),
   "no <pre>, no parent link, different words");
ok("an IIS listing is found",
   !!E.judgeDirIndex("/d/", 200, "<html><body><pre>"
     + "<a href='/'>[To Parent Directory]</a><br><br>"
     + "  4/2/2026  11:02 AM  1033 notes.txt</pre></body></html>"));
ok("an ordinary page is not a directory index",
   E.judgeDirIndex("/assets/", 200,
     "<html><body><h1>Our services</h1><p>Index of topics below.</p></body></html>")
   === null, "the words alone must not trigger it");
ok("a 404 is not a directory index", E.judgeDirIndex("/x/", 404, "") === null);
ok("a 403 is the answer we want", E.judgeDirIndex("/x/", 403, "Forbidden") === null);

// ----------------------------------------------------------- judgeBotDiff

{
  const v = E.judgeBotDiff(200, 403, "GPTBot");
  ok("a refused AI crawler is recorded as a real rule", v.blocked === true);
  ok("and the AEO cost is stated, not left implied",
     /out of AI answers/i.test(v.detail));
  ok("and it is said to protect no confidential data",
     /protects no confidential data/i.test(v.detail));
}
{
  const v = E.judgeBotDiff(200, 200, "GPTBot");
  ok("no difference is recorded as nothing being enforced", v.blocked === false);
  ok("and it says robots.txt is not enforced by it",
     /nothing here enforces it/i.test(v.detail));
  ok("and it is not dressed up as a defect",
     /normal and usually correct/i.test(v.detail));
}
{
  const v = E.judgeBotDiff(500, 500, "GPTBot");
  ok("no baseline means the check is reported as not run",
     v.id === "bot-check-unmeasured" && /not run/i.test(v.detail));
}

// ---------------------------------------------------------- judgeRobotsAi

{
  const r = E.judgeRobotsAi("User-agent: *\nAllow: /\n\n"
                            + "User-agent: GPTBot\nDisallow: /\n");
  ok("a disallowed AI agent is found", r.disallowed.includes("GPTBot"));
  ok("and it is named", r.named.includes("GPTBot"));
  ok("the wildcard group is not counted as an AI agent", r.named.length === 1);
}
{
  const r = E.judgeRobotsAi("User-agent: GPTBot\nUser-agent: ClaudeBot\nDisallow: /\n");
  ok("two agents sharing one group are both disallowed",
     r.disallowed.includes("GPTBot") && r.disallowed.includes("ClaudeBot"),
     r.disallowed.join(","));
}
{
  const r = E.judgeRobotsAi("User-agent: GPTBot\nDisallow: /admin\n");
  ok("a partial disallow is not a full block",
     r.allowed.includes("GPTBot") && !r.disallowed.includes("GPTBot"));
}
{
  const r = E.judgeRobotsAi("user-agent: gptbot\ndisallow: /\n");
  ok("agent names are matched case-insensitively",
     r.disallowed.includes("GPTBot"));
}
{
  const r = E.judgeRobotsAi("# User-agent: GPTBot\n# Disallow: /\nUser-agent: *\nAllow: /\n");
  ok("a commented-out block is not a block", !r.named.includes("GPTBot"));
}
ok("no file at all is reported as no file",
   E.judgeRobotsAi("").hasFile === false);
ok("the app's own HTML is not a robots.txt",
   E.judgeRobotsAi("<!doctype html><html>home</html>").hasFile === false,
   "a catch-all route already caught this workspace once");

// ------------------------------------------------------------- sameSite

ok("a subdomain is the same site",
   E.sameSite("api.example.com", "example.com") === true);
ok("a different domain is not", E.sameSite("evil.com", "example.com") === false);
ok("a two-part public suffix is handled",
   E.sameSite("api.example.co.uk", "www.example.co.uk") === true);
ok("and does not collapse two different co.uk sites",
   E.sameSite("a.co.uk", "b.co.uk") === false);

ok("a dev origin is recognised", E.isDevHost("http://localhost:3000/") === true
   && E.isDevHost("http://127.0.0.1/") === true
   && E.isDevHost("https://foo.test/") === true);
ok("a real host is not a dev origin",
   E.isDevHost("https://example.com/") === false);

// --------------------------------------------------------------- the report

{
  const data = {
    url: "https://x.test/", taken: "2026-12-05 00:00", devHost: false,
    findings: [E.judgeTable("customers", 200, "*/7"),
               E.judgeTable("posts", 200, "*/0")],
    dataApi: { origin: "https://ab.supabase.co", keyKind: "publishable",
               probed: true, why: "" },
    tables: [{ name: "customers", state: "open", total: 7 },
             { name: "posts", state: "empty", total: 0 },
             { name: "staff", state: "closed" }],
    robots: { hasFile: true, named: ["GPTBot"], disallowed: ["GPTBot"], allowed: [] },
  };
  const md = E.report(data);
  ok("the report lists every table, closed ones included",
     md.includes("`customers`") && md.includes("`posts`") && md.includes("`staff`"));
  ok("a closed table is shown as refused", /`staff` \| refused/.test(md));
  ok("an empty table is shown as not a pass in the table too",
     /not a pass/.test(md.split("## AI crawlers")[0]));
  ok("the report says a robots.txt line is not access control",
     /not an access control/i.test(md));
  ok("the report says plainly that nobody was logged in",
     /Nobody logged in/.test(md));
  ok("the report refuses the phrase penetration test",
     /not a penetration test/i.test(md));
  ok("the report says no name was guessed", /No name was guessed/i.test(md));
}

{
  const md = E.report({ url: "https://x.test/", taken: "t", findings: [],
                        dataApi: { origin: "", probed: false }, tables: [],
                        robots: { hasFile: false, named: [] } });
  ok("no database client is said plainly, not left blank",
     /No browser-side database client was found/.test(md));
  ok("a clean run still carries the limits section",
     /What this does not cover/.test(md));
}

{
  const md = E.report({ url: "https://x.test/", taken: "t", findings: [],
    dataApi: { origin: "https://other.example.net", keyKind: "publishable",
               probed: false, why: "it is on other.example.net, which is neither "
                                 + "this site nor a hosted project of it." },
    tables: [], robots: { hasFile: false, named: [] } });
  ok("a third-party Data API is reported as found and not probed",
     /did not probe it/.test(md) && /other.example.net/.test(md));
}

ok("findings sort blockers first",
   E.sortFindings([{ sev: "NOTE", title: "a" }, { sev: "BLOCKER", title: "b" }])[0].sev
   === "BLOCKER");

// ---------------------------------------------------------------- end to end

function fixtureServer() {
  const APP_JS = (origin) => `
    import { createClient } from "@supabase/supabase-js";
    const sb = createClient("${origin}", "${PUBLISHABLE}");
    export const load = async () => {
      const a = await sb.from("customers").select("*");
      const b = await sb.from("posts").select("*");
      const c = await sb.from("staff").select("*");
      const junk = Array.from("abcdef");
      return [a, b, c, junk];
    };
  `;
  const INDEX = `<!doctype html><html><head><meta charset="utf-8">
    <title>Fixture</title><link rel="stylesheet" href="/assets/site.css"></head>
    <body><h1>Fixture</h1><script type="module" src="/assets/app.js"></script>
    </body></html>`;
  const DIR_INDEX = `<html><head><title>Index of /assets</title></head><body>
    <h1>Index of /assets</h1><pre><a href="../">Parent Directory</a>
    <a href="app.js">app.js</a>
    <a href="client-quotes-2026.pdf">client-quotes-2026.pdf</a></pre></body></html>`;

  const srv = http.createServer((req, res) => {
    const u = new URL(req.url, "http://" + (req.headers.host || "127.0.0.1"));
    const origin = "http://" + req.headers.host;
    const send = (code, body, headers) => {
      res.writeHead(code, Object.assign({ "Content-Type": "text/html" }, headers || {}));
      res.end(req.method === "HEAD" ? undefined : body);
    };

    if (u.pathname === "/" && u.searchParams.get("author")) {
      return send(302, "", { Location: origin + "/author/" + PLANTED_LOGIN + "/" });
    }
    if (u.pathname === "/") return send(200, INDEX);
    if (u.pathname === "/assets/app.js") {
      return send(200, APP_JS(origin), { "Content-Type": "application/javascript" });
    }
    if (u.pathname === "/assets/site.css") {
      return send(200, "body{margin:0}", { "Content-Type": "text/css" });
    }
    if (u.pathname === "/assets/" || u.pathname === "/assets") {
      return send(200, DIR_INDEX);
    }
    if (u.pathname === "/robots.txt") {
      return send(200, "User-agent: *\nAllow: /\n\nUser-agent: GPTBot\n"
                     + "Disallow: /\n\nUser-agent: CCBot\nDisallow: /private\n",
                  { "Content-Type": "text/plain" });
    }
    if (u.pathname === "/wp-json/wp/v2/users") {
      return send(200, JSON.stringify([
        { id: 1, name: "Site Owner", slug: PLANTED_LOGIN, email: PLANTED_EMAIL },
        { id: 2, name: "Editor", slug: "editor2" },
      ]), { "Content-Type": "application/json" });
    }
    // The fake Data API. Note what it does NOT do: it never sends a row, and
    // the tool never asks for one, so the planted row value below can only
    // reach a report through a bug.
    if (u.pathname === "/rest/v1/customers") {
      return send(200, JSON.stringify([{ name: PLANTED_ROW }]),
                  { "Content-Range": "*/7", "Content-Type": "application/json" });
    }
    if (u.pathname === "/rest/v1/posts") {
      return send(200, "[]", { "Content-Range": "*/0",
                               "Content-Type": "application/json" });
    }
    if (u.pathname === "/rest/v1/staff") {
      return send(403, JSON.stringify({ code: "42501",
        message: "permission denied for table staff" }),
        { "Content-Type": "application/json" });
    }
    return send(404, "not found");
  });
  return srv;
}

function runCli(url, out, extra) {
  return new Promise((resolve) => {
    const p = spawn(process.execPath,
      [path.join(__dirname, "exposure.js"), url, "--out", out].concat(extra || []),
      { stdio: ["ignore", "pipe", "pipe"] });
    let so = "";
    let se = "";
    p.stdout.on("data", (d) => { so += d; });
    p.stderr.on("data", (d) => { se += d; });
    p.on("close", (code) => resolve({ code, so, se }));
  });
}

(async () => {
  const srv = fixtureServer();
  await new Promise((r) => srv.listen(0, "127.0.0.1", r));
  const base = "http://127.0.0.1:" + srv.address().port;

  try {
    const out = fs.mkdtempSync(path.join(os.tmpdir(), "exptest-"));
    const r = await runCli(base + "/", out);
    const jsonPath = path.join(out, "exposure.json");
    if (!fs.existsSync(jsonPath)) {
      ok("the run produced a report", false, (r.se || r.so).slice(0, 400));
    } else {
      const d = JSON.parse(fs.readFileSync(jsonPath, "utf8"));
      const md = fs.readFileSync(path.join(out, "exposure.md"), "utf8");
      const byName = {};
      for (const t of d.tables || []) byName[t.name] = t;

      ok("the Data API in the bundle was found and probed",
         d.dataApi && d.dataApi.probed === true,
         d.dataApi && (d.dataApi.why || d.dataApi.origin));
      ok("the key was read as publishable",
         d.dataApi && d.dataApi.keyKind === "publishable");
      ok("the three real tables were probed and the decoy was not",
         !!byName.customers && !!byName.posts && !!byName.staff
         && !byName.abcdef,
         Object.keys(byName).join(","));
      ok("the open table is open with its count",
         byName.customers && byName.customers.state === "open"
         && byName.customers.total === 7);
      ok("the empty table is empty, not closed",
         byName.posts && byName.posts.state === "empty");
      ok("the refused table is closed",
         byName.staff && byName.staff.state === "closed");
      ok("the open table is a blocker", sevOf(d.findings, "table-open-customers")
         === "BLOCKER");
      ok("the closed table produces no finding at all",
         !has(d.findings, "table-open-staff")
         && !has(d.findings, "table-empty-staff"));
      ok("the empty table still produces a note",
         has(d.findings, "table-empty-posts"));

      ok("the user list was found", has(d.findings, "cms-user-list"));
      ok("the author redirect was found", has(d.findings, "author-slug-redirect"));
      ok("the directory listing was found", has(d.findings, "dir-listing"));
      ok("robots.txt AI agents were read",
         d.robots && d.robots.disallowed.includes("GPTBot")
         && d.robots.allowed.includes("CCBot"),
         JSON.stringify(d.robots && d.robots.disallowed));
      ok("the edge was measured as not refusing AI crawlers",
         has(d.findings, "ai-crawlers-not-blocked"));

      ok("a blocker makes the tool exit non-zero", r.code === 1, "exit " + r.code);

      const all = md + JSON.stringify(d);
      ok("no report carries the row value the Data API offered",
         !all.includes(PLANTED_ROW),
         "a HEAD request cannot receive it, and nothing else asked");
      ok("no report carries a username", !all.includes(PLANTED_LOGIN));
      ok("no report carries the e-mail address", !all.includes(PLANTED_EMAIL));
      ok("no report carries the database key", !all.includes(PUBLISHABLE));
    }

    // A site with none of it: the same run must come back quiet and zero.
    const srv2 = http.createServer((req, res) => {
      if (req.url === "/robots.txt") {
        res.writeHead(200, { "Content-Type": "text/plain" });
        return res.end("User-agent: *\nAllow: /\n");
      }
      if (req.url === "/") {
        res.writeHead(200, { "Content-Type": "text/html" });
        return res.end("<!doctype html><html><body><h1>Clean</h1></body></html>");
      }
      res.writeHead(404, { "Content-Type": "text/html" });
      res.end("<!doctype html><html><body>not found</body></html>");
    });
    await new Promise((r2) => srv2.listen(0, "127.0.0.1", r2));
    const base2 = "http://127.0.0.1:" + srv2.address().port;
    const out2 = fs.mkdtempSync(path.join(os.tmpdir(), "exptest2-"));
    const r2 = await runCli(base2 + "/", out2);
    if (!fs.existsSync(path.join(out2, "exposure.json"))) {
      ok("the clean run produced a report", false, (r2.se || r2.so).slice(0, 400));
    } else {
      const d2 = JSON.parse(fs.readFileSync(path.join(out2, "exposure.json"), "utf8"));
      const blockers = (d2.findings || []).filter((f) => f.sev === "BLOCKER");
      ok("a clean site has no blockers", blockers.length === 0,
         blockers.map((b) => b.id).join(",") || "none");
      ok("a clean site exits zero", r2.code === 0, "exit " + r2.code);
      ok("a clean site reports no tables rather than inventing them",
         (d2.tables || []).length === 0);
      ok("a 404 answering the user list is not a user list",
         !has(d2.findings, "cms-user-list"));
      ok("a clean site is marked a dev origin, so the run is not oversold",
         d2.devHost === true);
    }
    srv2.close();
  } finally {
    srv.close();
  }

  const pass = RESULTS.filter(Boolean).length;
  console.log(`\n${pass}/${RESULTS.length} checks passed`);
  process.exit(pass === RESULTS.length ? 0 : 1);
})();
