#!/usr/bin/env node
/**
 * Does study.js measure the numbers that are actually in the page?
 *
 * Runs against fixture.html, whose every value is written down on purpose, so
 * a wrong reading is provable rather than a matter of opinion.
 */
const fs = require("fs");
const os = require("os");
const path = require("path");
const { execFile } = require("child_process");

const HERE = __dirname;
const results = [];

function ok(name, cond, extra) {
  results.push(!!cond);
  console.log(`${cond ? "PASS " : "FAIL "} ${name}${extra ? "  [" + extra + "]" : ""}`);
}

// Five studies, each its own browser and its own folder, so they share nothing
// and run together, three at a time. One after another this suite was the
// slowest in the folder, and a slow suite is the one that gets skipped.
const JOBS = {
  main: "fixture.html", declined: "fixture-consent.html",
  hidden: "fixture-consent.html?accept", dflt: "fixture-default.html",
  designed: "fixture-default.html?designed",
};
function study(page) {
  const [file, query] = page.split("?");
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "study-"));
  const u = "file:///" + path.join(HERE, file).replace(/\\/g, "/") +
    (query ? "?" + query : "");
  return new Promise((done) => execFile(process.execPath,
    [path.join(HERE, "study.js"), u, "--out", dir, "--widths", "1440"],
    { encoding: "utf8", timeout: 180000, maxBuffer: 1 << 26 }, (err, so, se) => {
      const read = (f) => {
        try { return fs.readFileSync(path.join(dir, f), "utf8"); }
        catch (e) { return ""; }
      };
      let json = {};
      try { json = JSON.parse(read("spec.json")); } catch (e) { /* below */ }
      const r = { code: err ? err.code : 0, stderr: se, spec: read("spec.md"),
        json, shot: fs.existsSync(path.join(dir, "study-1440.png")) };
      fs.rmSync(dir, { recursive: true, force: true });
      done(r);
    }));
}

