"use strict";
// Live diagrams. tabard draws each diagram as SVG (an <svg data-live="diagram">) holding every level its nodes open,
// each a <g data-level> with the view box it is shown in (data-view) and the scale it is drawn at (data-scale), all but
// the first hidden. Python draws everything; this script only shows, hides and moves what is there.
// Every diagram is a frame of fixed bands, each its own element that the drawing never reaches: the breadcrumb on
// top (.breadcrumb: the way back, when nodes open levels), the drawing (the only part that zooms, pans and opens
// levels; clipped to its box), the toolbar under it (.toolbar: zoom in, zoom out, fit), the note under that (.note: the
// level's own words, when a level has some). The caption is the document's, under the frame. Each band's height, and the drawing's, is set once and never changes with the level or the zoom: on
// a page the bands sit in the flow, the breadcrumb and the note as the page's text at a caption's size; where the place
// is fixed (a slide) they are cut from it as SVG, the drawing in the middle.
// - a node or a link with data-tooltip shows that text in a box by it, while pointed at or focused (Escape hides it);
// - a node with data-opens opens that level in its place (a click, or Enter on it), its breadcrumb above (.crumb: back);
// - a level starts whole, on a page at the top of the drawing, on a slide in its middle (an overview first; a page's
//   `data-view="readable"` starts it zoomed in to readable text instead), zooms (its buttons, Ctrl or Cmd with the
//   wheel, a pinch, + - 0) from that view in to `look.zoom` times it, or its natural size when larger, and pans when
//   zoomed in (a drag, one finger, the arrow keys); its fit button or a double click shows it whole again. A plain
//   wheel zooms on a slide; on a page it
//   always scrolls the page (a trackpad's two fingers), and the first time it shows a hint by its toolbar that says
//   how to zoom, as it does once a page's drawing whose text reads too small whole comes into view. On a page the
//   drawing's band has a ground and an edge of its own on screen (look.liveGround, look.liveEdge). The toolbar and the
//   hint never print.
// - a level told in scenes (data-told: how many; each part a scene brings carries data-scenes, the scenes it shows in,
//   and a hidden halo, data-halo, before it) opens at its first scene, the view fitted to the whole; the player at the
//   toolbar's left plays them (each for look.scene ms, stopping on the last), pauses, stops (back to scene 1) and steps
//   to the previous and the next scene (disabled while playing); the note band shows the scene's note, a polite live
//   region says "Scene 3 of 7: <note>" after a step, a stop or a pause. A download and print show the level whole.
// Keys and focus only where assistive technology sees the drawing: in a slideshow the slide's text copy speaks for it,
// and a click arms a drawing told in scenes, so Space, Home and the arrows go to its player until Escape, a click
// outside it or another slide.
// With reduced motion set, a level appears without moving; a scene never moves.
// The script may run more than once on a page (another site's page holding several embedded diagrams, each with its
// copy): each run brings to life only the diagrams no run has yet (data-ready), and the rules and the tooltip are the
// page's once. The rules are a constructed stylesheet, not a <style> element, so a page's Content Security Policy
// needs no source for them.
(() => {
  const diagrams = [...document.querySelectorAll('svg[data-live="diagram"]:not([data-ready])')];
  if (!diagrams.length) return;
  diagrams.forEach((svg) => (svg.dataset.ready = ""));
  const still = matchMedia("(prefers-reduced-motion: reduce)");
  let tip = document.getElementById("tabard-diagram-tooltip");
  if (!tip) {
    const ring = new CSSStyleSheet();
    ring.replaceSync(
      // the keyboard's focus only (`:focus-visible`, never a click): the drawing takes a soft tint and rounded corners
      // (the kit's), its nodes and buttons a thin ring in the kit's focus colour, so no outline is drawn at all
      "svg[data-live].tabard-armed { background: var(--tabard-focus-ground); border-radius: var(--tabard-focus-radius); }" +
        "svg[data-live][tabindex]:focus-visible { outline: none; background: var(--tabard-focus-ground);" +
        " border-radius: var(--tabard-focus-radius); box-shadow: 0 0 0 var(--tabard-focus-rule) var(--tabard-focus); }" +
        " svg[data-live][tabindex]:focus, [data-live] g[tabindex]:focus, [data-live] g[data-control]:focus { outline: none; }" +
        " [data-live] g[tabindex]:focus-visible > rect:first-child, [data-live] g[data-control]:focus-visible > rect:first-child" +
        " { stroke: var(--tabard-focus); }" +
        " @media print { [data-live=\"toolbar\"], .tabard-diagram-menu, .tabard-diagram-hint, .tabard-diagram-ring" +
        " { display: none !important; } }" +
        // a page's drawing band, on screen: its ground (a link label's patch on it too) and its edge
        " @media screen { svg.tabard-tinted { background: var(--tabard-ground); }" +
        " svg.tabard-tinted rect.ground { fill: var(--tabard-ground); }" +
        " svg.tabard-edged { box-shadow: 0 0 0 var(--tabard-rule) var(--tabard-edge); } }" +
        // a page's band of text: every level's part in one cell, so the band is as tall as the tallest, never moves
        " div[data-live] { display: grid; } div[data-live] > [data-at] { grid-area: 1 / 1; }" +
        ' div[data-live] > [display="none"] { visibility: hidden; }',
    );
    document.adoptedStyleSheets = [...document.adoptedStyleSheets, ring];
    // The tooltip: text only, never markup; in the brand's look (data-look), at the size the drawing is shown at.
    tip = document.createElement("div");
    tip.id = "tabard-diagram-tooltip";
    tip.setAttribute("role", "tooltip");
    tip.style.cssText = "position: fixed; display: none; z-index: 10; white-space: pre-line; max-width: 40ch;";
    document.body.append(tip);
  }
  let shown = null; // the node or link whose text the tooltip holds
  const hide = () => {
    tip.style.display = "none";
    shown?.removeAttribute("aria-describedby");
    shown = null;
  };
  tip.addEventListener("pointerleave", (event) => {
    if (!shown?.contains(event.relatedTarget)) hide();
  });
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && shown) hide();
  });

  const text = (element) => {
    const lines = [...element.querySelectorAll("text")]; // none in a page's band of text (`prose`): its own words
    return lines.length ? lines.map((line) => line.textContent).join(", ") : element.textContent;
  };

  // A band of a page's diagram as the page's own text (`name`: breadcrumb or note), from the group Python drew: each
  // level's part (data-at, hidden by its display attribute, as in the SVG) a line of spans in their colours, a crumb
  // still a crumb; set and wrapped by the page (web.css: a caption's size), never scaled with the drawing.
  const prose = (group, name) => {
    const element = document.createElement("div");
    element.dataset.live = name;
    for (const step of group.querySelectorAll(":scope > [data-at]")) {
      const part = document.createElement("div");
      part.dataset.at = step.dataset.at;
      if (step.dataset.scene) part.dataset.scene = step.dataset.scene; // a scene's note
      part.setAttribute("display", "none");
      for (const piece of step.children) {
        const line = piece.matches("text") ? piece : piece.querySelector("text");
        const span = document.createElement("span");
        span.textContent = line.textContent;
        span.style.color = line.getAttribute("fill");
        span.style.fontWeight = line.getAttribute("font-weight");
        if (piece.classList.contains("crumb")) {
          span.classList.add("crumb");
          span.dataset.back = piece.dataset.back;
        }
        part.append(span, name === "note" ? " " : ""); // a note's lines, wrapped for the drawing, run on as one
      }
      element.append(part);
    }
    group.remove();
    return element;
  };

  const live = (svg) => {
    const look = JSON.parse(svg.dataset.look);
    const levels = new Map([...svg.querySelectorAll("g[data-level]")].map((level) => [level.dataset.level, level]));
    const above = new Map(); // each level opened by a node: the level holding that node
    for (const [index, level] of levels) {
      for (const node of level.querySelectorAll("[data-opens]")) above.set(node.dataset.opens, index);
    }
    const keyboard = !svg.closest('[aria-hidden="true"]');
    let current = "0";
    const level = () => levels.get(current);
    const viewOf = (index) => levels.get(index).dataset.view.split(" ").map(Number);
    const fit = () => viewOf(current);
    const nearestOf = (index) => viewOf(index)[2] * Math.min(1 / look.zoom, Number(levels.get(index).dataset.scale));
    const nearest = () => nearestOf(current); // the narrowest view
    let box = fit();
    const placed = svg.parentElement?.closest("svg"); // the drawing's place is fixed: a slide's, a page's own drawing
    if (!placed && look.liveGround) {
      svg.style.setProperty("--tabard-ground", look.liveGround);
      svg.classList.add("tabard-tinted");
    }
    if (!placed && look.liveEdge) {
      svg.style.setProperty("--tabard-edge", look.liveEdge);
      svg.style.setProperty("--tabard-rule", `${look.rule}pt`);
      svg.classList.add("tabard-edged");
    }
    const width = parseFloat(svg.getAttribute("width"));
    svg.setAttribute("preserveAspectRatio", "xMidYMid meet");
    svg.style.setProperty("--tabard-focus", look.focus); // the focus ring, the drawing's tint and its corners
    svg.style.setProperty("--tabard-focus-ground", look.focusGround);
    svg.style.setProperty("--tabard-focus-radius", `${look.radius}pt`);
    svg.style.setProperty("--tabard-focus-rule", `${look.rule * 2}pt`);

    // The frame's bands: each group Python drew, hidden, with its room in points (data-size), in an <svg> of its own.
    let breadcrumb = svg.querySelector(":scope > .breadcrumb"); // none without levels: no way back to show
    const toolbar = svg.querySelector(":scope > .toolbar");
    const band = (group, name) => {
      const element = document.createElementNS(svg.namespaceURI, "svg");
      const [wide, tall] = group.dataset.size.split(" ").map(Number);
      element.dataset.live = name;
      element.setAttribute("viewBox", `0 0 ${wide} ${tall}`);
      group.removeAttribute("display");
      element.append(group);
      return { element, wide, tall };
    };
    let note = svg.querySelector(":scope > .note"); // none where no level has a note; the drawing's own, not Mermaid's
    if (!placed) {
      // on a page, the breadcrumb and the note are the page's text: a caption's size, wrapped to the column
      breadcrumb = breadcrumb && prose(breadcrumb, "breadcrumb");
      note = note && prose(note, "note");
    }
    const top = breadcrumb && (placed ? band(breadcrumb, "breadcrumb") : { element: breadcrumb });
    const player = svg.querySelector(":scope > .player"); // none for a diagram told whole
    let tools;
    if (!player) tools = band(toolbar, "toolbar");
    else if (placed) {
      // one band across the drawing: the player at its left, the view's buttons at its right, or under it (data-rows)
      const rows = Number(player.dataset.rows);
      const [wide, tall] = toolbar.dataset.size.split(" ").map(Number);
      const element = document.createElementNS(svg.namespaceURI, "svg");
      element.dataset.live = "toolbar";
      element.setAttribute("viewBox", `0 0 ${look.width} ${tall * rows}`);
      for (const group of [player, toolbar]) group.removeAttribute("display");
      toolbar.setAttribute("transform", `translate(${look.width - wide} ${tall * (rows - 1)})`);
      element.append(player, toolbar);
      tools = { element, wide: look.width, tall: tall * rows };
    } else {
      // a page: the player and the view's buttons in a row, at its ends; where the column is narrow, two
      const element = document.createElement("div");
      element.dataset.live = "toolbar";
      element.style.cssText = "display: flex; flex-wrap: wrap; align-items: center;";
      for (const [group, end] of [[player, ""], [toolbar, " margin-left: auto;"]]) {
        const part = band(group, "toolbar");
        delete part.element.dataset.live; // the row is the band
        part.element.style.cssText = `display: block; width: ${part.wide}pt; height: ${part.tall}pt;${end}`;
        element.append(part.element);
      }
      tools = { element };
    }
    const foot = note && (placed ? band(note, "note") : { element: note });
    const bands = [top, tools, foot].filter(Boolean).map((part) => part.element);
    let aspect = parseFloat(svg.getAttribute("height")) / width; // the drawing's box: its height for one of width
    if (placed) {
      // cut from the place: the breadcrumb across its top, left; the toolbar under the drawing, right; the note under
      // that, left; in the place's units
      const per = svg.width.baseVal.value / look.width; // the place's units to a point of the drawing
      const [x, y, wide, tall] = ["x", "y", "width", "height"].map((side) => svg[side].baseVal.value);
      const crumbs = top ? top.tall * per : 0;
      const notes = foot ? foot.tall * per : 0;
      const middle = tall - crumbs - tools.tall * per - notes;
      const put = (part, left, down, along, high, align) => {
        Object.entries({ x: left, y: down, width: along, height: high }).forEach(([k, v]) => part.setAttribute(k, v));
        part.setAttribute("preserveAspectRatio", `${align} meet`);
        svg.after(part);
      };
      if (top) put(top.element, x, y, Math.min(top.wide * per, wide), crumbs, "xMinYMid");
      put(tools.element, x + wide - tools.wide * per, y + crumbs + middle, tools.wide * per, tools.tall * per, "xMaxYMid");
      if (foot) put(foot.element, x, y + tall - notes, Math.min(foot.wide * per, wide), notes, "xMinYMin");
      svg.setAttribute("y", y + crumbs);
      svg.setAttribute("height", middle);
      aspect = middle / wide;
    } else {
      if (top) svg.before(top.element);
      if (!player) {
        tools.element.style.cssText = `display: block; margin-left: auto; width: ${tools.wide}pt; height: ${tools.tall}pt;`;
      }
      svg.after(tools.element);
      if (foot) tools.element.after(foot.element);
    }

    // Scenes: each level told in scenes shows one at a time (`scenes`, by level: the scene shown), from its first.
    const told = (index) => Number(levels.get(index).dataset.told ?? 0);
    const scenes = new Map([...levels.keys()].filter(told).map((index) => [index, 1]));
    let printing = false; // print shows the level whole
    const sceneOf = (index) => (printing ? 0 : (scenes.get(index) ?? 0)); // 0: the level whole
    // the breadcrumb's and the note's part for a level (the note's: the scene's, while one shows): each band shows the
    // current level's only
    const at = (group, index) => group?.querySelector(`[data-at="${index}"]:not([data-scene])`);
    const crumbsOf = (index) => at(breadcrumb, index);
    const noteOf = (index) =>
      sceneOf(index) ? note?.querySelector(`[data-at="${index}"][data-scene="${sceneOf(index)}"]`) : at(note, index);
    const counterOf = (index) => player?.querySelector(`.counter [data-at="${index}"][data-scene="${sceneOf(index)}"]`);
    const parts = (index) => [crumbsOf(index), noteOf(index), counterOf(index)];
    // the current level as its scene (`sceneOf`) holds it: its parts, its halos, the note and the counter
    const paint = () => {
      const scene = String(sceneOf(current));
      for (const part of level().querySelectorAll("[data-scenes]")) {
        if (scene === "0" || part.dataset.scenes.split(" ").includes(scene)) part.removeAttribute("display");
        else part.setAttribute("display", "none");
      }
      for (const halo of level().querySelectorAll(".halo")) {
        if (halo.dataset.halo === scene) halo.removeAttribute("display");
        else halo.setAttribute("display", "none");
      }
      for (const group of [note, player?.querySelector(".counter")]) {
        for (const part of group?.querySelectorAll(`[data-at="${current}"]`) ?? []) part.setAttribute("display", "none");
      }
      for (const part of parts(current)) part?.removeAttribute("display");
      player?.setAttribute("visibility", told(current) ? "visible" : "hidden"); // a level told whole leaves its place
    };
    paint();

    // A level fills the drawing's box: its whole view grown to the box's proportions, so a level shorter than the box
    // sits at its top on a page (no blank above it, the page's text right under it), centred down on a slide (between
    // the slide's title and its toolbar); one narrower centred across.
    const whole = () => {
      const [x, y, wide, tall] = fit();
      if (tall / wide < aspect) return [x, placed ? y - (wide * aspect - tall) / 2 : y, wide, wide * aspect];
      return [x - (tall / aspect - wide) / 2, y, tall / aspect, tall];
    };
    const show = (view) => {
      box = view;
      svg.setAttribute("viewBox", view.join(" "));
      const zoomed = box[2] < whole()[2];
      svg.style.cursor = zoomed ? "grab" : "";
      // two fingers always pinch the drawing; zoomed in, one finger pans it, on a page only across, so a page always
      // scrolls
      svg.style.touchAction = zoomed && placed ? "none" : zoomed ? "pan-y" : "pan-x pan-y";
    };
    const perUnit = () => svg.getBoundingClientRect().width / box[2]; // screen pixels to one unit of the drawing
    // A level whole in a box of proportions `ratio` (the drawing's): whether its smallest text shows smaller next to
    // the page's text than the brand's minimum is next to its body size (look.readable: `unread`), and whether also
    // smaller than the size it was drawn at (a phone's column; a level taller than the box: `small`). A CSS pixel is
    // 0.75 point (CSS Values).
    const scales = (index, ratio) => {
      const view = viewOf(index);
      const across = svg.getBoundingClientRect().width;
      const fontSize = parseFloat(getComputedStyle(document.body).fontSize);
      const least = (look.readable * fontSize) / Number(levels.get(index).dataset.smallest); // screen pixels per unit
      // screen pixels per unit, the level whole: set by the box's height where the level is taller for its width than
      // the box, by more than the drawing's two decimals
      const high = view[3] / ratio;
      const shown = across / (high > view[2] + 0.01 ? high : view[2]);
      const unread = !!across && shown < least;
      return { view, across, least, unread, small: unread && shown * view[2] < width / 0.75 };
    };
    // Where a level starts on a page: whole (`start`), unless the page asks for readable text (data-view="readable")
    // and whole it reads too small (`scales`); then at the readable size (left, top and width), centred across on its
    // nodes or from their left when they are wider, to pan.
    const begin = (index, ratio = aspect) => {
      if (placed || svg.dataset.view !== "readable") return null;
      const { view, across, least, small } = scales(index, ratio);
      if (!small) return null;
      const wide = Math.max(nearestOf(index), across / least);
      const content = 2 * view[0] + view[2]; // the level is centred in its view: its nodes run from 0 across this
      return [Math.min(0, (content - wide) / 2), view[1], wide];
    };
    // zoomed in, a level sits at the top of the drawing's box, as it does whole
    const start = () => {
      const at = begin(current);
      return at ? within([at[0], at[1], at[2], at[2] * aspect]) : whole();
    };
    // A page's drawing box, set once it has a width: as tall as the top level needs where it starts across the column
    // (whole; zoomed in to readable text, its whole height at that zoom, no taller than the window, or than the level
    // whole if that is taller), never taller than the window less the bands, so they show with it. No blank band under
    // the top level: a level it opens that is taller shows whole, narrower, centred across (zoom in to read).
    const frame = () => {
      const across = svg.getBoundingClientRect().width;
      const [, , wide, tall] = viewOf("0");
      const at = begin("0", Infinity);
      const fitted = (tall * across) / wide;
      const needs = at ? Math.min((tall * across) / at[2], Math.max(innerHeight, fitted)) : fitted;
      const parts = [svg, ...bands].map((part) => part.getBoundingClientRect());
      const around = Math.max(...parts.map((r) => r.bottom)) - Math.min(...parts.map((r) => r.top)) - parts[0].height;
      aspect = Math.min(needs, innerHeight - around) / across;
      svg.setAttribute("height", `${width * aspect}pt`);
    };

    for (const badge of svg.querySelectorAll(".opens")) badge.removeAttribute("display");
    const names = {
      in: "Zoom in",
      out: "Zoom out",
      fit: "Fit to view",
      export: "Download",
      play: "Play",
      stop: "Stop",
      previous: "Previous scene",
      next: "Next scene",
    };
    const buttons = [...tools.element.querySelectorAll("[data-control]")]; // the player's, then the view's
    for (const button of buttons) {
      button.setAttribute("aria-label", names[button.dataset.control]);
      button.style.cursor = "pointer";
    }
    const crumbs = breadcrumb ? [...breadcrumb.querySelectorAll(".crumb")] : [];
    for (const node of [...svg.querySelectorAll("[data-opens]"), ...crumbs]) node.style.cursor = "pointer";
    if (!keyboard) svg.style.outline = "none"; // a click may focus it, but no key reaches it: no ring
    if (keyboard) {
      svg.setAttribute("role", "group"); // its nodes are controls, so not one image
      svg.setAttribute("tabindex", "0");
      for (const node of svg.querySelectorAll("[data-opens]")) {
        node.setAttribute("tabindex", "0");
        node.setAttribute("role", "button");
        node.setAttribute("aria-label", `${text(node)}, opens a level`); // its words first, as a reader sees them
      }
      for (const crumb of crumbs) {
        crumb.setAttribute("tabindex", "0");
        crumb.setAttribute("role", "button");
        crumb.setAttribute("aria-label", `Back to ${text(crumb)}`);
      }
      for (const button of buttons) {
        button.setAttribute("tabindex", "0");
        button.setAttribute("role", "button");
      }
    }

    const point = (element) => {
      const shape = element.getBoundingClientRect();
      const scale = perUnit();
      tip.textContent = element.dataset.tooltip;
      Object.assign(tip.style, {
        display: "block",
        background: look.background,
        color: look.color,
        border: `${look.rule * scale}px solid ${look.border}`,
        borderRadius: `${look.radius * scale}px`,
        padding: `${look.padding * scale}px ${2 * look.padding * scale}px`,
        font: `${look.size * scale}px "${look.font}", ${look.generic}`,
        left: "0px",
        top: "0px",
        width: "",
        boxSizing: "border-box",
      });
      // beside what it describes, never over it, a gap between: the first of above, right, below and left that fits
      // the window and covers no other text of the level (a link's label); else above, or below where no room. Its
      // width is kept as measured, to the fraction: left a rounded pixel less by the window's edge, it would wrap a
      // line more and grow over what it describes
      const gap = look.padding * scale;
      const { width: wide, height: high } = tip.getBoundingClientRect();
      tip.style.width = `${wide}px`;
      const across = Math.max(0, Math.min(shape.left + shape.width / 2 - wide / 2, innerWidth - wide));
      const down = shape.top + shape.height / 2 - high / 2;
      const sides = [
        [across, shape.top - gap - high],
        [shape.right + gap, down],
        [across, shape.bottom + gap],
        [shape.left - gap - wide, down],
      ];
      const texts = [...level().querySelectorAll("text")]
        .filter((line) => !element.contains(line))
        .map((line) => line.getBoundingClientRect());
      const clear = ([x, y]) =>
        x >= 0 && y >= 0 && x + wide <= innerWidth && y + high <= innerHeight &&
        texts.every((r) => r.right <= x || x + wide <= r.left || r.bottom <= y || y + high <= r.top);
      const [x, y] = sides.find(clear) ?? (sides[0][1] >= 0 ? sides[0] : sides[2]);
      tip.style.left = `${x}px`;
      tip.style.top = `${y}px`;
      shown?.removeAttribute("aria-describedby");
      shown = element;
      element.setAttribute("aria-describedby", tip.id);
    };
    // the tooltip is fixed to the window: when the page (or a box around the drawing) scrolls, it follows what it
    // describes, so it never ends up over it
    addEventListener("scroll", () => shown && svg.contains(shown) && point(shown), { passive: true, capture: true });
    const pointed = (event) => event.target.closest?.("[data-tooltip]");
    svg.addEventListener("pointerover", (event) => {
      const element = pointed(event);
      if (element && element !== shown && !drag) point(element);
    });
    svg.addEventListener("pointerout", (event) => {
      if (shown && !shown.contains(event.relatedTarget) && event.relatedTarget !== tip) hide();
    });
    svg.addEventListener("focusin", (event) => {
      const element = pointed(event);
      if (element) point(element);
    });
    svg.addEventListener("focusout", hide);

    // The hint by a page's drawing: how to zoom, the first time a plain wheel scrolls the page past it, or to zoom
    // in, once it comes into view or opens a level whose text reads too small whole (`scales`). Once per drawing, for
    // `look.hint` ms; in the tooltip's look, in the toolbar's band, the pointer passing through it; a polite live
    // region, there and empty from the start, so a screen reader says it once.
    const hint = document.createElement("div");
    hint.className = "tabard-diagram-hint";
    hint.setAttribute("role", "status");
    hint.setAttribute("aria-live", "polite");
    const gap = look.padding;
    Object.assign(hint.style, {
      position: "fixed",
      zIndex: 9,
      pointerEvents: "none",
      opacity: 0,
      background: look.background,
      color: look.color,
      border: `${look.rule}pt solid ${look.border}`,
      borderRadius: `${look.radius}pt`,
      padding: `${gap}pt ${2 * gap}pt`,
      font: `${look.size}pt "${look.font}", ${look.generic}`,
      whiteSpace: "normal",
    });
    if (!placed) document.body.append(hint);
    let hinted = false;
    // how a reader zooms: a touch screen pinches; else a trackpad pinches, a wheel takes ⌘ (a Mac) or Ctrl
    const how = matchMedia("(pointer: coarse)").matches
      ? "Pinch"
      : `Pinch or ${/Mac|iP(hone|ad|od)/.test(navigator.platform) ? "⌘" : "Ctrl"} + scroll`;
    // in the toolbar's band, left of its buttons, never over the drawing; wrapped where the band is narrow
    const settle = () => {
      if (!hint.textContent) return;
      const shape = svg.getBoundingClientRect();
      const row = tools.element.getBoundingClientRect();
      hint.style.maxWidth = `${Math.max(row.left - shape.left - gap / 0.75, 0)}px`;
      const high = hint.getBoundingClientRect().height;
      hint.style.left = `${shape.left}px`;
      hint.style.top = `${row.top + Math.max((row.height - high) / 2, 0)}px`;
    };
    const say = (words) => {
      if (placed || hinted) return;
      hinted = true;
      hint.textContent = words;
      settle();
      hint.style.transition = still.matches ? "" : `opacity ${look.duration}ms`; // as the reader asks now
      hint.style.opacity = 1;
      setTimeout(() => {
        hint.style.opacity = 0;
        setTimeout(() => (hint.textContent = ""), still.matches ? 0 : look.duration);
      }, look.hint);
    };
    // the level shown is whole and reads too small: say to zoom in
    const unread = () => box[2] >= whole()[2] && scales(current, aspect).unread && say(`${how} to zoom in`);
    addEventListener("scroll", settle, { passive: true, capture: true });

    // Opening a level: shown in the drawing's place, growing a little out of it, the view fitted to it.
    const open = (index, focus) => {
      hide();
      pause(false); // the level left keeps its scene: going back finds it as it was
      level().setAttribute("display", "none");
      for (const part of parts(current)) part?.setAttribute("display", "none");
      const from = current;
      current = index;
      level().removeAttribute("display");
      paint();
      show(start());
      unread();
      if (!still.matches) {
        level().style.transformBox = "fill-box";
        level().style.transformOrigin = "center";
        level().animate([{ opacity: 0, transform: "scale(0.96)" }, { opacity: 1, transform: "none" }], {
          duration: look.duration,
          easing: `cubic-bezier(${look.easing.join(", ")})`,
        });
      }
      if (!keyboard) return;
      if (!focus) return svg.focus({ preventScroll: true }); // a click's node is hidden now: the drawing keeps the keys
      const back = [...(crumbsOf(current)?.querySelectorAll(".crumb") ?? [])].pop(); // a level opened: its way back
      let child = from; // a level above: the node on the way to where the reader was
      while (above.has(child) && above.get(child) !== index) child = above.get(child);
      (level().querySelector(`[data-opens="${child}"]`) ?? back ?? svg).focus();
      hide(); // the script moved the focus, not the reader: Escape stays the way up, not the tooltip's
    };
    const up = (focus) => open(above.get(current), focus);

    // The player: play shows each next scene for look.scene ms, stopping on the last (at the last it starts from the
    // first); pause holds the scene; stop goes back to scene 1; previous and next step, and do nothing while it plays
    // (aria-disabled, their icons in look.controlOff, still focusable). A polite live region, outside any frame hidden
    // from assistive technology, says the scene after a step, a stop or a pause, never on each scene while playing.
    let timer = null; // the next scene's, while the scenes play
    const voice = document.createElement("div");
    voice.className = "tabard-diagram-voice";
    voice.setAttribute("role", "status");
    voice.setAttribute("aria-live", "polite");
    voice.style.cssText =
      "position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); white-space: nowrap;";
    if (player) document.body.append(voice);
    const speak = () => {
      const words = (noteOf(current)?.textContent ?? "").replace(/\s+/g, " ").trim();
      voice.textContent = `Scene ${scenes.get(current)} of ${told(current)}: ${words}`;
    };
    const control = (name) => player.querySelector(`[data-control="${name}"]`);
    const refresh = () => {
      if (!player) return;
      const playing = timer !== null;
      control("play").querySelector('[data-icon="play"]').setAttribute("display", playing ? "none" : "inline");
      control("play").querySelector('[data-icon="pause"]').setAttribute("display", playing ? "inline" : "none");
      control("play").setAttribute("aria-label", playing ? "Pause" : "Play");
      for (const button of [control("previous"), control("next")]) {
        if (playing) button.setAttribute("aria-disabled", "true");
        else button.removeAttribute("aria-disabled");
        for (const icon of button.querySelectorAll("g[stroke]")) {
          icon.setAttribute("stroke", playing ? look.controlOff : look.control);
        }
      }
    };
    // Motion, unless the reader asks for less. What a scene brings starts and takes its time as Python wrote it
    // (data-delay, data-span: milliseconds, `diagram._timing`): a link draws from its source at look.drawEasing (slow in
    // and out), a node or a box fades and grows in at look.easing (out); once drawn, the links of the scene shown carry
    // dashes moving on towards their target (its halo's data-flow). A scene holds look.scene once what it brings is in,
    // then the next comes. Paused or stopped, nothing moves on.
    const curve = (points) => `cubic-bezier(${points.join(", ")})`;
    const STROKED = "path, line, polyline";
    const isLink = (part) =>
      part.classList.contains("link") || part.dataset.et === "message" || (part.dataset.id ?? "").startsWith("L_");
    let flowing = []; // the dashes' animations, while the scenes play
    const timed = (part) => ({ delay: Number(part.dataset.delay ?? 0), span: Number(part.dataset.span ?? 0) });
    // Scene `scene` comes in: its parts animate at their own starts. Returns when all of it is in (ms), so the scene
    // holds from then; 0 with reduced motion, where it shows at once.
    const enter = (scene) => {
      const mine = String(scene);
      let settle = 0;
      for (const part of level().querySelectorAll("[data-scenes]")) {
        if (part.dataset.scenes.split(" ")[0] !== mine) continue;
        const { delay, span } = timed(part);
        settle = Math.max(settle, delay + span);
        if (still.matches) continue;
        const options = { duration: span, delay, fill: "backwards" }; // hidden until its start
        const after = part.nextElementSibling; // a Mermaid link's overlay follows its line
        const overlays = [...part.querySelectorAll("[data-flow]"), ...(after?.dataset.flow ? [after] : [])];
        if (!overlays.length && !isLink(part)) {
          // a node or a box: fading in and growing from 96 % where it has no transform of its own (a Mermaid node's
          // would be replaced: it only fades); its ring fades with it
          const grows = !part.hasAttribute("transform");
          if (grows) {
            part.style.transformBox = "fill-box";
            part.style.transformOrigin = "center";
          }
          const frames = grows
            ? [{ opacity: 0, transform: "scale(0.96)" }, { opacity: 1, transform: "none" }]
            : [{ opacity: 0 }, { opacity: 1 }];
          part.animate(frames, { ...options, easing: curve(look.easing) });
          const ring = part.previousElementSibling;
          if (ring?.dataset.halo === mine) ring.animate([{ opacity: 0 }, { opacity: 1 }], { ...options, easing: curve(look.easing) });
          continue;
        }
        const drawing = curve(look.drawEasing);
        const shapes = new Set([part, ...part.querySelectorAll("*"), ...overlays.flatMap((o) => [o, ...o.querySelectorAll("*")])]);
        for (const shape of shapes) {
          if (shape.matches(STROKED)) {
            const length = shape.getTotalLength(); // drawn from its source as far as it has come
            const dashes = `${length} ${length}`;
            shape.animate(
              [{ strokeDasharray: dashes, strokeDashoffset: length }, { strokeDasharray: dashes, strokeDashoffset: 0 }],
              { ...options, easing: drawing },
            );
          } else if (shape.matches("polygon, rect, circle, text")) {
            shape.animate([{ opacity: 0 }, { opacity: 1 }], { ...options, easing: drawing }); // a head, a label
          }
        }
      }
      return settle;
    };
    // While the scenes play: the dashes of the links shown move on, each from when its line has been drawn.
    const flow = () => {
      for (const animation of flowing) animation.cancel();
      flowing = [];
      if (timer === null || still.matches || !told(current)) return;
      for (const overlay of level().querySelectorAll(`[data-flow][data-halo="${scenes.get(current)}"]`)) {
        const owner = overlay.closest("[data-span]") ?? overlay.previousElementSibling; // a link's own timing
        const { delay, span } = timed(owner ?? overlay);
        const [dash, gap, period] = overlay.dataset.flow.split(" ").map(Number);
        const dashes = `${dash} ${gap}`;
        for (const shape of overlay.querySelectorAll(STROKED)) {
          const frames = [
            { strokeDasharray: dashes, strokeDashoffset: 0 },
            { strokeDasharray: dashes, strokeDashoffset: -(dash + gap) },
          ];
          flowing.push(shape.animate(frames, { duration: period, iterations: Infinity, delay: delay + span }));
        }
      }
    };
    const tell = (scene) => {
      const before = scenes.get(current);
      scenes.set(current, scene);
      paint();
      const settle = scene !== before ? enter(scene) : 0;
      flow();
      return settle;
    };
    const pause = (aloud) => {
      if (timer === null) return;
      clearTimeout(timer);
      timer = null;
      flow();
      refresh();
      if (aloud) speak();
    };
    const finish = () => {
      // the last scene has held its dwell: playing ends on it
      timer = null;
      flow();
      refresh();
    };
    const step = () => {
      const next = scenes.get(current) + 1;
      const settle = tell(next); // what it brings comes in, then it holds
      timer = setTimeout(next < told(current) ? step : finish, settle + look.scene);
    };
    const play = () => {
      if (timer !== null) return pause(true);
      if (scenes.get(current) >= told(current)) {
        // at the last, play starts again from the first
        const settle = tell(1);
        timer = setTimeout(told(current) > 1 ? step : finish, settle + look.scene);
      } else timer = setTimeout(step, look.scene); // the scene shown holds, then the next comes
      flow();
      refresh();
    };
    const move = (by) => {
      if (timer !== null) return; // while playing, previous and next do nothing
      tell(Math.min(told(current), Math.max(1, scenes.get(current) + by)));
      speak();
    };

    const press = (target, focus) => {
      const button = target.closest("[data-control]");
      if (button) return act[button.dataset.control](focus), true;
      const crumb = target.closest(".crumb");
      if (crumb) return open(crumb.dataset.back, focus), true;
      const node = target.closest("[data-opens]");
      if (node) return open(node.dataset.opens, focus), true;
      return false;
    };
    let drag = null; // a pan under way: where it started, on screen and in the drawing
    let moved = false;
    svg.addEventListener("click", (event) => {
      if (!moved) press(event.target, false);
    });
    for (const part of bands) part.addEventListener("click", (event) => press(event.target, false));

    // Zooming and panning: the view box, always the box's proportions, narrows down to `nearest`, within the level.
    const within = ([x, y, wide, tall]) => {
      const [left, high, most, deep] = whole();
      return [Math.min(Math.max(x, left), left + most - wide), Math.min(Math.max(y, high), high + deep - tall), wide, tall];
    };
    const zoom = (factor, x, y) => {
      const wide = Math.min(whole()[2], Math.max(nearest(), box[2] / factor));
      const ratio = wide / box[2];
      show(within([x - (x - box[0]) * ratio, y - (y - box[1]) * ratio, wide, wide * aspect]));
    };
    const inDrawing = (clientX, clientY) => {
      const at = new DOMPoint(clientX, clientY).matrixTransform(svg.getScreenCTM().inverse());
      return [at.x, at.y];
    };
    const middle = () => [box[0] + box[2] / 2, box[1] + box[3] / 2];

    // Downloads: the level shown, whole, as SVG (its ground, its fonts, nothing of the page's) or PNG (that SVG drawn
    // look.export times its CSS pixels), and the diagram's table as CSV (data-table, written by Python). Each file is
    // a blob the page makes itself: nothing is fetched, so the page's policy holds.
    const save = (blob, name) => {
      const link = document.createElement("a");
      const url = URL.createObjectURL(blob);
      link.href = url;
      link.download = name;
      document.body.append(link);
      link.click();
      link.remove();
      setTimeout(() => URL.revokeObjectURL(url), 0); // the download has begun: the page need not keep the blob
    };
    const named = (index) => levels.get(index).dataset.title.replace(/[^\p{L}\p{N}]+/gu, "-").replace(/^-|-$/g, "");
    // A file as a data: address, so a download carries it: a saved SVG reaches no host's file, and a picture drawn
    // for a PNG loads nothing.
    const inline = (blob) =>
      new Promise((done) => {
        const reader = new FileReader();
        reader.onload = () => done(reader.result);
        reader.readAsDataURL(blob);
      });
    // The page's @font-face rules of the drawing's family, each file inside: a host that serves the fonts itself
    // (embed's fonts="host") names them by address, fetched here from its own origin (its policy's connect-src).
    // A rule whose file cannot be fetched is left out: the text falls back to the generic family after the brand's.
    const own = (sheet) => !sheet.href || new URL(sheet.href).origin === location.origin; // another's rules are closed
    // a sheet whose rules the page may not read (a file's, beside a page opened from disk: each its own origin) has
    // none to give
    const rules = (sheet) => {
      try {
        return [...sheet.cssRules];
      } catch {
        return [];
      }
    };
    const carried = async (rule) => {
      let text = rule.cssText;
      for (const [whole, address] of text.matchAll(/url\(\s*["']?([^"')]+)["']?\s*\)/g)) {
        if (address.startsWith("data:")) continue;
        const response = await fetch(new URL(address, rule.parentStyleSheet.href || document.baseURI)).catch(() => null);
        if (!response?.ok) return "";
        text = text.replace(whole, `url("${await inline(await response.blob())}")`);
      }
      return text;
    };
    const faces = async () =>
      (
        await Promise.all(
          [...document.styleSheets]
            .filter(own)
            .flatMap(rules)
            .filter((rule) => rule instanceof CSSFontFaceRule)
            .filter((rule) => rule.style.getPropertyValue("font-family").replace(/["']/g, "") === look.font)
            .map(carried),
        )
      )
        .filter(Boolean)
        .join("\n");
    const picture = async () => {
      const [x, y, wide, tall] = fit();
      const scale = Number(level().dataset.scale);
      const out = document.createElementNS(svg.namespaceURI, "svg");
      out.setAttribute("width", `${wide * scale}pt`);
      out.setAttribute("height", `${tall * scale}pt`);
      out.setAttribute("viewBox", `${x} ${y} ${wide} ${tall}`);
      const fonts = document.createElementNS(svg.namespaceURI, "style");
      fonts.textContent = await faces();
      const ground = document.createElementNS(svg.namespaceURI, "rect");
      Object.entries({ x, y, width: wide, height: tall, fill: look.ground }).forEach(([k, v]) => ground.setAttribute(k, v));
      const copy = level().cloneNode(true);
      copy.removeAttribute("display");
      for (const badge of copy.querySelectorAll(".opens, .halo")) badge.remove();
      for (const part of copy.querySelectorAll("[data-scenes]")) part.removeAttribute("display"); // the level whole
      for (const element of [copy, ...copy.querySelectorAll("[data-opens], [aria-describedby]")]) {
        for (const name of ["style", "tabindex", "role", "aria-label", "aria-describedby"]) element.removeAttribute(name);
      }
      out.append(fonts, ground, copy);
      return new XMLSerializer().serializeToString(out);
    };
    const base64 = (text) => btoa(Array.from(new TextEncoder().encode(text), (byte) => String.fromCharCode(byte)).join(""));
    const formats = {
      svg: async () => save(new Blob([await picture()], { type: "image/svg+xml" }), `${named(current)}.svg`),
      png: async () => {
        const [, , wide, tall] = fit();
        const pixels = (Number(level().dataset.scale) * look.export) / 0.75; // a CSS pixel is 0.75 point
        const name = `${named(current)}.png`;
        const image = new Image();
        image.onload = () => {
          const canvas = document.createElement("canvas");
          canvas.width = Math.round(wide * pixels);
          canvas.height = Math.round(tall * pixels);
          canvas.getContext("2d").drawImage(image, 0, 0, canvas.width, canvas.height);
          canvas.toBlob((blob) => save(blob, name), "image/png");
        };
        image.src = `data:image/svg+xml;base64,${base64(await picture())}`; // a data: picture, as the policy allows
      },
      csv: () => save(new Blob([svg.dataset.table], { type: "text/csv" }), `${named("0")}.csv`),
    };
    // The download button's menu: one button per format, in the tooltip's look, by the button.
    const download = toolbar.querySelector('[data-control="export"]');
    download.setAttribute("aria-haspopup", "menu");
    const menu = document.createElement("div");
    menu.className = "tabard-diagram-menu";
    menu.setAttribute("role", "menu");
    menu.style.cssText =
      `position: fixed; display: none; z-index: 11; flex-direction: column; background: ${look.background}; ` +
      `color: ${look.color}; border: ${look.rule}pt solid ${look.border}; border-radius: ${look.radius}pt; ` +
      `padding: ${look.padding}pt 0; font: ${look.size}pt "${look.font}", ${look.generic};`;
    for (const [format, words] of [["svg", "SVG picture"], ["png", "PNG picture"], ["csv", "CSV table"]]) {
      const item = document.createElement("button");
      item.type = "button";
      item.dataset.format = format;
      item.setAttribute("role", "menuitem");
      item.textContent = words;
      item.style.cssText =
        `font: inherit; color: inherit; background: none; border: 0; text-align: left; cursor: pointer; ` +
        `padding: ${look.padding}pt ${2 * look.padding}pt;`;
      menu.append(item);
    }
    document.body.append(menu);
    const close = (focus) => {
      menu.style.display = "none";
      if (focus) download.focus();
    };
    const choose = (focus) => {
      const shape = download.getBoundingClientRect();
      menu.style.display = "flex";
      menu.style.left = `${Math.max(0, Math.min(shape.right - menu.offsetWidth, innerWidth - menu.offsetWidth))}px`;
      const below = shape.bottom + menu.offsetHeight <= innerHeight;
      menu.style.top = `${below ? shape.bottom : Math.max(0, shape.top - menu.offsetHeight)}px`;
      if (focus) menu.querySelector("button").focus();
    };
    menu.addEventListener("click", (event) => {
      const item = event.target.closest("[data-format]");
      if (!item) return;
      close(false);
      formats[item.dataset.format]();
    });
    menu.addEventListener("keydown", (event) => {
      if (event.key !== "Escape") return;
      event.stopPropagation();
      close(keyboard);
    });
    document.addEventListener("pointerdown", (event) => {
      if (!menu.contains(event.target) && !download.contains(event.target)) close(false);
    });

    const act = {
      in: () => zoom(look.step, ...middle()),
      out: () => zoom(1 / look.step, ...middle()),
      fit: () => show(whole()),
      export: (focus) => (menu.style.display === "none" ? choose(focus) : close(false)),
      play: () => told(current) && play(),
      stop: () => {
        if (!told(current)) return;
        pause(false);
        tell(1);
        speak();
      },
      previous: () => told(current) && move(-1),
      next: () => told(current) && move(1),
    };
    show(whole());
    let started = false; // a page's drawing is framed once it has a width (a hidden mode's, when it shows)
    new ResizeObserver(() => {
      if (started || !svg.getBoundingClientRect().width) return;
      started = true;
      if (!placed) frame();
      show(start());
      if (placed) return;
      new IntersectionObserver(
        (seen, watch) => {
          if (!seen.some((entry) => entry.isIntersecting)) return;
          watch.disconnect();
          unread();
        },
        { threshold: 0.5 },
      ).observe(svg);
    }).observe(svg);
    addEventListener("beforeprint", () => {
      printing = true; // a page prints the whole level, every scene's parts, its own note
      paint();
      show(whole());
    });
    addEventListener("afterprint", () => {
      printing = false;
      paint();
    });
    svg.addEventListener(
      "wheel",
      (event) => {
        if (!(event.ctrlKey || event.metaKey || placed)) return say(`${how} to zoom`); // it scrolls
        event.preventDefault();
        zoom(2 ** (-event.deltaY / 100), ...inDrawing(event.clientX, event.clientY)); // a wheel's notch, 100 px: twice
      },
      { passive: false },
    );
    svg.addEventListener("dblclick", () => show(whole()));
    // Two fingers pinch: the view when they met, scaled by how far apart they are now over how far then, about the
    // point between them. On a page the browser leaves a pinch on the drawing to it (touch-action, `show`); a slide's
    // drawing is inside the slide's SVG, where touch-action does not reach, so there the browser zooms the page.
    const fingers = new Map(); // each finger on the drawing: where it is on screen
    let pinch = null;
    const apart = () => {
      const [a, b] = fingers.values();
      return [Math.hypot(a[0] - b[0], a[1] - b[1]), (a[0] + b[0]) / 2, (a[1] + b[1]) / 2];
    };
    svg.addEventListener("pointerdown", (event) => {
      if (event.pointerType !== "touch") return;
      fingers.set(event.pointerId, [event.clientX, event.clientY]);
      if (fingers.size !== 2) return;
      drag = null;
      moved = true; // a pinch is never a click
      pinch = { apart: apart()[0], box: [...box] };
    });
    svg.addEventListener("pointermove", (event) => {
      if (!fingers.has(event.pointerId)) return;
      fingers.set(event.pointerId, [event.clientX, event.clientY]);
      if (!pinch || fingers.size !== 2) return;
      const [now, x, y] = apart();
      show(pinch.box);
      zoom(now / pinch.apart, ...inDrawing(x, y));
    });
    const lift = (event) => {
      fingers.delete(event.pointerId);
      if (fingers.size < 2) pinch = null;
    };
    svg.addEventListener("pointerup", lift);
    svg.addEventListener("pointercancel", lift);
    svg.addEventListener("pointerdown", (event) => {
      if (pinch) return;
      moved = false;
      if (event.button !== 0 || box[2] >= whole()[2]) return;
      event.preventDefault(); // a pan: no text selected, no node focused (a click still opens: it is not cancelled)
      drag = { x: event.clientX, y: event.clientY, box: [...box] };
    });
    svg.addEventListener("pointermove", (event) => {
      if (!drag || pinch) return;
      const dx = event.clientX - drag.x;
      const dy = event.clientY - drag.y;
      if (!moved && Math.hypot(dx, dy) < 4) return; // a click that wobbles is still a click
      if (!moved) svg.setPointerCapture(event.pointerId);
      moved = true;
      const scale = perUnit();
      show(within([drag.box[0] - dx / scale, drag.box[1] - dy / scale, box[2], box[3]]));
    });
    const stop = () => {
      drag = null;
    };
    svg.addEventListener("pointerup", stop);
    svg.addEventListener("pointercancel", stop);

    // An arrow key: on a level told in scenes ← and → show the previous and the next scene (true); else, and with
    // Shift, an arrow pans a level zoomed in (true); otherwise it does nothing (false).
    const arrow = (event) => {
      const nudge = box[2] / 10;
      const pans = { ArrowLeft: [-nudge, 0], ArrowRight: [nudge, 0], ArrowUp: [0, -nudge], ArrowDown: [0, nudge] };
      if (!(event.key in pans)) return false;
      if (told(current) && !event.shiftKey && (event.key === "ArrowLeft" || event.key === "ArrowRight")) {
        act[event.key === "ArrowLeft" ? "previous" : "next"]();
        return true;
      }
      if (box[2] >= whole()[2]) return false;
      const [dx, dy] = pans[event.key];
      show(within([box[0] + dx, box[1] + dy, box[2], box[3]]));
      return true;
    };

    // On a slide no key reaches the drawing (its frame is hidden from assistive technology): a click in a drawing told
    // in scenes arms it, a ring round it, so Space, Home and the arrows go to its player until Escape, a click outside
    // it or another slide.
    if (placed && player) {
      const slide = svg.closest(".slide");
      // armed: the drawing takes the soft tint of the focus (no outline: a click draws none)
      let armed = false;
      const arm = (on) => {
        armed = on;
        svg.classList.toggle("tabard-armed", on);
      };
      // in the drawing or its bands: where its place is, drawn or not (a slide's picture takes a click on the blank)
      const mine = ({ clientX: x, clientY: y }) =>
        [svg, ...bands].some((part) => {
          const r = part.getBoundingClientRect();
          return r.width && x >= r.left && x <= r.right && y >= r.top && y <= r.bottom;
        });
      document.addEventListener("pointerdown", (event) => arm(mine(event) && told(current) > 0), true);
      document.addEventListener(
        "keydown",
        (event) => {
          if (!armed || event.altKey || event.ctrlKey || event.metaKey) return;
          if (slide && !slide.classList.contains("current")) return arm(false); // the slide turned
          if (event.key === "Escape") arm(false);
          else if (!told(current)) return;
          else if (event.key === " ") act.play();
          else if (event.key === "Home") act.stop();
          else if (!arrow(event) && !event.key.startsWith("Arrow")) return; // an arrow is the drawing's, armed
          event.preventDefault();
          event.stopPropagation(); // before the slideshow's own keys
        },
        true,
      );
    }

    if (!keyboard) return;
    const keys = (event) => {
      if (event.altKey || event.ctrlKey || event.metaKey) return;
      let done = true;
      if (event.key === "Enter" || event.key === " ") {
        done = press(event.target, true); // a node, a crumb or a button: its own
        if (!done && event.key === " " && told(current)) {
          act.play(); // elsewhere on a level told in scenes: play or pause
          done = true;
        }
      } else if (event.key === "Home" && told(current)) act.stop();
      else if (event.key === "Escape") {
        if (shown) hide();
        else if (current !== "0") up(true);
        else done = false;
      } else if (event.key === "+" || event.key === "=") act.in();
      else if (event.key === "-") act.out();
      else if (event.key === "0") act.fit();
      else done = arrow(event);
      if (!done) return;
      event.preventDefault();
      event.stopPropagation(); // a slide's keys stay the slide's
    };
    svg.addEventListener("keydown", keys);
    for (const part of bands) part.addEventListener("keydown", keys);
  };
  diagrams.forEach(live);
})();
