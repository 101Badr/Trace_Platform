/* Media: optional hero loop video, explainer video or storyboard, pause controls.
   Videos never autoplay with sound and are skipped for reduced-motion / data-saver users. */
(function () {
  "use strict";
  var reduceMotion = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  var saveData = navigator.connection && navigator.connection.saveData;

  // Hero background loop (only when a CDN URL was configured)
  document.querySelectorAll("video[data-hero-video]").forEach(function (video) {
    var src = video.getAttribute("data-src");
    var toggle = document.querySelector("[data-hero-video-toggle]");
    if (!src || reduceMotion || saveData) { if (toggle) toggle.hidden = true; return; }
    video.src = src;
    video.muted = true;
    video.play().then(function () { video.classList.add("is-playing"); }).catch(function () { if (toggle) toggle.hidden = true; });
    if (toggle) {
      toggle.hidden = false;
      toggle.addEventListener("click", function () {
        if (video.paused) { video.play(); toggle.setAttribute("aria-label", "إيقاف الفيديو"); toggle.innerHTML = '<i data-lucide="pause"></i>'; }
        else { video.pause(); toggle.setAttribute("aria-label", "تشغيل الفيديو"); toggle.innerHTML = '<i data-lucide="play"></i>'; }
        if (window.lucide) window.lucide.createIcons();
      });
    }
  });

  // Storyboard explainer (used when no explainer video file is configured)
  document.querySelectorAll("[data-storyboard]").forEach(function (board) {
    var slides = board.querySelectorAll("[data-slide]");
    var bar = board.querySelector("[data-story-progress]");
    var playBtn = board.querySelector("[data-story-play]");
    var label = board.querySelector("[data-story-count]");
    var index = 0, timer = null, duration = reduceMotion ? 7000 : 5200, started = 0, raf = null;

    function show(i) {
      index = (i + slides.length) % slides.length;
      slides.forEach(function (s, n) { s.classList.toggle("is-active", n === index); s.setAttribute("aria-hidden", n !== index); });
      if (label) label.textContent = (index + 1) + " / " + slides.length;
      started = performance.now();
    }
    function tick(now) {
      var p = Math.min(1, (now - started) / duration);
      if (bar) bar.style.width = ((index + p) / slides.length * 100) + "%";
      if (p >= 1) show(index + 1);
      raf = requestAnimationFrame(tick);
    }
    function play() { if (raf) return; started = performance.now(); raf = requestAnimationFrame(tick); setIcon("pause"); }
    function pause() { if (raf) cancelAnimationFrame(raf); raf = null; setIcon("play"); }
    function setIcon(name) {
      if (!playBtn) return;
      playBtn.innerHTML = '<i data-lucide="' + name + '"></i>';
      playBtn.setAttribute("aria-label", name === "play" ? "تشغيل" : "إيقاف مؤقت");
      if (window.lucide) window.lucide.createIcons();
    }
    if (playBtn) playBtn.addEventListener("click", function () { raf ? pause() : play(); });
    var nextBtn = board.querySelector("[data-story-next]"), prevBtn = board.querySelector("[data-story-prev]");
    if (nextBtn) nextBtn.addEventListener("click", function () { show(index + 1); });
    if (prevBtn) prevBtn.addEventListener("click", function () { show(index - 1); });
    show(0);
    var modal = board.closest(".modal");
    if (modal) {
      new MutationObserver(function () { if (modal.classList.contains("is-open")) { show(0); play(); } else { pause(); } })
        .observe(modal, { attributes: true, attributeFilter: ["class"] });
    } else { play(); }
  });

  // Real explainer <video> inside a modal: pause when the modal closes
  document.querySelectorAll(".modal video").forEach(function (video) {
    video.closest(".modal").addEventListener("trace:modalclose", function () { video.pause(); });
  });
})();
