/* Bootstraps icons, toasts, reveal-on-scroll and score animations. */
(function () {
  "use strict";
  if (window.lucide) window.lucide.createIcons();

  // ---------------------------------------------------------------- Toasts
  var region = document.querySelector(".toasts");
  var icons = { success: "check-circle-2", warning: "alert-triangle", danger: "x-circle", info: "info" };
  function dismiss(toast) {
    toast.classList.add("is-leaving");
    setTimeout(function () { toast.remove(); }, 260);
  }
  function arm(toast) {
    var close = toast.querySelector(".toast__close");
    if (close) close.addEventListener("click", function () { dismiss(toast); });
    var timeout = toast.classList.contains("toast--danger") ? 9000 : 6000;
    var timer = setTimeout(function () { dismiss(toast); }, timeout);
    toast.addEventListener("mouseenter", function () { clearTimeout(timer); });
  }
  if (region) region.querySelectorAll(".toast").forEach(arm);
  window.TraceToast = function (message, tone) {
    if (!region) return;
    tone = tone || "info";
    var toast = document.createElement("div");
    toast.className = "toast toast--" + tone;
    toast.setAttribute("role", tone === "danger" ? "alert" : "status");
    toast.innerHTML = '<span class="toast__icon"><i data-lucide="' + (icons[tone] || "info") + '"></i></span><div></div>' +
      '<button type="button" class="toast__close" aria-label="إغلاق"><i data-lucide="x" class="icon-sm"></i></button>';
    toast.querySelector("div").textContent = message;
    region.appendChild(toast);
    if (window.lucide) window.lucide.createIcons();
    arm(toast);
  };

  // ---------------------------------------------------------------- Score rings & meters
  function animateScores(scope) {
    (scope || document).querySelectorAll("[data-ring]").forEach(function (bar) {
      var target = bar.getAttribute("data-ring");
      requestAnimationFrame(function () { bar.style.strokeDashoffset = target; });
    });
    (scope || document).querySelectorAll("[data-meter]").forEach(function (bar) {
      var target = bar.getAttribute("data-meter");
      requestAnimationFrame(function () { bar.style.width = target + "%"; });
    });
  }

  // ---------------------------------------------------------------- Reveal on scroll
  var reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  var revealItems = document.querySelectorAll(".reveal");
  if (!reduce && "IntersectionObserver" in window && revealItems.length) {
    document.documentElement.classList.add("reveal-ready");
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        if (entry.isIntersecting) {
          entry.target.classList.add("is-visible");
          animateScores(entry.target);
          io.unobserve(entry.target);
        }
      });
    }, { rootMargin: "0px 0px -8% 0px", threshold: 0.08 });
    revealItems.forEach(function (el) { io.observe(el); });
    // Safety net: never leave content hidden.
    setTimeout(function () { revealItems.forEach(function (el) { el.classList.add("is-visible"); }); animateScores(); }, 2500);
  }
  window.addEventListener("load", function () { animateScores(); });
  setTimeout(animateScores, 120);
})();
