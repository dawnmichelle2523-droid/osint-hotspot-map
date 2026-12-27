(function () {
  const tabs = document.querySelectorAll("[data-tab]");
  const state = { reports: [], subscribers: [], logs: [], regions: [], tiers: [], settings: {} };

  function showTab(name) {
    tabs.forEach(function (button) {
      button.setAttribute("aria-selected", button.dataset.tab === name ? "true" : "false");
    });
    ["drafts", "upload", "subscribers", "logs", "settings"].forEach(function (tab) {
      document.getElementById("tab-" + tab).classList.toggle("hidden", tab !== name);
    });
  }

  function fillSelect(select, values) {
    select.innerHTML = "";
    values.forEach(function (value) {
      const option = document.createElement("option");
      option.value = value;
      option.textContent = value;
      select.appendChild(option);
    });
  }

  function fillChecks(root, values, name) {
    root.innerHTML = "";
    values.forEach(function (value) {
      const label = document.createElement("label");
      const input = document.createElement("input");
      input.type = "checkbox";
      input.name = name;
      input.value = value;
      label.appendChild(input);
      label.appendChild(document.createTextNode(value));
      root.appendChild(label);
    });
  }

  function renderDrafts() {
    const root = document.getElementById("tab-drafts");
    root.innerHTML = "";
    const pending = state.reports.filter(function (item) { return item.status !== "published"; });
    if (!pending.length) {
      const empty = document.createElement("p");
      empty.className = "empty panel";
      empty.textContent = "No drafts are waiting for sign-off.";
      root.appendChild(empty);
      return;
    }
    pending.forEach(function (report) {
      const card = document.createElement("article");
      card.className = "card";
      card.innerHTML = "";
      const title = document.createElement("h2");
      title.textContent = report.title;
      const meta = document.createElement("p");
      meta.className = "muted";
      meta.textContent = [report.status, report.tier, report.region, report.report_date].join(" · ");
      const actions = document.createElement("div");
      actions.className = "card-actions";
      const publish = document.createElement("button");
      publish.className = "btn primary";
      publish.type = "button";
      publish.textContent = "Publish";
      publish.addEventListener("click", function () { publishReport(report.id); });
      const hold = document.createElement("button");
      hold.className = "btn";
      hold.type = "button";
      hold.textContent = "Hold";
      hold.addEventListener("click", function () { holdReport(report.id); });
      const view = document.createElement("a");
      view.className = "btn ghost";
      view.href = "/portal/reports/" + encodeURIComponent(report.id);
      view.textContent = "View PDF";
      actions.appendChild(publish);
      actions.appendChild(hold);
      actions.appendChild(view);
      card.appendChild(title);
      card.appendChild(meta);
      card.appendChild(actions);
      root.appendChild(card);
    });
  }

  function renderSubscribers() {
    const rows = document.getElementById("subscriber-rows");
    rows.innerHTML = "";
    state.subscribers.forEach(function (item) {
      const tr = document.createElement("tr");
      tr.innerHTML = "<td></td><td></td><td></td><td></td><td></td>";
      tr.children[0].textContent = item.name || "";
      tr.children[1].textContent = item.email;
      tr.children[2].textContent = (item.regions || []).join(", ") || "All";
      tr.children[3].textContent = (item.tiers || []).join(", ") || "All";
      const button = document.createElement("button");
      button.className = "btn danger";
      button.type = "button";
      button.textContent = "Remove";
      button.addEventListener("click", function () { removeSubscriber(item.id); });
      tr.children[4].appendChild(button);
      rows.appendChild(tr);
    });
  }

  function renderLogs() {
    const rows = document.getElementById("log-rows");
    rows.innerHTML = "";
    state.logs.forEach(function (item) {
      const tr = document.createElement("tr");
      [item.created_at, item.recipient, item.status, item.detail].forEach(function (value) {
        const td = document.createElement("td");
        td.textContent = value || "";
        tr.appendChild(td);
      });
      rows.appendChild(tr);
    });
  }

  async function refresh() {
    const response = await fetch("/portal/api/admin/overview?tenant=emerald", { credentials: "same-origin" });
    if (response.status === 401) {
      location.href = "/portal/login?next=/portal/admin";
      return;
    }
    const payload = await response.json();
    state.reports = payload.reports || [];
    state.subscribers = payload.subscribers || [];
    state.logs = payload.logs || [];
    state.settings = payload.settings || {};
    renderDrafts();
    renderSubscribers();
    renderLogs();
    renderSettings();
  }

  function renderSettings() {
    const settings = state.settings || {};
    document.getElementById("settings-from").value = settings.from_email || "Emerald Solutions Risk Desk <riskdesk@emerald-georisk.com>";
    document.getElementById("settings-bcc").value = settings.bcc_email || "";
    document.getElementById("settings-reply").value = settings.reply_to_email || "";
    document.getElementById("settings-effective").textContent =
      "Currently sending BCC " + (settings.effective_bcc_email || "(none)") +
      " and Reply-To " + (settings.effective_reply_to_email || "(none)") + ".";
  }

  async function publishReport(id) {
    await fetch("/api/v1/reports/" + encodeURIComponent(id) + "/publish", {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ notify_subscribers: true }),
    });
    await refresh();
  }

  async function holdReport(id) {
    await fetch("/api/v1/reports/" + encodeURIComponent(id) + "/hold", {
      method: "POST",
      credentials: "same-origin",
    });
    await refresh();
  }

  async function removeSubscriber(id) {
    await fetch("/portal/api/admin/subscribers/" + encodeURIComponent(id), {
      method: "DELETE",
      credentials: "same-origin",
    });
    await refresh();
  }

  document.getElementById("upload-form").addEventListener("submit", async function (event) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    data.set("tenant", "emerald");
    data.set("headlines", JSON.stringify([data.get("headline1"), data.get("headline2"), data.get("headline3")].filter(Boolean)));
    data.set("notify_subscribers", form.notify_subscribers.checked ? "true" : "false");
    const status = document.getElementById("upload-status");
    status.textContent = "Saving…";
    const response = await fetch("/api/v1/reports", { method: "POST", credentials: "same-origin", body: data });
    const payload = await response.json();
    status.textContent = payload.ok ? "Report saved." : (payload.message || "Upload failed.");
    if (payload.ok) {
      form.reset();
      await refresh();
    }
  });

  document.getElementById("subscriber-form").addEventListener("submit", async function (event) {
    event.preventDefault();
    const form = event.currentTarget;
    const regions = Array.from(form.querySelectorAll("input[name=region]:checked")).map(function (item) { return item.value; });
    const tiers = Array.from(form.querySelectorAll("input[name=tier]:checked")).map(function (item) { return item.value; });
    await fetch("/portal/api/admin/subscribers", {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ tenant: "emerald", name: form.name.value, email: form.email.value, regions: regions, tiers: tiers, active: true }),
    });
    form.reset();
    await refresh();
  });

  document.getElementById("settings-form").addEventListener("submit", async function (event) {
    event.preventDefault();
    const form = event.currentTarget;
    const status = document.getElementById("settings-status");
    status.textContent = "Saving…";
    const response = await fetch("/portal/api/admin/settings", {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        tenant: "emerald",
        bcc_email: form.bcc_email.value,
        reply_to_email: form.reply_to_email.value,
      }),
    });
    const payload = await response.json();
    status.textContent = payload.ok ? "Email settings saved." : (payload.message || "Could not save settings.");
    if (payload.ok) await refresh();
  });

  tabs.forEach(function (button) {
    button.addEventListener("click", function () { showTab(button.dataset.tab); });
  });

  async function boot() {
    const response = await fetch("/portal/api/bootstrap?tenant=emerald", { credentials: "same-origin" });
    const payload = await response.json();
    state.regions = payload.regions || [];
    state.tiers = payload.tiers || [];
    fillSelect(document.getElementById("upload-region"), state.regions);
    fillSelect(document.getElementById("upload-tier"), state.tiers);
    fillChecks(document.getElementById("subscriber-regions"), state.regions, "region");
    fillChecks(document.getElementById("subscriber-tiers"), state.tiers, "tier");
    await refresh();
  }

  boot();
})();
