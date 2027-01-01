(function () {
  const STATUS_CLASS = {
    "Licensed and on sale": "starlink-sale",
    "Licensed, not on sale yet": "starlink-pending",
    "Permit only": "starlink-permit",
    "Not licensed": "starlink-unlicensed",
    "Banned": "starlink-banned",
    "Not confirmed": "starlink-unconfirmed",
  };
  const FLAG_FILES = {
    syria: ["sy"], dez: ["sy"], iraq: ["iq"], sudan: ["sd"], mali: ["ml", "ci"],
    saudi: ["sa"], cuba: ["cu"], lebanon: ["lb"], uganda: ["ug"], kenya: ["ke"],
    ethiopia: ["et"], cameroon: ["cm"], cotedivoire: ["ci"], senegal: ["sn"], madagascar: ["mg"], egypt: ["eg"], nigeria: ["ng"], benin: ["bj"], rwanda: ["rw"], ukraine: ["ua"], iran: ["ir"], israel: ["il"],
  };
  const MONTHS = [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
  ];
  const DISCLAIMER = "This is general information, not legal advice. Check with the regulator before travel.";

  function escapeHtml(value) {
    return String(value || "").replace(/[&<>"']/g, function (char) {
      return ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[char];
    });
  }

  function formatDate(value) {
    const text = String(value || "").trim();
    if (!text) return "";
    const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(text);
    if (!match) return text;
    const month = MONTHS[Number(match[2]) - 1];
    if (!month) return text;
    return String(Number(match[3])) + " " + month + " " + match[1];
  }

  function shownDate(value) {
    return formatDate(value) || "date not shown";
  }

  function flagHtml(areaId) {
    if (areaId === "me") return '<img class="starlink-flag" src="/static/portal/maps/middle-east.svg" alt="">';
    if (areaId === "hormuz") return '<img class="starlink-flag" src="/static/portal/maps/hormuz.svg" alt="">';
    return (FLAG_FILES[areaId] || []).map(function (code) {
      return '<img class="starlink-flag" src="/static/portal/flags/' + code + '.svg" alt="">';
    }).join("");
  }

  function entriesFor(areaId, area, syria) {
    if (areaId === "dez") {
      return {
        entries: ((syria || {}).starlink) || [],
        note: (area && area.starlink_note) || "Deir ez-Zor uses the Syria Starlink entry.",
      };
    }
    return { entries: (area && area.starlink) || [], note: (area && area.starlink_note) || "" };
  }

  function sourceHtml(source) {
    const href = String(source.url || "");
    if (!/^https?:\/\//i.test(href)) return "";
    return '<li><span class="starlink-source-line"><a href="' + escapeHtml(href) + '" target="_blank" rel="noopener noreferrer">' +
      escapeHtml(source.title) + '</a><span class="starlink-source-date">' + escapeHtml(shownDate(source.last_updated)) + "</span></span>" +
      (source.says ? "<span>" + escapeHtml(source.says) + "</span>" : "") + "</li>";
  }

  function answerCard(label, value) {
    return '<article class="starlink-answer"><h3>' + label + '</h3><p>' + escapeHtml(value || "Not filed") + "</p></article>";
  }

  function smallCard(label, value) {
    return '<article class="starlink-mini"><h3>' + label + '</h3><p>' + escapeHtml(value || "Not filed") + "</p></article>";
  }

  function statusHtml(entry) {
    const status = (entry && entry.status) || "Not confirmed";
    const tone = STATUS_CLASS[status] || "starlink-unconfirmed";
    return '<p class="starlink-status ' + tone + '">' + escapeHtml(status) + "</p>";
  }

  function entryHtml(entry, showStatus) {
    const status = entry.status || "Not confirmed";
    const checked = formatDate(entry.checked_on);
    return '<article class="starlink-entry">' +
      '<div class="starlink-entry-top">' +
        (entry.place ? "<h3>" + escapeHtml(entry.place) + "</h3>" : "") +
        (showStatus ? statusHtml(entry) : "") +
      "</div>" +
      (showStatus && entry.summary ? '<p class="starlink-summary">' + escapeHtml(entry.summary) + "</p>" : "") +
      (status === "Not confirmed" ? '<p class="starlink-unconfirmed-note">Not confirmed. This is not permission to bring in or use Starlink.</p>' : "") +
      (entry.note ? '<p class="starlink-note">' + escapeHtml(entry.note) + "</p>" : "") +
      '<div class="starlink-answers">' +
        answerCard("Can I bring one in?", entry.bring_in) +
        answerCard("Can I use it?", entry.use) +
      "</div>" +
      '<section class="starlink-todo"><h3>What to do</h3><p>' + escapeHtml(entry.what_to_do || "Not filed") + "</p></section>" +
      '<div class="starlink-minis">' +
        smallCard("At sea and in vehicles", entry.sea_and_vehicles) +
        smallCard("Penalties", entry.penalties) +
        smallCard("Practical risk", entry.practical_risk) +
      "</div>" +
      '<dl class="starlink-meta">' +
        "<div><dt>Confidence</dt><dd>" + escapeHtml(entry.confidence || "Not filed") + "</dd></div>" +
        "<div><dt>Date checked</dt><dd>" + escapeHtml(checked || "Not filed") + "</dd></div>" +
      "</dl>" +
      ((entry.sources || []).length
        ? '<ul class="starlink-sources">' + entry.sources.map(sourceHtml).join("") + "</ul>"
        : '<p class="starlink-empty">No sources filed.</p>') +
      '<p class="starlink-checked">Sources last updated - ' + escapeHtml(shownDate(entry.sources_last_updated)) +
        ". Last checked by Emerald - " + escapeHtml(shownDate(entry.last_checked || entry.checked_on)) + ".</p>" +
      "</article>";
  }

  function closePanel(button, panel) {
    panel.classList.add("hidden");
    panel.innerHTML = "";
    button.setAttribute("aria-expanded", "false");
  }

  function render(areaId, area, syria) {
    const button = document.getElementById("starlink-btn");
    const panel = document.getElementById("starlink-panel");
    if (!button || !panel) return;
    const masthead = document.getElementById("country-masthead-name");
    const country = (area && area.name) || (masthead && masthead.textContent.trim()) || "this country";
    button.setAttribute("aria-label", "Starlink rules");
    const packed = entriesFor(areaId, area || {}, syria || {});
    button.onclick = function () {
      const open = panel.classList.contains("hidden");
      if (!open) {
        closePanel(button, panel);
        return;
      }
      const single = packed.entries.length === 1;
      const body = packed.entries.length
        ? packed.entries.map(function (entry) { return entryHtml(entry, !single); }).join("")
        : '<p class="starlink-empty">Starlink rules not yet checked</p>';
      panel.innerHTML =
        '<div class="starlink-panel-head">' +
          '<div class="starlink-identity">' + flagHtml(areaId) +
            "<h2>Starlink rules - " + escapeHtml(country) + "</h2>" +
            (single ? statusHtml(packed.entries[0]) : "") +
          "</div>" +
          '<button class="btn starlink-close" type="button">Close</button>' +
        "</div>" +
        (single && packed.entries[0].summary ? '<p class="starlink-summary">' + escapeHtml(packed.entries[0].summary) + "</p>" : "") +
        (packed.note ? '<p class="starlink-note">' + escapeHtml(packed.note) + "</p>" : "") +
        body +
        '<p class="starlink-disclaimer">' + DISCLAIMER + "</p>" +
        '<p class="starlink-trademark">Starlink is a trademark of SpaceX. Emerald is not affiliated with or endorsed by Starlink.</p>';
      panel.classList.remove("hidden");
      button.setAttribute("aria-expanded", "true");
      const close = panel.querySelector(".starlink-close");
      if (close) close.onclick = function () { closePanel(button, panel); };
    };
    button.setAttribute("aria-expanded", "false");
    panel.classList.add("hidden");
    panel.innerHTML = "";
  }

  window.EmeraldStarlink = { render: render };
})();
