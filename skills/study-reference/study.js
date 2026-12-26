#!/usr/bin/env node
/**
 * Study a reference page and write down what it is actually made of, so the
 * rebuild works from measurements instead of from an impression.
 *
 *   node study.js <url> [--out <dir>] [--widths 390,1440] [--full]
 *
 * Writes <out>/spec.md, <out>/spec.json and a screenshot per width.
 * Measures: type scale, colour palette, spacing, radii, shadows, container
 * width, section rhythm, every transition and animation with its duration and
 * easing, what happens on hover, what animates in on scroll and how far it
 * travels, whether the header changes on scroll, and whether any of it is
 * switched off for prefers-reduced-motion.
 *
 * Use it only on a reference you are entitled to use. It records a spec; it
 * does not copy code, markup or assets.
 */
const fs = require("fs");
const path = require("path");
const { launch } = require("../_browser/chrome.js");


const DEFAULT_WIDTHS = [390, 1440];
const HEIGHTS = { 360: 640, 390: 844, 768: 1024, 1024: 768, 1440: 900, 1920: 1080 };

function arg(name, fallback) {
  const i = process.argv.indexOf("--" + name);
  return i > -1 && process.argv[i + 1] ? process.argv[i + 1] : fallback;
}

// ------------------------------------------------------------ in-page: tokens
/* eslint-disable no-undef */
function readTokens() {
  const tally = (map, k) => { if (k) map[k] = (map[k] || 0) + 1; };
  const sorted = (map, n) => Object.entries(map)
    .sort((a, b) => b[1] - a[1]).slice(0, n)
    .map(([value, count]) => ({ value, count }));

  const visible = (el) => {
    const cs = getComputedStyle(el);
    if (cs.display === "none" || cs.visibility === "hidden") return false;
    const r = el.getBoundingClientRect();
    return r.width > 1 && r.height > 1;
  };

  // Modern stylesheets compute to lab() and oklab(), which nobody can rebuild
  // from. Let the browser resolve any colour to plain rgb by painting it.
  const cvs = document.createElement("canvas");
  cvs.width = cvs.height = 1;
  const cx = cvs.getContext("2d", { willReadFrequently: true });
  const hex = (c) => {
    if (!c || c === "none") return c;
    try {
      cx.clearRect(0, 0, 1, 1);
      cx.fillStyle = "#000000";
      cx.fillStyle = c;
      cx.clearRect(0, 0, 1, 1);
      cx.fillRect(0, 0, 1, 1);
      const d = cx.getImageData(0, 0, 1, 1).data;
      const a = +(d[3] / 255).toFixed(2);
      if (a === 0) return "transparent";
      const h = "#" + [d[0], d[1], d[2]]
        .map((n) => n.toString(16).padStart(2, "0")).join("");
      return a < 1 ? h + " @ " + a : h;
    } catch (e) { return c; }
  };
  // the hover probe runs later in this same page and reuses it
  window.__hex = hex;

  const type = {};      // role -> { size, weight, lineHeight, family, ... }
  const sizes = {}, families = {}, weights = {}, radii = {}, shadows = {};
  const fg = {}, bg = {}, borders = {}, gradients = {};
  const gaps = {}, sectionPad = {};
  const roleOf = (el) => {
    const t = el.tagName.toLowerCase();
    if (/^h[1-6]$/.test(t)) return t;
    if (t === "button") return "button";
    if (t === "a") return el.closest("nav") ? "nav link" : "link";
    if (t === "p" || t === "li" || t === "span") return "body";
    return null;
  };

  const all = Array.from(document.querySelectorAll("body *"));
  for (const el of all) {
    if (!visible(el)) continue;
    const cs = getComputedStyle(el);
    const text = (el.textContent || "").trim();

    if (text && el.children.length === 0) {
      tally(sizes, cs.fontSize);
      tally(families, cs.fontFamily.split(",")[0].replace(/["']/g, "").trim());
      tally(weights, cs.fontWeight);
      tally(fg, hex(cs.color));
    }
    // a heading is still a heading when it wraps a span, which is how most
    // real sites write them - reading only leaf text loses every h1
    const role = roleOf(el);
    if (role && text && !type[role]) {
      type[role] = {
        family: cs.fontFamily.split(",")[0].replace(/["']/g, "").trim(),
        size: cs.fontSize, weight: cs.fontWeight,
        lineHeight: cs.lineHeight, letterSpacing: cs.letterSpacing,
        transform: cs.textTransform, color: hex(cs.color),
        sample: text.slice(0, 60),
      };
    }
    if (cs.backgroundColor && cs.backgroundColor !== "rgba(0, 0, 0, 0)") {
      tally(bg, hex(cs.backgroundColor));
    }
    if (/gradient/.test(cs.backgroundImage)) {
      tally(gradients, cs.backgroundImage.slice(0, 120));
    }
    if (cs.borderTopWidth !== "0px") {
      tally(borders, cs.borderTopWidth + " " + cs.borderTopStyle + " " +
        hex(cs.borderTopColor));
    }
    if (cs.borderRadius && cs.borderRadius !== "0px") tally(radii, cs.borderRadius);
    if (cs.boxShadow && cs.boxShadow !== "none") tally(shadows, cs.boxShadow);
    if (/flex|grid/.test(cs.display) && cs.gap && cs.gap !== "normal") {
      tally(gaps, cs.gap);
    }
  }

  // section rhythm: the first ancestor whose own children are the sections.
  // Real sites wrap everything in two or three layout divs, so taking the
  // children of <main> blindly finds one child and reports nothing.
  const tallKids = (el) => Array.from(el.children)
    .filter((k) => visible(k) && k.getBoundingClientRect().height > 80);
  let candidates = Array.from(document.querySelectorAll("section"))
    .filter((el) => visible(el) && el.getBoundingClientRect().height > 80);
  if (candidates.length < 3) {
    // no real <section> markup: walk down past the layout wrappers
    let host = document.querySelector("main") || document.body;
    for (let depth = 0; depth < 5; depth++) {
      const kids = tallKids(host);
      if (kids.length >= 3 || kids.length !== 1) break;
      host = kids[0];
    }
    candidates = tallKids(host);
  }
  const sections = candidates
    .map((el, i) => {
      const cs = getComputedStyle(el);
      const r = el.getBoundingClientRect();
      tally(sectionPad, cs.paddingTop);
      tally(sectionPad, cs.paddingBottom);
      const heads = el.querySelectorAll("h1,h2,h3");
      return {
        i: i + 1,
        tag: el.tagName.toLowerCase(),
        height: Math.round(r.height),
        vhRatio: +(r.height / window.innerHeight).toFixed(2),
        padTop: cs.paddingTop, padBottom: cs.paddingBottom,
        background: hex(cs.backgroundColor),
        heading: heads[0] ? (heads[0].textContent || "").trim().slice(0, 70) : "",
        columns: getComputedStyle(el).gridTemplateColumns !== "none"
          ? getComputedStyle(el).gridTemplateColumns
          : null,
      };
    });

  // container: the widest repeated content width that is narrower than the
  // viewport is almost always the container
  const widths = {};
  for (const el of all) {
    if (!visible(el)) continue;
    const r = el.getBoundingClientRect();
    if (r.width > window.innerWidth * 0.5 && r.width < window.innerWidth - 8) {
      tally(widths, Math.round(r.width) + "px");
    }
  }

  const fonts = [];
  try {
    document.fonts.forEach((f) => {
      if (f.status === "loaded") fonts.push(f.family + " " + f.weight + " " + f.style);
    });
  } catch (e) { /* not available */ }

  const imgs = Array.from(document.images).filter(visible).map((im) => ({
    ratio: im.naturalWidth && im.naturalHeight
      ? +(im.naturalWidth / im.naturalHeight).toFixed(2) : null,
    ext: (im.currentSrc || im.src || "").split("?")[0].split(".").pop().slice(0, 5),
    srcset: !!im.srcset,
    lazy: im.loading === "lazy",
  }));

  return {
    viewport: { w: window.innerWidth, h: window.innerHeight },
    documentHeight: document.documentElement.scrollHeight,
    type, fonts: Array.from(new Set(fonts)).slice(0, 12),
    sizes: sorted(sizes, 10), families: sorted(families, 6),
    weights: sorted(weights, 6),
    foreground: sorted(fg, 8), background: sorted(bg, 10),
    borders: sorted(borders, 5), gradients: sorted(gradients, 4),
    radii: sorted(radii, 6), shadows: sorted(shadows, 5),
    gaps: sorted(gaps, 8), sectionPadding: sorted(sectionPad, 8),
    container: sorted(widths, 4),
    sections,
    images: { count: imgs.length, withSrcset: imgs.filter((i) => i.srcset).length,
      lazy: imgs.filter((i) => i.lazy).length,
      formats: Array.from(new Set(imgs.map((i) => i.ext))).slice(0, 6),
      ratios: Array.from(new Set(imgs.map((i) => i.ratio))).filter(Boolean).slice(0, 8) },
  };
}

// ------------------------------------------------------------- in-page: media
/**
 * How much of the page is picture, and how many different grounds it uses.
 *
 * Everything else here describes what is on the page. This describes what is
 * missing from a page nobody designed: it is all text on one flat colour. The
 * starter page this system ships had no picture, no typeface of its own and
 * three short sections, and look.js passed it with no major, because every
 * rule it had was about something being wrong and an empty page has nothing
 * wrong with it.
 *
 * Covered area is counted on a grid rather than by adding rectangles up, so a
 * photo inside a frame inside a background is counted once.
 */
function readMedia() {
  const vw = window.innerWidth, vh = window.innerHeight;
  const CELL = 40;
  const docH = Math.min(document.documentElement.scrollHeight, 30000);
  const cols = Math.ceil(vw / CELL), rows = Math.ceil(docH / CELL);
  const grid = new Uint8Array(cols * rows);
  const y0 = window.scrollY;
  const mark = (r) => {
    const a = Math.max(0, Math.floor(r.left / CELL));
    const b = Math.min(cols, Math.ceil(r.right / CELL));
    const c = Math.max(0, Math.floor((r.top + y0) / CELL));
    const d = Math.min(rows, Math.ceil((r.bottom + y0) / CELL));
    for (let y = c; y < d; y++) for (let x = a; x < b; x++) grid[y * cols + x] = 1;
  };
  let pieces = 0;
  for (const el of document.querySelectorAll("body *")) {
    const tag = el.tagName.toLowerCase();
    if (el.parentElement && el.parentElement.closest("svg")) continue;
    const isMedia = /^(img|video|canvas|svg|model-viewer)$/.test(tag);
    const cs = getComputedStyle(el);
    const bg = /url\(/.test(cs.backgroundImage);
    if (!isMedia && !bg) continue;
    if (cs.visibility === "hidden" || cs.display === "none") continue;
    const r = el.getBoundingClientRect();
    // An icon is not a picture. Neither is a hairline texture strip.
    if (r.width < 120 || r.height < 90) continue;
    pieces++;
    mark(r);
  }
  const share = (from, to) => {
    let n = 0, all = 0;
    for (let y = Math.max(0, from); y < Math.min(rows, to); y++) {
      for (let x = 0; x < cols; x++) { all++; n += grid[y * cols + x]; }
    }
    return all ? +(n / all).toFixed(3) : 0;
  };
  // The ground a visitor sees on each screen, read down the left margin where
  // there is rarely anything but background. Off the section elements it would
  // be wrong, because the colour is as often on a wrapper or on a child.
  const wide = [];
  for (const el of document.querySelectorAll("html, body, body *")) {
    const r = el.getBoundingClientRect();
    if (r.left > 8 || r.width < vw * 0.9 || r.height < 40) continue;
    const cs = getComputedStyle(el);
    const c = cs.backgroundColor;
    if (cs.position === "fixed" || !c || /,\s*0\)$/.test(c)) continue;
    wide.push({ c, top: r.top + y0, bottom: r.bottom + y0, area: r.width * r.height });
  }
  const grounds = {};
  const steps = Math.min(40, Math.max(1, Math.round(docH / (vh / 2))));
  for (let i = 0; i < steps; i++) {
    const y = (docH / steps) * (i + 0.5);
    let best = null, bestArea = Infinity;
    for (const w of wide) {
      if (w.top > y || w.bottom < y || w.area > bestArea) continue;
      best = w.c; bestArea = w.area;
    }
    const k = best || "none";
    grounds[k] = (grounds[k] || 0) + 1;
  }
  return {
    pieces,
    firstScreen: share(0, Math.round(vh / CELL)),
    wholePage: share(0, rows),
    grounds: Object.keys(grounds).map((k) => ({ value: k, count: grounds[k] }))
      .sort((a, b) => b.count - a.count),
  };
}

// ------------------------------------------------------------- in-page: tells
/**
 * The signals that make a page read as a model's default, counted.
 *
 * One of these on its own is a design choice. Several together are the page a
 * model produces when nobody chose anything, so this only counts and look.js
 * decides. The list was checked against two published audits (credited in
 * web-build-standards section 3), and only what a browser can measure without
 * an opinion is here.
 */
function readTells() {
  const visible = (el) => {
    const cs = getComputedStyle(el);
    if (cs.display === "none" || cs.visibility === "hidden") return false;
    const r = el.getBoundingClientRect();
    return r.width > 1 && r.height > 1;
  };
  const words = (el) => (el.textContent || "").replace(/\s+/g, " ").trim();
  const cvs = document.createElement("canvas");
  cvs.width = cvs.height = 1;
  const cx = cvs.getContext("2d", { willReadFrequently: true });
  const rgba = (c) => {
    cx.clearRect(0, 0, 1, 1);
    cx.fillStyle = "#000000";
    cx.fillStyle = c;
    cx.fillRect(0, 0, 1, 1);
    const d = cx.getImageData(0, 0, 1, 1).data;
    return [d[0], d[1], d[2], d[3] / 255];
  };
  const hex = (c) => "#" + rgba(c).slice(0, 3)
    .map((n) => n.toString(16).padStart(2, "0")).join("");

  // Tailwind's own indigo, violet and purple at 500 to 700, v3 hex and v4
  // oklch. An exact match is a colour nobody mixed. A client whose brand is
  // violet has their own violet, so matching the swatch and not the hue is
  // what keeps this off them.
  const stock = new Set(["#6366f1", "#4f46e5", "#4338ca", "#8b5cf6", "#7c3aed",
    "#6d28d9", "#a855f7", "#9333ea", "#7e22ce"].concat([
    "oklch(0.585 0.233 277.117)", "oklch(0.511 0.262 276.966)",
    "oklch(0.457 0.24 277.023)", "oklch(0.606 0.25 292.717)",
    "oklch(0.541 0.281 293.009)", "oklch(0.491 0.27 292.581)",
    "oklch(0.627 0.265 303.9)", "oklch(0.558 0.288 302.321)",
    "oklch(0.496 0.265 301.924)"].map(hex)));

  const all = Array.from(document.querySelectorAll("body *")).filter(visible);
  const out = { gradientText: [], stockAccent: [], glows: [], eyebrows: [],
    headings: 0, iconRows: [], emoji: [], centredHero: false };
  const isEmoji = /^\p{Extended_Pictographic}/u;

  for (const el of all) {
    const cs = getComputedStyle(el);
    const clip = cs.webkitBackgroundClip || cs.backgroundClip || "";
    if (/text/.test(clip) && /gradient/.test(cs.backgroundImage) && words(el)) {
      out.gradientText.push(words(el).slice(0, 50));
    }
    if (el.matches("button, a, [role=button], input[type=submit]") &&
        !/^rgba\(0, 0, 0, 0\)$|^transparent$/.test(cs.backgroundColor)) {
      const h = hex(cs.backgroundColor);
      if (stock.has(h)) out.stockAccent.push(h + " " + words(el).slice(0, 30));
    }
    // A glow is a coloured shadow that is not cast in any direction. A shadow
    // with an offset is a lift, and a zero-offset ring with no blur is focus.
    for (const m of (cs.boxShadow || "").matchAll(
      /((?:rgba?|oklch|oklab|lab|color)\([^)]*\)) (-?[\d.]+)px (-?[\d.]+)px ([\d.]+)px[^,]*/g)) {
      if (/inset/.test(m[0])) continue;
      const [r, g, b, a] = rgba(m[1]);
      if (Math.max(r, g, b) - Math.min(r, g, b) > 60 && a >= 0.15 &&
          Math.abs(+m[2]) <= 2 && Math.abs(+m[3]) <= 2 && +m[4] >= 16) {
        out.glows.push(m[0].slice(0, 60));
        break;
      }
    }
    if (el.children.length === 0 && isEmoji.test(words(el)) &&
        !/^[\u00a9\u00ae\u2122\d#*]/.test(words(el)) && !el.closest("footer")) {
      out.emoji.push(words(el).slice(0, 30));
    }
  }

  // the small label above a heading, as tracked capitals or as a pill
  const heads = all.filter((el) => /^H[12]$/.test(el.tagName) && words(el));
  out.headings = heads.length;
  for (const h of heads) {
    let p = h.previousElementSibling;
    if (!p && h.parentElement) p = h.parentElement.previousElementSibling;
    if (!p || !visible(p) || p.closest("nav, header") ||
        p.querySelector("h1,h2,h3,h4,img,p + p") ||
        p.matches("a, time, nav, label, h1, h2, h3, h4")) continue;
    const text = words(p);
    if (!text || text.length > 45) continue;
    const gap = h.getBoundingClientRect().top - p.getBoundingClientRect().bottom;
    if (gap < -4 || gap > 64) continue;
    const leaf = [p].concat(Array.from(p.querySelectorAll("*")))
      .find((x) => Array.from(x.childNodes).some(
        (n) => n.nodeType === 3 && n.textContent.trim())) || p;
    const cs = getComputedStyle(leaf);
    if (parseFloat(cs.fontSize) > 16) continue;
    const letters = text.replace(/[^A-Za-z]/g, "");
    const caps = cs.textTransform === "uppercase" ||
      (letters.length > 2 && letters === letters.toUpperCase());
    const tracked = parseFloat(cs.letterSpacing) > 0.3;
    const pill = [p, leaf].some((x) => {
      const c = getComputedStyle(x), r = x.getBoundingClientRect();
      return parseFloat(c.borderTopLeftRadius) >= r.height / 2 - 1 &&
        r.height < 48 && (c.borderTopWidth !== "0px" ||
          rgba(c.backgroundColor)[3] > 0);
    });
    if ((caps && tracked) || pill) out.eyebrows.push(text.slice(0, 45));
  }

  // three or more equal cards in a row, each a small icon over a title
  const iconOver = (card) => {
    const title = Array.from(card.querySelectorAll("h2,h3,h4,h5,strong"))
      .find(visible);
    if (!title || !card.querySelector("p")) return false;
    const top = title.getBoundingClientRect().top;
    return Array.from(card.querySelectorAll("svg, img, i, span, div"))
      .some((x) => {
        if (!visible(x) || x.contains(title) || title.contains(x)) return false;
        const r = x.getBoundingClientRect();
        if (r.width > 72 || r.height > 72 || r.width < 12 ||
            r.bottom > top + 4) return false;
        return /^(svg|img|i)$/i.test(x.tagName) || isEmoji.test(words(x));
      });
  };
  for (const row of all) {
    const kids = Array.from(row.children).filter(visible);
    if (kids.length < 3) continue;
    const box = kids.map((k) => k.getBoundingClientRect());
    const same = kids.filter((k, i) => Math.abs(box[i].top - box[0].top) < 4 &&
      Math.abs(box[i].width - box[0].width) < 4 && box[i].width > 140);
    if (same.length >= 3 && same.every(iconOver)) out.iconRows.push(same.length);
  }

  // everything in the first screen on one centre line
  const h1 = heads.find((h) => h.tagName === "H1");
  if (h1 && h1.getBoundingClientRect().top + window.scrollY < window.innerHeight) {
    const mid = window.innerWidth / 2;
    const near = (el) => {
      const r = el.getBoundingClientRect();
      return Math.abs((r.left + r.right) / 2 - mid) < 24;
    };
    const after = (sel) => all.find((el) => el.matches(sel) && words(el) &&
      h1.compareDocumentPosition(el) & Node.DOCUMENT_POSITION_FOLLOWING);
    const lede = after("p");
    const cta = after("a, button");
    const ctaRow = cta && cta.parentElement;
    out.centredHero = getComputedStyle(h1).textAlign === "center" && near(h1) &&
      !!lede && getComputedStyle(lede).textAlign === "center" && near(lede) &&
      !!cta && (near(cta) || near(ctaRow));
  }
  for (const k of ["gradientText", "stockAccent", "glows", "eyebrows", "emoji"]) {
    out[k] = { count: out[k].length, examples: Array.from(new Set(out[k])).slice(0, 5) };
  }
  return out;
}

// ------------------------------------------------------------ in-page: motion
function readMotion() {
  const tally = (map, k) => { if (k) map[k] = (map[k] || 0) + 1; };
  const sorted = (map, n) => Object.entries(map)
    .sort((a, b) => b[1] - a[1]).slice(0, n)
    .map(([value, count]) => ({ value, count }));

  const transitions = {}, animations = {};
  // element counts, not distinct-combination counts. Comparing a reduced
  // motion run against a normal one needs a number that cannot move just
  // because the page rendered slightly differently.
  let movingEls = 0, animatedEls = 0;
  const nonZero = (d) => d && d.split(",").some((x) => parseFloat(x) > 0);
  for (const el of Array.from(document.querySelectorAll("body *"))) {
    const cs = getComputedStyle(el);
    if (nonZero(cs.transitionDuration)) {
      movingEls++;
      tally(transitions, [cs.transitionProperty, cs.transitionDuration,
        cs.transitionTimingFunction, cs.transitionDelay].join(" | "));
    }
    if (cs.animationName && cs.animationName !== "none" &&
        nonZero(cs.animationDuration)) {
      animatedEls++;
      tally(animations, [cs.animationName, cs.animationDuration,
        cs.animationTimingFunction, cs.animationIterationCount,
        cs.animationDelay].join(" | "));
    }
  }

  // keyframes, read off the stylesheets we are allowed to read
  const keyframes = [];
  for (const sheet of Array.from(document.styleSheets)) {
    let rules = null;
    try { rules = sheet.cssRules; } catch (e) { continue; }   // cross-origin
    for (const rule of Array.from(rules || [])) {
      if (rule.type === CSSRule.KEYFRAMES_RULE) {
        keyframes.push({
          name: rule.name,
          steps: Array.from(rule.cssRules).map((k) => k.keyText + " { " +
            (k.style.cssText || "").slice(0, 160) + " }"),
        });
      }
    }
  }

  const sticky = Array.from(document.querySelectorAll("body *"))
    .filter((el) => /fixed|sticky/.test(getComputedStyle(el).position))
    .slice(0, 6)
    .map((el) => ({
      tag: el.tagName.toLowerCase(),
      position: getComputedStyle(el).position,
      height: Math.round(el.getBoundingClientRect().height),
      background: getComputedStyle(el).backgroundColor,
      backdrop: getComputedStyle(el).backdropFilter,
    }));

  return {
    movingEls, animatedEls,
    transitions: sorted(transitions, 12),
    animations: sorted(animations, 10),
    keyframes: keyframes.slice(0, 10),
    sticky,
    scrollBehavior: getComputedStyle(document.documentElement).scrollBehavior,
  };
}

// ---------------------------------------------------- in-page: reveal probing
function markBelowFold() {
  window.__probe = Array.from(document.querySelectorAll("body *"))
    .filter((el) => {
      const r = el.getBoundingClientRect();
      const cs = getComputedStyle(el);
      return r.top > window.innerHeight * 0.9 && r.width > 40 && r.height > 20 &&
        cs.display !== "none";
    })
    .slice(0, 400);
  return window.__probe.map((el) => {
    const cs = getComputedStyle(el);
    return { o: cs.opacity, t: cs.transform, c: cs.clipPath, v: cs.visibility };
  });
}

function readProbe() {
  return (window.__probe || []).map((el) => {
    const cs = getComputedStyle(el);
    return {
      o: cs.opacity, t: cs.transform, c: cs.clipPath, v: cs.visibility,
      dur: cs.transitionDuration, ease: cs.transitionTimingFunction,
      delay: cs.transitionDelay,
      adur: cs.animationDuration, aname: cs.animationName,
      tag: el.tagName.toLowerCase(),
    };
  });
}

function readHover() {
  const out = [];
  const targets = Array.from(document.querySelectorAll(
    "button, a.btn, a[class*=button], [class*=card], nav a"))
    .slice(0, 8);
  const hx = window.__hex || ((c) => c);
  for (const el of targets) {
    const cs = getComputedStyle(el);
    out.push({
      tag: el.tagName.toLowerCase(),
      label: (el.textContent || "").trim().slice(0, 30),
      before: {
        bg: hx(cs.backgroundColor), color: hx(cs.color),
        transform: cs.transform, shadow: cs.boxShadow,
        border: hx(cs.borderColor), opacity: cs.opacity,
      },
      dur: cs.transitionDuration, ease: cs.transitionTimingFunction,
    });
  }
  window.__hover = targets;
  return out;
}
/* eslint-enable no-undef */

// ------------------------------------------------------------------- analysing
function travelOf(transform) {
  // "matrix(1, 0, 0, 1, 0, 40)" -> 40px of movement
  const m = /matrix\(([^)]+)\)/.exec(transform || "");
  if (!m) return 0;
  const p = m[1].split(",").map((n) => parseFloat(n.trim()));
  if (p.length < 6) return 0;
  return Math.round(Math.max(Math.abs(p[4]), Math.abs(p[5])));
}

function revealSummary(before, after) {
  const revealed = [];
  for (let i = 0; i < Math.min(before.length, after.length); i++) {
    const b = before[i], a = after[i];
    const fadedIn = parseFloat(b.o) < 0.95 && parseFloat(a.o) >= 0.95;
    const moved = b.t !== a.t && b.t !== "none";
    const unclipped = b.c !== a.c && b.c && b.c !== "none";
    if (fadedIn || moved || unclipped) {
      revealed.push({
        tag: a.tag,
        from: { opacity: b.o, transform: b.t, clip: b.c },
        travel: travelOf(b.t),
        duration: a.dur !== "0s" ? a.dur : a.adur,
        easing: a.ease, delay: a.delay, animation: a.aname,
      });
    }
  }
  const dur = {}, ease = {}, travel = [];
  for (const r of revealed) {
    if (r.duration) dur[r.duration] = (dur[r.duration] || 0) + 1;
    if (r.easing) ease[r.easing] = (ease[r.easing] || 0) + 1;
    if (r.travel) travel.push(r.travel);
  }
  travel.sort((a, b) => a - b);
  return {
    count: revealed.length,
    checked: before.length,
    typicalDuration: Object.entries(dur).sort((a, b) => b[1] - a[1])[0] || null,
    typicalEasing: Object.entries(ease).sort((a, b) => b[1] - a[1])[0] || null,
    medianTravel: travel.length ? travel[Math.floor(travel.length / 2)] : 0,
    examples: revealed.slice(0, 8),
  };
}

async function scrollThrough(page) {
  await page.evaluate(async () => {
    const step = Math.round(window.innerHeight * 0.7);
    const end = document.documentElement.scrollHeight;
    for (let y = 0; y < end; y += step) {
      window.scrollTo(0, y);
      await new Promise((r) => setTimeout(r, 320));
    }
    window.scrollTo(0, end);
    await new Promise((r) => setTimeout(r, 900));
  });
}

// ---------------------------------------------------------- in-page: consent
/**
 * Decline the cookie dialog, because a measurement taken behind one is a
 * measurement of the dialog. Found on the first real run of this tool against
 * five live sites: every screenshot was of the consent wall, the page behind it
 * never scrolled, and the motion numbers were therefore nonsense.
 *
 * Only ever the refusing button. If a site offers nothing but "Accept", the
 * spec says so and the numbers are reported as taken behind the wall, because
 * accepting on someone's behalf is not this tool's to do.
 */
function declineConsent() {
  var no = /^(reject all|reject|decline|deny|refuse|only necessary|necessary only|essential only|continue without|rejeitar todos|rejeitar|rechazar todo|rechazar|refuser tout|refuser|ablehnen|alle ablehnen|weigeren)\b/i;
  var yes = /^(accept|allow|agree|got it|aceitar|aceptar|accepter|zustimmen)\b/i;
  var seen = "";
  var els = [].slice.call(document.querySelectorAll("button,a,[role=button],input[type=button]"));
  for (var i = 0; i < els.length; i++) {
    var el = els[i];
    var txt = (el.textContent || el.value || "").trim();
    if (!txt || txt.length > 40) continue;
    var box = el.getBoundingClientRect();
    if (!box.width || !box.height) continue;
    if (no.test(txt)) { el.click(); return { declined: txt }; }
    if (yes.test(txt)) seen = txt;
  }
  // No refusing button we can reach. The dialog's buttons are often inside an
  // out-of-process iframe, where no script of ours can click them. Take the
  // wall out of the way instead: remove the known containers and give the page
  // its scroll back. Nothing is accepted by doing this, no consent is given and
  // no tracking cookie is set, and the numbers below are then the page's own.
  var walls = [
    "#CybotCookiebotDialog", "#CybotCookiebotDialogBodyUnderlay",
    ".cky-consent-container", ".cky-overlay", ".cky-modal",
    "#onetrust-consent-sdk", "#usercentrics-root", "#cmpwrapper",
    "[id*='cookie-banner' i]", "[class*='cookie-banner' i]",
    "[class*='cookie-consent' i]", "[id*='cookie-consent' i]",
    "[class*='cookiebanner' i]", "[aria-label*='cookie' i][role='dialog']"
  ];
  var removed = 0;
  walls.forEach(function (sel) {
    var list;
    try { list = document.querySelectorAll(sel); } catch (e) { return; }
    [].slice.call(list).forEach(function (el) { el.remove(); removed++; });
  });
  // Anything fixed, covering most of the screen, that says "cookie".
  [].slice.call(document.querySelectorAll("div,section,aside")).forEach(function (el) {
    if (removed > 8) return;
    var s = getComputedStyle(el);
    if (s.position !== "fixed" && s.position !== "sticky") return;
    var r = el.getBoundingClientRect();
    if (r.width * r.height < innerWidth * innerHeight * 0.25) return;
    if (!/cookie|consent/i.test(el.textContent || "")) return;
    el.remove(); removed++;
  });
  if (removed) {
    [document.documentElement, document.body].forEach(function (el) {
      if (!el) return;
      el.style.overflow = ""; el.style.position = ""; el.style.height = "";
      el.classList.remove("cky-modal-open", "cookie-open", "no-scroll", "overflow-hidden");
    });
    return { hidden: removed, offered: seen || "" };
  }
  return seen ? { blocked: seen } : { none: true };
}


/**
 * Run the decline-or-hide step and say what it did. Called twice: once after
 * load, and again just before the screenshot, because a consent script can
 * take six seconds to put its dialog up. The first Delta run measured a clean
 * page and then photographed the cookie wall that had appeared meanwhile.
 */
async function clearConsent(page) {
  try {
    return await page.evaluate("(" + declineConsent.toString() + ")()");
  } catch (e) {
    return { error: String(e.message || e).slice(0, 80) };
  }
}


async function studyWidth(ctx, url, w, outDir, fullPage) {
  const page = await ctx.newPage();
  await page.setViewportSize({ width: w, height: HEIGHTS[w] || 900 });
  let status = null;
  try {
    const r = await page.goto(url, { waitUntil: "networkidle", timeout: 60000 });
    status = r ? r.status() : null;
  } catch (e) {
    try {
      const r = await page.goto(url, { waitUntil: "domcontentloaded", timeout: 45000 });
      status = r ? r.status() : null;
    } catch (e2) {
      await page.close();
      return { width: w, error: String(e2.message || e2) };
    }
  }
  await page.waitForTimeout(1200);

    // Decline the cookie dialog before anything is measured. Everything below
    // reads the rendered page, and a modal with the body scroll locked under
    // it is not the page.
    let consent = await clearConsent(page);
    if (consent && (consent.declined || consent.hidden)) await page.waitForTimeout(900);


  const before = await page.evaluate(markBelowFold);
  const tokens = await page.evaluate(readTokens);
  tokens.tells = await page.evaluate(readTells);
  tokens.media = await page.evaluate(readMedia);
  const motion = await page.evaluate(readMotion);
  const hoverBefore = await page.evaluate(readHover);

  // what changes when you actually hover
  const hover = [];
  for (let i = 0; i < hoverBefore.length; i++) {
    try {
      await page.evaluate((n) => window.__hover[n].dispatchEvent(
        new MouseEvent("mouseover", { bubbles: true })), i);
      const el = await page.evaluateHandle((n) => window.__hover[n], i);
      await el.asElement().hover({ timeout: 2000 });
      await page.waitForTimeout(420);
      const after = await page.evaluate((n) => {
        const cs = getComputedStyle(window.__hover[n]);
        const hx = window.__hex || ((c) => c);
        return { bg: hx(cs.backgroundColor), color: hx(cs.color),
          transform: cs.transform, shadow: cs.boxShadow,
          border: hx(cs.borderColor), opacity: cs.opacity };
      }, i);
      const b = hoverBefore[i];
      const changed = Object.keys(after).filter((k) => after[k] !== b.before[k]);
      if (changed.length) {
        hover.push({ el: b.tag + " \"" + b.label + "\"", duration: b.dur,
          easing: b.ease,
          changes: changed.map((k) => k + ": " + b.before[k] + " -> " + after[k]) });
      }
    } catch (e) { /* element went away or is not hoverable */ }
  }

  await scrollThrough(page);
  const after = await page.evaluate(readProbe);
  const reveal = revealSummary(before, after);

  const headerAfter = await page.evaluate(() => {
    const h = document.querySelector("header") ||
      Array.from(document.querySelectorAll("body *")).find(
        (el) => /fixed|sticky/.test(getComputedStyle(el).position));
    if (!h) return null;
    const cs = getComputedStyle(h);
    return { height: Math.round(h.getBoundingClientRect().height),
      background: cs.backgroundColor, shadow: cs.boxShadow,
      backdrop: cs.backdropFilter };
  });

  // back to the top before the screenshot. The scroll probe leaves the page
  // at the footer, and a footer is no use as a design reference.
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.waitForTimeout(700);
  // Again, because a consent script can put its dialog up long after load,
  // and the screenshot is the half of this report a person actually looks at.
  const late = await clearConsent(page);
  if (late && (late.declined || late.hidden)) {
    await page.waitForTimeout(600);
    if (!consent || consent.none) consent = late;
  }
  const shotScrollY = await page.evaluate(() => Math.round(window.scrollY));
  const shot = path.join(outDir, `study-${w}.png`);
  await page.screenshot({ path: shot, fullPage });
  await page.close();
  return { width: w, status, consent, tokens, motion, hover, reveal, headerAfter,
    screenshot: shot, shotScrollY };
}

// -------------------------------------------------------------------- report
function list(items, label) {
  if (!items || !items.length) return [`- ${label}: none found`];
  return [`- ${label}: ` + items.map((i) => `\`${i.value}\` (${i.count})`).join(", ")];
}

function buildReport(url, views, reduced) {
  const L = [];
  L.push(`# Reference spec`, ``, `- URL: ${url}`,
    `- Measured: ${new Date().toISOString()}`,
    `- Widths: ${views.map((v) => v.width).join(", ")}`, ``,
    `Measured from the rendered result. It is a spec to build to, not code to`,
    `copy — use it only on a reference you are entitled to use, and never`,
    `reuse its images, fonts or markup.`, ``, `---`, ``);

  for (const v of views) {
    if (v.error) { L.push(`## ${v.width}px`, ``, `Could not load: ${v.error}`, ``); continue; }
    const t = v.tokens, m = v.motion;
    L.push(`## ${v.width}px  (HTTP ${v.status})`, ``);
    const c = v.consent || {};
    if (c.declined) L.push(`- Cookie dialog: declined ("${c.declined}")`, ``);
    else if (c.hidden) L.push(`- Cookie dialog: no reachable refuse button, so `
      + `${c.hidden} consent element(s) were removed and the page's scroll `
      + `restored before measuring. Nothing was accepted.`, ``);
    else if (c.blocked) L.push(`- Cookie dialog: **not dismissed**. It offered only `
      + `"${c.blocked}", which this tool will not click, so everything below was `
      + `measured behind it and the screenshot is of the dialog.`, ``);
    else if (c.error) L.push(`- Cookie dialog: could not be checked (${c.error})`, ``);
    L.push(`### Type`, ``);
    for (const [role, d] of Object.entries(t.type)) {
      L.push(`- **${role}** — ${d.family} ${d.size}/${d.lineHeight}, weight ${d.weight}` +
        `, tracking ${d.letterSpacing}` +
        (d.transform !== "none" ? `, ${d.transform}` : "") +
        `, ${d.color}`);
    }
    L.push(``, ...list(t.sizes, "Sizes in use"), ...list(t.families, "Families"),
      ...list(t.weights, "Weights"));
    if (t.fonts.length) L.push(`- Loaded webfonts: ${t.fonts.join("; ")}`);
    L.push(``, `### Colour`, ``, ...list(t.background, "Backgrounds"),
      ...list(t.foreground, "Text"), ...list(t.borders, "Borders"),
      ...list(t.gradients, "Gradients"));
    L.push(``, `### Shape and depth`, ``, ...list(t.radii, "Radii"),
      ...list(t.shadows, "Shadows"));
    L.push(``, `### Space`, ``, ...list(t.sectionPadding, "Section padding"),
      ...list(t.gaps, "Flex and grid gaps"), ...list(t.container, "Content width"));
    L.push(``, `### Rhythm`, ``,
      `Document height ${t.documentHeight}px over ${t.sections.length} sections.`, ``,
      `| # | tag | height | x viewport | padding | heading |`,
      `|---|---|---|---|---|---|`);
    for (const s of t.sections.slice(0, 14)) {
      L.push(`| ${s.i} | ${s.tag} | ${s.height}px | ${s.vhRatio} | ${s.padTop}/${s.padBottom} | ${s.heading || "-"} |`);
    }
    const wrappers = t.sections.filter((s) => s.vhRatio > 4).length;
    if (wrappers >= Math.max(1, t.sections.length / 2)) {
      L.push(``, `**Do not trust this table.** ${wrappers} of ${t.sections.length} ` +
        `rows are taller than four screens, which means this page has no ` +
        `section markup and what was measured is layout wrappers. Read the ` +
        `rhythm off the screenshot instead, and take the section padding from ` +
        `the Space figures above.`);
    }
    if (t.tells) {
      const g = t.tells;
      const say = (k, label) => L.push(`- ${label}: ${g[k].count}` +
        (g[k].examples.length ? ` (${g[k].examples.map((x) => `"${x}"`).join(", ")})` : ""));
      L.push(``, `### Default-look signals`, ``,
        `Counted, not judged. \`look.js\` judges them, and only several together`,
        `mean anything.`, ``);
      say("gradientText", "Gradient-filled text");
      say("stockAccent", "Buttons in an untouched framework violet");
      say("glows", "Coloured glows");
      say("eyebrows", `Small label above a heading, out of ${g.headings} headings`);
      say("emoji", "Text starting with an emoji");
      L.push(`- Rows of equal icon cards: ${g.iconRows.length}`,
        `- First screen all on one centre line: ${g.centredHero ? "yes" : "no"}`);
    }
    L.push(``, `### Motion`, ``);
    L.push(`**Transitions** (property | duration | easing | delay)`, ``);
    for (const x of m.transitions.slice(0, 8)) L.push(`- \`${x.value}\` x${x.count}`);
    if (!m.transitions.length) L.push(`- none`);
    L.push(``, `**Animations** (name | duration | easing | iterations | delay)`, ``);
    for (const x of m.animations.slice(0, 8)) L.push(`- \`${x.value}\` x${x.count}`);
    if (!m.animations.length) L.push(`- none`);
    if (m.keyframes.length) {
      L.push(``, `**Keyframes**`, ``);
      for (const k of m.keyframes) {
        L.push(`- \`@keyframes ${k.name}\``);
        for (const s of k.steps.slice(0, 4)) L.push(`  - ${s}`);
      }
    }
    L.push(``, `**On scroll**`, ``,
      `${v.reveal.count} of ${v.reveal.checked} elements below the fold animate in.`);
    if (v.reveal.typicalDuration) {
      L.push(`Typical duration ${v.reveal.typicalDuration[0]} ` +
        `(${v.reveal.typicalDuration[1]} elements), easing ` +
        `${v.reveal.typicalEasing ? v.reveal.typicalEasing[0] : "?"}, ` +
        `median travel ${v.reveal.medianTravel}px.`);
    }
    for (const e of v.reveal.examples) {
      L.push(`- ${e.tag}: from opacity ${e.from.opacity}` +
        (e.travel ? `, ${e.travel}px away` : "") +
        `, over ${e.duration} ${e.easing}` +
        (e.delay && e.delay !== "0s" ? `, delay ${e.delay}` : ""));
    }
    L.push(``, `**On hover**`, ``);
    if (!v.hover.length) L.push(`- nothing measurable changed on hover`);
    for (const h of v.hover) {
      L.push(`- ${h.el} over ${h.duration} ${h.easing}`);
      for (const c of h.changes) L.push(`  - ${c}`);
    }
    if (m.sticky.length) {
      L.push(``, `**Fixed and sticky**`, ``);
      for (const s of m.sticky) {
        L.push(`- ${s.tag} ${s.position}, ${s.height}px, ${s.background}` +
          (s.backdrop && s.backdrop !== "none" ? `, backdrop ${s.backdrop}` : ""));
      }
      if (v.headerAfter) {
        L.push(`- after scrolling: ${v.headerAfter.height}px, ` +
          `${v.headerAfter.background}, shadow ${v.headerAfter.shadow}`);
      }
    }
    L.push(``, `Scroll behaviour: \`${m.scrollBehavior}\``);
    L.push(``, `### Images`, ``,
      `${t.images.count} images, ${t.images.withSrcset} with srcset, ` +
      `${t.images.lazy} lazy. Formats: ${t.images.formats.join(", ") || "-"}. ` +
      `Aspect ratios: ${t.images.ratios.join(", ") || "-"}.`);
    if (t.media) {
      L.push(``, `Pictures cover ${Math.round(t.media.firstScreen * 100)}% of the ` +
        `first screen and ${Math.round(t.media.wholePage * 100)}% of the page, ` +
        `over ${t.media.grounds.length} background colour(s).`);
    }
    L.push(``, `Screenshot: \`${path.basename(v.screenshot)}\``, ``, `---`, ``);
  }

  L.push(`## Reduced motion`, ``);
  const base = views.filter((v) => !v.error).pop();
  if (!reduced) {
    L.push(`Not measured.`, ``);
  } else if (reduced.error || !base) {
    L.push(`Could not measure: ${reduced.error || "no usable baseline"}`, ``);
  } else {
    const nb = base.motion.movingEls + base.motion.animatedEls;
    const nr = reduced.motion.movingEls + reduced.motion.animatedEls;
    const drop = nb ? 1 - nr / nb : 0;
    L.push(`Elements with a non-zero transition or animation: ` +
      `**${nb} normally, ${nr} with \`prefers-reduced-motion: reduce\`**` +
      (nb ? ` (${Math.round(drop * 100)}% fewer)` : "") + `.`,
      `Elements animating in on scroll: ${base.reveal.count} normally, ` +
      `${reduced.reveal.count} under reduce.`, ``);
    if (nb === 0) {
      L.push(`There is no motion to switch off.`, ``);
    } else if (drop >= 0.7 ||
               (reduced.reveal.count === 0 && base.reveal.count >= 5)) {
      // one reveal disappearing is noise between two page loads, not proof
      L.push(`This reference respects reduced motion. Match that.`, ``);
    } else if (drop >= 0.2) {
      L.push(`This reference switches off **some** of its motion under ` +
        `reduce. Do better: cover all of it.`, ``);
    } else {
      L.push(`Nothing measurable is switched off under \`reduce\`. If you ` +
        `rebuild this motion, add the media query yourself: wrap it in ` +
        `\`@media (prefers-reduced-motion: no-preference)\`, or disable it ` +
        `under \`reduce\`.`, ``);
    }
  }

  L.push(`## Before you build from this`, ``,
    `1. Look at the screenshots. The numbers describe the page; they do not`,
    `   show you whether it reads well.`,
    `2. Round the measurements to a scale of your own. 23px of padding in a`,
    `   reference is 24px in a system.`,
    `3. Fonts are licensed separately. Check before using the same family.`,
    `4. Rebuild and then measure your own build the same way, so the`,
    `   comparison is numbers against numbers.`, ``);
  return L.join("\n");
}

// ----------------------------------------------------------------------- main
(async () => {
  const url = process.argv[2];
  if (!url || url.startsWith("--")) {
    console.error("usage: node study.js <url> [--out dir] [--widths 390,1440] [--full]");
    process.exit(2);
  }
  const outDir = arg("out", path.join(process.cwd(), "reference-study"));
  const widths = arg("widths", "").split(",").map((n) => parseInt(n.trim(), 10))
    .filter(Boolean);
  const useWidths = widths.length ? widths : DEFAULT_WIDTHS;
  const fullPage = process.argv.includes("--full");
  fs.mkdirSync(outDir, { recursive: true });

  const browser = await launch();
  const views = [];
  try {
    const ctx = await browser.newContext({ deviceScaleFactor: 1 });
    for (const w of useWidths) {
      process.stderr.write(`studying at ${w}px...\n`);
      views.push(await studyWidth(ctx, url, w, outDir, fullPage));
    }
    await ctx.close();

    // the same page again, with reduced motion asked for
    process.stderr.write("checking prefers-reduced-motion...\n");
    let reduced = null;
    try {
      const rctx = await browser.newContext({ reducedMotion: "reduce" });
      const w = useWidths[useWidths.length - 1];
      const r = await studyWidth(rctx, url, w, path.join(outDir, "reduced"),
        false);
      reduced = r.error ? { error: r.error }
        : { motion: r.motion, reveal: r.reveal };
      await rctx.close();
    } catch (e) {
      reduced = { error: String(e.message || e) };
    }

    const report = buildReport(url, views, reduced);
    fs.writeFileSync(path.join(outDir, "spec.md"), report + "\n", "utf8");
    fs.writeFileSync(path.join(outDir, "spec.json"),
      JSON.stringify({ url, measured: new Date().toISOString(), views, reduced },
        null, 1), "utf8");
    // A measurement is only worth taking if something can act on it, and the
    // format agents actually read is DESIGN.md. Written here so it is never
    // the step somebody forgets to run.
    try {
      const { build } = require(path.join(__dirname, "designmd.js"));
      const nameFor = url.replace(/^https?:\/\//, "").split("/")[0];
      fs.writeFileSync(path.join(outDir, "DESIGN.md"),
        build({ url, measured: new Date().toISOString(), views, reduced },
              nameFor), "utf8");
    } catch (e) {
      console.error(`DESIGN.md not written: ${e.message}`);
    }

    console.log(report);
    console.log(`\nwritten to ${outDir}`);
    const usable = views.filter((v) => !v.error).length;
    process.exit(usable ? 0 : 1);
  } finally {
    await browser.close();
  }
})();
