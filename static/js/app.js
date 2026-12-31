// G.A.W EDU APP — small progressive-enhancement helpers.
document.addEventListener("DOMContentLoaded", function () {
  var toggle = document.querySelector("[data-menu-toggle]");
  var sidebar = document.querySelector(".sidebar") || document.querySelector(".public-nav");
  if (toggle && sidebar) {
    toggle.addEventListener("click", function () {
      var open = sidebar.classList.toggle("open");
      toggle.setAttribute("aria-expanded", open ? "true" : "false");
    });
  }

  // Confirm destructive actions marked with data-confirm.
  document.querySelectorAll("[data-confirm]").forEach(function (el) {
    el.addEventListener("submit", function (event) {
      if (!window.confirm(el.getAttribute("data-confirm"))) {
        event.preventDefault();
      }
    });
  });

  // Print buttons (inline onclick would be blocked by our CSP).
  document.querySelectorAll("[data-print]").forEach(function (el) {
    el.addEventListener("click", function () { window.print(); });
  });

  // Mark-all-present helper on the attendance page.
  var markAll = document.querySelector("[data-mark-all]");
  if (markAll) {
    markAll.addEventListener("click", function () {
      document.querySelectorAll("select[data-attendance-status]").forEach(
        function (select) { select.value = "PRESENT"; }
      );
    });
  }
});
