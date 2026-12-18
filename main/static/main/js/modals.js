/* Modals and confirmation dialogs (destructive actions are confirmed twice: modal + server POST). */
(function () {
  "use strict";
  var lastFocus = null;

  function open(modal) {
    lastFocus = document.activeElement;
    modal.classList.add("is-open");
    modal.removeAttribute("aria-hidden");
    var focusable = modal.querySelector("[data-modal-focus], button, a, input, textarea, select");
    if (focusable) setTimeout(function () { focusable.focus(); }, 50);
    document.body.style.overflow = "hidden";
  }
  function close(modal) {
    modal.classList.remove("is-open");
    modal.setAttribute("aria-hidden", "true");
    document.body.style.overflow = "";
    modal.dispatchEvent(new CustomEvent("trace:modalclose"));
    if (lastFocus) lastFocus.focus();
  }

  document.addEventListener("click", function (event) {
    var opener = event.target.closest("[data-modal-open]");
    if (opener) {
      var modal = document.getElementById(opener.getAttribute("data-modal-open"));
      if (modal) { event.preventDefault(); open(modal); }
      return;
    }
    if (event.target.closest("[data-modal-close]") || event.target.classList.contains("modal")) {
      var current = event.target.closest(".modal");
      if (current) close(current);
    }
  });
  document.addEventListener("keydown", function (event) {
    if (event.key !== "Escape") return;
    document.querySelectorAll(".modal.is-open").forEach(close);
  });

  // <form data-confirm="message"> → confirmation modal before submitting
  var confirmModal = document.getElementById("confirm-modal");
  var pendingForm = null;
  document.addEventListener("submit", function (event) {
    var form = event.target;
    if (!form.matches("[data-confirm]") || form.dataset.confirmed === "1" || !confirmModal) return;
    event.preventDefault();
    pendingForm = form;
    confirmModal.querySelector("[data-confirm-text]").textContent = form.getAttribute("data-confirm");
    var label = form.getAttribute("data-confirm-label");
    if (label) confirmModal.querySelector("[data-confirm-accept]").textContent = label;
    open(confirmModal);
  });
  if (confirmModal) {
    confirmModal.querySelector("[data-confirm-accept]").addEventListener("click", function () {
      if (!pendingForm) return;
      pendingForm.dataset.confirmed = "1";
      close(confirmModal);
      if (pendingForm.requestSubmit) pendingForm.requestSubmit(); else pendingForm.submit();
    });
  }

  window.TraceModal = { open: open, close: close };
})();
