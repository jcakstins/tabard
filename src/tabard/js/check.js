"use strict";
// What `tabard check` measures of a saved page as a browser shows it (browser.py judges it). Every box is in CSS pixels
// on the page, left, top, right, bottom: scrolling moves none. It changes nothing itself but a host's theme (`show`,
// as the host's switch does); `open` and `press` click what a reader clicks, so the diagram's own script
// (diagram-live.js) does the rest.
window.tabardCheck = (() => {
  const onPage = (r) => [r.left + scrollX, r.top + scrollY, r.right + scrollX, r.bottom + scrollY];
  const box = (element) => onPage(element.getBoundingClientRect());
  // An <svg>'s place: inside another SVG (a slide) its client box is that of what it draws, so its place is its x, y,
  // width and height in its parent's units.
  const place = (svg) => {
    if (!svg.parentElement.closest("svg")) return box(svg);
    const [x, y, w, h] = ["x", "y", "width", "height"].map((side) => svg[side].baseVal.value);
    const m = svg.parentNode.getScreenCTM();
    const a = new DOMPoint(x, y).matrixTransform(m);
    const b = new DOMPoint(x + w, y + h).matrixTransform(m);
    return [a.x + scrollX, a.y + scrollY, b.x + scrollX, b.y + scrollY];
  };
  const shown = (element) => element.checkVisibility({ visibilityProperty: true, opacityProperty: true });
  const clipped = new Map(); // an element inside one cut to nothing (a text copy for screen readers): never seen
  const unseen = (element) => {
    if (!element) return false;
    if (!clipped.has(element)) {
      clipped.set(element, getComputedStyle(element).clipPath !== "none" || unseen(element.parentElement));
    }
    return clipped.get(element);
  };
  // The part of the page an element's content shows in: its ancestors that cut what runs over them (a scrolling
  // table, an <svg>) cut it, and text never shows past the block that holds it (a line's font box may: its leading).
  const ALL = [-Infinity, -Infinity, Infinity, Infinity];
  const meet = (a, b) => [Math.max(a[0], b[0]), Math.max(a[1], b[1]), Math.min(a[2], b[2]), Math.min(a[3], b[3])];
  const limits = new Map();
  const limit = (element) => {
    if (!element) return ALL;
    if (!limits.has(element)) {
      const style = getComputedStyle(element);
      const svg = element instanceof SVGSVGElement;
      const cuts = svg || style.overflowX !== "visible" || style.overflowY !== "visible";
      limits.set(element, cuts ? meet(limit(element.parentElement), svg ? place(element) : box(element)) : limit(element.parentElement));
    }
    return limits.get(element);
  };
  const block = (element) => {
    let holder = element;
    while (holder.parentElement && ["inline", "contents"].includes(getComputedStyle(holder).display)) {
      holder = holder.parentElement;
    }
    return box(holder);
  };
  const words = (element) => element.textContent.replace(/\s+/g, " ").trim();
  const short = (text) => (text.length > 40 ? `${text.slice(0, 39)}…` : text);
  const KINDS = { H1: "heading", H2: "heading", H3: "heading", H4: "heading", H5: "heading", H6: "heading",
    P: "paragraph", LI: "list item", TD: "table cell", TH: "table cell", FIGCAPTION: "caption", BUTTON: "button" };
  const kind = (element) => {
    const block = element.closest(Object.keys(KINDS).join(", "));
    return block ? `${KINDS[block.tagName]} '${short(words(block))}'` : `text '${short(words(element))}'`;
  };

  // The colour modes the page offers its reader: both with a switch; the one its root names; in a host's page, those
  // its fragments draw (light where it holds none).
  const modes = () => {
    if (document.querySelector('[data-action="mode"]')) return ["light", "dark"];
    if (document.documentElement.dataset.mode) return [document.documentElement.dataset.mode];
    const drawn = new Set([...document.querySelectorAll(".tabard-embed > [data-mode]")].map((d) => d.dataset.mode));
    return drawn.size ? ["light", "dark"].filter((mode) => drawn.has(mode)) : ["light"];
  };
  // The dark mode of a fragment that follows its host's theme (`embed(theme=)`): its selector put on the page's root,
  // as the host's own switch does, so the host's dark rules apply too (the page itself follows the reader's system,
  // which browser.py sets).
  const THEMED = /^:is\((.+)\) \.tabard-embed \[data-mode="dark"\]$/;
  const show = (mode) => {
    if (mode !== "dark") return;
    const root = document.documentElement;
    for (const style of document.querySelectorAll(".tabard-embed > style")) {
      for (const rule of style.sheet.cssRules) {
        const theme = rule.selectorText?.match(THEMED)?.[1] ?? "";
        for (const [, name, value, word] of theme.matchAll(/\[([\w-]+)(?:=["']?([^"'\]]*)["']?)?\]|\.([\w-]+)/g)) {
          if (word) root.classList.add(word);
          else root.setAttribute(name, value ?? "");
        }
      }
    }
  };

  // The diagrams the reader sees, and the bands the diagram's script set beside each (breadcrumb, toolbar, note).
  const diagrams = () => [...document.querySelectorAll('svg[data-live="diagram"]')].filter(shown);
  const bands = (svg) => [...svg.parentNode.children].filter((e) => e !== svg && e.dataset?.live);
  const level = (svg) => svg.querySelector("g[data-level]:not([display])");
  const caption = (svg) => svg.closest("figure")?.querySelector("figcaption") ?? null;
  const named = (svg, index) => svg.getAttribute("aria-label") ?? `diagram ${index + 1}`;
  const levels = (svg) => [...svg.querySelectorAll("g[data-level]")].map((g) => [g.dataset.level, g.dataset.title]);

  // A level as shown: its nodes (each named by its first line) and their text, its links' labels and their text. A
  // node of tabard's own is its outline and its text; one Mermaid drew (inside the level's [data-mermaid] group) is
  // what it draws, without the badge an HTML page adds, its text inside by Mermaid's measure (tested where drawn).
  const outline = (g) => {
    const parts = [...g.children].filter((part) => !part.classList.contains("opens")).map(box);
    return [Math.min(...parts.map((b) => b[0])), Math.min(...parts.map((b) => b[1])),
      Math.max(...parts.map((b) => b[2])), Math.max(...parts.map((b) => b[3]))];
  };
  // What a level shows of `selector`: none of a scene not shown (each hidden by its display attribute).
  const showing = (svg, selector) => [...level(svg).querySelectorAll(selector)].filter((e) => !e.closest('[display="none"]'));
  const shapes = (svg) => {
    const shownLevel = level(svg);
    const nodes = showing(svg, "[data-node]").map((g) => {
      const drawn = g.closest("[data-mermaid]");
      return {
        name: g.querySelector("text")?.textContent.trim() ?? "",
        box: drawn ? outline(g) : box(g.querySelector(":scope > rect")),
        texts: drawn ? [] : [...g.querySelectorAll(":scope > text")].map(box),
      };
    });
    const labels = [
      ...showing(svg, ".link").filter((g) => g.querySelector(":scope > rect"))
        .map((g) => ({ name: words(g), box: box(g.querySelector(":scope > rect")) })),
      ...showing(svg, "[data-mermaid] .edgeLabel").filter((g) => words(g))
        .map((g) => ({ name: words(g), box: box(g) })),
    ];
    return { nodes, labels };
  };

  // What each Mermaid drawing of a level shows, for the one overlap rule (`problems.meeting`), as the shim reports it
  // where a document is drawn (`finish` in mermaid-render.js): each text with letters, as its outline on the page (its
  // box's corners, turned with it), and each mark with an edge to cross: an outlined box or polygon, a dot (16 sides
  // round it); not the badge an HTML page adds to a node that opens a level.
  const onScreen = (element, points) => {
    const m = element.getScreenCTM();
    return points.map(([x, y]) => {
      const p = new DOMPoint(x, y).matrixTransform(m);
      return [p.x + scrollX, p.y + scrollY];
    });
  };
  const DOTS = /^(circle|ellipse)$/i;
  const outlineOf = (element) => {
    const b = element.getBBox();
    if (!DOTS.test(element.tagName)) {
      return onScreen(element, [[b.x, b.y], [b.x + b.width, b.y], [b.x + b.width, b.y + b.height], [b.x, b.y + b.height]]);
    }
    const [cx, cy, rx, ry, r] = [b.x + b.width / 2, b.y + b.height / 2, b.width / 2, b.height / 2, 1 / Math.cos(Math.PI / 16)];
    const round = Array.from({ length: 16 }, (_, k) => [cx + rx * r * Math.cos((k * Math.PI) / 8), cy + ry * r * Math.sin((k * Math.PI) / 8)]);
    return onScreen(element, round);
  };
  const paints = (paint) => Boolean(paint) && paint !== "none" && !/rgba\([^)]*,\s*0\)$/.test(paint);
  const edged = (mark) => {
    const style = getComputedStyle(mark);
    const stroked = paints(style.stroke) && parseFloat(style.strokeWidth) > 0;
    const filled = paints(style.fill) && parseFloat(style.fillOpacity) > 0;
    const b = mark.getBBox();
    return b.width > 0 && b.height > 0 && (DOTS.test(mark.tagName) ? filled || stroked : stroked);
  };
  const drawn = (svg) => [...level(svg).querySelectorAll("[data-mermaid]")].map((group) => ({
    words: [...group.querySelectorAll("text")].filter((text) => words(text) && shown(text) && !text.closest(".opens"))
      .map((text) => ({ name: short(words(text)), outline: outlineOf(text) })),
    marks: [...group.querySelectorAll("rect, circle, ellipse, polygon")]
      .filter((mark) => shown(mark) && !mark.closest(".opens") && edged(mark)).map(outlineOf),
  }));

  // A line drawn through a text's letters: each stroked, unfilled line of the level shown (a link, a branch, a
  // lifeline; not a band as wide as the letters), followed a CSS pixel at a time, and where it runs inside a text's letters (its box less `LETTERS` of
  // its height at top and bottom, in the text's own units, so a turned text is turned too) and nothing opaque painted
  // after it covers it there (the patch under a label), it shows through the text. Each as the text, how far the line
  // runs through it and the line's width, in CSS pixels (browser.py judges how far is too far).
  const LETTERS = 0.2; // the room for ascenders over a text's capitals and for descenders under its baseline
  const alpha = (element) => {
    let share = 1;
    for (let up = element; up && up instanceof SVGElement; up = up.parentNode) share *= parseFloat(getComputedStyle(up).opacity);
    return share;
  };
  const opaque = (element) => {
    const style = getComputedStyle(element);
    return paints(style.fill) && !/rgba\(/.test(style.fill) && parseFloat(style.fillOpacity) === 1 && alpha(element) === 1;
  };
  const inverse = (element) => element.getScreenCTM().inverse();
  const local = (point, m) => new DOMPoint(point.x, point.y).matrixTransform(m);
  const crossings = (svg) => {
    const geometry = "path, line, polyline, rect, polygon, circle, ellipse";
    const parts = showing(svg, geometry).filter((e) => shown(e) && !e.closest(".opens") && !e.closest("defs, marker"));
    const lines = parts.filter((e) => {
      const style = getComputedStyle(e);
      // a <line> has no inside: a fill its style sheet gives it (Mermaid's lifelines) paints nothing
      const filled = e.tagName !== "line" && paints(style.fill);
      return paints(style.stroke) && parseFloat(style.strokeWidth) > 0 && !filled && alpha(e) > 0;
    });
    const covers = parts.filter(opaque).map((e) => ({ element: e, m: inverse(e), box: e.getBoundingClientRect() }));
    const texts = showing(svg, "text").filter((t) => words(t) && shown(t) && !t.closest(".opens")).map((t) => {
      const b = t.getBBox();
      const inner = [b.x, b.y + LETTERS * b.height, b.x + b.width, b.y + (1 - LETTERS) * b.height];
      const s = t.getScreenCTM();
      const letters = (inner[3] - inner[1]) * Math.hypot(s.a, s.b); // the letters' band, in CSS pixels
      return { name: short(words(t)), m: inverse(t), inner, letters, box: t.getBoundingClientRect() };
    }).filter((t) => t.inner[2] > t.inner[0]);
    const inside = (r, x, y) => x >= r.left && x <= r.right && y >= r.top && y <= r.bottom;
    const found = [];
    for (const line of lines) {
      const length = line.getTotalLength();
      const m = line.getScreenCTM();
      const steps = Math.ceil(length * Math.hypot(m.a, m.b)); // a CSS pixel at a time
      const points = Array.from({ length: steps + 1 }, (_, k) => line.getPointAtLength((length * k) / steps).matrixTransform(m));
      const later = covers.filter((c) => line.compareDocumentPosition(c.element) & Node.DOCUMENT_POSITION_FOLLOWING);
      const width = parseFloat(getComputedStyle(line).strokeWidth) * Math.hypot(m.a, m.b);
      for (const text of texts) {
        // a stroke as wide as the letters is a band (a sankey's flow), not a line: a text sits on it as on a fill
        if (width >= text.letters) continue;
        let run = 0;
        for (const p of points) {
          if (!inside(text.box, p.x, p.y)) continue;
          const q = local(p, text.m);
          const [left, top, right, bottom] = text.inner;
          if (q.x < left || q.x > right || q.y < top || q.y > bottom) continue;
          const hidden = later.some((c) => inside(c.box, p.x, p.y) && c.element.isPointInFill(local(p, c.m)));
          if (!hidden) run += 1;
        }
        if (run > 0) found.push({ name: text.name, run, width });
      }
    }
    return found;
  };

  // Everything `browser.py` judges of one diagram at one moment.
  const measure = (svg) => {
    const drawing = place(svg);
    const { nodes, labels } = shapes(svg);
    const cut = (b) => [Math.max(b[0], drawing[0]), Math.max(b[1], drawing[1]), Math.min(b[2], drawing[2]),
      Math.min(b[3], drawing[3])];
    const seen = [
      ...nodes.flatMap((n) => [n.box, ...n.texts].map((b) => ({ name: `node '${n.name}'`, box: b }))),
      ...labels.map((l) => ({ name: `label '${l.name}'`, box: l.box })),
    ].map((s) => ({ name: s.name, box: cut(s.box) })).filter(({ box: b }) => b[2] > b[0] && b[3] > b[1]);
    const parts = Object.fromEntries(bands(svg).map((band) => [band.dataset.live, {
      box: place(band),
      lines: [...band.querySelectorAll("[data-at]:not([display]) :is(text, span)")].map(box),
    }]));
    const toolbar = bands(svg).find((band) => band.dataset.live === "toolbar");
    const buttons = toolbar ? [...toolbar.querySelectorAll("[data-control]")].map((b) => ({
      name: b.getAttribute("aria-label") ?? b.dataset.control,
      box: box(b),
    })) : [];
    const tip = document.getElementById("tabard-diagram-tooltip");
    const menu = [...document.querySelectorAll(".tabard-diagram-menu")].find((m) => m.style.display !== "none");
    const root = document.documentElement;
    return {
      drawing,
      caption: caption(svg) && box(caption(svg)),
      bands: parts,
      buttons,
      download: toolbar?.querySelector('[data-control="export"]') ? box(toolbar.querySelector('[data-control="export"]')) : null,
      nodes,
      labels,
      mermaid: drawn(svg),
      crossings: crossings(svg),
      seen,
      tooltip: tip && tip.style.display !== "none" ? box(tip) : null,
      menu: menu ? box(menu) : null,
      window: [scrollX, scrollY, scrollX + root.clientWidth, scrollY + innerHeight],
      scrolls: root.scrollHeight > innerHeight + 1,
    };
  };

  // The page around a diagram (none: the whole page): each line of visible text, by what holds it; a slide's text
  // (Typst's glyph runs) and pictures; other drawings, pictures and live diagrams with their bands.
  const content = (svg) => {
    clipped.clear(); // what the page shows now: a deck has turned its slide since
    limits.clear();
    const mine = svg ? [svg, ...bands(svg), caption(svg)].filter(Boolean) : [];
    const skip = (element) =>
      mine.some((part) => part.contains(element)) ||
      element.closest("#tabard-diagram-tooltip, .tabard-diagram-menu, .tabard-diagram-hint") ||
      unseen(element) ||
      !shown(element);
    const found = [];
    const add = (name, element, seen) => {
      const cut = meet(seen, limit(element.parentElement));
      if (cut[2] > cut[0] && cut[3] > cut[1]) found.push({ name, box: cut });
    };
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    for (let node = walker.nextNode(); node; node = walker.nextNode()) {
      const element = node.parentElement;
      if (!node.textContent.trim() || !element || element.closest("script, style") || skip(element)) continue;
      if (element.closest("svg")) {
        add(`text '${short(words(element))}'`, element, box(element));
        continue;
      }
      const range = document.createRange();
      range.selectNodeContents(node);
      const holder = block(element);
      for (const r of range.getClientRects()) if (r.width && r.height) add(kind(element), element, meet(onPage(r), holder));
    }
    const slide = document.querySelector(".slide.current");
    if (slide) {
      for (const run of slide.querySelectorAll(".layer g:has(> use)")) {
        if (!skip(run)) add("the slide's text", run, box(run));
      }
    }
    for (const picture of document.querySelectorAll("img, image")) {
      if (!skip(picture)) add(`picture '${short(picture.getAttribute("alt") ?? "")}'`, picture, box(picture));
    }
    for (const other of document.querySelectorAll("svg[data-live]")) {
      if (!skip(other)) add(`figure '${short(other.getAttribute("aria-label") ?? other.dataset.live)}'`, other, place(other));
    }
    for (const drawing of document.querySelectorAll("svg:not([data-live]):not(.layer)")) {
      if (!drawing.parentElement.closest("svg") && !skip(drawing)) add("figure", drawing, box(drawing));
    }
    return found;
  };

  // A reader's clicks: on the node that opens `index` (on top: the way back to it), on a toolbar button.
  // A click as a reader makes it: pressed, let go, clicked (a drag before it ended when the pointer was pressed again).
  const click = (element) => {
    if (!element) return;
    for (const type of ["pointerdown", "pointerup"]) {
      element.dispatchEvent(new PointerEvent(type, { bubbles: true, cancelable: true, button: 0, isPrimary: true }));
    }
    element.dispatchEvent(new MouseEvent("click", { bubbles: true, cancelable: true }));
  };
  const open = (svg, index) => {
    if (index !== "0") return click(svg.querySelector(`[data-opens="${index}"]`));
    return click(bands(svg).flatMap((band) => [...band.querySelectorAll('.crumb[data-back="0"]')])[0]);
  };
  const press = (svg, name) => {
    const button = bands(svg).flatMap((band) => [...band.querySelectorAll(`[data-control="${name}"]`)])[0];
    button?.scrollIntoView({ block: "center" }); // a reader presses a button they see
    return click(button);
  };
  // The middle of the drawing in the window, brought into it: where a drag starts.
  const middle = (svg) => {
    svg.scrollIntoView({ block: "center" });
    const [left, top, right, bottom] = place(svg);
    return [(left + right) / 2 - scrollX, (top + bottom) / 2 - scrollY];
  };
  // The shown level's elements with a tooltip: each brought into the window, where the pointer goes and its box.
  const tipped = (svg) => showing(svg, "[data-tooltip]").length;
  const aim = (svg, index) => {
    const element = showing(svg, "[data-tooltip]")[index];
    const target = element.querySelector(":scope > rect") ?? element.querySelector("path") ?? element;
    target.scrollIntoView({ block: "center" });
    const r = target.getBoundingClientRect();
    return { name: words(element.classList.contains("node") ? element.querySelector("text") : element) || "a link",
      x: r.left + r.width / 2, y: r.top + r.height / 2, box: onPage(r) };
  };
  // The frame's parts by name: the drawing, each band, the caption.
  const frame = (svg) => {
    const boxes = { drawing: place(svg) };
    for (const band of bands(svg)) boxes[band.dataset.live] = place(band);
    if (caption(svg)) boxes.caption = box(caption(svg));
    return boxes;
  };
  // The animations running now, by name.
  const moving = () =>
    document.getAnimations().filter((a) => a.playState === "running").map((a) => a.animationName ?? "a script's");

  // What axe-core (put in the page by browser.py) finds of the given `impacts`: in a diagram's drawing and bands with
  // the tooltip and the menu (`svg`), or in the rest of the page (none). Each as its rule, impact, the element in
  // words (a node by its first line, else its tag and its name or text: no place, which moves) and why.
  const called = (element) => {
    const node = element.closest("[data-node]");
    if (node) return `node '${short(words(node.querySelector("text") ?? node))}'`;
    const shownText = element.innerText ?? element.textContent; // as laid out, where it is HTML: a table's cells apart
    const name = element.getAttribute("aria-label") ?? shownText.replace(/\s+/g, " ").trim();
    return name ? `${element.localName} '${short(name)}'` : element.localName;
  };
  const audit = async (svg, impacts) => {
    const tip = document.getElementById("tabard-diagram-tooltip");
    const overlays = [tip, ...document.querySelectorAll(".tabard-diagram-menu, .tabard-diagram-hint")];
    const own = (drawing) => [drawing, ...bands(drawing)];
    const parts = svg ? [...own(svg), ...overlays] : [...diagrams().flatMap(own), ...overlays];
    const context = svg ? { include: parts.filter(Boolean) } : { exclude: parts.filter(Boolean) };
    const { violations, incomplete } = await axe.run(context, {
      resultTypes: ["violations", "incomplete"], elementRef: true,
    });
    const found = (rule, n, impact) => [
      rule.id, impact, called(n.element), [...n.any, ...n.all, ...n.none].map((c) => c.message).join("; "),
    ];
    // Axe files text of exactly its ground's colour (a 1:1 ratio) as incomplete, not as a violation: the one
    // incomplete result of a rule that can be decided here, and as unreadable as text gets. The others (a background
    // image or gradient, a part covered, an overlay) axe could not measure: nothing to decide.
    const equal = incomplete.filter((rule) => rule.id === "color-contrast").flatMap((rule) => rule.nodes
      .filter((n) => n.any.some((c) => c.data?.messageKey === "equalRatio"))
      .map((n) => found(rule, n, "serious")));
    return [
      ...violations.flatMap((rule) => rule.nodes.filter((n) => impacts.includes(n.impact))
        .map((n) => found(rule, n, n.impact))),
      ...equal.filter((f) => impacts.includes(f[1])),
    ];
  };
  // How many scenes the level shown is told in: none, 0.
  const told = (svg) => Number(level(svg).dataset.told ?? 0);
  return {
    place, frame, modes, show, diagrams, named, levels, measure, content, open, press, middle, tipped, aim, moving, audit,
    told,
  };
})();
