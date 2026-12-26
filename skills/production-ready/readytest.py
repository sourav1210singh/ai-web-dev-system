# -*- coding: utf-8 -*-
"""Does ready.py find each fault, stay quiet on the fixed version, and size the
project from its source?

Every check is a pair: the fault, and the same code written properly. The
second half is the one that matters, because several of these patterns fired
wrongly on real projects before the pairs existed and each of those cases is
pinned here in invented code.
"""
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ready as R  # noqa: E402

RESULTS = []


def ok(name, cond, extra=""):
    RESULTS.append(bool(cond))
    print("%-5s %s%s" % ("PASS" if cond else "FAIL", name,
                         ("  [%s]" % str(extra)[:140]) if extra else ""))


def ids(path, src):
    return [f[1] for f in R.check_file(path, R.blank_comments(src))]


FN = "supabase/functions/enquiry/index.ts"
HOOK = "supabase/functions/pay-webhook/index.ts"
PAGE = "src/pages/List.tsx"

# (check, why, file, faulty, fixed)
PAIRS = [
    ("public-secret", "a secret under a public prefix", PAGE,
     "const k = import.meta.env.VITE_PAY_SECRET_KEY;",
     "const k = import.meta.env.VITE_SUPABASE_PUBLISHABLE_KEY;"),
    ("sql-string", "a value inside a template", FN,
     "await pool.query(`select * from users where email = '${email}'`);",
     "await pool.query('select * from users where email = $1', [email]);"),
    ("sql-string", "a value joined on", FN,
     "await pool.query(\"select * from users where id = \" + id);",
     "const r = await sql`select * from users where id = ${id}`;"),
    ("fast-hash", "a fast hash on a password", FN,
     "const h = createHash('sha256').update(password).digest('hex');",
     "const h = createHash('sha256').update(fileBytes).digest('hex');"),
    ("webhook-unsigned", "a webhook that believes anybody", HOOK,
     "Deno.serve(async (req) => { const s = new Stripe(env('STRIPE_SECRET_KEY'));"
     " const e = await req.json(); await db.from('orders').insert(e); });",
     "Deno.serve(async (req) => { const e = stripe.webhooks.constructEvent(b, s, k); });"),
    ("webhook-unsigned", "against one that compares a shared secret", HOOK,
     "Deno.serve(async (req) => { const e = await req.json(); });",
     "Deno.serve(async (req) => { if (got !== WEBHOOK_SECRET) return no(); });"),
    ("payment-no-key", "money moved with no key", FN,
     "await stripe.refunds.create({ charge: id });",
     "await stripe.refunds.create({ charge: id }, { idempotencyKey: orderId });"),
    ("open-endpoint", "a public form endpoint with no limit", FN,
     "Deno.serve(async (req) => { await db.from('leads').insert(row); });",
     "Deno.serve(async (req) => { if (await rateLimited(ip)) return r429();"
     " await db.from('leads').insert(row); });"),
    ("open-endpoint", "against a helper nobody can call from outside",
     "src/lib/mail.server.ts",
     "export const POST = async () => { await resend.emails.send(m); };",
     "export async function sendMail(m) { await resend.emails.send(m); }"),
    ("fetch-no-timeout", "a call out with no timeout", FN,
     "const r = await fetch('https://api.example.com/x', { method: 'POST' });",
     "const r = await fetch('https://api.example.com/x',"
     " { signal: AbortSignal.timeout(8000) });"),
    ("query-in-loop", "a read per item", PAGE,
     "for (const o of orders) { const c = await db.from('customers').select('name').eq('id', o.c); }",
     "const c = await db.from('customers').select('name').in('id', ids);"),
    ("query-in-loop", "a read per item inside map", PAGE,
     "await Promise.all(orders.map(async (o) => { return db.from('customers').select('name').eq('id', o.c); }));",
     "await Promise.all(files.map(async (f) => { return db.from('files').insert(f); }));"),
    ("query-in-loop", "against reading page by page", PAGE,
     "while (more) { const r = await db.from('posts').select('id').eq('x', y); }",
     "while (more) { const r = await db.from('posts').select('id').range(a, b); }"),
    ("unbounded-read", "a list with no end", PAGE,
     "const { data } = await supabase\n  .from('posts')\n  .select('id, title')\n  .order('date');\n",
     "const { data } = await supabase\n  .from('posts')\n  .select('id, title')\n  .order('date')\n  .limit(20);\n"),
    ("search-no-debounce", "a request per key", PAGE,
     "useEffect(() => { fetch('/api/find?q=' + query).then(show); }, [query]);",
     "useEffect(() => { const t = setTimeout(() => fetch('/api/find?q=' + query), 300);"
     " return () => clearTimeout(t); }, [query]);"),
]


