/* ============================================================
   MaintainRec — app.js (vanilla JS)
   ============================================================ */
(function () {
    "use strict";

    document.addEventListener("DOMContentLoaded", function () {
        // ---------- Hamburger toggle ----------
        var hamburger = document.getElementById("hamburger");
        var sidebar   = document.getElementById("sidebar");

        if (hamburger && sidebar) {
            hamburger.addEventListener("click", function () {
                sidebar.classList.toggle("sidebar--open");
            });
        }

        // Close sidebar when overlay is clicked (mobile)
        var overlay = document.getElementById("sidebar-overlay");
        if (overlay && sidebar) {
            overlay.addEventListener("click", function () {
                sidebar.classList.remove("sidebar--open");
            });
        }

        // ---------- Delete confirmation ----------
        var deleteForms = document.querySelectorAll(".delete-form");
        deleteForms.forEach(function (form) {
            form.addEventListener("submit", function (e) {
                if (!confirm("Are you sure you want to delete this item?")) {
                    e.preventDefault();
                }
            });
        });

        // ---------- Table filter ----------
        var filterInput = document.getElementById("filter-search");
        if (filterInput) {
            filterInput.addEventListener("input", function () {
                var q     = filterInput.value.toLowerCase();
                var table = filterInput.closest("table, .card, .main").querySelector("table");
                if (!table) return;
                var rows  = table.querySelectorAll("tbody tr");
                rows.forEach(function (row) {
                    row.style.display = row.textContent.toLowerCase().indexOf(q) > -1 ? "" : "none";
                });
            });
        }
    });
})();
