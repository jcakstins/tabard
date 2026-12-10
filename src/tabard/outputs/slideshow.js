"use strict";
// Present the deck one slide at a time. Next: → ↓ Space Enter PageDown; previous: ← ↑ Backspace PageUp; Home and End;
// N the speaker's notes; F full screen; D light or dark. The address ends in the slide's number (#3), so a link opens
// that slide; a link to a heading's id opens the slide that holds it.
(() => {
  const root = document.documentElement;
  const slides = Array.from(document.querySelectorAll(".slide"));
  const count = document.querySelector("[data-count]");
  let current = -1;

  const show = (index) => {
    const next = Math.max(0, Math.min(slides.length - 1, index));
    if (next === current) return;
    if (current >= 0) slides[current].classList.remove("current");
    current = next;
    slides[current].classList.add("current");
    count.textContent = `${current + 1} / ${slides.length}`;
    history.replaceState(null, "", `#${current + 1}`);
  };

  const fromAddress = () => {
    const name = decodeURIComponent(location.hash.slice(1));
    if (/^\d+$/.test(name)) return Number(name) - 1;
    const target = name ? document.getElementById(name) : null;
    const slide = target ? target.closest(".slide") : null;
    return slide ? slides.indexOf(slide) : 0;
  };

  const toggleNotes = () => {
    const on = root.toggleAttribute("data-notes");
    document.querySelector('[data-action="notes"]').setAttribute("aria-pressed", String(on));
  };

  const actions = {
    next: () => show(current + 1),
    previous: () => show(current - 1),
    first: () => show(0),
    last: () => show(slides.length - 1),
    notes: toggleNotes,
    full: () => (document.fullscreenElement ? document.exitFullscreen() : root.requestFullscreen()),
  };
  const keys = {
    ArrowRight: "next",
    ArrowDown: "next",
    PageDown: "next",
    " ": "next",
    Enter: "next",
    ArrowLeft: "previous",
    ArrowUp: "previous",
    PageUp: "previous",
    Backspace: "previous",
    Home: "first",
    End: "last",
    n: "notes",
    f: "full",
    d: "mode",
  };

  document.addEventListener("keydown", (event) => {
    if (event.altKey || event.ctrlKey || event.metaKey) return;
    if (event.target.closest("button") && (event.key === " " || event.key === "Enter")) return;
    const action = keys[event.key.length === 1 ? event.key.toLowerCase() : event.key];
    if (!action) return;
    event.preventDefault();
    if (action in actions) actions[action]();
    else document.querySelector(`[data-action="${action}"]`)?.click();
  });
  for (const button of document.querySelectorAll("[data-action]")) {
    const action = actions[button.dataset.action];
    if (action) button.addEventListener("click", action);
  }
  window.addEventListener("hashchange", () => show(fromAddress()));
  show(fromAddress());
})();
