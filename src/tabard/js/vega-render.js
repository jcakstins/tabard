"use strict";
// tabard's chart renderer in V8 (engine.render_chart): Vega-Lite compiles a spec, Vega draws it as SVG, and the width of
// every text comes from a table Python fills with Typst's shaping (engine.measure), so a chart is laid out with the
// widths its text is drawn at. V8 cannot call Python while Vega lays out, so a render that meets a text the table lacks
// records it and uses an estimate; Python measures what was missed and renders again until nothing is.
(() => {
  const widths = new Map(); // "fonts key|[text, family, size, weight]" -> width in points
  let missed = new Map();
  const weights = { normal: 400, bold: 700 }; // CSS Fonts: the keywords' numeric weights
  const weight = (value) => (value == null ? 400 : (weights[value] ?? (Number(value) || 400)));
  let fonts = "";

  // Vega calls this for each text's bounds and for each prefix it tries while truncating a text to its limit. It must
  // not call Vega's estimateWidth, which truncates and so calls back here, and it caps a width at the text's limit, as
  // Vega's own canvas measuring does in effect: the drawn text is cut to fit it.
  vega.textMetrics.width = (item, text) => {
    const line = text == null ? "" : String(text).trim();
    const size = item.fontSize != null ? +item.fontSize || 0 : 11; // Vega's default size
    if (!line || size <= 0) return 0;
    const shaped = [line, String(item.font), size, weight(item.fontWeight)];
    const key = `${fonts}|${JSON.stringify(shaped)}`;
    let width = widths.get(key);
    if (width === undefined) {
      missed.set(key, shaped);
      width = 0.8 * line.length * size; // Vega's own estimate, for this pass only
    }
    return item.limit > 0 ? Math.min(width, item.limit) : width;
  };

  globalThis.tabardChart = {
    // Store the widths Python measured for the texts the last render missed, in its order.
    learn(measured) {
      [...missed.keys()].forEach((key, index) => widths.set(key, measured[index]));
    },
    // Draw `spec` (Vega-Lite JSON) with the widths known for the font files `key` names: the SVG, how far right and
    // down Vega drew in it (past its size where a mark is placed in pixels beyond it), the texts the table lacked, and
    // what Vega-Lite and Vega reported.
    async render(spec, key) {
      fonts = key;
      missed = new Map();
      const warnings = [];
      const errors = [];
      const logger = {
        level() {
          return this;
        },
        error: (...message) => errors.push(message.map(String).join(" ")),
        warn: (...message) => {
          const text = message.map(String).join(" ");
          // a drawing has no window for a chart's interactions to listen to: they work in an HTML page, not a problem
          if (!text.startsWith("Can not resolve event source")) warnings.push(text);
        },
        info() {},
        debug() {},
      };
      let svg = "";
      let reach = [0, 0];
      try {
        const compiled = vegaLite.compile(JSON.parse(spec), { logger }).spec;
        const view = new vega.View(vega.parse(compiled), { renderer: "none", logger });
        await view.runAsync();
        vega.resetSVGDefIds(); // ids count from 1 in every drawing: the same spec, the same bytes
        svg = await view.toSVG();
        // the SVG sets the scene at its padding and origin
        const [[x, y], padding, bounds] = [view.origin(), view.padding(), view.scenegraph().root.bounds];
        reach = [padding.left + x + bounds.x2, padding.top + y + bounds.y2];
        view.finalize();
      } catch (error) {
        errors.push(String(error && error.message ? error.message : error));
      }
      return JSON.stringify({ svg, reach, missed: [...missed.values()], warnings, errors });
    },
  };
})();
