(function () {
  const tabs = document.querySelectorAll("[data-tab]");
  const state = { reports: [], subscribers: [], logs: [], regions: [], tiers: [], settings: {}, viewers: [], readOnly: false };

  function isReadOnly() {
    return state.readOnly || document.body.classList.contains("is-readonly");
  }

  function showTab(name) {
    tabs.forEach(function (button) {
      button.setAttribute("aria-selected", button.dataset.tab === name ? "true" : "false");
    });
    ["drafts", "upload", "subscribers", "logs", "settings", "viewers", "clients", "proposals"].forEach(function (tab) {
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
      if (!isReadOnly()) {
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
        actions.appendChild(publish);
        actions.appendChild(hold);
      }
      const view = document.createElement("a");
      view.className = "btn ghost";
      view.href = "/portal/reports/" + encodeURIComponent(report.id);
      view.textContent = "View PDF";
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
      if (!isReadOnly()) {
        const button = document.createElement("button");
        button.className = "btn danger";
        button.type = "button";
        button.textContent = "Remove";
        button.addEventListener("click", function () { removeSubscriber(item.id); });
        tr.children[4].appendChild(button);
      }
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

  function renderViewers() {
    const rows = document.getElementById("viewer-rows");
    if (!rows) return;
    rows.innerHTML = "";
    state.viewers.forEach(function (item) {
      const tr = document.createElement("tr");
      tr.innerHTML = "<td></td><td></td><td></td><td></td>";
      tr.children[0].textContent = item.display_name || "";
      tr.children[1].textContent = item.email;
      tr.children[2].textContent = item.disabled ? "Disabled" : "Active";
      const actions = document.createElement("div");
      if (!isReadOnly()) {
        const toggle = document.createElement("button");
        toggle.className = "btn";
        toggle.type = "button";
        toggle.textContent = item.disabled ? "Enable" : "Disable";
        toggle.addEventListener("click", function () { toggleViewer(item.id, item.disabled); });
        const reset = document.createElement("button");
        reset.className = "btn";
        reset.type = "button";
        reset.textContent = "Reset password";
        reset.addEventListener("click", function () { resetViewer(item.id); });
        actions.appendChild(toggle);
        actions.appendChild(reset);
      }
      tr.children[3].appendChild(actions);
      rows.appendChild(tr);
    });
  }

  async function loadViewers() {
    const response = await fetch("/portal/api/admin/viewers?tenant=emerald", { credentials: "same-origin" });
    const payload = await response.json();
    state.viewers = payload.viewers || [];
    renderViewers();
  }

  async function toggleViewer(id, disabled) {
    await fetch("/portal/api/admin/viewers/" + encodeURIComponent(id) + (disabled ? "/enable" : "/disable"), {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json" },
      body: "{}",
    });
    await loadViewers();
  }

  async function resetViewer(id) {
    const response = await fetch("/portal/api/admin/viewers/" + encodeURIComponent(id) + "/reset", {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ send_email: false }),
    });
    const payload = await response.json();
    const status = document.getElementById("viewer-link");
    status.textContent = payload.set_password_url ? "One-time set-password link: " + payload.set_password_url : (payload.message || "Reset failed.");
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
    await loadViewers();
    await loadClients();
    await loadProposals();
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

  async function loadClients() {
    const response = await fetch("/portal/api/admin/operations/clients?tenant=emerald", { credentials: "same-origin" });
    const payload = await response.json();
    const rows = document.getElementById("client-rows");
    if (!rows) return;
    rows.innerHTML = "";
    [].concat(payload.clients || [], payload.weekly_recipients || []).forEach(function (item) {
      const tr = document.createElement("tr");
      [item.name, item.entity, (item.areas || []).join(", ") || "None yet", item.group || ""].forEach(function (value) {
        const td = document.createElement("td");
        td.textContent = value || "";
        tr.appendChild(td);
      });
      tr.addEventListener("click", function () {
        const form = document.getElementById("client-form");
        form.name.value = item.name || "";
        form.entity.value = item.entity || "";
        form.areas.value = (item.areas || []).join(", ");
        form.aliases.value = (item.aliases || []).join(", ");
        form.context.value = item.context || "";
        form.group.value = item.group || "";
        form.logo.value = item.logo || "";
      });
      rows.appendChild(tr);
    });
  }

  async function loadProposals() {
    const response = await fetch("/portal/api/admin/operations/proposals?tenant=emerald", { credentials: "same-origin" });
    const payload = await response.json();
    const rows = document.getElementById("proposal-rows");
    if (!rows) return;
    rows.innerHTML = "";
    (payload.proposals || []).forEach(function (item) {
      const tr = document.createElement("tr");
      [item.title, item.kind, item.client_name, item.documents_to_follow ? "Documents to follow" : (item.status || "Updated")].forEach(function (value) {
        const td = document.createElement("td");
        td.textContent = value || "";
        tr.appendChild(td);
      });
      tr.addEventListener("click", function () {
        const form = document.getElementById("proposal-form");
        form.slug.value = item.slug || "";
        form.title.value = item.title || "";
        form.kind.value = item.kind || "proposal";
        form.client_slug.value = item.client_slug || "";
        form.reference.value = item.reference || "";
        form.subtitle.value = item.subtitle || "";
        form.summary.value = item.summary || "";
        form.scope.value = Array.isArray(item.scope) ? item.scope.join("\n") : (item.scope || "");
        form.locations.value = (item.locations || []).join(", ");
        form.key_dates.value = (item.key_dates || []).map(function (entry) {
          if (entry && typeof entry === "object") return [entry.date, entry.event].filter(Boolean).join(" — ");
          return entry;
        }).join("; ");
        if (form.commercial_headline) form.commercial_headline.value = item.commercial_headline || "";
        form.status.value = item.status || "";
        form.document_ids.value = (item.document_ids || []).join(", ");
      });
      rows.appendChild(tr);
    });
  }

  document.getElementById("proposal-form").addEventListener("submit", async function (event) {
    event.preventDefault();
    const form = event.currentTarget;
    const status = document.getElementById("proposal-status");
    const response = await fetch("/portal/api/admin/operations/proposals", {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        tenant: "emerald",
        slug: form.slug.value,
        title: form.title.value,
        kind: form.kind.value,
        client_slug: form.client_slug.value,
        reference: form.reference.value,
        subtitle: form.subtitle.value,
        summary: form.summary.value,
        scope: form.scope.value.split("\n").map(function (item) { return item.trim(); }).filter(Boolean),
        locations: form.locations.value.split(",").map(function (item) { return item.trim(); }).filter(Boolean),
        key_dates: form.key_dates.value.split(";").map(function (item) { return item.trim(); }).filter(Boolean),
        commercial_headline: form.commercial_headline ? form.commercial_headline.value : "",
        status: form.status.value,
        document_ids: form.document_ids.value.split(",").map(function (item) { return item.trim(); }).filter(Boolean),
      }),
    });
    const payload = await response.json();
    status.textContent = payload.ok ? "Proposal or RFQ saved." : (payload.message || "Could not save.");
    if (payload.ok) await loadProposals();
  });

  document.getElementById("client-form").addEventListener("submit", async function (event) {
    event.preventDefault();
    const form = event.currentTarget;
    const status = document.getElementById("client-status");
    const response = await fetch("/portal/api/admin/operations/clients", {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        tenant: "emerald",
        name: form.name.value,
        entity: form.entity.value,
        areas: form.areas.value.split(",").map(function (item) { return item.trim(); }).filter(Boolean),
        aliases: form.aliases.value.split(",").map(function (item) { return item.trim(); }).filter(Boolean),
        context: form.context.value,
        group: form.group.value,
        logo: form.logo.value,
      }),
    });
    const payload = await response.json();
    status.textContent = payload.ok ? "Client saved." : (payload.message || "Could not save client.");
    if (payload.ok) await loadClients();
  });

  document.getElementById("viewer-form").addEventListener("submit", async function (event) {
    event.preventDefault();
    const form = event.currentTarget;
    const status = document.getElementById("viewer-status");
    const link = document.getElementById("viewer-link");
    status.textContent = "Creating viewer…";
    const response = await fetch("/portal/api/admin/viewers", {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        tenant: "emerald",
        email: form.email.value,
        display_name: form.display_name.value,
        send_email: form.send_email.checked,
      }),
    });
    const payload = await response.json();
    status.textContent = payload.ok ? "Viewer created. No email was sent unless you asked for it." : (payload.message || "Could not create viewer.");
    link.textContent = payload.set_password_url ? "One-time set-password link: " + payload.set_password_url : "";
    if (payload.ok) {
      form.reset();
      await loadViewers();
    }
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
    state.readOnly = !!(payload.user && payload.user.role === "viewer");
    if (state.readOnly) document.body.classList.add("is-readonly");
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
