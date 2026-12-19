/* ==========================================================================
   TRACE — Intelligent Object Scanner (landing hero).
   An ILLUSTRATIVE demo: it walks through the objects in one photo and shows
   sample report data and sample scores. It does not recognise anything in the
   image — the real matching engine compares report data (matching/engine/).

   - Edit or add items in ITEMS only; the animation logic reads everything from there.
   - Speed: CYCLE_MS below, or data-cycle="5000" on [data-scanner] in the template.
   - Hotspots are in pixels of the ORIGINAL image (IMAGE.w × IMAGE.h). The stage keeps
     that aspect ratio, so frames stay on the right object at every screen size.
   ========================================================================== */
(function () {
  "use strict";

  var IMAGE = { w: 1774, h: 887 };         // main/static/main/images/hero/trace-main-scene.webp
  var CYCLE_MS = 5000;                      // time on each object while auto-playing
  var MANUAL_DWELL = 1.6;                   // a clicked object stays this many cycles
  var FRAME_PAD = 10;                       // frame padding around a hotspot (image px)

  var ITEMS = [
    { id: "car-key", name: "مفتاح سيارة", icon: "key-round", category: "مفاتيح", color: "أسود",
      location: "صالة الانتظار", time: "قبل ساعتين", image: "car-key.webp", score: 94,
      hotspot: { x: 732, y: 650, w: 216, h: 105 } },
    { id: "backpack", name: "حقيبة ظهر", icon: "backpack", category: "حقائب", color: "أسود",
      location: "المبنى الرئيسي", time: "صباح اليوم", image: "backpack.webp", score: 96,
      hotspot: { x: 270, y: 34, w: 598, h: 644 } },
    { id: "smartphone", name: "هاتف ذكي", icon: "smartphone", category: "إلكترونيات", color: "رمادي داكن",
      location: "منطقة الجلوس", time: "قبل 40 دقيقة", image: "smartphone.webp", score: 91,
      hotspot: { x: 978, y: 634, w: 268, h: 92 } },
    { id: "wallet", name: "محفظة جلدية", icon: "wallet", category: "محافظ", color: "أسود",
      location: "الاستقبال", time: "أمس مساءً", image: "wallet.webp", score: 88,
      hotspot: { x: 372, y: 645, w: 342, h: 147 } },
    { id: "earbuds", name: "سماعات لاسلكية", icon: "headphones", category: "إلكترونيات", color: "أبيض",
      location: "قاعة الاجتماعات", time: "قبل 3 ساعات", image: "earbuds.webp", score: 93,
      hotspot: { x: 900, y: 568, w: 116, h: 90 } },
    { id: "watch", name: "ساعة يد", icon: "watch", category: "إكسسوارات", color: "أسود",
      location: "بهو الفندق", time: "صباح اليوم", image: "watch.webp", score: 90,
      hotspot: { x: 918, y: 515, w: 116, h: 75 } }
  ];

  var RING_C = 2 * Math.PI * 26;            // circumference of the score ring (r = 26)
  var reduceMotion = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  function initHeroScanner(root) {
    var el = {
      stage: root.querySelector("[data-scanner-stage]"),
      hotspots: root.querySelector("[data-scanner-hotspots]"),
      hole: root.querySelector("[data-scanner-hole]"),
      corners: root.querySelectorAll("[data-corner]"),
      sweep: root.querySelector("[data-scanner-sweep]"),
      link: root.querySelector("[data-scanner-link]"),
      linkPath: root.querySelector("[data-scanner-link] path"),
      linkDot: root.querySelector("[data-scanner-link] circle"),
      bar: root.querySelector("[data-scanner-bar]"),
      toggle: root.querySelector("[data-scanner-toggle]"),
      card: root.querySelector("[data-scanner-card]"),
      lens: root.querySelector("[data-scanner-lens]"),
      image: root.querySelector("[data-scanner-image]"),
      name: root.querySelector("[data-scanner-name]"),
      attrs: root.querySelector("[data-scanner-attrs]"),
      score: root.querySelector("[data-scanner-score]"),
      ring: root.querySelector("[data-scanner-ring]")
    };
    if (!el.stage || !el.card) return;

    var cycle = parseInt(root.getAttribute("data-cycle"), 10) || CYCLE_MS;
    var imageBase = root.getAttribute("data-image-base") || "";
    var state = { index: -1, paused: {}, cycleStart: 0, cycleLength: cycle, remaining: cycle };
    var timers = { cycle: null, swap: null, score: null, read: null };
    var scoreFrame = null;
    var buttons = [], spots = [];

    function clearTimer(name) { if (timers[name]) { clearTimeout(timers[name]); timers[name] = null; } }
    function isRunning() { return Object.keys(state.paused).length === 0; }

    // ------------------------------------------------------------ build controls from ITEMS
    ITEMS.forEach(function (item, i) {
      var b = document.createElement("button");
      b.type = "button";
      b.className = "scanner-bar__item";
      b.setAttribute("aria-pressed", "false");
      b.setAttribute("aria-label", item.name);
      b.title = item.name;
      b.innerHTML = '<i data-lucide="' + item.icon + '"></i>';
      b.addEventListener("click", function () { selectItem(i, { manual: true }); });
      el.bar.insertBefore(b, el.toggle);
      buttons.push(b);

      var h = item.hotspot, s = document.createElement("button");
      s.type = "button";
      s.className = "scene__spot";
      s.setAttribute("aria-label", "تحليل: " + item.name);
      s.style.left = (h.x / IMAGE.w * 100) + "%";
      s.style.top = (h.y / IMAGE.h * 100) + "%";
      s.style.width = (h.w / IMAGE.w * 100) + "%";
      s.style.height = (h.h / IMAGE.h * 100) + "%";
      s.tabIndex = -1;                      // the bar is the keyboard path; spots are for pointer/touch
      s.addEventListener("click", function () { selectItem(i, { manual: true }); });
      spots.push(s);
    });
    // Big objects first so smaller ones that overlap them stay clickable on top.
    spots.map(function (s, i) { return { s: s, a: ITEMS[i].hotspot.w * ITEMS[i].hotspot.h }; })
      .sort(function (a, b) { return b.a - a.a; })
      .forEach(function (o) { el.hotspots.appendChild(o.s); });
    if (window.lucide) window.lucide.createIcons();
    root.classList.add("is-live");

    // ------------------------------------------------------------ geometry (stage px)
    function frameRect(item) {
      var k = el.stage.getBoundingClientRect().width / IMAGE.w, h = item.hotspot;
      return { x: (h.x - FRAME_PAD) * k, y: (h.y - FRAME_PAD) * k, w: (h.w + FRAME_PAD * 2) * k, h: (h.h + FRAME_PAD * 2) * k };
    }

    function updateHotspot(item, instant) {
      var r = frameRect(item);
      root.classList.toggle("is-instant", !!instant);
      var c = 18;                             // corner bracket size (px), matches CSS
      var pos = { tl: [r.x, r.y], tr: [r.x + r.w - c, r.y], bl: [r.x, r.y + r.h - c], br: [r.x + r.w - c, r.y + r.h - c] };
      el.corners.forEach(function (corner) {
        var p = pos[corner.getAttribute("data-corner")];
        corner.style.transform = "translate3d(" + p[0].toFixed(1) + "px," + p[1].toFixed(1) + "px,0)";
      });
      // Spotlight hole in the dimming mask (SVG user units = image px)
      var h = item.hotspot, pad = FRAME_PAD * 3;
      el.hole.style.transform = "translate(" + (h.x - pad) + "px," + (h.y - pad) + "px) scale(" + (h.w + pad * 2) + "," + (h.h + pad * 2) + ")";
      // One soft scan line across the frame
      if (!reduceMotion && !instant && el.sweep) {
        el.sweep.classList.remove("is-running");
        el.sweep.style.setProperty("--sx", r.x + "px");
        el.sweep.style.setProperty("--sy", r.y + "px");
        el.sweep.style.setProperty("--sw", r.w + "px");
        el.sweep.style.setProperty("--sh", r.h + "px");
        void el.sweep.offsetWidth;            // restart the CSS animation
        el.sweep.classList.add("is-running");
      }
      if (instant) requestAnimationFrame(function () { root.classList.remove("is-instant"); });
    }

    // Thin animated line from the object to the focus window (only when the card floats over the scene).
    function updateLink(item, animate) {
      if (!el.link) return;
      var floating = getComputedStyle(el.card).position === "absolute";
      el.link.classList.toggle("is-hidden", !floating);
      if (!floating) return;
      var base = el.link.getBoundingClientRect(), st = el.stage.getBoundingClientRect();
      var lens = el.lens.getBoundingClientRect(), r = frameRect(item);
      var fx = st.left - base.left + r.x, fy = st.top - base.top + r.y;
      var lx = lens.left - base.left, ly = lens.top - base.top;
      var card = el.card.getBoundingClientRect();
      var cardLeft = card.left - base.left, cardBottom = card.bottom - base.top;
      var a, b, c1, c2;
      if (fy > cardBottom + 6) {                  // object below the card: frame top → card edge under the window
        a = { x: fx + r.w / 2, y: fy };
        b = { x: lx + lens.width / 2, y: cardBottom };
        var dy = (a.y - b.y) * 0.5;
        c1 = { x: a.x, y: a.y - dy }; c2 = { x: b.x, y: b.y + dy };
      } else if (fx + r.w < cardLeft - 12) {  // object beside the card: frame side → card edge level with the window
        a = { x: fx + r.w, y: fy + r.h * 0.35 };
        b = { x: cardLeft, y: ly + lens.height / 2 };
        var dx = Math.max(24, (b.x - a.x) * 0.5);
        c1 = { x: a.x + dx * 0.4, y: a.y - Math.abs(a.y - b.y) * 0.6 }; c2 = { x: b.x - dx, y: b.y };
      } else {                                // object tucked under the card: no room for a line
        el.link.classList.add("is-hidden");
        return;
      }
      function pt(p) { return p.x.toFixed(1) + " " + p.y.toFixed(1); }
      var d = "M" + pt(a) + " C" + pt(c1) + " " + pt(c2) + " " + pt(b);
      el.linkPath.setAttribute("d", d);
      el.linkDot.setAttribute("cx", a.x.toFixed(1));
      el.linkDot.setAttribute("cy", a.y.toFixed(1));
      var len = el.linkPath.getTotalLength();
      el.link.classList.add("is-instant");
      el.linkPath.style.strokeDasharray = len;
      el.linkPath.style.strokeDashoffset = animate && !reduceMotion ? len : 0;
      void el.linkPath.getBoundingClientRect();
      el.link.classList.remove("is-instant");
      if (animate && !reduceMotion) el.linkPath.style.strokeDashoffset = 0;
    }

    function updatePreview(item) {
      el.image.src = imageBase + item.image;
      el.image.alt = "صورة مقربة: " + item.name;
      el.name.textContent = item.name;
    }

    function updateAnalysis(item) {
      var rows = [["الفئة", item.category], ["اللون", item.color], ["الموقع", item.location], ["الوقت", item.time]];
      el.attrs.innerHTML = "";
      rows.forEach(function (row) {
        var div = document.createElement("div");
        var dt = document.createElement("dt"), dd = document.createElement("dd");
        dt.textContent = row[0]; dd.textContent = row[1];
        div.appendChild(dt); div.appendChild(dd);
        el.attrs.appendChild(div);
      });
    }

    function animateScore(target) {
      if (scoreFrame) cancelAnimationFrame(scoreFrame);
      el.ring.style.strokeDashoffset = (RING_C * (1 - target / 100)).toFixed(2);
      if (reduceMotion) { el.score.textContent = target; return; }
      var start = null, dur = 1000;
      function step(now) {
        if (start === null) start = now;
        var t = Math.min(1, (now - start) / dur), eased = 1 - Math.pow(1 - t, 3);
        el.score.textContent = Math.round(target * eased);
        if (t < 1) scoreFrame = requestAnimationFrame(step);
      }
      scoreFrame = requestAnimationFrame(step);
    }

    function resetScore() {
      if (scoreFrame) cancelAnimationFrame(scoreFrame);
      root.classList.add("is-instant-score");
      el.ring.style.strokeDashoffset = RING_C.toFixed(2);
      el.score.textContent = "0";
      void el.ring.getBoundingClientRect();
      root.classList.remove("is-instant-score");
    }

    // ------------------------------------------------------------ selection + cycle
    function scheduleNext(length) {
      clearTimer("cycle");
      state.cycleLength = length;
      state.remaining = length;
      if (isRunning()) {
        state.cycleStart = Date.now();
        timers.cycle = setTimeout(nextItem, length);
      }
    }

    function selectItem(index, opts) {
      opts = opts || {};
      var first = state.index === -1;
      var item = ITEMS[index];
      clearTimer("swap"); clearTimer("score");
      state.index = index;
      buttons.forEach(function (b, i) {
        b.setAttribute("aria-pressed", i === index ? "true" : "false");
        b.classList.toggle("is-active", i === index);
      });
      spots.forEach(function (s, i) { s.classList.toggle("is-active", i === index); });
      el.card.setAttribute("aria-live", opts.manual ? "polite" : "off");

      updateHotspot(item, first);
      el.card.classList.remove("is-ready");    // fade the old analysis out
      if (el.link) el.link.classList.remove("is-ready");
      var swapDelay = first || reduceMotion ? 0 : 360;
      timers.swap = setTimeout(function () {
        updatePreview(item);
        updateAnalysis(item);
        resetScore();
        updateLink(item, true);
        requestAnimationFrame(function () {
          el.card.classList.add("is-ready");
          if (el.link) el.link.classList.add("is-ready");
        });
        timers.score = setTimeout(function () { animateScore(item.score); }, reduceMotion ? 0 : 650);
      }, swapDelay);
      scheduleNext(opts.manual ? Math.round(cycle * MANUAL_DWELL) : cycle);
    }

    function nextItem() { selectItem((state.index + 1) % ITEMS.length); }

    function pauseScanner(reason) {
      var wasRunning = isRunning();
      state.paused[reason] = true;
      if (wasRunning && timers.cycle) {
        state.remaining = Math.max(400, state.cycleLength - (Date.now() - state.cycleStart));
        clearTimer("cycle");
      }
      syncToggle();
    }

    function resumeScanner(reason) {
      if (!state.paused[reason]) return;
      delete state.paused[reason];
      if (isRunning() && !timers.cycle && state.index !== -1) {
        state.cycleStart = Date.now();
        state.cycleLength = state.remaining;
        timers.cycle = setTimeout(nextItem, state.remaining);
      }
      syncToggle();
    }

    function syncToggle() {
      if (!el.toggle) return;
      var stopped = state.paused.user || state.paused.reduced;
      el.toggle.setAttribute("aria-pressed", stopped ? "true" : "false");
      el.toggle.setAttribute("aria-label", stopped ? "تشغيل الاستعراض التلقائي" : "إيقاف الاستعراض التلقائي");
      el.toggle.title = el.toggle.getAttribute("aria-label");
      el.toggle.innerHTML = '<i data-lucide="' + (stopped ? "play" : "pause") + '"></i>';
      if (window.lucide) window.lucide.createIcons();
    }

    if (el.toggle) el.toggle.addEventListener("click", function () {
      if (state.paused.user || state.paused.reduced) {
        delete state.paused.reduced;
        resumeScanner("user");
        if (isRunning() && !timers.cycle) scheduleNext(cycle);
        syncToggle();
      } else {
        pauseScanner("user");
      }
    });

    // Reading the analysis pauses the cycle (mouse, keyboard focus or a tap).
    el.card.addEventListener("mouseenter", function () { pauseScanner("reading"); });
    el.card.addEventListener("mouseleave", function () { resumeScanner("reading"); });
    el.card.addEventListener("focusin", function () { pauseScanner("reading"); });
    el.card.addEventListener("focusout", function () { resumeScanner("reading"); });
    el.card.addEventListener("pointerdown", function (e) {
      if (e.pointerType === "mouse") return;
      pauseScanner("reading");
      clearTimer("read");
      timers.read = setTimeout(function () { resumeScanner("reading"); }, 8000);
    });

    // Only animate while the hero is on screen and the tab is visible.
    if ("IntersectionObserver" in window) {
      new IntersectionObserver(function (entries) {
        entries.forEach(function (e) { if (e.isIntersecting) resumeScanner("offscreen"); else pauseScanner("offscreen"); });
      }, { threshold: 0.15 }).observe(root);
    }
    document.addEventListener("visibilitychange", function () {
      if (document.hidden) pauseScanner("hidden"); else resumeScanner("hidden");
    });

    // Keep frames and the link glued to the objects when the layout changes size.
    var resizeFrame = null;
    function relayout() {
      if (resizeFrame) cancelAnimationFrame(resizeFrame);
      resizeFrame = requestAnimationFrame(function () {
        if (state.index === -1) return;
        updateHotspot(ITEMS[state.index], true);
        updateLink(ITEMS[state.index], false);
      });
    }
    if ("ResizeObserver" in window) { var ro = new ResizeObserver(relayout); ro.observe(root); ro.observe(el.stage); }
    else window.addEventListener("resize", relayout);

    if (reduceMotion) state.paused.reduced = true;   // no auto-play; the visitor can still pick objects or press play
    syncToggle();
    var startWhenReady = function () { selectItem(0); };
    var img = el.stage.querySelector("img");
    if (img && !img.complete) img.addEventListener("load", startWhenReady, { once: true });
    else startWhenReady();
  }

  document.querySelectorAll("[data-scanner]").forEach(initHeroScanner);
})();
