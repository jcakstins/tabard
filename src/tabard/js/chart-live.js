"use strict";
// Live charts. tabard draws each Vega-Lite chart as SVG (an <svg data-live="vega-lite"> carrying the spec it was drawn
// from in its <metadata>); here the same Vega draws it again, in its place and at its size, so a reader can hover a
// mark for its values, click a legend or zoom where the chart asks for it. utc.js, vega and vega-lite run first (the
// scripts engine.chart_scripts names). Nothing moves on its own; a chart that cannot be drawn keeps its static drawing.
(() => {
  const charts = [...document.querySelectorAll('svg[data-live="vega-lite"]')];
  if (!charts.length) return;

  // Vega reads a pointer's place in screen pixels, but a chart is shown scaled (to a page's measure, to a slide's
  // frame) while Vega lays it out in its own units. Before Vega sees a pointer event over a chart, or while a drag that
  // began on one goes on, its client coordinates are moved to where they fall in the chart's own units.
  let dragged = null;
  let pointer = [0, 0];
  const unscale = (event) => {
    pointer = [event.clientX, event.clientY];
    const chart = dragged ?? event.target?.closest?.('svg[data-live="vega-lite"]')?.firstElementChild;
    if (event.type === "pointerdown" || event.type === "mousedown") dragged = chart;
    if (event.type === "pointerup" || event.type === "mouseup") dragged = null;
    if (!(chart instanceof SVGSVGElement) || !chart.width.baseVal.value) return;
    const box = chart.getBoundingClientRect();
    const scale = box.width / chart.width.baseVal.value;
    for (const [axis, start] of [["clientX", box.left], ["clientY", box.top]]) {
      Object.defineProperty(event, axis, { value: start + (event[axis] - start) / scale });
    }
  };
  for (const type of ["pointerdown", "pointermove", "pointerup", "mousedown", "mousemove", "mouseup", "wheel", "click"]) {
    window.addEventListener(type, unscale, { capture: true });
  }

  // A mark's values in a box by the pointer, in the brand's look (the spec's usermeta.tabard.tooltip), at the size the
  // chart is shown at. Text only: a value is set as text, never as markup.
  const tip = document.createElement("div");
  tip.setAttribute("role", "tooltip");
  tip.style.cssText = "position: fixed; pointer-events: none; display: none; z-index: 10; white-space: nowrap;";
  document.body.append(tip);
  const tooltip = (look, svg) => (handler, event, item, value) => {
    if (value == null || value === "") {
      tip.style.display = "none";
      return;
    }
    const scale = svg.getBoundingClientRect().width / svg.viewBox.baseVal.width;
    const rows = typeof value === "object" ? Object.entries(value) : [[null, value]];
    tip.replaceChildren(
      ...rows.map(([name, shown]) => {
        const row = document.createElement("div");
        row.textContent = name == null ? String(shown) : `${name}: ${shown}`;
        return row;
      }),
    );
    Object.assign(tip.style, {
      display: "block",
      background: look.background,
      color: look.color,
      border: `${look.rule * scale}px solid ${look.border}`,
      borderRadius: `${look.radius * scale}px`,
      padding: `${look.padding * scale}px ${2 * look.padding * scale}px`,
      font: `${look.size * scale}px "${look.font}", ${look.generic}`,
      left: `${pointer[0] + look.size * scale}px`,
      top: `${pointer[1] + look.size * scale}px`,
    });
  };

  const draw = async (svg) => {
    const spec = JSON.parse(svg.querySelector("metadata").textContent);
    const look = spec.usermeta.tabard.tooltip;
    spec.config.font = `"${spec.config.font}", ${look.generic}`; // where the font is missing: the same kind of type
    // its name for a screen reader (Vega names every chart "Vega visualization"): what the chart says it is, else its
    // title, else its figure's caption, else its kind
    const mark = spec.mark?.type ?? spec.mark;
    spec.description ??=
      [spec.title?.text ?? spec.title].flat().join(" ") ||
      svg.closest("figure")?.querySelector("figcaption")?.textContent.trim() ||
      (mark ? `${mark[0].toUpperCase()}${mark.slice(1)} chart` : "Chart");
    const logger = vega.logger(vega.Error); // what Vega-Lite warns of, the static drawing reported as problems
    const view = new vega.View(vega.parse(vegaLite.compile(spec, { logger }).spec), {
      logger,
      renderer: "svg",
      hover: true,
      tooltip: tooltip(look, svg),
    });
    view.initialize(svg, document.createElement("div")); // controls a spec binds to inputs are not shown
    // Vega names its container's role `aria-roleDescription`: a <div> folds the name to ARIA's lower case, an <svg>
    // keeps it, a name ARIA does not know
    svg.setAttribute("aria-roledescription", svg.getAttribute("aria-roleDescription"));
    svg.removeAttribute("aria-roleDescription");
    await view.runAsync();
  };

  // Vega measures text with the page's fonts: wait until the charts' fonts have loaded.
  const families = new Set(charts.map((svg) => JSON.parse(svg.querySelector("metadata").textContent).config.font));
  Promise.all([...families].map((family) => document.fonts.load(`16px "${family}"`))).then(() =>
    charts.forEach((svg) => draw(svg).catch((error) => console.error("tabard: a chart could not be drawn live", error))),
  );
})();
