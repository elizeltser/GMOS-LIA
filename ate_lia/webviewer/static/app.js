// GMOS-LIA web viewer: small helpers, no external libraries.
(function () {
  "use strict";

  // Session filter (W-BRW-2)
  var filter = document.getElementById("filter");
  if (filter) {
    filter.addEventListener("input", function () {
      var q = filter.value.trim().toLowerCase();
      document.querySelectorAll("tr.session").forEach(function (tr) {
        tr.hidden = q !== "" && tr.dataset.name.indexOf(q) < 0;
      });
    });
  }

  // Folder sizes computed in the background: fill in the "…" placeholders.
  function pollStats(tries) {
    var pending = {};
    document.querySelectorAll(".stat").forEach(function (el) {
      if (el.textContent.trim() === "…") {
        var root = el.dataset.root || "";
        (pending[root] = pending[root] || {})[el.dataset.p] = true;
      }
    });
    var roots = Object.keys(pending);
    if (!roots.length || tries <= 0) return;
    roots.forEach(function (root) {
      var qs = Object.keys(pending[root]).map(function (p) {
        return "p=" + encodeURIComponent(p);
      });
      if (root) qs.push("root=" + encodeURIComponent(root));
      fetch("/api/stats?" + qs.join("&"), { credentials: "same-origin" })
        .then(function (r) { return r.json(); })
        .then(function (data) {
          document.querySelectorAll(".stat").forEach(function (el) {
            var s = data[el.dataset.p];
            if (s && (el.dataset.root || "") === root) {
              el.textContent = s[el.dataset.field];
            }
          });
        })
        .catch(function () {});
    });
    setTimeout(function () { pollStats(tries - 1); }, 1000);
  }
  setTimeout(function () { pollStats(30); }, 300);

  // Sub-folders fold open and load their content on first open (level 3+).
  document.addEventListener("toggle", function (ev) {
    var d = ev.target;
    if (!d.matches || !d.matches("details.subdir") || !d.open || d.dataset.loaded) return;
    d.dataset.loaded = "1";
    var box = d.querySelector(":scope > .fragment");
    fetch(d.dataset.src, { credentials: "same-origin" })
      .then(function (r) { if (!r.ok) throw new Error(r.status); return r.text(); })
      .then(function (html) { box.innerHTML = html; pollStats(30); updateSelection(); })
      .catch(function (e) { box.innerHTML = '<p class="error">Could not load (' + e.message + ").</p>"; });
  }, true);

  // Selection shortcuts and "zip selected" (W-DL-3)
  var form = document.getElementById("zipform");
  function boxes() { return form ? form.querySelectorAll('input[name="path"]') : []; }
  function fmt(n) {
    var u = ["B", "kB", "MB", "GB", "TB"], i = 0;
    while (n >= 1000 && i < u.length - 1) { n /= 1000; i++; }
    return (i ? n.toFixed(1) : n.toFixed(0)) + " " + u[i];
  }
  function updateSelection() {
    if (!form) return;
    var count = 0, size = 0;
    boxes().forEach(function (b) { if (b.checked) { count++; size += +b.dataset.size; } });
    document.getElementById("zipsel").disabled = count === 0;
    document.getElementById("selinfo").textContent = count ? count + " selected, " + fmt(size) : "";
  }
  if (form) {
    form.addEventListener("change", updateSelection);
    form.querySelectorAll("button[data-select]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        var what = btn.dataset.select;
        boxes().forEach(function (b) {
          if (what === "all") b.checked = true;
          else if (what === "none") b.checked = false;
          else if (b.dataset.kind === what) b.checked = true;
        });
        updateSelection();
      });
    });
  }

  // Gallery: full-size view on click (W-VIEW-1)
  var lb = document.getElementById("lightbox");
  document.addEventListener("click", function (ev) {
    var a = ev.target.closest && ev.target.closest("a.thumb");
    if (!a || !lb || ev.ctrlKey || ev.metaKey) return;
    ev.preventDefault();
    lb.querySelector("img").src = a.getAttribute("href");
    lb.querySelector("figcaption").textContent = a.dataset.caption || "";
    lb.hidden = false;
  });
  if (lb) {
    lb.addEventListener("click", function () { lb.hidden = true; });
    document.addEventListener("keydown", function (ev) { if (ev.key === "Escape") lb.hidden = true; });
  }
})();