def write(root, files):
    for rel, body in files.items():
        p = os.path.join(root, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with io.open(p, "w", encoding="utf-8") as f:
            f.write(body)


def main():
    for cid, why, path, bad, good in PAIRS:
        got = ids(path, bad)
        ok("%s: %s" % (cid, why), cid in got, got)
        got = ids(path, good)
        ok("  and the fixed version is quiet", cid not in got, got)
    ok("every check it has is tested above",
       {p[0] for p in PAIRS} == set(R.CHECKS),
       set(R.CHECKS) ^ {p[0] for p in PAIRS})

    ok("a rule written in a comment is not a finding",
       ids(FN, "// never: pool.query(`select ${x}`)\n/* VITE_X_SECRET */\n") == [])
    ok("an address in a string does not start a comment",
       "https://a.example/b" in R.blank_comments("const u = 'https://a.example/b'; // c"))
    src = "/* one\ntwo */\nconst a = import.meta.env.VITE_A_SECRET;\n"
    f = R.check_file(PAGE, R.blank_comments(src))
    ok("the line number survives a comment above it", f and f[0][2] == 3, f)
    ok("a checkout session is not money moving",
       "payment-no-key" not in ids(FN, "await stripe.checkout.sessions.create({});"))
    ok("server code is known by what it calls, not only by its folder",
       "open-endpoint" in ids("src/lib/lead.functions.ts",
                              "export const f = createServerFn().handler(async () => {"
                              " await db.from('leads').insert(x); });"))

    # ---- the 32 items
    ok("all 32 items are placed", len(R.ITEMS) == 32, len(R.ITEMS))
    named = {m for i in R.ITEMS for m in re.findall(r"ready\.py: ([a-z-]+)", i[3])}
    ok("every check an item names exists", named <= set(R.CHECKS), named - set(R.CHECKS))
    with io.open(os.path.join(HERE, "SKILL.md"), encoding="utf-8") as fh:
        skill = fh.read()
    missing = [c for c in R.CHECKS if "`%s`" % c not in skill]
    ok("the skill explains every check", not missing, missing)

    tmp = tempfile.mkdtemp(prefix="readytest-")
    try:
        tool = os.path.join(HERE, "ready.py")

        def run(root, *args):
            return subprocess.run([sys.executable, "-X", "utf8", tool, root] + list(args),
                                  capture_output=True, text=True, encoding="utf-8", timeout=60)

        b = os.path.join(tmp, "brochure")
        write(b, {"src/Home.tsx": "export const Home = () => <h1>Hello</h1>;"})
        l_ = os.path.join(tmp, "lead")
        write(l_, {"src/Contact.tsx": "<form onSubmit={send}></form>"})
        a = os.path.join(tmp, "app")
        write(a, {"src/Login.tsx": "await supabase.auth.signInWithPassword(x);",
                  "node_modules/x/i.js": "const k = VITE_BAD_SECRET;",
                  "src/a.test.ts": "const k = VITE_TEST_SECRET;"})
        tiers = [R.assess(x)["tier"] for x in (b, l_, a)]
        h = os.path.join(tmp, "handler")
        write(h, {"api/enquiry.js": "module.exports = async (req, res) => {"
                                    " if (req.method !== 'POST') return; };"})
        ok("a plain page with a handler behind its form takes leads",
           R.assess(h)["tier"] == "lead", R.assess(h)["tier"])
        ok("the tier comes from the source", tiers == ["brochure", "lead", "app"], tiers)
        n = [len(R.assess(x)["do"]) for x in (b, l_, a)]
        ok("and a bigger tier has more to do", n[0] < n[1] < n[2] < 32, n)
        items = [i["item"] for i in R.assess(a)["do"]]
        ok("nothing is told to add a load balancer, even an app",
           "A load balancer" not in items and "Horizontal scaling" not in items)
        ok("other people's code and tests are not read",
           R.assess(a)["findings"] == [], R.assess(a)["findings"])

        r = run(a)
        ok("a clean run exits 0 and does not call the project ready",
           r.returncode == 0 and "not the same as ready" in r.stdout, r.returncode)
        write(a, {"src/k.ts": "const k = import.meta.env.VITE_MAIL_SECRET;"})
        out = os.path.join(tmp, "out")
        r = run(a, "--out", out)
        with io.open(os.path.join(out, "ready.json"), encoding="utf-8") as fh:
            j = json.load(fh)
        ok("a blocker exits 1", r.returncode == 1, r.returncode)
        ok("and the file on disk names the file and the line",
           j["findings"][0]["file"] == "src/k.ts" and j["findings"][0]["line"] == 1,
           j["findings"])
        r = run(a, "--tier", "brochure")
        ok("a tier given by hand is said to be given by hand",
           "given by hand" in r.stdout, r.stdout[:80])
        e = os.path.join(tmp, "empty")
        os.makedirs(e)
        ok("a folder with no source exits 2, never clean", run(e).returncode == 2)
        ok("a folder that is not there exits 2",
           run(os.path.join(tmp, "nowhere")).returncode == 2)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    bad = RESULTS.count(False)
    print("\n%d/%d checks passed" % (len(RESULTS) - bad, len(RESULTS)))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
