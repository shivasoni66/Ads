(function () {
  "use strict";

  var toggle = document.querySelector(".nav-toggle");
  var nav = document.getElementById("primary-nav");
  if (toggle && nav) {
    toggle.addEventListener("click", function () {
      var expanded = toggle.getAttribute("aria-expanded") === "true";
      toggle.setAttribute("aria-expanded", String(!expanded));
      nav.classList.toggle("is-open", !expanded);
    });
  }

  var copyButtons = document.querySelectorAll(".copy-link-btn");
  copyButtons.forEach(function (btn) {
    btn.addEventListener("click", function () {
      var value = btn.getAttribute("data-copy-url");
      var status = btn.parentElement ? btn.parentElement.querySelector(".copy-status") : null;
      if (!value || !navigator.clipboard) {
        return;
      }
      navigator.clipboard.writeText(value).then(function () {
        if (status) {
          status.textContent = "Copied!";
          setTimeout(function () {
            status.textContent = "";
          }, 2500);
        }
      }).catch(function () {});
    });
  });

  var grid = document.getElementById("blog-article-grid");
  var searchInput = document.getElementById("article-search");
  var filterButtons = document.querySelectorAll(".filter-btn");
  var emptyState = document.getElementById("no-filter-results");

  if (grid && filterButtons.length > 0) {
    var activeFilter = "all";
    var cards = Array.prototype.slice.call(grid.querySelectorAll(".article-card"));

    var applyFilter = function () {
      var query = searchInput ? searchInput.value.trim().toLowerCase() : "";
      var visible = 0;

      cards.forEach(function (card) {
        var cat = card.getAttribute("data-category") || "";
        var isTut = card.getAttribute("data-tutorial") === "true";
        var matchesCat =
          activeFilter === "all" ||
          (activeFilter === "tutorial" ? isTut : cat === activeFilter);
        var text = card.textContent.toLowerCase();
        var matchesQuery = query === "" || text.indexOf(query) !== -1;

        var show = matchesCat && matchesQuery;
        card.hidden = !show;
        if (show) {
          visible += 1;
        }
      });

      if (emptyState) {
        emptyState.hidden = visible > 0;
      }
    };

    filterButtons.forEach(function (btn) {
      btn.addEventListener("click", function () {
        activeFilter = btn.getAttribute("data-filter") || "all";
        filterButtons.forEach(function (b) {
          b.classList.toggle("is-active", b === btn);
        });
        applyFilter();
      });
    });

    if (searchInput) {
      searchInput.addEventListener("input", applyFilter);
    }
  }
})();
