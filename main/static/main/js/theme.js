/* Theme switch — the initial theme is applied by an inline <head> script before paint.
   This file only handles toggling and persistence (localStorage "trace-theme"). */
(function () {
  "use strict";
  var KEY = "trace-theme";
  var root = document.documentElement;

  function current() { return root.getAttribute("data-theme") === "dark" ? "dark" : "light"; }

  function apply(theme) {
    root.setAttribute("data-theme", theme);
    try { localStorage.setItem(KEY, theme); } catch (e) { /* private mode */ }
    document.querySelectorAll("[data-theme-toggle]").forEach(function (btn) {
      btn.setAttribute("aria-pressed", theme === "dark" ? "true" : "false");
      btn.setAttribute("aria-label", theme === "dark" ? "التبديل إلى الوضع النهاري" : "التبديل إلى الوضع الليلي");
      btn.setAttribute("title", btn.getAttribute("aria-label"));
    });
    window.dispatchEvent(new CustomEvent("trace:themechange", { detail: { theme: theme } }));
  }

  document.addEventListener("click", function (event) {
    var btn = event.target.closest("[data-theme-toggle]");
    if (!btn) return;
    apply(current() === "dark" ? "light" : "dark");
  });

  apply(current());
  // Enable color transitions only after first paint to avoid animated flashes on load.
  window.requestAnimationFrame(function () { root.classList.add("theme-ready"); });
  window.TraceTheme = { current: current, apply: apply };
})();
