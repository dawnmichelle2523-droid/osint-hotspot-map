(function () {
  const library = document.getElementById("library");
  const regionSelect = document.getElementById("region");
  const tierSelect = document.getElementById("tier");
  const form = document.getElementById("filters");

  function option(select, value) {
    const node = document.createElement("option");
    node.value = value;
    node.textContent = value;
    select.appendChild(node);
  }

  function card(report) {
    const article = document.createElement("article");
    article.className = "card";
    const title = document.createElement("h2");
    title.textContent = report.title;
    const meta = document.createElement("div");
    meta.className = "meta";
    [report.report_date, report.region].forEach(function (text) {
      const span = document.createElement("span");
      span.className = "muted";
      span.textContent = text;
      meta.appendChild(span);
    });
    const badge = document.createElement("span");
    badge.className = "badge";
    badge.textContent = report.tier;
    meta.appendChild(badge);
    const list = document.createElement("ol");
    list.className = "headlines";
    (report.headlines || []).filter(Boolean).forEach(function (line) {
      const item = document.createElement("li");
      item.textContent = line;
      list.appendChild(item);
    });
    const actions = document.createElement("div");
    actions.className = "card-actions";
    const view = document.createElement("a");
    view.className = "btn primary";
    view.href = "/portal/reports/" + encodeURIComponent(report.id);
    view.textContent = "View PDF";
    const download = document.createElement("a");
    download.className = "btn";
    download.href = report.download_url;
    download.textContent = "Download PDF";
    actions.appendChild(view);
    actions.appendChild(download);
    article.appendChild(title);
    article.appendChild(meta);
    article.appendChild(list);
    article.appendChild(actions);
    return article;
  }

  async function load() {
    const params = new URLSearchParams(new FormData(form));
    const tenant = location.pathname.split("/").filter(Boolean).pop() || "emerald";
    params.set("tenant", tenant === "emerald" || tenant === "georiskglobal" ? tenant : "emerald");
    const response = await fetch("/portal/api/reports?" + params.toString(), { credentials: "same-origin" });
    if (response.status === 401) {
      location.href = "/portal/login?next=" + encodeURIComponent(location.pathname);
      return;
    }
    const payload = await response.json();
    library.innerHTML = "";
    const reports = payload.reports || [];
    if (!reports.length) {
      const empty = document.createElement("p");
      empty.className = "empty panel";
      empty.textContent = "No published reports match those filters.";
      library.appendChild(empty);
      return;
    }
    reports.forEach(function (report) { library.appendChild(card(report)); });
  }

  async function boot() {
    const response = await fetch("/portal/api/bootstrap", { credentials: "same-origin" });
    const payload = await response.json();
    (payload.regions || []).forEach(function (item) { option(regionSelect, item); });
    (payload.tiers || []).forEach(function (item) { option(tierSelect, item); });
    if (payload.user && payload.user.role === "admin") {
      document.getElementById("admin-link").classList.remove("hidden");
    }
    if (payload.tenant && payload.tenant.name) {
      document.title = "Report library — " + payload.tenant.name;
    }
    await load();
  }

  form.addEventListener("submit", function (event) {
    event.preventDefault();
    load();
  });
  boot();
})();
