/* Navbar, mobile menu, sidebar, dropdowns, landing section tracking, small toggles. */
(function () {
  "use strict";

  // Sticky navbar border on scroll
  var navbar = document.querySelector(".navbar");
  if (navbar) {
    var onScroll = function () { navbar.classList.toggle("is-scrolled", window.scrollY > 8); };
    window.addEventListener("scroll", onScroll, { passive: true });
    onScroll();
  }

  // Generic disclosure toggles: [data-toggle="#target"]
  document.addEventListener("click", function (event) {
    var trigger = event.target.closest("[data-toggle]");
    if (!trigger) return;
    var target = document.querySelector(trigger.getAttribute("data-toggle"));
    if (!target) return;
    var open = target.hasAttribute("hidden");
    target.toggleAttribute("hidden", !open);
    trigger.setAttribute("aria-expanded", open ? "true" : "false");
  });

  // Sidebar (tablet / mobile)
  var sidebar = document.querySelector(".sidebar");
  var backdrop = document.querySelector(".sidebar-backdrop");
  function setSidebar(open) {
    if (!sidebar) return;
    sidebar.classList.toggle("is-open", open);
    if (backdrop) backdrop.classList.toggle("is-open", open);
    document.querySelectorAll("[data-sidebar-toggle]").forEach(function (b) { b.setAttribute("aria-expanded", open ? "true" : "false"); });
  }
  document.addEventListener("click", function (event) {
    if (event.target.closest("[data-sidebar-toggle]")) { setSidebar(!sidebar.classList.contains("is-open")); }
    else if (event.target.classList && event.target.classList.contains("sidebar-backdrop")) { setSidebar(false); }
  });

  // Dropdowns
  function closeDropdowns(except) {
    document.querySelectorAll(".dropdown.is-open").forEach(function (d) {
      if (d !== except) {
        d.classList.remove("is-open");
        var t = d.querySelector("[data-dropdown]");
        if (t) t.setAttribute("aria-expanded", "false");
      }
    });
  }
  document.addEventListener("click", function (event) {
    var trigger = event.target.closest("[data-dropdown]");
    if (trigger) {
      var dropdown = trigger.closest(".dropdown");
      var willOpen = !dropdown.classList.contains("is-open");
      closeDropdowns(dropdown);
      dropdown.classList.toggle("is-open", willOpen);
      trigger.setAttribute("aria-expanded", willOpen ? "true" : "false");
      return;
    }
    if (!event.target.closest(".dropdown__menu")) closeDropdowns(null);
  });
  document.addEventListener("keydown", function (event) {
    if (event.key === "Escape") { closeDropdowns(null); setSidebar(false); }
  });

  // Landing: highlight the nav link of the visible section
  var sectionLinks = document.querySelectorAll(".navbar__link[href^='#']");
  if (sectionLinks.length && "IntersectionObserver" in window) {
    var map = {};
    sectionLinks.forEach(function (link) { map[link.getAttribute("href").slice(1)] = link; });
    var observer = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        if (entry.isIntersecting && map[entry.target.id]) {
          sectionLinks.forEach(function (l) { l.classList.remove("is-active"); });
          map[entry.target.id].classList.add("is-active");
        }
      });
    }, { rootMargin: "-45% 0px -50% 0px" });
    Object.keys(map).forEach(function (id) { var el = document.getElementById(id); if (el) observer.observe(el); });
  }

  // "How it works" interactive steps
  document.querySelectorAll("[data-how]").forEach(function (root) {
    var steps = root.querySelectorAll("[data-how-step]");
    var scenes = root.querySelectorAll("[data-how-scene]");
    function activate(index) {
      steps.forEach(function (s, i) { s.classList.toggle("is-active", i === index); s.setAttribute("aria-selected", i === index); });
      scenes.forEach(function (s, i) { s.classList.toggle("is-active", i === index); });
    }
    steps.forEach(function (step, index) {
      step.addEventListener("click", function () { activate(index); });
      step.addEventListener("mouseenter", function () { activate(index); });
    });
  });

  // Compare page: mobile switcher between lost / found columns
  document.querySelectorAll("[data-compare-switch]").forEach(function (group) {
    var pair = document.querySelector(group.getAttribute("data-compare-switch"));
    group.querySelectorAll("button[data-show]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        pair.setAttribute("data-show", btn.getAttribute("data-show"));
        group.querySelectorAll("button").forEach(function (b) {
          b.classList.toggle("is-active", b === btn); b.setAttribute("aria-pressed", b === btn);
        });
      });
    });
  });

  // Video modal: switch between the intro film and the explainer; pause what is hidden.
  document.querySelectorAll("[data-video-tabs]").forEach(function (group) {
    var box = document.querySelector(group.getAttribute("data-video-tabs"));
    if (!box) return;
    group.querySelectorAll("button[data-video]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        var key = btn.getAttribute("data-video");
        box.querySelectorAll("[data-video-panel]").forEach(function (panel) {
          var show = panel.getAttribute("data-video-panel") === key;
          panel.hidden = !show;
          if (!show) panel.querySelectorAll("video").forEach(function (v) { v.pause(); });
        });
        group.querySelectorAll("button").forEach(function (b) {
          b.classList.toggle("is-active", b === btn); b.setAttribute("aria-pressed", b === btn);
        });
      });
    });
  });
  document.querySelectorAll(".modal").forEach(function (modal) {
    modal.addEventListener("trace:modalclose", function () {
      modal.querySelectorAll("video").forEach(function (v) { v.pause(); });
    });
  });

  // Gallery thumbnails
  document.querySelectorAll("[data-gallery]").forEach(function (gallery) {
    var main = gallery.querySelector("[data-gallery-main]");
    gallery.querySelectorAll("[data-gallery-thumb]").forEach(function (thumb) {
      thumb.addEventListener("click", function () {
        main.src = thumb.getAttribute("data-gallery-thumb");
        gallery.querySelectorAll("[data-gallery-thumb]").forEach(function (t) { t.classList.toggle("is-active", t === thumb); });
      });
    });
  });

  // Copy to clipboard: [data-copy="text"]
  document.addEventListener("click", function (event) {
    var btn = event.target.closest("[data-copy]");
    if (!btn || !navigator.clipboard) return;
    navigator.clipboard.writeText(btn.getAttribute("data-copy")).then(function () {
      if (window.TraceToast) window.TraceToast("تم النسخ إلى الحافظة.", "success");
    });
  });

  // Remember the reports view mode (grid / table)
  document.querySelectorAll("[data-view-mode]").forEach(function (link) {
    link.addEventListener("click", function () {
      try { localStorage.setItem("trace-report-view", link.getAttribute("data-view-mode")); } catch (e) {}
    });
  });
})();
