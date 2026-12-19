/* Forms: password visibility, multi-step wizard over a Django form, drag & drop images,
   live review summary, loading states. The server always re-validates everything. */
(function () {
  "use strict";

  // Password show / hide
  document.addEventListener("click", function (event) {
    var btn = event.target.closest("[data-password-toggle]");
    if (!btn) return;
    var input = document.getElementById(btn.getAttribute("data-password-toggle"));
    if (!input) return;
    var show = input.type === "password";
    input.type = show ? "text" : "password";
    btn.setAttribute("aria-pressed", show ? "true" : "false");
    btn.setAttribute("aria-label", show ? "إخفاء كلمة المرور" : "إظهار كلمة المرور");
    btn.innerHTML = '<i data-lucide="' + (show ? "eye-off" : "eye") + '"></i>';
    if (window.lucide) window.lucide.createIcons();
  });

  // Loading state on submit (only after the browser accepted the form)
  document.addEventListener("submit", function (event) {
    var form = event.target;
    if (event.defaultPrevented || !form.matches("[data-loading]")) return;
    var button = event.submitter || form.querySelector("[type=submit]");
    if (button) { button.classList.add("is-loading"); button.setAttribute("aria-busy", "true"); }
  });

  // ---------------------------------------------------------------- Wizard
  document.querySelectorAll("[data-wizard]").forEach(function (form) {
    var steps = Array.prototype.slice.call(form.querySelectorAll("[data-step]"));
    var indicators = form.querySelectorAll("[data-step-indicator]");
    var prev = form.querySelector("[data-wizard-prev]");
    var next = form.querySelector("[data-wizard-next]");
    var submit = form.querySelector("[data-wizard-submit]");
    var counter = form.querySelector("[data-step-counter]");
    var index = 0;

    function fieldsOf(step) { return step.querySelectorAll("input, select, textarea"); }

    function show(i) {
      index = Math.max(0, Math.min(i, steps.length - 1));
      steps.forEach(function (s, n) { s.classList.toggle("is-active", n === index); });
      indicators.forEach(function (ind, n) {
        ind.classList.toggle("is-current", n === index);
        ind.classList.toggle("is-done", n < index);
        if (n === index) ind.setAttribute("aria-current", "step"); else ind.removeAttribute("aria-current");
      });
      prev.hidden = index === 0;
      next.hidden = index === steps.length - 1;
      submit.hidden = index !== steps.length - 1;
      if (counter) counter.textContent = (index + 1) + " / " + steps.length;
      if (index === steps.length - 1) fillReview();
      var heading = steps[index].querySelector("h2");
      if (heading) { heading.setAttribute("tabindex", "-1"); heading.focus({ preventScroll: true }); }
      var top = form.getBoundingClientRect().top + window.scrollY - 90;
      if (window.scrollY > top) window.scrollTo({ top: top, behavior: "smooth" });
    }

    function validStep(step) {
      var ok = true;
      fieldsOf(step).forEach(function (field) {
        if (ok && field.willValidate && !field.checkValidity()) { field.reportValidity(); ok = false; }
      });
      return ok;
    }

    next.addEventListener("click", function () { if (validStep(steps[index])) show(index + 1); });
    prev.addEventListener("click", function () { show(index - 1); });
    indicators.forEach(function (ind, n) {
      ind.addEventListener("click", function () {
        if (n < index) { show(n); return; }
        for (var k = index; k < n; k++) { if (!validStep(steps[k])) { show(k); return; } }
        show(n);
      });
    });
    form.addEventListener("keydown", function (event) {
      if (event.key === "Enter" && event.target.tagName === "INPUT" && index < steps.length - 1) {
        event.preventDefault(); next.click();
      }
    });

    function valueOf(name) {
      var fields = form.querySelectorAll("[name='" + name + "']");
      if (!fields.length) return "";
      var field = fields[0];
      if (field.type === "radio") {
        var checked = form.querySelector("[name='" + name + "']:checked");
        if (!checked) return "";
        var label = checked.closest("label");
        return label ? (label.getAttribute("data-label") || label.textContent.trim()) : checked.value;
      }
      if (field.tagName === "SELECT") return field.value ? field.options[field.selectedIndex].text : "";
      if (field.type === "datetime-local" && field.value) return field.value.replace("T", " ");
      return field.value.trim();
    }
    function fillReview() {
      form.querySelectorAll("[data-review]").forEach(function (el) {
        var value = valueOf(el.getAttribute("data-review"));
        el.textContent = value || "—";
      });
      var imagesCount = form.querySelector("[data-review-images]");
      var input = form.querySelector("input[type=file][multiple]");
      if (imagesCount && input) imagesCount.textContent = input.files.length + " صورة جديدة";
    }

    // Start on the first step with a server-side error (keeps valid input visible).
    var firstError = steps.findIndex(function (s) { return s.querySelector(".has-error, .form-errors"); });
    form.classList.remove("no-js");
    show(firstError >= 0 ? firstError : 0);
    indicators.forEach(function (ind, n) { if (steps[n] && steps[n].querySelector(".has-error")) ind.classList.add("has-error"); });
  });

  // ---------------------------------------------------------------- Dropzone
  document.querySelectorAll("[data-dropzone]").forEach(function (zone) {
    var input = zone.querySelector("input[type=file]");
    var list = document.querySelector(zone.getAttribute("data-dropzone"));
    var max = parseInt(zone.getAttribute("data-max") || "6", 10);
    var maxBytes = parseInt(zone.getAttribute("data-max-mb") || "5", 10) * 1024 * 1024;
    var files = [];
    if (!input || typeof DataTransfer === "undefined") return;

    function sync() {
      var dt = new DataTransfer();
      files.forEach(function (f) { dt.items.add(f); });
      input.files = dt.files;
      render();
    }
    function render() {
      list.innerHTML = "";
      files.forEach(function (file, i) {
        var item = document.createElement("div");
        item.className = "preview";
        var img = document.createElement("img");
        img.alt = "معاينة " + file.name;
        img.src = URL.createObjectURL(file);
        img.onload = function () { URL.revokeObjectURL(img.src); };
        var remove = document.createElement("button");
        remove.type = "button";
        remove.className = "preview__remove";
        remove.setAttribute("aria-label", "إزالة " + file.name);
        remove.innerHTML = '<i data-lucide="x" class="icon-sm"></i>';
        remove.addEventListener("click", function () { files.splice(i, 1); sync(); });
        item.appendChild(img); item.appendChild(remove); list.appendChild(item);
      });
      if (window.lucide) window.lucide.createIcons();
    }
    function add(newFiles) {
      Array.prototype.forEach.call(newFiles, function (file) {
        if (!/^image\/(jpeg|png|webp)$/.test(file.type)) {
          window.TraceToast && window.TraceToast("«" + file.name + "» ليست صورة مدعومة (JPG/PNG/WEBP).", "warning"); return;
        }
        if (file.size > maxBytes) {
          window.TraceToast && window.TraceToast("«" + file.name + "» أكبر من الحجم المسموح.", "warning"); return;
        }
        var dup = files.some(function (f) { return f.name === file.name && f.size === file.size; });
        if (!dup && files.length < max) files.push(file);
        else if (files.length >= max) window.TraceToast && window.TraceToast("الحد الأقصى " + max + " صور.", "warning");
      });
      sync();
    }
    input.addEventListener("change", function () { var picked = input.files; add(picked); });
    ["dragenter", "dragover"].forEach(function (ev) {
      zone.addEventListener(ev, function (e) { e.preventDefault(); zone.classList.add("is-dragover"); });
    });
    ["dragleave", "drop"].forEach(function (ev) {
      zone.addEventListener(ev, function (e) { e.preventDefault(); zone.classList.remove("is-dragover"); });
    });
    zone.addEventListener("drop", function (e) { if (e.dataTransfer) add(e.dataTransfer.files); });
  });

  // ---------------------------------------------------------------- Location map pins → select
  document.querySelectorAll("[data-map-select]").forEach(function (map) {
    var select = document.getElementById(map.getAttribute("data-map-select"));
    if (!select) return;
    function mark() {
      map.querySelectorAll("[data-location]").forEach(function (pin) {
        pin.classList.toggle("is-active", pin.getAttribute("data-location") === select.value);
      });
    }
    map.querySelectorAll("[data-location]").forEach(function (pin) {
      pin.addEventListener("click", function () { select.value = pin.getAttribute("data-location"); mark(); });
      pin.addEventListener("keydown", function (e) { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); pin.dispatchEvent(new Event("click")); } });
    });
    select.addEventListener("change", mark);
    mark();
  });

  // Onboarding: organization type changes the proposed default locations (only if untouched)
  var typeInputs = document.querySelectorAll("[data-org-type] input[type=radio]");
  var locationsBox = document.querySelector("[data-default-locations]");
  if (typeInputs.length && locationsBox) {
    var defaults = JSON.parse(document.getElementById("default-locations").textContent);
    var touched = false;
    locationsBox.addEventListener("input", function () { touched = true; });
    typeInputs.forEach(function (radio) {
      radio.addEventListener("change", function () { if (!touched && defaults[radio.value]) locationsBox.value = defaults[radio.value]; });
    });
  }
})();
