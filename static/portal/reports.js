(function () {
  const state = {
    payload: null,
    range: "week",
    region: "all",
    status: "all",
    openIds: {},
  };

  function $(id) {
    return document.getElementById(id);
  }

  function setText(id, value) {
    $(id).textContent = value;
  }

  function chipActive(root, attr, value) {
    root.querySelectorAll(".chip").forEach(function (chip) {
      chip.classList.toggle("is-active", chip.getAttribute(attr) === value);
    });
  }

  function matchesRange(report) {
    if (state.range === "all") return true;
    if (state.range === "today") return Boolean(report.is_today);
    return Boolean(report.in_last_7_days || report.is_today);
  }

  function matchesStatus(report) {
    if (state.status === "all") return true;
    if (state.status === "unpublished") {
      return report.status !== "published" || report.dispatch_status === "unpublished";
    }
    if (state.status === "failed") return report.dispatch_status === "failed";
    if (state.status === "sent") {
      return report.status === "published" && report.dispatch_status !== "failed" && report.dispatch_status !== "unpublished";
    }
    return true;
  }

  function visibleReports() {
    const reports = (state.payload && state.payload.reports) || [];
    return reports.filter(function (report) {
      if (!matchesRange(report)) return false;
      if (state.region !== "all" && report.region !== state.region) return false;
      return matchesStatus(report);
    });
  }

  function pill(text, extra) {
    const span = document.createElement("span");
    span.className = "pill" + (extra ? " " + extra : "");
    span.textContent = text;
    return span;
  }

  function statusClass(status) {
    return "status-" + (status || "pending");
  }

  function renderKpis() {
    const kpis = (state.payload && state.payload.kpis) || {};
    setText("kpi-reports", String(kpis.reports_today ?? "0"));
    setText("kpi-emails", String(kpis.emails_sent_today ?? "0"));
    setText("kpi-subscribers", String(kpis.active_subscribers ?? "0"));
    const rate = kpis.delivery_rate == null ? "—" : kpis.delivery_rate + "%";
    setText("kpi-rate", rate + " / " + String(kpis.failed ?? 0) + " failed");
    const refreshed = (state.payload && (state.payload.refreshed_at_uk || state.payload.refreshed_at)) || "";
    setText("refreshed-at", refreshed ? "Last refreshed: " + refreshed : "Last refreshed: unavailable");
  }

  function renderRegions() {
    const root = $("filter-region");
    const regions = (state.payload && state.payload.regions) || [];
    const current = state.region;
    root.innerHTML = "";
    const all = document.createElement("button");
    all.className = "chip" + (current === "all" ? " is-active" : "");
    all.type = "button";
    all.setAttribute("data-region", "all");
    all.textContent = "All";
    root.appendChild(all);
    regions.forEach(function (region) {
      const chip = document.createElement("button");
      chip.className = "chip" + (current === region ? " is-active" : "");
      chip.type = "button";
      chip.setAttribute("data-region", region);
      chip.textContent = region;
      root.appendChild(chip);
    });
  }

  function renderDeliveries(report) {
    const wrap = document.createElement("div");
    wrap.className = "table-wrap";
    const deliveries = report.deliveries || [];
    if (!deliveries.length) {
      const empty = document.createElement("p");
      empty.className = "empty-note";
      empty.textContent = report.status === "published"
        ? "No delivery records are stored for this report yet."
        : "This report has not been emailed.";
      wrap.appendChild(empty);
      return wrap;
    }
    const table = document.createElement("table");
    table.className = "delivery-table";
    table.innerHTML = "<thead><tr><th>Recipient</th><th>Email</th><th>Status</th><th>Resend ID</th><th>Timestamp</th></tr></thead>";
    const body = document.createElement("tbody");
    deliveries.forEach(function (item) {
      const tr = document.createElement("tr");
      const name = document.createElement("td");
      name.textContent = item.name || "—";
      const email = document.createElement("td");
      email.textContent = item.email || "—";
      const status = document.createElement("td");
      status.className = statusClass(item.status);
      status.textContent = item.status || "pending";
      const resend = document.createElement("td");
      resend.textContent = item.resend_id || "—";
      const time = document.createElement("td");
      const stamps = [item.timestamp_uk || item.timestamp || "—"];
      if (item.timestamp_damascus) stamps.push(item.timestamp_damascus);
      time.textContent = stamps.join(" · ");
      tr.appendChild(name);
      tr.appendChild(email);
      tr.appendChild(status);
      tr.appendChild(resend);
      tr.appendChild(time);
      body.appendChild(tr);
    });
    table.appendChild(body);
    wrap.appendChild(table);
    return wrap;
  }

  function renderReports() {
    const root = $("report-list");
    const status = $("dispatch-status");
    root.innerHTML = "";
    const reports = visibleReports();
    if (!state.payload) {
      status.textContent = "Loading live reports…";
      return;
    }
    if (!reports.length) {
      status.textContent = "No reports match these filters.";
      return;
    }
    status.textContent = reports.length + " report" + (reports.length === 1 ? "" : "s") + " in view.";
    reports.forEach(function (report) {
      const card = document.createElement("article");
      card.className = "report-card" + (state.openIds[report.id] ? " is-open" : "") + (report.dispatch_status === "failed" ? " is-failed" : "");
      const toggle = document.createElement("button");
      toggle.className = "report-toggle";
      toggle.type = "button";
      toggle.setAttribute("aria-expanded", state.openIds[report.id] ? "true" : "false");
      const left = document.createElement("div");
      const title = document.createElement("h2");
      title.textContent = report.title || "Untitled report";
      const meta = document.createElement("div");
      meta.className = "report-meta";
      meta.appendChild(pill(report.region || "Region"));
      meta.appendChild(pill(report.tier || "Tier"));
      meta.appendChild(pill(report.report_date || "No date"));
      if (report.risk_rating) meta.appendChild(pill(report.risk_rating, "risk"));
      meta.appendChild(pill((report.dispatch_status || report.status || "draft").replace("_", " "), report.dispatch_status || ""));
      left.appendChild(title);
      left.appendChild(meta);
      const side = document.createElement("div");
      side.className = "report-side";
      const published = document.createElement("div");
      published.textContent = report.published_at_uk
        ? "Published " + report.published_at_uk
        : (report.created_at_uk ? "Created " + report.created_at_uk : "Not published");
      side.appendChild(published);
      if (report.published_at_damascus) {
        const damascus = document.createElement("div");
        damascus.textContent = report.published_at_damascus;
        side.appendChild(damascus);
      }
      const counts = report.delivery_counts || {};
      const tally = document.createElement("div");
      tally.textContent = (counts.sent || 0) + " sent · " + (counts.failed || 0) + " failed · " + (counts.pending || 0) + " pending";
      side.appendChild(tally);
      toggle.appendChild(left);
      toggle.appendChild(side);
      toggle.addEventListener("click", function () {
        state.openIds[report.id] = !state.openIds[report.id];
        renderReports();
      });
      const body = document.createElement("div");
      body.className = "report-body";
      const stamps = document.createElement("div");
      stamps.className = "stamp-row muted";
      stamps.textContent = [
        report.created_at_uk ? "Created " + report.created_at_uk : "",
        report.published_at_uk ? "Published " + report.published_at_uk : "",
        report.published_at_damascus || "",
      ].filter(Boolean).join(" · ");
      const actions = document.createElement("div");
      actions.className = "action-row";
      const pdf = document.createElement("a");
      pdf.className = "btn primary";
      pdf.href = report.pdf_url || ("/portal/reports/" + encodeURIComponent(report.id) + "/pdf");
      pdf.target = "_blank";
      pdf.rel = "noopener";
      pdf.textContent = "Open PDF";
      const view = document.createElement("a");
      view.className = "btn ghost";
      view.href = "/portal/reports/" + encodeURIComponent(report.id);
      view.textContent = "Portal view";
      actions.appendChild(pdf);
      actions.appendChild(view);
      body.appendChild(stamps);
      body.appendChild(actions);
      body.appendChild(renderDeliveries(report));
      card.appendChild(toggle);
      card.appendChild(body);
      root.appendChild(card);
    });
  }

  function renderDistribution() {
    const root = $("distribution-body");
    root.innerHTML = "";
    const distribution = (state.payload && state.payload.distribution) || [];
    if (!distribution.length) {
      const empty = document.createElement("p");
      empty.className = "empty-note";
      empty.textContent = "No active subscribers are stored yet.";
      root.appendChild(empty);
      return;
    }
    distribution.forEach(function (region) {
      const block = document.createElement("section");
      block.className = "region-block";
      const heading = document.createElement("h3");
      heading.textContent = region.region;
      block.appendChild(heading);
      (region.tiers || []).forEach(function (tier) {
        const tierBlock = document.createElement("div");
        tierBlock.className = "tier-block";
        const label = document.createElement("p");
        label.textContent = tier.tier + " · " + String(tier.count || 0);
        tierBlock.appendChild(label);
        const people = tier.subscribers || [];
        if (!people.length) {
          const empty = document.createElement("p");
          empty.className = "empty-note";
          empty.textContent = "No active subscribers on this list.";
          tierBlock.appendChild(empty);
        } else {
          people.forEach(function (person) {
            const line = document.createElement("p");
            line.className = "subscriber-line";
            line.textContent = (person.name ? person.name + " · " : "") + person.email;
            tierBlock.appendChild(line);
          });
        }
        block.appendChild(tierBlock);
      });
      root.appendChild(block);
    });
  }

  function renderAll() {
    renderKpis();
    renderRegions();
    renderReports();
    renderDistribution();
  }

  function showLoginPrompt() {
    $("dispatch-status").textContent = "Sign in is required to view subscriber delivery records.";
    location.href = "/portal/login?next=" + encodeURIComponent(location.pathname || "/admin/reports");
  }

  async function refresh() {
    $("dispatch-status").textContent = "Refreshing live reports…";
    const response = await fetch("/portal/api/admin/dispatch?tenant=emerald", { credentials: "same-origin" });
    if (response.status === 401) {
      showLoginPrompt();
      return;
    }
    if (response.status === 403) {
      $("dispatch-status").textContent = "Administrator access is required.";
      return;
    }
    const payload = await response.json();
    if (!payload.ok) {
      $("dispatch-status").textContent = payload.message || "The dispatch feed could not be loaded.";
      return;
    }
    state.payload = payload;
    renderAll();
  }

  function openDrawer(open) {
    const drawer = $("distribution-drawer");
    drawer.classList.toggle("hidden", !open);
    drawer.setAttribute("aria-hidden", open ? "false" : "true");
    $("lists-btn").setAttribute("aria-expanded", open ? "true" : "false");
  }

  $("refresh-btn").addEventListener("click", function () { refresh(); });
  $("lists-btn").addEventListener("click", function () { openDrawer(true); });
  $("lists-close").addEventListener("click", function () { openDrawer(false); });
  $("distribution-drawer").addEventListener("click", function (event) {
    if (event.target === $("distribution-drawer")) openDrawer(false);
  });
  $("filter-range").addEventListener("click", function (event) {
    const chip = event.target.closest("[data-range]");
    if (!chip) return;
    state.range = chip.getAttribute("data-range");
    chipActive($("filter-range"), "data-range", state.range);
    renderReports();
  });
  $("filter-region").addEventListener("click", function (event) {
    const chip = event.target.closest("[data-region]");
    if (!chip) return;
    state.region = chip.getAttribute("data-region");
    chipActive($("filter-region"), "data-region", state.region);
    renderReports();
  });
  $("filter-status").addEventListener("click", function (event) {
    const chip = event.target.closest("[data-status]");
    if (!chip) return;
    state.status = chip.getAttribute("data-status");
    chipActive($("filter-status"), "data-status", state.status);
    renderReports();
  });

  refresh();
})();
