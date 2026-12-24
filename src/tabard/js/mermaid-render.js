"use strict";
// tabard's Mermaid renderer in V8 (engine.render_mermaid), after linkedom and before Mermaid. linkedom gives the
// document; this file adds what a browser's layout would answer: getBBox, getComputedTextLength, getBoundingClientRect,
// getTotalLength, getComputedStyle. Text widths come from a table Python fills with Typst's shaping of the brand's
// fonts (engine.measure); V8 cannot call Python mid-render, so a render that meets an unmeasured text records it and
// estimates, and Python renders again until nothing is missed (as vega-render.js). Not a layout engine: the font
// cascade reads font properties (and corners) only, in rule order, without specificity; a line's box is the font's
// ascender and descender. On Mermaid 13 (no DOM, an integrator's measurer) only `measure` and the font table stay.
(() => {
  // --- the clock and chance, fixed: the same diagram gives the same bytes ---
  const FIXED = Date.UTC(2026, 0, 1);
  Date.now = () => FIXED;
  let seed = 1;
  Math.random = () => {
    // mulberry32
    seed |= 0;
    seed = (seed + 0x6d2b79f5) | 0;
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };

  // --- a word is never broken between its letters: Mermaid splits a word wider than its wrapping width into the
  // letters that fit ("recommendati" / "on", its only use of Intl.Segmenter); one segment a word sets it whole on a
  // line of its own, as a browser does, and its node grows to hold it ---
  // Chinese and Japanese break between any two characters, so each of theirs stays a segment of its own
  Intl.Segmenter = class {
    segment(text) {
      return [...text.matchAll(/[\p{Ideo}\p{sc=Hira}\p{sc=Kana}]|[^\p{Ideo}\p{sc=Hira}\p{sc=Kana}]+/gu)].map(
        ([segment]) => ({ segment }),
      );
    }
  };

  const { window, document } = linkedom.parseHTML("<!doctype html><html><head></head><body></body></html>");
  globalThis.window = window;
  globalThis.document = document;
  for (const name of Object.getOwnPropertyNames(window)) {
    if (/^[A-Z]/.test(name) && !(name in globalThis)) {
      try {
        globalThis[name] = window[name];
      } catch {}
    }
  }
  for (const name of ["Element", "HTMLElement", "SVGElement", "Node", "DOMParser", "DocumentFragment", "Text"]) {
    globalThis[name] = window[name];
  }
  globalThis.navigator = window.navigator ?? { userAgent: "tabard" };
  // the screen a C4 diagram sizes itself by: the 1000 by 800 an HTML container is below
  globalThis.screen = window.screen = { width: 1000, height: 800, availWidth: 1000, availHeight: 800 };
  window.navigator ??= globalThis.navigator;
  globalThis.self = window;
  window.setTimeout = globalThis.setTimeout;
  window.clearTimeout = globalThis.clearTimeout = () => {};
  window.requestAnimationFrame = globalThis.requestAnimationFrame = () => 0; // never: a render loop would spin forever
  window.Math = Math;
  window.Date = Date;
  globalThis.structuredClone ??= (value) => JSON.parse(JSON.stringify(value));
  globalThis.queueMicrotask ??= (f) => Promise.resolve().then(f);
  window.queueMicrotask ??= globalThis.queueMicrotask;

  // --- fonts: what Python told us ---
  let FONTS = { default: "sans-serif", families: {}, size: 16 }; // families: name -> {ascent, descent} in ems
  const widths = new Map(); // "fonts key|[text, family, weight]" -> width at size 1
  let missed = new Map();
  let fonts = ""; // which font files the widths are of; none: estimates only, never asked of Python
  const weightOf = (value, parent = 400) => {
    if (value == null || value === "") return parent;
    const v = String(value).trim();
    if (v === "normal") return 400;
    if (v === "bold") return 700;
    if (v === "bolder") return Math.min(900, Math.max(700, parent + 300));
    if (v === "lighter") return Math.max(100, parent - 300);
    return Number(v) || parent;
  };
  const familyOf = (value) => {
    if (!value) return null;
    for (const raw of String(value).split(",")) {
      const name = raw.trim().replace(/^["']|["']$/g, "");
      if (FONTS.families[name]) return name;
    }
    return null;
  };

  // --- a small cascade for font and paint properties: Mermaid's own stylesheet, inline style, attributes ---
  const sheets = new Map(); // stylesheet text -> [[selector, [{prop: value}, {important prop: value}]], ...]
  // the corners too: usvg (tabard's PDF and PNG) reads rx and ry as attributes only, so a rendered rect gets them so;
  // and what shows a mark, for the words and boxes a drawing reports (`finish`)
  const PROPS = ["font-size", "font-family", "font-weight", "dominant-baseline", "text-anchor", "alignment-baseline", "rx", "ry",
    "fill", "stroke", "display", "visibility", "opacity", "fill-opacity", "stroke-width"];
  // a declaration list as [normal, important]: an important one outranks an inline style (CSS Cascade 4, 6.4); a
  // value Mermaid writes from an unset option ("undefined") is invalid, and dropped as a browser drops it
  const parseDecls = (text) => {
    const out = [{}, {}];
    for (const part of String(text || "").split(";")) {
      const at = part.indexOf(":");
      if (at < 0) continue;
      const key = part.slice(0, at).trim().toLowerCase();
      const value = part.slice(at + 1);
      const bare = value.replace(/!important/, "").trim();
      if (PROPS.includes(key) && !/^(undefined|null|NaN(px)?)?$/.test(bare)) out[/!important/.test(value) ? 1 : 0][key] = bare;
    }
    return out;
  };
  // a selector's specificity (Selectors 4, 17): ids, then classes and attributes, then types, as one number
  const specificity = (selector) => {
    const ids = (selector.match(/#[\w-]+/g) || []).length;
    const classes = (selector.match(/\.[\w-]+|\[[^\]]*\]/g) || []).length;
    const types = (selector.replace(/#[\w-]+|\.[\w-]+|\[[^\]]*\]/g, " ").match(/(^|[\s>+~])[a-zA-Z][\w-]*/g) || []).length;
    return ids * 1e6 + classes * 1e3 + types;
  };
  const rulesOf = (text) => {
    let rules = sheets.get(text);
    if (rules) return rules;
    rules = [];
    const flat = text.replace(/@keyframes[^{]*\{(?:[^{}]*\{[^{}]*\})*[^{}]*\}/g, "");
    for (const block of flat.split("}")) {
      const at = block.indexOf("{");
      if (at < 0) continue;
      const decls = parseDecls(block.slice(at + 1));
      if (!decls.some((each) => Object.keys(each).length)) continue;
      for (const selector of block.slice(0, at).split(",")) {
        const s = selector.trim();
        if (s && !s.startsWith("@") && !s.includes(":")) rules.push([s, decls]);
      }
    }
    // the cascade: the more specific rule wins, then the later one (a stable sort keeps their order)
    rules.sort((one, other) => specificity(one[0]) - specificity(other[0]));
    sheets.set(text, rules);
    return rules;
  };
  const sheetFor = (el) => {
    let svg = el;
    while (svg && svg.parentNode && !(svg.tagName && svg.tagName.toLowerCase() === "svg" && svg.querySelector?.("style")))
      svg = svg.parentNode;
    const style = svg?.querySelector?.("style");
    return style ? rulesOf(style.textContent || "") : [];
  };
  // the cascade of one element, cached while its class, id, style, font attributes and parent stay the same
  const ownCache = new WeakMap();
  const own = (el) => {
    const key = [el.getAttribute?.("class"), el.getAttribute?.("id"), el.getAttribute?.("style"), ...PROPS.map((p) => el.getAttribute?.(p))].join("|");
    const hit = ownCache.get(el);
    if (hit && hit.key === key && hit.parent === el.parentNode && hit.sheet === sheetFor(el)) return hit.value;
    const value = ownUncached(el);
    ownCache.set(el, { key, parent: el.parentNode, sheet: sheetFor(el), value });
    return value;
  };
  const ownUncached = (el) => {
    const found = {};
    const firm = {};
    for (const [selector, [normal, important]] of sheetFor(el)) {
      let hit = false;
      try {
        hit = el.matches(selector);
      } catch {}
      if (hit) {
        Object.assign(found, normal);
        Object.assign(firm, important);
      }
    }
    for (const p of PROPS) {
      const a = el.getAttribute?.(p);
      if (a != null && found[p] == null) found[p] = a;
    }
    const [inline, inlineImportant] = parseDecls(el.getAttribute?.("style"));
    return Object.assign(found, inline, firm, inlineImportant);
  };
  const font = (el) => {
    if (!el || !el.getAttribute) return { size: FONTS.size, family: FONTS.default, weight: 400 };
    const parent = font(el.parentNode);
    const o = own(el);
    let size = parent.size;
    const fs = o["font-size"];
    if (fs) {
      const n = parseFloat(fs);
      if (/rem$/.test(fs)) size = n * FONTS.size;
      else if (/em$/.test(fs)) size = n * parent.size;
      else if (/ex$/.test(fs)) size = n * 0.5 * parent.size; // CSS Values 4: an ex is 0.5em where x-height is unknown
      else if (/pt$/.test(fs)) size = (n * 4) / 3; // 72 points and 96 pixels make an inch
      else if (/%$/.test(fs)) size = (n / 100) * parent.size;
      else if (!Number.isNaN(n)) size = n;
    }
    const result = {
      size,
      family: familyOf(o["font-family"]) || parent.family,
      weight: weightOf(o["font-weight"], parent.weight),
      baseline: o["dominant-baseline"] || o["alignment-baseline"] || parent.baseline,
      anchor: o["text-anchor"] || parent.anchor,
    };
    return result;
  };
  const resetFonts = () => {
    // a new render changes the tree; cached fonts are per element, so clearing the map is enough
    for (const k of [...sheets.keys()]) sheets.delete(k);
  };

  // Mermaid lays out an entity of its source (`#lt;`, `#59;`) as a run of its own (`ﬂ°lt¶ß`) and decodes it only in
  // the SVG it returns (12.4.1's encodeEntities, decodeEntities): measured as the reader sees it
  const entity = document.createElement("div");
  const decoded = (text) =>
    text.includes("ﬂ")
      ? text
          .replace(/ﬂ\xB0\xB0/g, "&#")
          .replace(/ﬂ\xB0/g, "&")
          .replace(/\xB6\xDF/g, ";")
          .replace(/&#?\w+;/g, (named) => {
            entity.innerHTML = named;
            return entity.textContent;
          })
      : text;
  const measure = (raw, f) => {
    if (!raw) return 0;
    const text = decoded(raw);
    const shaped = [text, f.family, Math.round(f.weight)];
    const key = `${fonts}|${JSON.stringify(shaped)}`;
    const w = widths.get(key);
    if (w !== undefined) return w * f.size;
    if (fonts) missed.set(key, shaped);
    return 0.55 * text.length * f.size; // an estimate, for this pass only (or for a render without fonts)
  };

  // --- geometry ---
  const num = (v, size = FONTS.size) => {
    if (v == null || v === "") return 0;
    const s = String(v).trim();
    const n = parseFloat(s);
    if (Number.isNaN(n)) return 0;
    return /em$/.test(s) ? n * size : n;
  };
  const IDENTITY = [1, 0, 0, 1, 0, 0];
  const mul = (m, n) => [
    m[0] * n[0] + m[2] * n[1],
    m[1] * n[0] + m[3] * n[1],
    m[0] * n[2] + m[2] * n[3],
    m[1] * n[2] + m[3] * n[3],
    m[0] * n[4] + m[2] * n[5] + m[4],
    m[1] * n[4] + m[3] * n[5] + m[5],
  ];
  const transformOf = (el) => {
    const t = el.getAttribute?.("transform");
    if (!t) return IDENTITY;
    let m = IDENTITY;
    for (const [, op, args] of t.matchAll(/(\w+)\s*\(([^)]*)\)/g)) {
      const a = args.split(/[\s,]+/).filter(Boolean).map(Number);
      if (op === "translate") m = mul(m, [1, 0, 0, 1, a[0] || 0, a[1] || 0]);
      else if (op === "scale") m = mul(m, [a[0], 0, 0, a[1] ?? a[0], 0, 0]);
      else if (op === "matrix") m = mul(m, a);
      else if (op === "rotate") {
        const r = ((a[0] || 0) * Math.PI) / 180;
        const [cx, cy] = [a[1] || 0, a[2] || 0];
        m = mul(m, [1, 0, 0, 1, cx, cy]);
        m = mul(m, [Math.cos(r), Math.sin(r), -Math.sin(r), Math.cos(r), 0, 0]);
        m = mul(m, [1, 0, 0, 1, -cx, -cy]);
      }
    }
    return m;
  };
  const apply = (m, box) => {
    if (!box) return null;
    const pts = [
      [box.x, box.y],
      [box.x + box.width, box.y],
      [box.x, box.y + box.height],
      [box.x + box.width, box.y + box.height],
    ].map(([x, y]) => [m[0] * x + m[2] * y + m[4], m[1] * x + m[3] * y + m[5]]);
    const xs = pts.map((p) => p[0]);
    const ys = pts.map((p) => p[1]);
    const x = Math.min(...xs);
    const y = Math.min(...ys);
    return { x, y, width: Math.max(...xs) - x, height: Math.max(...ys) - y };
  };
  // whether an element shows: none of it or its ancestors set display none or opacity 0, nor sit in what is drawn only
  // by reference (defs, a marker, a symbol), and the nearest visibility set is not hidden
  const UNDRAWN = ["defs", "marker", "symbol", "clippath", "mask", "pattern", "lineargradient", "radialgradient"];
  const shown = (el) => {
    let visibility = null;
    for (let at = el; at?.tagName; at = at.parentNode) {
      const o = own(at);
      if (o.display === "none" || parseFloat(o.opacity) === 0 || UNDRAWN.includes(at.tagName.toLowerCase())) return false;
      visibility ??= o.visibility ?? null;
      if (at.tagName.toLowerCase() === "svg") break;
    }
    return visibility !== "hidden" && visibility !== "collapse";
  };
  // whether a mark paints anything: its fill (inherited, black where none is set) or its outline: its stroke
  // (inherited, none where none is set)
  const inherited = (el, prop) => {
    for (let at = el; at?.tagName; at = at.parentNode) if (own(at)[prop] != null) return own(at)[prop];
    return null;
  };
  const clear = (paint) => /^(none|transparent)$/i.test(paint) || /rgba\([^)]*,\s*0\)/.test(paint);
  const outlined = (el) => !clear(inherited(el, "stroke") ?? "none") && parseFloat(inherited(el, "stroke-width") ?? "1") > 0;
  const painted = (el) =>
    (!clear(inherited(el, "fill") ?? "black") && parseFloat(inherited(el, "fill-opacity") ?? "1") > 0) || outlined(el);
  // an element's box in its drawing's units: its own box through its and each ancestor's transform, up to the svg
  const inRoot = (el) => {
    let box = apply(transformOf(el), local(el));
    for (let up = el.parentNode; up?.tagName && up.tagName.toLowerCase() !== "svg"; up = up.parentNode)
      box = apply(transformOf(up), box);
    return box;
  };
  // an element's own box as its four corners in its drawing's units (a turned text stays a turned box): top left, top
  // right, bottom right, bottom left
  const toRoot = (el, points) => {
    let m = transformOf(el);
    for (let up = el.parentNode; up?.tagName && up.tagName.toLowerCase() !== "svg"; up = up.parentNode)
      m = mul(transformOf(up), m);
    return points.flatMap(([x, y]) => [m[0] * x + m[2] * y + m[4], m[1] * x + m[3] * y + m[5]]);
  };
  const corners = (el) => {
    const box = local(el) || { x: 0, y: 0, width: 0, height: 0 };
    return toRoot(el, [[box.x, box.y], [box.x + box.width, box.y], [box.x + box.width, box.y + box.height], [box.x, box.y + box.height]]);
  };
  // a dot (a circle or an ellipse) as the 16-sided outline round it, in its drawing's units
  const DOTS = /^(circle|ellipse)$/i;
  const dot = (el) => {
    const box = local(el);
    const [cx, cy, rx, ry] = [box.x + box.width / 2, box.y + box.height / 2, box.width / 2, box.height / 2];
    const r = 1 / Math.cos(Math.PI / 16); // the polygon round the dot, so it holds all of it
    return toRoot(el, Array.from({ length: 16 }, (_, k) => [cx + rx * r * Math.cos((k * Math.PI) / 8), cy + ry * r * Math.sin((k * Math.PI) / 8)]));
  };
  const union = (boxes) => {
    const real = boxes.filter(Boolean);
    if (!real.length) return null;
    const x = Math.min(...real.map((b) => b.x));
    const y = Math.min(...real.map((b) => b.y));
    const r = Math.max(...real.map((b) => b.x + b.width));
    const b = Math.max(...real.map((b) => b.y + b.height));
    return { x, y, width: r - x, height: b - y };
  };
  const fromPoints = (pts) => {
    if (!pts.length) return null;
    const xs = pts.map((p) => p[0]);
    const ys = pts.map((p) => p[1]);
    const x = Math.min(...xs);
    const y = Math.min(...ys);
    return { x, y, width: Math.max(...xs) - x, height: Math.max(...ys) - y };
  };

  // path data -> sampled points (curves at 8 steps), enough for bounds and lengths
  // an elliptical arc from (x1, y1) to (x2, y2) as points along it, every sixteenth of a turn or closer: its centre from
  // its end points (SVG 1.1, appendix F.6.5, "Conversion from endpoint to center parameterization"), then sampled
  const arcPoints = (x1, y1, rx, ry, phi, large, sweep, x2, y2) => {
    if (!rx || !ry || (x1 === x2 && y1 === y2)) return [[x2, y2]];
    const [cos, sin] = [Math.cos((phi * Math.PI) / 180), Math.sin((phi * Math.PI) / 180)];
    const [dx, dy] = [(x1 - x2) / 2, (y1 - y2) / 2];
    const [x1p, y1p] = [cos * dx + sin * dy, -sin * dx + cos * dy];
    let [ax, ay] = [Math.abs(rx), Math.abs(ry)];
    const grow = (x1p * x1p) / (ax * ax) + (y1p * y1p) / (ay * ay); // radii too small to reach: scaled up (F.6.6)
    if (grow > 1) [ax, ay] = [ax * Math.sqrt(grow), ay * Math.sqrt(grow)];
    const top = ax * ax * ay * ay - ax * ax * y1p * y1p - ay * ay * x1p * x1p;
    const bottom = ax * ax * y1p * y1p + ay * ay * x1p * x1p;
    const root = Math.sqrt(Math.max(0, top / bottom)) * (Number(large) === Number(sweep) ? -1 : 1);
    const [cxp, cyp] = [(root * ax * y1p) / ay, (-root * ay * x1p) / ax];
    const [cx, cy] = [cos * cxp - sin * cyp + (x1 + x2) / 2, sin * cxp + cos * cyp + (y1 + y2) / 2];
    const angle = (ux, uy, vx, vy) => Math.atan2(ux * vy - uy * vx, ux * vx + uy * vy);
    const start = angle(1, 0, (x1p - cxp) / ax, (y1p - cyp) / ay);
    let turn = angle((x1p - cxp) / ax, (y1p - cyp) / ay, (-x1p - cxp) / ax, (-y1p - cyp) / ay);
    if (!Number(sweep) && turn > 0) turn -= 2 * Math.PI;
    else if (Number(sweep) && turn < 0) turn += 2 * Math.PI;
    const steps = Math.max(2, Math.ceil(Math.abs(turn) / (Math.PI / 8)));
    return Array.from({ length: steps }, (_, k) => {
      const t = start + (turn * (k + 1)) / steps;
      const [px, py] = [ax * Math.cos(t), ay * Math.sin(t)];
      return [cx + cos * px - sin * py, cy + sin * px + cos * py];
    });
  };
  const pathPoints = (d) => {
    const tokens = String(d || "").match(/[a-zA-Z]|-?(?:\d+\.?\d*|\.\d+)(?:e[-+]?\d+)?/g) || [];
    const pts = [];
    let i = 0;
    let cmd = "";
    let x = 0;
    let y = 0;
    let sx = 0;
    let sy = 0;
    const next = () => Number(tokens[i++]);
    const curve = (p0, ps) => {
      for (let s = 1; s <= 8; s++) {
        const t = s / 8;
        const all = [p0, ...ps];
        while (all.length > 1) {
          for (let k = 0; k < all.length - 1; k++)
            all[k] = [all[k][0] + (all[k + 1][0] - all[k][0]) * t, all[k][1] + (all[k + 1][1] - all[k][1]) * t];
          all.pop();
        }
        pts.push(all[0]);
      }
    };
    while (i < tokens.length) {
      if (/[a-zA-Z]/.test(tokens[i])) cmd = tokens[i++];
      const rel = cmd === cmd.toLowerCase();
      const ox = rel ? x : 0;
      const oy = rel ? y : 0;
      switch (cmd.toUpperCase()) {
        case "M":
          x = ox + next();
          y = oy + next();
          sx = x;
          sy = y;
          pts.push([x, y]);
          cmd = rel ? "l" : "L";
          break;
        case "L":
          x = ox + next();
          y = oy + next();
          pts.push([x, y]);
          break;
        case "H":
          x = (rel ? x : 0) + next();
          pts.push([x, y]);
          break;
        case "V":
          y = (rel ? y : 0) + next();
          pts.push([x, y]);
          break;
        case "C": {
          const c = [
            [ox + next(), oy + next()],
            [ox + next(), oy + next()],
            [ox + next(), oy + next()],
          ];
          curve([x, y], c);
          [x, y] = c[2];
          break;
        }
        case "S":
        case "Q": {
          const c = [
            [ox + next(), oy + next()],
            [ox + next(), oy + next()],
          ];
          curve([x, y], c);
          [x, y] = c[1];
          break;
        }
        case "T":
          x = ox + next();
          y = oy + next();
          pts.push([x, y]);
          break;
        case "A": {
          const [rx, ry, phi, large, sweep] = [next(), next(), next(), next(), next()];
          const ex = ox + next();
          const ey = oy + next();
          pts.push(...arcPoints(x, y, rx, ry, phi, large, sweep, ex, ey));
          x = ex;
          y = ey;
          break;
        }
        case "Z":
          x = sx;
          y = sy;
          pts.push([x, y]);
          break;
        default:
          i++;
      }
    }
    return pts;
  };

  // text: each child tspan with x / y / dy starts a line; a line's width is the sum of its runs
  const textBox = (el) => {
    const f = font(el);
    const metrics = FONTS.families[f.family] || { ascent: 0.9, descent: 0.25 };
    const lines = [];
    let line = null;
    let x0 = num(el.getAttribute("x"), f.size);
    let y = num(el.getAttribute("y"), f.size) + num(el.getAttribute("dy"), f.size);
    const startLine = (node, nf) => {
      const xa = node.getAttribute("x");
      const ya = node.getAttribute("y");
      const dya = node.getAttribute("dy");
      if (xa != null || ya != null || dya != null || !line) {
        if (ya != null) y = num(ya, nf.size);
        if (dya != null) y += num(dya, nf.size);
        line = { x: xa != null ? num(xa, nf.size) : line ? line.x : x0, y, width: 0, size: nf.size, f: nf };
        lines.push(line);
      }
    };
    const walk = (node, inLine) => {
      for (const child of node.childNodes) {
        if (child.nodeType === 3) {
          if (!line) startLine(el, f);
          line.width += measure(child.textContent, font(node));
        } else if (child.nodeType === 1 && child.tagName.toLowerCase() === "tspan") {
          const cf = font(child);
          if (!inLine || child.getAttribute("x") != null || child.getAttribute("y") != null || child.getAttribute("dy") != null)
            startLine(child, cf);
          walk(child, true);
        }
      }
    };
    walk(el, false);
    if (!lines.length) return { x: x0, y, width: 0, height: 0 };
    const boxes = lines.map((l) => {
      const anchor = l.f.anchor || f.anchor;
      const left = anchor === "middle" ? l.x - l.width / 2 : anchor === "end" ? l.x - l.width : l.x;
      let base = l.y;
      const b = l.f.baseline || f.baseline;
      if (b === "middle" || b === "central") base += ((metrics.ascent - metrics.descent) / 2) * l.size;
      else if (b === "hanging" || b === "text-before-edge" || b === "before-edge") base += metrics.ascent * l.size;
      else if (b === "text-after-edge" || b === "after-edge" || b === "ideographic") base -= metrics.descent * l.size;
      return { x: left, y: base - metrics.ascent * l.size, width: l.width, height: (metrics.ascent + metrics.descent) * l.size };
    });
    return union(boxes);
  };

  const local = (el) => {
    const tag = (el.tagName || "").toLowerCase();
    const a = (n) => num(el.getAttribute(n));
    switch (tag) {
      case "text":
        return textBox(el);
      case "tspan":
        return textBox(el);
      case "rect":
      case "image":
      case "foreignobject":
        return { x: a("x"), y: a("y"), width: a("width"), height: a("height") };
      case "circle":
        return { x: a("cx") - a("r"), y: a("cy") - a("r"), width: 2 * a("r"), height: 2 * a("r") };
      case "ellipse":
        return { x: a("cx") - a("rx"), y: a("cy") - a("ry"), width: 2 * a("rx"), height: 2 * a("ry") };
      case "line":
        return fromPoints([
          [a("x1"), a("y1")],
          [a("x2"), a("y2")],
        ]);
      case "polygon":
      case "polyline": {
        const n = (el.getAttribute("points") || "").split(/[\s,]+/).filter(Boolean).map(Number);
        const pts = [];
        for (let k = 0; k + 1 < n.length; k += 2) pts.push([n[k], n[k + 1]]);
        return fromPoints(pts);
      }
      case "path":
        return fromPoints(pathPoints(el.getAttribute("d")));
      case "style":
      case "title":
      case "desc":
      case "defs":
      case "marker":
      case "clippath":
      case "mask":
      case "lineargradient":
      case "radialgradient":
      case "filter":
        return null;
      default: {
        // a group, svg, a, switch: its children in its space
        if (el.getAttribute?.("display") === "none") return null;
        const kids = [...(el.children || [])].map((child) => apply(transformOf(child), local(child)));
        let box = union(kids);
        if (tag === "svg" && el.parentNode?.closest?.("svg") && el.getAttribute("width") && el.getAttribute("viewBox")) {
          // a nested svg (an icon): its own place; the drawing's own svg, which a treemap gives a width, is its content
          box = { x: a("x"), y: a("y"), width: a("width"), height: a("height") };
        }
        return box;
      }
    }
  };
  const bbox = (el) => {
    // an SVGRect has x, y, width and height only: Mermaid tells it from a DOMRect by `bbox.left ?? 0`
    const box = local(el) || { x: 0, y: 0, width: 0, height: 0 };
    return { x: box.x, y: box.y, width: box.width, height: box.height };
  };

  const proto = window.SVGElement?.prototype ?? window.Element.prototype;
  proto.getBBox = function () {
    const box = bbox(this);
    // a text's height in whole units, up: Mermaid stacks a sequence's lines each a line's height below the last and
    // rounds where it sets them, which set a fractional line up to a unit into the one above it
    const tag = (this.tagName || "").toLowerCase();
    return tag === "text" ? { ...box, height: Math.ceil(box.height - 1e-9) } : box;
  };
  proto.getComputedTextLength = function () {
    let w = 0;
    const walk = (node) => {
      for (const c of node.childNodes) {
        if (c.nodeType === 3) w += measure(c.textContent, font(node));
        else if (c.nodeType === 1) walk(c);
      }
    };
    walk(this);
    return w;
  };
  proto.getSubStringLength = function (start, count) {
    return measure((this.textContent || "").substr(start, count), font(this));
  };
  proto.getTotalLength = function () {
    const pts = pathPoints(this.getAttribute("d"));
    let l = 0;
    for (let k = 1; k < pts.length; k++) l += Math.hypot(pts[k][0] - pts[k - 1][0], pts[k][1] - pts[k - 1][1]);
    return l;
  };
  proto.getPointAtLength = function (at) {
    const pts = pathPoints(this.getAttribute("d"));
    let l = 0;
    for (let k = 1; k < pts.length; k++) {
      const s = Math.hypot(pts[k][0] - pts[k - 1][0], pts[k][1] - pts[k - 1][1]);
      if (l + s >= at && s > 0) {
        const t = (at - l) / s;
        return { x: pts[k - 1][0] + (pts[k][0] - pts[k - 1][0]) * t, y: pts[k - 1][1] + (pts[k][1] - pts[k - 1][1]) * t };
      }
      l += s;
    }
    const last = pts[pts.length - 1] || [0, 0];
    return { x: last[0], y: last[1] };
  };
  const screen = function () {
    let m = transformOf(this);
    for (let p = this.parentNode; p && p.getAttribute; p = p.parentNode) m = mul(transformOf(p), m);
    const box = apply(m, local(this)) || { x: 0, y: 0, width: 0, height: 0 };
    return { ...box, top: box.y, left: box.x, right: box.x + box.width, bottom: box.y + box.height };
  };
  proto.getBoundingClientRect = screen;
  // an HTML container is a fixed 1000 by 800 box (cytoscape sizes its viewport from it)
  window.HTMLElement.prototype.getBoundingClientRect = () => ({ x: 0, y: 0, width: 1000, height: 800, top: 0, left: 0, right: 1000, bottom: 800 });
  for (const [name, value] of [["clientWidth", 1000], ["clientHeight", 800], ["offsetWidth", 1000], ["offsetHeight", 800]])
    Object.defineProperty(window.HTMLElement.prototype, name, { get: () => value, configurable: true });
  proto.getCTM = proto.getScreenCTM = function () {
    const m = transformOf(this);
    return { a: m[0], b: m[1], c: m[2], d: m[3], e: m[4], f: m[5] };
  };
  window.getComputedStyle = globalThis.getComputedStyle = (el) => {
    const f = font(el);
    const values = { "font-size": `${f.size}px`, "font-family": f.family, "font-weight": String(f.weight) };
    return new Proxy(values, {
      get(target, name) {
        if (name === "getPropertyValue") return (p) => target[p] ?? (/^(padding|margin|border.*width)/.test(p) ? "0px" : "");
        if (typeof name !== "string") return undefined;
        const css = name.replace(/[A-Z]/g, (c) => `-${c.toLowerCase()}`);
        return target[css] ?? (/^(padding|margin|border.*width)/.test(css) ? "0px" : ""); // no box model: no padding
      },
    });
  };

  // a 2D canvas that draws nothing: cytoscape (mindmap, architecture) makes one even when only its layout is used
  const canvas = new Proxy(
    {},
    {
      get(target, key) {
        if (key in target) return target[key];
        if (key === "measureText") return (text) => ({ width: measure(String(text), font(null)) });
        if (key === "getImageData" || key === "createImageData") return () => ({ data: new Uint8ClampedArray(4) });
        if (key === "canvas") return undefined;
        return () => {};
      },
      set(target, key, value) {
        target[key] = value;
        return true;
      },
    },
  );
  if (window.HTMLCanvasElement) window.HTMLCanvasElement.prototype.getContext = () => canvas;
  window.devicePixelRatio = 1;
  // CSS.supports, as far as a sequence's `box` asks it whether its first word is a colour (else it creates `Option`,
  // which linkedom lacks): a hex, a colour function, `transparent` or one of the named colours of CSS Color 4 (§6.1,
  // the 148 names) is one, any other word is the box's title
  const NAMED_COLORS = new Set([
    "aliceblue", "antiquewhite", "aqua", "aquamarine", "azure", "beige", "bisque", "black", "blanchedalmond", "blue",
    "blueviolet", "brown", "burlywood", "cadetblue", "chartreuse", "chocolate", "coral", "cornflowerblue",
    "cornsilk", "crimson", "cyan", "darkblue", "darkcyan", "darkgoldenrod", "darkgray", "darkgreen", "darkgrey",
    "darkkhaki", "darkmagenta", "darkolivegreen", "darkorange", "darkorchid", "darkred", "darksalmon",
    "darkseagreen", "darkslateblue", "darkslategray", "darkslategrey", "darkturquoise", "darkviolet", "deeppink",
    "deepskyblue", "dimgray", "dimgrey", "dodgerblue", "firebrick", "floralwhite", "forestgreen", "fuchsia",
    "gainsboro", "ghostwhite", "gold", "goldenrod", "gray", "green", "greenyellow", "grey", "honeydew", "hotpink",
    "indianred", "indigo", "ivory", "khaki", "lavender", "lavenderblush", "lawngreen", "lemonchiffon", "lightblue",
    "lightcoral", "lightcyan", "lightgoldenrodyellow", "lightgray", "lightgreen", "lightgrey", "lightpink",
    "lightsalmon", "lightseagreen", "lightskyblue", "lightslategray", "lightslategrey", "lightsteelblue",
    "lightyellow", "lime", "limegreen", "linen", "magenta", "maroon", "mediumaquamarine", "mediumblue",
    "mediumorchid", "mediumpurple", "mediumseagreen", "mediumslateblue", "mediumspringgreen", "mediumturquoise",
    "mediumvioletred", "midnightblue", "mintcream", "mistyrose", "moccasin", "navajowhite", "navy", "oldlace",
    "olive", "olivedrab", "orange", "orangered", "orchid", "palegoldenrod", "palegreen", "paleturquoise",
    "palevioletred", "papayawhip", "peachpuff", "peru", "pink", "plum", "powderblue", "purple", "rebeccapurple",
    "red", "rosybrown", "royalblue", "saddlebrown", "salmon", "sandybrown", "seagreen", "seashell", "sienna",
    "silver", "skyblue", "slateblue", "slategray", "slategrey", "snow", "springgreen", "steelblue", "tan", "teal",
    "thistle", "tomato", "turquoise", "violet", "wheat", "white", "whitesmoke", "yellow", "yellowgreen",
  ]);
  const isColor = (value) => {
    const word = String(value).trim().toLowerCase();
    return /^(#[0-9a-f]{3,8}|(rgb|hsl)a?\s*\(.*\))$/.test(word) || word === "transparent" || NAMED_COLORS.has(word);
  };
  window.CSS = { supports: (property, value) => property === "color" && isColor(value) };

  // --- words that read on their fill (WCAG 2.x contrast, Understanding SC 1.4.3) ---
  const rgbOf = (paint) => {
    const value = String(paint || "").trim().toLowerCase();
    if (value === "white") return [255, 255, 255, 1];
    if (value === "black") return [0, 0, 0, 1];
    const hex = value.match(/^#([0-9a-f]{3}|[0-9a-f]{6})$/);
    if (hex) {
      const h = hex[1].length === 3 ? [...hex[1]].map((c) => c + c).join("") : hex[1];
      return [0, 2, 4].map((at) => parseInt(h.slice(at, at + 2), 16)).concat(1);
    }
    const rgb = value.match(/^rgba?\(([^)]*)\)$/);
    if (rgb) {
      const [r, g, b, a = 1] = rgb[1].split(/[\s,/]+/).filter(Boolean).map(Number);
      return [r, g, b, a];
    }
    return null; // a gradient, hsl, currentColor: not judged
  };
  const luminance = ([r, g, b]) => {
    const [lr, lg, lb] = [r, g, b].map((v) => {
      const c = v / 255;
      return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
    });
    return 0.2126 * lr + 0.7152 * lg + 0.0722 * lb;
  };
  const ratio = (one, other) => {
    const [light, dark] = [luminance(one), luminance(other)].sort((p, q) => q - p);
    return (light + 0.05) / (dark + 0.05);
  };
  const LEGIBLE = 4.5; // WCAG 2.x AA for text under 18.66 px bold: the least a word on a fill may have
  // a mark's own outline in its drawing's units, as flat x, y pairs: a path's points (arcs sampled), a polygon's, a
  // dot's 16 sides, a rect's corners
  const shapeOf = (mark) => {
    const tag = mark.tagName.toLowerCase();
    if (tag === "path") return toRoot(mark, pathPoints(mark.getAttribute("d")));
    if (tag === "polygon") {
      const n = (mark.getAttribute("points") || "").split(/[\s,]+/).filter(Boolean).map(Number);
      return toRoot(mark, Array.from({ length: Math.floor(n.length / 2) }, (_, k) => [n[2 * k], n[2 * k + 1]]));
    }
    return DOTS.test(tag) ? dot(mark) : corners(mark);
  };
  // whether a point lies inside an outline (flat x, y pairs), by the even-odd rule
  const holds = (flat, x, y) => {
    let inside = false;
    for (let a = 0, b = flat.length - 2; a < flat.length; b = a, a += 2) {
      const [ax, ay, bx, by] = [flat[a], flat[a + 1], flat[b], flat[b + 1]];
      if (ay > y !== by > y && x < ((bx - ax) * (y - ay)) / (by - ay) + ax) inside = !inside;
    }
    return inside;
  };
  // Mermaid gives some kinds one colour for every label whatever its fill (a pie's, a journey's tasks, kanban's
  // sections): a word that would not read on what lies under it (the fills under its middle, each at its opacity,
  // over the drawing's ground) takes whichever of the brand's inks reads better there
  const legible = (root, { ground, inks }) => {
    const fills = [...root.querySelectorAll("rect, circle, ellipse, polygon, path")].filter((mark) => shown(mark));
    for (const text of root.querySelectorAll("text")) {
      if (!text.textContent.trim() || !shown(text)) continue;
      const box = inRoot(text);
      if (!box) continue;
      const [x, y] = [box.x + box.width / 2, box.y + box.height / 2];
      let under = rgbOf(ground).slice(0, 3);
      for (const mark of fills) {
        const at = inRoot(mark);
        if (!at || x < at.x || x > at.x + at.width || y < at.y || y > at.y + at.height) continue;
        if (!holds(shapeOf(mark), x, y)) continue; // inside its box, outside its shape: a pie's neighbouring slice
        const paint = rgbOf(inherited(mark, "fill") ?? "black");
        if (!paint) continue;
        let alpha = paint[3] * parseFloat(inherited(mark, "fill-opacity") ?? "1");
        for (let up = mark; up?.tagName && up !== root; up = up.parentNode) alpha *= parseFloat(own(up).opacity ?? "1");
        under = under.map((v, i) => paint[i] * alpha + v * (1 - alpha));
      }
      const runs = [...text.querySelectorAll("tspan")].filter((run) => run.textContent.trim());
      const ink = rgbOf(inherited(runs.length ? runs[0] : text, "fill") ?? "black");
      if (!ink || ratio(ink, under) >= LEGIBLE) continue;
      const best = inks.reduce((one, other) => (ratio(rgbOf(other), under) > ratio(rgbOf(one), under) ? other : one));
      for (const part of [text, ...runs]) part.setAttribute("style", `${part.getAttribute("style") || ""};fill:${best} !important`);
    }
  };

  // Only the colours the drawing paints stay in its markup, which the brand gives: Mermaid writes its defaults where its
  // style sheet then overrides them (an actor's fill and stroke attributes), rules for classes the drawing never uses (a
  // popup menu's shadow), and markers nothing points at. Each element's fill and stroke as the cascade resolves them
  // (all read before any is written: a rule may select by an attribute), then every rule no element matches and every
  // def nothing references, dropped.
  const PAINTS = ["fill", "stroke"];
  const branded = (root) => {
    const elements = [root, ...root.querySelectorAll("*")];
    const resolved = elements.map((el) => PAINTS.map((p) => own(el)[p]));
    elements.forEach((el, at) => {
      const [inline, important] = parseDecls(el.getAttribute("style"));
      PAINTS.forEach((p, k) => {
        const value = resolved[at][k];
        if (value == null) return;
        el.setAttribute(p, value);
        if (inline[p] == null && important[p] == null) return;
        // the inline style keeps one declaration of each paint: the one that won
        const rest = el.getAttribute("style").split(";").filter((part) => part.split(":")[0].trim().toLowerCase() !== p);
        el.setAttribute("style", [...rest, `${p}:${value}${important[p] != null ? " !important" : ""}`].join(";"));
      });
    });
    const used = (selector) => {
      const base = selector.replace(/::?[\w-]+(\([^)]*\))?/g, "").trim();
      if (!base || /[>+~]$/.test(base)) return true; // a selector of a state alone (`:root`): kept
      try {
        return root.matches(base) || root.querySelector(base) != null;
      } catch {
        return true; // a selector the DOM cannot read: kept
      }
    };
    for (const style of root.querySelectorAll("style")) {
      const text = style.textContent || "";
      const kept = [];
      let at = 0;
      while (at < text.length) {
        const open = text.indexOf("{", at);
        if (open < 0) break;
        // the rule's end: its braces balanced (an @-rule holds rules of its own)
        let depth = 0;
        let end = open;
        for (; end < text.length; end++) {
          if (text[end] === "{") depth++;
          else if (text[end] === "}" && --depth === 0) break;
        }
        const prelude = text.slice(at, open).trim();
        const body = text.slice(open, end + 1);
        if (prelude.startsWith("@")) kept.push(prelude + body);
        else {
          const selectors = prelude.split(",").filter((s) => used(s.trim()));
          // a selector the cascade reads has given its paint to the elements' attributes: the rule keeps the rest
          const read = selectors.filter((s) => !s.includes(":"));
          const unpainted = body.slice(1, -1).split(";").filter((d) => !PAINTS.includes(d.split(":")[0].trim().toLowerCase()));
          if (read.length && unpainted.join("").trim()) kept.push(`${read.join(",")}{${unpainted.join(";")}}`);
          const states = selectors.filter((s) => s.includes(":"));
          if (states.length) kept.push(states.join(",") + body);
        }
        at = end + 1;
      }
      style.textContent = kept.join("");
    }
    const DEFS = "marker, symbol, linearGradient, radialGradient, pattern, clipPath, mask, filter";
    for (const def of root.querySelectorAll(DEFS)) {
      const id = def.getAttribute("id");
      if (!id) continue;
      const others = root.toString().split(`id="${id}"`).join("");
      if (![")", '"', "'"].some((after) => others.includes(`#${id}${after}`))) def.remove();
    }
  };

  // What a drawing needs after Mermaid drew it: each word legible on its fill (`legible`, with `inks`: the ground and
  // the brand's two inks), each rect's corners as attributes (from the style sheet: usvg reads only attributes), the box
  // of each element `boxed` selects as `data-box` ("x y width height", as getBBox gives it: in the element's own units,
  // where a mark drawn inside it goes), and the smallest type size any text is set in.
  const finish = (svg, boxed, inks) => {
    const root = new window.DOMParser().parseFromString(svg, "image/svg+xml").documentElement;
    // a sequence participant's lines: Mermaid sets them a type size apart round their middle, closer than a line's
    // box (its font's ascent and descent); apart by that line, in whole units up, as its other lines (`getBBox`)
    for (const run of root.querySelectorAll("text.actor > tspan[dy]")) {
      const f = font(run);
      const metrics = FONTS.families[f.family];
      if (metrics) run.setAttribute("dy", String((num(run.getAttribute("dy")) / f.size) * Math.ceil((metrics.ascent + metrics.descent) * f.size - 1e-9)));
    }
    if (inks) legible(root, inks);
    // a sequence's message label on a patch of the ground, its own box, as a link's label is (`_css`): a lifeline it
    // crosses runs under its letters, not through them. One patch under all its lines (each a text, one after the
    // other), before the first.
    const label = "text.messageText";
    for (const first of inks ? root.querySelectorAll(label) : []) {
      if (first.previousElementSibling?.matches(label)) continue;
      const lines = [first];
      while (lines.at(-1).nextElementSibling?.matches(label)) lines.push(lines.at(-1).nextElementSibling);
      const boxes = lines.filter((line) => line.textContent.trim()).map(bbox);
      if (!boxes.length) continue;
      const [x, y] = [Math.min(...boxes.map((b) => b.x)), Math.min(...boxes.map((b) => b.y))];
      const width = Math.max(...boxes.map((b) => b.x + b.width)) - x;
      const height = Math.max(...boxes.map((b) => b.y + b.height)) - y;
      const patch = root.ownerDocument.createElementNS("http://www.w3.org/2000/svg", "rect");
      for (const [name, value] of Object.entries({ class: inks.patch, x, y, width, height, fill: inks.ground })) {
        patch.setAttribute(name, String(value));
      }
      first.parentNode.insertBefore(patch, first);
    }
    for (const rect of root.querySelectorAll("rect")) {
      const set = own(rect);
      for (const corner of ["rx", "ry"]) if (set[corner] != null) rect.setAttribute(corner, String(num(set[corner])));
    }
    if (inks) branded(root);
    if (boxed) {
      for (const element of root.querySelectorAll(boxed)) {
        const box = bbox(element);
        element.setAttribute("data-box", [box.x, box.y, box.width, box.height].map((v) => v.toFixed(2)).join(" "));
      }
    }
    let smallest = null; // of what holds letters itself: a tspan may set a size its text element does not
    for (const element of root.querySelectorAll("text, tspan")) {
      const letters = [...element.childNodes].some((child) => child.nodeType === 3 && child.textContent.trim());
      if (letters) smallest = Math.min(smallest ?? Infinity, font(element).size);
    }
    // what the drawing shows, in its units, for the overlaps a document reports: each text with letters (its words,
    // its box and its corners: a turned text is a turned box) and each mark with an edge to cross: an outlined rect or
    // polygon, a dot (a painted circle or ellipse); a band of colour without an outline has none
    const round = (values) => values.map((v) => Math.round(v * 100) / 100);
    const words = [...root.querySelectorAll("text")].filter((text) => text.textContent.trim() && shown(text))
      .map((text) => ({ text: text.textContent.replace(/\s+/g, " ").trim(), box: inRoot(text), corners: corners(text) }));
    const marks = [...root.querySelectorAll("rect, circle, ellipse, polygon")]
      .filter((mark) => shown(mark) && painted(mark) && (DOTS.test(mark.tagName) || outlined(mark)))
      .filter((mark) => (local(mark)?.width ?? 0) > 0 && (local(mark)?.height ?? 0) > 0)
      .map((mark) => round(DOTS.test(mark.tagName) ? dot(mark) : corners(mark)));
    // the drawing's box takes in all its words: Mermaid sizes some kinds' (a radar's) without their labels or legend
    const view = (root.getAttribute("viewBox") || "").trim().split(/[\s,]+/).map(Number);
    if (view.length === 4 && view.every(Number.isFinite)) {
      const all = union([{ x: view[0], y: view[1], width: view[2], height: view[3] }, ...words.map((word) => word.box)]);
      const grown = [all.x, all.y, all.width, all.height];
      if (grown.some((value, at) => Math.abs(value - view[at]) > 0.01)) root.setAttribute("viewBox", grown.map((v) => v.toFixed(2)).join(" "));
    }
    return { svg: root.toString(), smallest, words: words.map((word) => [word.text, round(word.corners)]), marks };
  };

  globalThis.tabardMermaid = {
    // Store the widths Python measured (`[[key, width at size 1], ...]`, each key as a render's `missed` gave it).
    know(measured) {
      for (const [key, width] of measured) widths.set(key, width);
    },
    // Register Iconify packs (`[{name, icons}]`), each replacing any of its name.
    icons(packs) {
      mermaid.registerIconPacks(packs);
    },
    // Draw `source` with `config` (Mermaid's, given whole every time: initialize starts from Mermaid's defaults) and
    // the widths known for the font files `key` names (`families`: each family's ascent and descent in ems; none: a
    // render on estimates). The SVG with what `finish` adds, Mermaid's kind of diagram, the texts the table lacked,
    // or Mermaid's error.
    async render(id, source, config, key, families, boxed) {
      fonts = key;
      FONTS = { default: config.fontFamily || "sans-serif", families, size: 16 };
      missed = new Map();
      seed = 1;
      resetFonts();
      document.body.innerHTML = "";
      let out;
      const { tabardInks: inks, ...mermaids } = config; // tabard's own: the inks words take (`finish`), not Mermaid's
      try {
        mermaid.initialize(mermaids);
        const { svg, diagramType } = await mermaid.render(id, source);
        out = { ...finish(svg, boxed, inks), kind: diagramType };
      } catch (e) {
        out = { error: String((e && (e.message || e.str)) || e) };
      }
      out.missed = [...missed.entries()];
      return JSON.stringify(out);
    },
  };
})();
