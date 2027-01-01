(function () {
  var regionSelect = document.getElementById("feed-region");
  var countrySelect = document.getElementById("feed-country");
  var feedList = document.getElementById("feed-list");
  var feedEmpty = document.getElementById("feed-empty");
  var feedStatus = document.getElementById("feed-status");
  var reportList = document.getElementById("report-list");
  var reportEmpty = document.getElementById("report-empty");
  var monthInput = document.getElementById("report-month");
  var reportType = "daily";

  function escapeHtml(value) {
    return String(value || "").replace(/[&<>"']/g, function (char) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[char];
    });
  }

  function fillCountries(countries) {
    var current = countrySelect.value;
    var options = ['<option value="">All countries</option>'];
    (countries || []).forEach(function (name) {
      options.push('<option value="' + escapeHtml(name) + '">' + escapeHtml(name) + "</option>");
    });
    countrySelect.innerHTML = options.join("");
    if (current) countrySelect.value = current;
  }

  function renderFeed(payload) {
    var items = (payload && payload.items) || [];
    fillCountries(payload && payload.countries);
    feedList.innerHTML = items.map(function (item) {
      var stamp = String(item.time_uk || "").replace(/\s+UK$/, "");
      var time = stamp ? "UK time - " + stamp : "UK time - not stated";
      var place = item.country ? "<span>" + escapeHtml(item.country) + "</span>" : "";
      return "<li><a href=\"" + escapeHtml(item.url) + "\" target=\"_blank\" rel=\"noopener noreferrer\">" +
        escapeHtml(item.title) + "</a><div class=\"geo-item-meta\"><span>" +
        escapeHtml(item.source_name || "Source not stated") + "</span><span>" +
        escapeHtml(time) + "</span>" + place + "</div></li>";
    }).join("");
    feedEmpty.hidden = items.length > 0;
    feedStatus.textContent = items.length
      ? items.length + " headlines"
      : "No headlines returned";
  }

  function loadFeed() {
    var params = new URLSearchParams();
    params.set("region", regionSelect.value || "Global");
    if (countrySelect.value) params.set("country", countrySelect.value);
    feedStatus.textContent = "Loading headlines";
    fetch("/geopolitical-news/api/headlines?" + params.toString(), { credentials: "same-origin", cache: "no-store" })
      .then(function (response) { return response.json().then(function (body) { return { ok: response.ok, body: body }; }); })
      .then(function (result) {
        if (!result.ok) {
          renderFeed({ items: [], countries: [] });
          feedStatus.textContent = "Headlines could not be loaded";
          feedEmpty.hidden = false;
          return;
        }
        renderFeed(result.body);
      })
      .catch(function () {
        renderFeed({ items: [], countries: [] });
        feedStatus.textContent = "Headlines could not be loaded";
        feedEmpty.hidden = false;
      });
  }

  function renderReports(documents) {
    reportList.innerHTML = (documents || []).map(function (item) {
      return "<li><a href=\"" + escapeHtml(item.open_path) + "\">" + escapeHtml(item.filename) +
        "</a><div class=\"geo-report-meta\"><span>" + escapeHtml(item.document_date) +
        "</span><a href=\"" + escapeHtml(item.download_path) + "\">Download</a></div></li>";
    }).join("");
    reportEmpty.hidden = (documents || []).length > 0;
  }

  function loadReports() {
    var params = new URLSearchParams();
    params.set("type", reportType);
    if (monthInput.value) params.set("month", monthInput.value);
    fetch("/geopolitical-news/api/reports?" + params.toString(), { credentials: "same-origin", cache: "no-store" })
      .then(function (response) { return response.json(); })
      .then(function (body) { renderReports(body && body.documents); })
      .catch(function () { renderReports([]); });
  }

  regionSelect.addEventListener("change", loadFeed);
  countrySelect.addEventListener("change", loadFeed);
  monthInput.addEventListener("change", loadReports);
  document.querySelectorAll(".geo-tab").forEach(function (button) {
    button.addEventListener("click", function () {
      reportType = button.getAttribute("data-type") || "daily";
      document.querySelectorAll(".geo-tab").forEach(function (tab) {
        tab.classList.toggle("is-active", tab === button);
      });
      loadReports();
    });
  });

  loadFeed();
  loadReports();
})();
