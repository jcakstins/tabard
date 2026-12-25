// The tooltips of an image's markers in an HTML page (markers.draw with live=True). A marker is a group `g.marker` in the
// image's SVG with its note as `data-tooltip`: pointed at, it shows the note in a box by it, in the page's own look
// (the custom properties of the roles and the caption's size); Escape hides it. The legend under the image lists every
// note as text, which is what a keyboard or a screen reader reads: a marker is not a stop of its own.
(() => {
  if (document.getElementById("tabard-marker-tooltip")) return; // another run of this script has set it up
  const tip = document.createElement("div");
  tip.id = "tabard-marker-tooltip";
  tip.setAttribute("role", "tooltip");
  tip.style.cssText =
    "position: fixed; display: none; z-index: 10; white-space: pre-line; max-width: 40ch; pointer-events: none;" +
    "background: var(--color-surface); color: var(--color-text); border: calc(var(--space-rule) * var(--rem)) solid var(--color-border);" +
    "border-radius: calc(var(--space-radius) * var(--rem)); padding: calc(var(--space-cell) * var(--rem));" +
    "font: calc(var(--text-caption-size) * var(--rem)) var(--font-body);";
  document.body.append(tip);
  const marker = (event) => event.target.closest?.("g.marker[data-tooltip]");
  const hide = () => {
    tip.style.display = "none";
  };
  document.addEventListener("pointerover", (event) => {
    const found = marker(event);
    if (!found) return;
    tip.textContent = found.dataset.tooltip;
    tip.style.display = "block";
    const at = found.getBoundingClientRect();
    const room = tip.getBoundingClientRect();
    // above the marker, centred on it, kept inside the window; below it where there is no room above
    const left = Math.min(Math.max(0, at.left + at.width / 2 - room.width / 2), window.innerWidth - room.width);
    const top = at.top - room.height - 4 >= 0 ? at.top - room.height - 4 : at.bottom + 4;
    tip.style.left = `${left}px`;
    tip.style.top = `${top}px`;
  });
  document.addEventListener("pointerout", (event) => {
    if (marker(event)) hide();
  });
  document.addEventListener("scroll", hide, { passive: true, capture: true });
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") hide();
  });
})();