(async () => {
const R = {};
const queue = Object.entries(JOBS);
await Promise.all([1, 2, 3].map(async () => {
  while (queue.length) {
    const [k, page] = queue.shift();
    R[k] = await study(page);
    if (!R[k].spec) console.log(`${k}: no spec, exit ${R[k].code} ${R[k].stderr.slice(-300)}`);
  }
}));
const { spec, code, json } = R.main;

ok("it ran and wrote a spec", spec.length > 500, `${spec.length} chars, exit ${code}`);

// type
ok("reads the h1 size and line height", /\*\*h1\*\*.*48px\/56px/.test(spec));
ok("reads the h1 weight", /\*\*h1\*\*.*weight 700/.test(spec));
ok("reads the h1 tracking", /\*\*h1\*\*.*tracking -0\.5px/.test(spec));
ok("reads the h2 size", /\*\*h2\*\*.*32px\/40px/.test(spec));
ok("reads the body size", /\*\*(body|p)\*\*.*18px\/30px/.test(spec));

// colour and shape
ok("normalises colours to hex", /#1f6feb/.test(spec));
ok("does not leave lab() or oklab() in the spec",
  !/\b(?:ok)?lab\(/.test(spec));
ok("finds the card radius", /Radii:.*12px/.test(spec));
ok("finds the card shadow", /Shadows:.*8px 24px/.test(spec));

// space
ok("finds the 96px section padding", /Section padding:.*96px/.test(spec));
ok("finds the 32px grid gap", /gaps:.*32px/i.test(spec));
ok("finds the 1200px content width", /Content width:.*1200px/.test(spec));

// rhythm: the fixture uses real <section> markup, so this is the good path
ok("finds all three sections", /over 3 sections/.test(spec));
ok("reads the section padding in the table", /\| section \|.*96px\/96px/.test(spec));
ok("names a section by its heading", /Second section heading/.test(spec));
ok("does not cry wrapper on real section markup",
  !/Do not trust this table/.test(spec));

// motion
ok("finds the 300ms button transition",
  /background-color.*\| 0\.3s(, 0\.3s)? \|.*ease-in-out/.test(spec));
ok("finds the 600ms reveal transition", /0\.6s \| cubic-bezier/.test(spec));
ok("finds the keyframe animation by name", /@keyframes drift/.test(spec));
ok("reads the keyframe steps", /translateY\(-12px\)/.test(spec));
ok("finds the 2400ms infinite animation", /drift \| 2\.4s .*infinite/.test(spec));

// scroll reveal
const m = /(\d+) of (\d+) elements below the fold animate in/.exec(spec);
ok("counts the elements that animate in on scroll", m && Number(m[1]) >= 5,
  m ? `${m[1]} of ${m[2]}` : "line not found");
ok("reports the reveal duration", /Typical duration 0\.6s/.test(spec));
ok("reports the reveal easing", /easing cubic-bezier/.test(spec));
ok("measures how far the reveal travels", /median travel (3[5-9]|4[0-5])px/.test(spec));

// hover
ok("measures what changes on hover", /On hover/.test(spec) &&
  /Book a call/.test(spec));
ok("reads the hover colour change", /bg: #1f6feb -> #0b4fc4/.test(spec));
ok("reads the hover scale", /transform:.*matrix\(1\.04/.test(spec));

// sticky header
ok("finds the sticky header", /sticky, 72px/.test(spec));

// reduced motion
ok("checks prefers-reduced-motion", /## Reduced motion/.test(spec));
ok("credits the fixture for respecting it",
  /respects reduced motion/.test(spec));
ok("counts the motion elements on both sides, not distinct rules",
  /Elements with a non-zero transition or animation: \*\*\d+ normally, \d+/.test(spec));
ok("reads the h1 colour as hex", /\*\*h1\*\*.*#16202a/.test(spec));

// honesty
ok("says the numbers are not a substitute for looking",
  /Look at the screenshots/.test(spec));
ok("warns about font licensing", /licensed separately/.test(spec));
ok("a screenshot was actually written",
  R.main.shot);
// the scroll probe ends at the footer; the screenshot must not
ok("the screenshot is taken from the top of the page",
  json.views && json.views[0] && json.views[0].shotScrollY === 0,
  json.views && json.views[0] ? "scrollY " + json.views[0].shotScrollY : "no json");

// --- the consent wall ------------------------------------------------------
// A spec measured from behind a cookie dialog is a spec of the dialog. This
// fixture puts one up a second and a half after load, which is what a real
// consent script does, and the screenshot is taken long after that.
const declined = R.declined.spec;
ok("a late cookie dialog is declined before the page is measured",
   /Cookie dialog: declined \("Reject all"\)/.test(declined),
   (declined.match(/- Cookie dialog:.*/) || ["no line"])[0].slice(0, 70));
ok("and the page behind it is what got measured",
   /The page behind the wall/.test(declined) || /48px/.test(declined),
   declined ? "spec written" : "no spec");

const hidden = R.hidden.spec;
ok("a dialog offering only Accept is removed, never accepted",
   /Cookie dialog: no reachable refuse button/.test(hidden),
   (hidden.match(/- Cookie dialog:.*/) || ["no line"])[0].slice(0, 70));
ok("and the spec says plainly that nothing was accepted",
   /Nothing was accepted/.test(hidden), hidden ? "spec written" : "no spec");

// --- the default look ------------------------------------------------------
// One page carrying every signal a known number of times, and the same content
// with a decision behind it. The second half matters more: its button is a
// violet of its own and carries a lifted violet shadow, so a check that reads
// hue instead of the exact stock swatch fails here.
const tellsOf = (r) => {
  const view = (r.json.views || [])[0];
  return { view, md: r.spec, tells: (view && view.tokens.tells) || {} };
};
const cnt = (t, k) => (t[k] || {}).count;
const dflt = tellsOf(R.dflt);
const d = dflt.tells;
ok("counts the gradient-filled text", cnt(d, "gradientText") === 1, cnt(d, "gradientText"));
ok("counts the stock violet button", cnt(d, "stockAccent") === 1,
  JSON.stringify(d.stockAccent));
ok("counts the glow", cnt(d, "glows") === 1, JSON.stringify(d.glows));
ok("counts a pill and two tracked labels above three headings",
  cnt(d, "eyebrows") === 3 && d.headings === 3, JSON.stringify(d.eyebrows));
ok("counts one row of three icon cards",
  JSON.stringify(d.iconRows) === "[3]", JSON.stringify(d.iconRows));
ok("counts the emoji labels", cnt(d, "emoji") === 3, JSON.stringify(d.emoji));
ok("sees the hero is all on one centre line", d.centredHero === true);
ok("and writes them into the spec a person reads",
  /### Default-look signals/.test(dflt.md));
const designed = tellsOf(R.designed).tells;
ok("the same content, designed, counts nothing at all",
  ["gradientText", "stockAccent", "glows", "eyebrows", "emoji"]
    .every((k) => cnt(designed, k) === 0) &&
  (designed.iconRows || [1]).length === 0 && designed.centredHero === false,
  JSON.stringify(designed).slice(0, 200));

const med = (dflt.view && dflt.view.tokens.media) || {};
ok("counts how much of the page is picture, and its grounds",
  typeof med.firstScreen === "number" && typeof med.wholePage === "number" &&
  med.wholePage >= 0 && med.wholePage <= 1 && (med.grounds || []).length >= 1,
  JSON.stringify(med));

// the whole wire: what study.js wrote, judged by look.js
const { judge } = require("../web-build-standards/look.js");
const verdict = dflt.view ? judge(dflt.view) : [];
ok("look.js calls that page the default, from a real spec",
  verdict.some((f) => f.level === "MAJOR" && /default generated page/.test(f.what)),
  verdict.map((f) => f.what).join("; ").slice(0, 160));

const bad = results.filter((r) => !r).length;
console.log(`\n${results.length - bad}/${results.length} checks passed`);
process.exit(bad ? 1 : 0);
})();
