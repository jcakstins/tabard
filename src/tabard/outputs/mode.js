"use strict";
// The light and dark switch: each button with data-action="mode" flips the page between the brand's two modes. The
// page starts in the mode its root names (data-mode), else in the reader's own setting, which it follows until switched.
(() => {
  const root = document.documentElement;
  const system = matchMedia("(prefers-color-scheme: dark)");
  const buttons = document.querySelectorAll('[data-action="mode"]');
  const dark = () => (root.dataset.mode ? root.dataset.mode === "dark" : system.matches);
  const show = () => buttons.forEach((button) => button.setAttribute("aria-pressed", String(dark())));
  buttons.forEach((button) =>
    button.addEventListener("click", () => {
      root.dataset.mode = dark() ? "light" : "dark";
      show();
    }),
  );
  system.addEventListener("change", show);
  show();
})();
