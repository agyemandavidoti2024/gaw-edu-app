// G.A.W EDU APP — small progressive-enhancement helpers.
// The pages work without JavaScript; this only improves menus,
// confirms destructive actions, prints documents, marks attendance,
// highlights the current navigation item and prevents double submits.
document.addEventListener("DOMContentLoaded", function () {
  var toggle = document.querySelector("[data-menu-toggle]");
  var sidebar = document.querySelector(".sidebar") || document.querySelector(".public-nav");
  if (toggle && sidebar) {
    toggle.addEventListener("click", function () {
      var open = sidebar.classList.toggle("open");
      toggle.setAttribute("aria-expanded", open ? "true" : "false");
      toggle.setAttribute("aria-label", open ? "Close menu" : "Open menu");
    });
    document.addEventListener("keydown", function (event) {
      if (event.key === "Escape" && sidebar.classList.contains("open")) {
        sidebar.classList.remove("open");
        toggle.setAttribute("aria-expanded", "false");
        toggle.setAttribute("aria-label", "Open menu");
        toggle.focus();
      }
    });
  }

  // Highlight the current section (not colour-only: aria-current too).
  var path = window.location.pathname;
  var best = null;
  document.querySelectorAll(".side-nav a, .public-nav a:not(.btn)").forEach(function (link) {
    var href = link.getAttribute("href");
    if (!href || href === "#") return;
    if (href === path || (href.length > 1 && path.indexOf(href) === 0)) {
      if (!best || href.length > best.getAttribute("href").length) best = link;
    }
  });
  if (best) {
    best.classList.add("is-active");
    best.setAttribute("aria-current", "page");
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

  // Prevent accidental double submission (admissions, payments).
  document.querySelectorAll("form[method='post'], form[method='POST']").forEach(function (form) {
    form.addEventListener("submit", function () {
      var button = form.querySelector("button[type='submit']");
      if (button) {
        window.setTimeout(function () {
          button.disabled = true;
          button.setAttribute("aria-disabled", "true");
        }, 0);
      }
    });
  });
});
