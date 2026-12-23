// @ts-check
// The light, system and dark theme switch (PDL-173, ADR-0008), on every page.
// Base.astro loads it in <head> without defer, so the chosen theme is set
// before the first paint. The choice stays in this browser: localStorage key
// "tema" holds "light" or "dark", and no key means the system setting.
(() => {
  const KEY = "tema";
  const root = document.documentElement;
  let current = "system";

  /** @param {unknown} value */
  const clean = (value) => (value === "light" || value === "dark" ? value : "system");

  const read = () => {
    try {
      return clean(localStorage.getItem(KEY));
    } catch {
      return current; // storage blocked: keep this page's choice
    }
  };

  /** @returns {NodeListOf<HTMLButtonElement>} */
  const buttons = () => document.querySelectorAll("button[data-tema]");

  /** @param {string} theme */
  const apply = (theme) => {
    current = theme;
    root.dataset["theme"] = theme;
    for (const b of buttons()) b.setAttribute("aria-pressed", String(b.dataset["tema"] === theme));
  };

  apply(read());
  document.addEventListener("DOMContentLoaded", () => {
    apply(read());
    for (const b of buttons()) {
      b.addEventListener("click", () => {
        const theme = clean(b.dataset["tema"]);
        try {
          if (theme === "system") localStorage.removeItem(KEY);
          else localStorage.setItem(KEY, theme);
        } catch {
          // Storage blocked: the choice holds on this page only.
        }
        apply(theme);
      });
    }
  });
  // Another tab changed the choice, or the browser brought this page back.
  addEventListener("storage", () => apply(read()));
  addEventListener("pageshow", (e) => e.persisted && apply(read()));
})();
