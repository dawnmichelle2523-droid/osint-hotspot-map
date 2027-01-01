(function () {
  document.documentElement.classList.add("js");
  var menu = document.getElementById("public-menu");
  var nav = document.getElementById("public-nav");
  if (menu && nav) {
    menu.addEventListener("click", function () {
      var open = nav.classList.toggle("is-open");
      menu.setAttribute("aria-expanded", open ? "true" : "false");
    });
  }

  var reveals = document.querySelectorAll(".reveal");
  if ("IntersectionObserver" in window) {
    var observer = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        if (entry.isIntersecting) entry.target.classList.add("is-visible");
      });
    }, { threshold: 0.16 });
    reveals.forEach(function (node) { observer.observe(node); });
  } else {
    reveals.forEach(function (node) { node.classList.add("is-visible"); });
  }

  var grid = document.getElementById("public-geo-grid");
  var empty = document.getElementById("public-geo-empty");
  var buttons = document.querySelectorAll("[data-geo-region]");
  if (!grid) return;

  function escapeHtml(value) {
    return String(value || "").replace(/[&<>"']/g, function (char) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[char];
    });
  }

  function render(items) {
    var rows = (items || []).slice(0, 6);
    grid.innerHTML = rows.map(function (item) {
      var stamp = String(item.time_uk || "").replace(/\s+UK$/, "");
      var time = stamp ? "UK time - " + stamp : "UK time - not stated";
      return '<article class="public-geo-card"><a href="' + escapeHtml(item.url) + '" target="_blank" rel="noopener noreferrer">' +
        escapeHtml(item.title) + '</a><div class="public-geo-meta"><span>' + escapeHtml(item.source_name || "Source not stated") +
        "</span><span>" + escapeHtml(time) + "</span></div></article>";
    }).join("");
    empty.hidden = rows.length > 0;
  }

  function load(region) {
    fetch("/public/geopolitical-headlines?region=" + encodeURIComponent(region || "Global"), { cache: "no-store" })
      .then(function (response) { return response.json(); })
      .then(function (payload) { render(payload && payload.items); })
      .catch(function () { render([]); });
  }

  buttons.forEach(function (button) {
    button.addEventListener("click", function () {
      buttons.forEach(function (item) { item.classList.toggle("is-active", item === button); });
      load(button.getAttribute("data-geo-region"));
    });
  });
  load("Global");
})();
