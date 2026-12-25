"use strict";
// Present the deck one slide at a time. Each control button names its key (aria-keyshortcuts, written by the page's
// writer): Home first slide, ← previous, → next, O all slides, N the speaker's notes, D light or dark, F full screen.
// Also next: ↓ Space Enter PageDown; previous: ↑ Backspace PageUp; End the last slide. In the overview the arrows and
// Home and End move between the slides, Enter or a click opens one, Escape (or O) closes it. The address ends in the
// slide's number (#3), so a link opens that slide; a link to a heading's id opens the slide that holds it.
(() => {
  const root = document.documentElement;
  const slides = Array.from(document.querySelectorAll(".slide"));
  const picks = Array.from(document.querySelectorAll(".pick"));
  const count = document.querySelector("[data-count]");
  const control = (action) => document.querySelector(`[data-action="${action}"]`);
  const pressed = (action, on) => control(action)?.setAttribute("aria-pressed", String(on));
  let current = -1;

  const show = (index) => {
    const next = Math.max(0, Math.min(slides.length - 1, index));
    if (next === current) return;
    if (current >= 0) {
      slides[current].classList.remove("current");
      picks[current].removeAttribute("aria-current");
    }
    current = next;
    slides[current].classList.add("current");
    picks[current].setAttribute("aria-current", "true");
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

  const overviewOpen = () => root.hasAttribute("data-overview");
  const overview = (open) => {
    root.toggleAttribute("data-overview", open);
    pressed("overview", open);
    (open ? picks[current] : control("overview")).focus();
  };

  const actions = {
    next: () => show(current + 1),
    previous: () => show(current - 1),
    first: () => show(0),
    last: () => show(slides.length - 1),
    overview: () => overview(!overviewOpen()),
    notes: () => pressed("notes", root.toggleAttribute("data-notes")),
    full: () => (document.fullscreenElement ? document.exitFullscreen() : root.requestFullscreen()),
  };
  const name = (key) => (key.length === 1 ? key.toLowerCase() : key);
  const keys = {
    ...Object.fromEntries(
      Array.from(document.querySelectorAll("[aria-keyshortcuts]"), (button) => [
        name(button.getAttribute("aria-keyshortcuts")),
        button.dataset.action,
      ]),
    ),
    ArrowDown: "next",
    PageDown: "next",
    " ": "next",
    Enter: "next",
    ArrowUp: "previous",
    PageUp: "previous",
    Backspace: "previous",
    End: "last",
  };

  // In the overview a key moves the focus over the slides' pictures, as they lie in rows.
  const across = () => {
    const tops = picks.map((pick) => Math.round(pick.getBoundingClientRect().top));
    return tops.filter((top) => top === tops[0]).length;
  };
  const overviewKey = (key, at) => {
    const step = { ArrowRight: 1, ArrowLeft: -1, ArrowDown: across(), ArrowUp: -across() }[key];
    if (step !== undefined) return Math.max(0, Math.min(picks.length - 1, at + step));
    return { Home: 0, End: picks.length - 1 }[key];
  };

  document.addEventListener("keydown", (event) => {
    if (event.altKey || event.ctrlKey || event.metaKey) return;
    if (overviewOpen()) {
      if (event.key === "Escape") {
        event.preventDefault();
        overview(false);
        return;
      }
      const at = picks.indexOf(document.activeElement);
      const to = at >= 0 ? overviewKey(event.key, at) : undefined;
      if (to !== undefined) {
        event.preventDefault();
        picks[to].focus();
        return;
      }
    }
    if (event.target.closest("button") && (event.key === " " || event.key === "Enter")) return;
    const action = keys[name(event.key)];
    if (!action) return;
    event.preventDefault();
    if (action in actions) actions[action]();
    else control(action)?.click();
  });
  for (const button of document.querySelectorAll("[data-action]")) {
    const action = actions[button.dataset.action];
    if (action) button.addEventListener("click", action);
  }
  for (const pick of picks) {
    pick.addEventListener("click", () => {
      show(Number(pick.dataset.slide) - 1);
      overview(false);
    });
  }
  document.addEventListener("fullscreenchange", () => pressed("full", document.fullscreenElement !== null));
  window.addEventListener("hashchange", () => show(fromAddress()));
  show(fromAddress());
})();
