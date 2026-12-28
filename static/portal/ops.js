(function () {
  const AREA_BOUNDS = {
    all: [[4.2, -12], [38, 60]],
    syria: [[32.2, 35.5], [37.4, 42.4]],
    dez: [[34.4, 39.6], [36.0, 41.3]],
    me: [[12, 32], [37.5, 60]],
    iraq: [[29, 38.7], [37.4, 48.8]],
    sudan: [[8.5, 21.8], [22.2, 38.6]],
    mali: [[4.3, -8.6], [25.0, 4.3]],
    saudi: [[16.3, 34.5], [32.2, 55.7]],
    cuba: [[19.5, -85.2], [23.5, -73.8]],
    lebanon: [[33.05, 35.05], [34.70, 36.65]],
    uganda: [[-1.50, 29.50], [4.30, 35.10]],
  };
  const RATING_SCORE = {
    low: 18,
    moderate: 36,
    caution: 42,
    elevated: 55,
    high: 74,
    severe: 88,
    critical: 94,
    "extreme / critical": 98,
    "extreme": 98,
  };

  const state = {
    area: "all",
    payload: null,
    map: null,
    verifiedLayer: null,
    liveLayer: null,
    counters: {},
    refreshMs: 30000,
    cycle: 0,
  };

  const els = {
    live: document.getElementById("live-indicator"),
    liveLabel: document.getElementById("live-label"),
    clockUk: document.getElementById("clock-uk"),
    clockDamascus: document.getElementById("clock-damascus"),
    updated: document.getElementById("last-updated"),
    stale: document.getElementById("stale-banner"),
    empty: document.getElementById("desk-empty"),
    callout: document.getElementById("callout"),
    gauges: document.getElementById("gauge-grid"),
    spark: document.getElementById("sparkline"),
    sparkLabel: document.getElementById("spark-label"),
    counts: document.getElementById("count-row"),
    headlines: document.getElementById("headline-list"),
    triggers: document.getElementById("trigger-list"),
    air: document.getElementById("air-list"),
    desks: document.getElementById("desk-grid"),
    recordedSends: document.getElementById("recorded-sends"),
    recordedLists: document.getElementById("recorded-lists"),
    schedule: document.getElementById("schedule-list"),
    platform: document.getElementById("platform-list"),
    ticker: document.getElementById("ticker-track"),
    caption: document.getElementById("map-caption"),
    fullscreen: document.getElementById("fullscreen-btn"),
  };

  function reducedMotion() {
    return window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  }

  function pad(value) {
    return String(value).padStart(2, "0");
  }

  function zonedClock(timeZone) {
    const parts = new Intl.DateTimeFormat("en-GB", {
      timeZone: timeZone,
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
      hour12: false,
    }).formatToParts(new Date());
    const lookup = {};
    parts.forEach((part) => { lookup[part.type] = part.value; });
    return pad(lookup.hour) + ":" + pad(lookup.minute) + ":" + pad(lookup.second);
  }

  function tickClocks() {
    els.clockUk.textContent = zonedClock("Europe/London");
    els.clockDamascus.textContent = zonedClock("Asia/Damascus");
  }

  function escapeHtml(value) {
    return String(value || "").replace(/[&<>"']/g, (char) => ({
      "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
    }[char]));
  }

  function ratingScore(rating) {
    const key = String(rating || "").trim().toLowerCase();
    if (RATING_SCORE[key] != null) return RATING_SCORE[key];
    if (key.indexOf("critical") >= 0 || key.indexOf("extreme") >= 0) return 96;
    if (key.indexOf("severe") >= 0) return 88;
    if (key.indexOf("high") >= 0) return 74;
    if (key.indexOf("elevat") >= 0) return 55;
    if (key.indexOf("caution") >= 0 || key.indexOf("moderate") >= 0) return 40;
    return rating ? 30 : 0;
  }

  const RING_COLOUR = { LOW: "#00B050", MEDIUM: "#FFC000", HIGH: "#FF0000", EXTREME: "#000000" };
  const RING_TEXT = { LOW: "#00B050", MEDIUM: "#FFC000", HIGH: "#FF0000", EXTREME: "#F3F7F5" };

  function canonicalRating(value) {
    const key = String(value || "").trim().toUpperCase();
    if (RING_COLOUR[key]) return key;
    if (key.indexOf("EXTREME") >= 0 || key.indexOf("CRITICAL") >= 0 || key.indexOf("SEVERE") >= 0) return "EXTREME";
    if (key.indexOf("HIGH") >= 0) return "HIGH";
    if (key.indexOf("MEDIUM") >= 0 || key.indexOf("MODERATE") >= 0 || key.indexOf("ELEVATED") >= 0 || key.indexOf("CAUTION") >= 0) return "MEDIUM";
    if (key.indexOf("LOW") >= 0) return "LOW";
    return "";
  }

  function ratingColour(rating) {
    return RING_COLOUR[canonicalRating(rating)] || "#93ABA1";
  }

  function gaugeSvg(score, rating) {
    const radius = 20;
    const circ = 2 * Math.PI * radius;
    const offset = circ - (Math.max(0, Math.min(score, 100)) / 100) * circ;
    const level = canonicalRating(rating);
    const colour = ratingColour(level);
    const extreme = level === "EXTREME";
    return (
      '<svg viewBox="0 0 54 54" aria-hidden="true">' +
      '<circle cx="27" cy="27" r="20" fill="none" stroke="rgba(243,247,245,0.28)" stroke-width="6"></circle>' +
      (extreme
        ? '<circle cx="27" cy="27" r="20" fill="none" stroke="#F3F7F5" stroke-width="8" stroke-linecap="round" stroke-dasharray="' +
          circ.toFixed(2) + '" stroke-dashoffset="' + offset.toFixed(2) + '" transform="rotate(-90 27 27)"></circle>'
        : "") +
      '<circle cx="27" cy="27" r="20" fill="none" stroke="' + colour + '" stroke-width="6" ' +
      'stroke-linecap="round" stroke-dasharray="' + circ.toFixed(2) + '" stroke-dashoffset="' + offset.toFixed(2) + '" ' +
      'transform="rotate(-90 27 27)"></circle></svg>'
    );
  }

  function snapshot() {
    return (state.payload && state.payload.snapshot) || { areas: {}, desks: [], schedule: [], platform: {} };
  }

  function areaIds() {
    if (state.area === "all") return ["syria", "dez", "me", "iraq", "sudan", "mali", "saudi", "cuba", "lebanon", "uganda"];
    return [state.area];
  }

  function areaData(id) {
    const areas = snapshot().areas || {};
    return areas[id] || { ratings: [], headlines: [], counts: [], trend: [], pins: [], triggers: [], air: [] };
  }

  function matchArea(itemAreas) {
    if (state.area === "all") return true;
    return (itemAreas || []).indexOf(state.area) >= 0;
  }

  function animateCounter(node, next) {
    const target = Number(next);
    if (!isFinite(target)) {
      node.textContent = next == null || next === "" ? "—" : String(next);
      return;
    }
    if (reducedMotion()) {
      node.textContent = String(Math.round(target));
      return;
    }
    const start = Number(node.dataset.value || 0);
    const started = performance.now();
    const duration = 700;
    function frame(now) {
      const t = Math.min(1, (now - started) / duration);
      const eased = 1 - Math.pow(1 - t, 3);
      const value = start + (target - start) * eased;
      node.textContent = String(Math.round(value));
      if (t < 1) requestAnimationFrame(frame);
      else node.dataset.value = String(target);
    }
    requestAnimationFrame(frame);
  }

  function renderGauges() {
    const ids = areaIds();
    els.gauges.innerHTML = ids.map((id) => {
      const area = areaData(id);
      const rating = area.rating || ((area.ratings || [])[0] && area.ratings[0].rating) || "No rating";
      const level = canonicalRating(area.rating || rating);
      const score = ratingScore(area.rating || rating);
      const labelColour = RING_TEXT[level] || "#F4FFF9";
      return (
        '<article class="gauge' + (level === "EXTREME" ? " extreme" : "") + '">' + gaugeSvg(score, level || rating) +
        '<div><p class="area">' + escapeHtml(area.name || id) + '</p>' +
        '<p class="rating ' + escapeHtml(level) + '" style="color:' + labelColour + '">' + escapeHtml(level || rating) + "</p></div></article>"
      );
    }).join("");
  }

  function renderSpark() {
    const preferred = state.area === "all" ? "syria" : state.area;
    const area = areaData(preferred);
    const trend = area.trend || [];
    els.sparkLabel.textContent = (area.name || "Area") + " mapped items";
    if (!trend.length) {
      els.spark.innerHTML = "";
      return;
    }
    const values = trend.map((item) => Number(item.value) || 0);
    const max = Math.max.apply(null, values.concat([1]));
    const points = values.map((value, index) => {
      const x = values.length === 1 ? 120 : (index / (values.length - 1)) * 240;
      const y = 50 - (value / max) * 42;
      return x.toFixed(1) + "," + y.toFixed(1);
    }).join(" ");
    els.spark.innerHTML =
      '<polyline fill="none" stroke="#3DDC97" stroke-width="2.5" points="' + points + '"></polyline>';
  }

  function renderCounts() {
    const rows = [];
    areaIds().forEach((id) => {
      (areaData(id).counts || []).forEach((item) => rows.push(item));
    });
    const shown = rows.slice(0, 4);
    if (!shown.length) {
      els.counts.innerHTML = '<article class="counter"><p class="label">Incident counts</p><p class="value">—</p></article>';
      return;
    }
    els.counts.innerHTML = shown.map((item, index) => (
      '<article class="counter"><p class="label">' + escapeHtml(item.measure) +
      '</p><p class="value" data-counter="' + index + '">0</p></article>'
    )).join("");
    shown.forEach((item, index) => {
      const node = els.counts.querySelector('[data-counter="' + index + '"]');
      const numeric = item.numeric != null ? item.numeric : parseFloat(String(item.value).replace(/[^0-9.]/g, ""));
      if (isFinite(numeric)) animateCounter(node, numeric);
      else node.textContent = item.value || "—";
    });
  }

  function windowRows(rows, size) {
    if (rows.length <= size) return rows;
    const start = state.cycle % rows.length;
    const out = [];
    for (let i = 0; i < size; i += 1) out.push(rows[(start + i) % rows.length]);
    return out;
  }

  function fillList(node, rows, empty, render) {
    if (!rows.length) {
      node.innerHTML = "<li><span>" + escapeHtml(empty) + "</span></li>";
      return;
    }
    node.innerHTML = rows.map(render).join("");
  }

  function renderSide() {
    const headlines = [];
    const triggers = [];
    const air = [];
    areaIds().forEach((id) => {
      const area = areaData(id);
      (area.headlines || []).forEach((item) => headlines.push(Object.assign({ area: area.name }, item)));
      (area.triggers || []).forEach((item) => triggers.push(Object.assign({ area: area.name }, item)));
      (area.air || []).forEach((item) => air.push(Object.assign({ area: area.name }, item)));
    });
    const seenAir = {};
    const uniqueAir = [];
    air.forEach((item) => {
      const key = String(item.place || "").toLowerCase();
      if (seenAir[key]) return;
      seenAir[key] = true;
      uniqueAir.push(item);
    });
    fillList(els.headlines, windowRows(headlines, 3), "No verified headlines in this snapshot.", (item) => (
      "<li><strong>" + escapeHtml(item.title) + "</strong><span>" +
      escapeHtml(item.area) + " · " + escapeHtml(item.detail) + "</span></li>"
    ));
    fillList(els.triggers, windowRows(triggers, 3), "No triggers in this snapshot.", (item) => (
      "<li><strong>" + escapeHtml(item.place) + " · " + escapeHtml(item.status) + "</strong><span>" +
      escapeHtml(item.trigger) + "</span></li>"
    ));
    fillList(els.air, windowRows(uniqueAir, 3), "No airport or airspace rows in this snapshot.", (item) => (
      "<li><strong>" + escapeHtml(item.place) + " · " + escapeHtml(item.status) +
      "</strong><span>" + escapeHtml(item.detail) + "</span></li>"
    ));
  }

  function personLabel(person) {
    const parts = [];
    if (person && person.name) parts.push(person.name);
    if (person && person.email) parts.push(person.email);
    if (person && person.organisation) parts.push(person.organisation);
    if (person && person.note) parts.push(person.note);
    return parts.join(" · ") || "Unnamed recipient";
  }

  function recipientLines(label, people) {
    const rows = people || [];
    if (!rows.length) {
      return '<p class="record-line"><span>' + escapeHtml(label) + ":</span> None recorded</p>";
    }
    return (
      '<p class="record-line"><span>' + escapeHtml(label) + ":</span></p><ul class=\"recipient-list\">" +
      rows.map((person) => "<li>" + escapeHtml(personLabel(person)) + "</li>").join("") +
      "</ul>"
    );
  }

  function sendBlocks(sends) {
    const rows = sends || [];
    if (!rows.length) return '<p class="record-line">No recipients recorded for this send.</p>';
    return rows.map((send, index) => (
      '<div class="record-send"><p class="record-line"><span>UK send time:</span> ' +
      escapeHtml(send.sent_at_uk || send.sent_at || "—") +
      (rows.length > 1 ? " · Send " + (index + 1) : "") + "</p>" +
      recipientLines("To", send.to) + recipientLines("Cc", send.cc) + "</div>"
    )).join("");
  }

  function deskRecipientSummary(item) {
    const people = [];
    const seen = {};
    (item.sends || []).forEach((send) => {
      [].concat(send.to || [], send.cc || [], send.bcc || []).forEach((person) => {
        const key = String((person && (person.email || person.name)) || "").toLowerCase();
        if (!key || seen[key]) return;
        seen[key] = true;
        people.push(person.name || person.email || "Recipient");
      });
    });
    if (!people.length) return "";
    const shown = people.slice(0, 2).map((name) => escapeHtml(name)).join(", ");
    const extra = people.length > 2 ? " +" + (people.length - 2) : "";
    return people.length + " recipient" + (people.length === 1 ? "" : "s") + " · " + shown + extra;
  }

  function recordsPayload() {
    return (state.payload && state.payload.records) || { sent_items: [], distribution_lists: [] };
  }

  function renderRecords() {
    const records = recordsPayload();
    const items = records.sent_items || [];
    if (!items.length) {
      els.recordedSends.innerHTML = '<article class="record-card"><p>No recorded sent items are stored.</p></article>';
    } else {
      els.recordedSends.innerHTML = items.map((item) => (
        '<article class="record-card"><p class="name">' + escapeHtml(item.item || item.document || "Recorded send") +
        '</p><p class="record-tag">Records only</p><p>' + escapeHtml(item.document || "No document") +
        "</p><p>Sender: " + escapeHtml(item.sender || "—") + "</p>" +
        sendBlocks(item.sends) + "</article>"
      )).join("");
    }
    const lists = records.distribution_lists || [];
    if (!lists.length) {
      els.recordedLists.innerHTML = '<article class="record-card"><p>No recorded distribution lists are stored.</p></article>';
    } else {
      els.recordedLists.innerHTML = lists.map((item) => (
        '<article class="record-card"><p class="name">' + escapeHtml(item.list || "Recorded list") +
        '</p><p class="record-tag">Records only · ' + escapeHtml(item.status || "No status") +
        "</p><p>Sender: " + escapeHtml(item.sender || "—") + "</p><p>Rule: " +
        escapeHtml(item.rule || "—") + "</p>" +
        recipientLines("To", item.to) + recipientLines("Cc", item.cc) + recipientLines("Bcc", item.bcc) +
        "</article>"
      )).join("");
    }
  }

  function renderOps() {
    const desks = snapshot().desks || [];
    if (!desks.length) {
      els.desks.innerHTML = '<article class="desk-card"><p class="name">Desk status</p><p>No desk snapshot has been ingested yet.</p></article>';
    } else {
      els.desks.innerHTML = desks.map((item) => {
        const outcome = item.outcome || "—";
        const klass = /hold|none|archiv/i.test(outcome) ? " is-hold" : "";
        const summary = deskRecipientSummary(item);
        return (
          '<article class="desk-card"><p class="name">' + escapeHtml(item.desk) +
          '</p><p class="outcome' + klass + '">' + escapeHtml(outcome) +
          "</p><p>" + escapeHtml(item.produced) + "</p><p>" + escapeHtml(item.hold) +
          "</p>" + (summary ? '<p class="desk-recipients">' + summary + "</p>" : "") +
          "</article>"
        );
      }).join("");
    }
    const schedule = snapshot().schedule || [];
    fillList(els.schedule, schedule, "No schedule rows in this snapshot.", (item) => (
      "<li><strong>" + escapeHtml(item.run) + "</strong><span>" +
      escapeHtml(item.when) + " · " + escapeHtml(item.today) + "</span></li>"
    ));
    const platform = snapshot().platform || {};
    const sites = platform.sites || [];
    if (!sites.length) {
      els.platform.innerHTML = "<li><span>No platform status has been ingested yet.</span></li>";
    } else {
      els.platform.innerHTML = sites.slice(0, 3).map((item) => (
        "<li><strong>" + escapeHtml(item.site) + " · " + escapeHtml(item.state) +
        "</strong><span>" + escapeHtml(item.last) + " · " + escapeHtml(item.detail) + "</span></li>"
      )).join("");
    }
  }

  function pinIcon(kind) {
    const pulse = reducedMotion() ? "" : " pulse";
    return L.divIcon({
      className: "ops-pin " + kind + pulse,
      html: "<span></span>",
      iconSize: [14, 14],
      iconAnchor: [7, 7],
    });
  }

  function ensureMap() {
    if (state.map || typeof L === "undefined") return;
    state.map = L.map("ops-map", { zoomControl: false, attributionControl: true, worldCopyJump: true }).setView([24, 38], 4);
    L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}", {
      maxZoom: 16,
      attribution: "Tiles &copy; Esri",
    }).addTo(state.map);
    L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Reference/MapServer/tile/{z}/{y}/{x}", {
      maxZoom: 16,
    }).addTo(state.map);
    state.verifiedLayer = L.layerGroup().addTo(state.map);
    state.liveLayer = L.layerGroup().addTo(state.map);
    state.map.fitBounds(AREA_BOUNDS.all, { padding: [12, 12] });
  }

  function renderMap() {
    ensureMap();
    if (!state.map) return;
    state.verifiedLayer.clearLayers();
    state.liveLayer.clearLayers();
    const seen = {};
    areaIds().forEach((id) => {
      (areaData(id).pins || []).forEach((pin) => {
        if (state.area === "all" && id === "syria" && /deir ez-zor|al-omar/i.test(pin.label || "")) return;
        const key = pin.lat + "," + pin.lng + "," + pin.label;
        if (seen[key]) return;
        seen[key] = true;
        const marker = L.marker([pin.lat, pin.lng], { icon: pinIcon("verified"), title: pin.label });
        marker.bindPopup(
          "<strong>" + escapeHtml(pin.label) + "</strong><br>Verified desk finding<br>" +
          escapeHtml(pin.detail || "") + "<br>" + escapeHtml(pin.kind || "")
        );
        marker.addTo(state.verifiedLayer);
      });
    });
    const live = ((state.payload && state.payload.live) || {}).events || [];
    live.forEach((event) => {
      if (!matchArea((event && event.areas) || []) || event.lat == null || event.lng == null) return;
      const marker = L.marker([event.lat, event.lng], { icon: pinIcon("unverified"), title: event.title });
      marker.bindPopup(
        "<strong>" + escapeHtml(event.place || event.country) + "</strong><br>Unverified reported event<br>" +
        escapeHtml(event.title)
      );
      marker.addTo(state.liveLayer);
    });
    const bounds = AREA_BOUNDS[state.area] || AREA_BOUNDS.all;
    const liveCount = live.filter((event) => matchArea((event && event.areas) || [])).length;
    els.caption.textContent = "Verified desk pins and unverified reported events. Live reported events in view: " + liveCount + ". Positions are approximate.";
    const fit = () => {
      state.map.invalidateSize();
      state.map.fitBounds(bounds, { padding: [18, 18], maxZoom: state.area === "all" ? 5 : 8 });
    };
    fit();
    setTimeout(fit, 80);
    setTimeout(fit, 300);
  }

  function tickerText(value) {
    let text = String(value || "").replace(/https?:\/\/\S+/g, "").replace(/\s+/g, " ").trim();
    if (text.length > 140) {
      text = text.slice(0, 140).replace(/\s+\S*$/, "") + "…";
    }
    return text;
  }

  function renderTicker() {
    const live = ((state.payload && state.payload.live) || {}).events || [];
    const rows = live.filter((event) => {
      const title = String(event.title || "").trim();
      return matchArea((event && event.areas) || []) && title && title.toLowerCase() !== "incident";
    }).slice(0, 18);
    if (!rows.length) {
      els.ticker.innerHTML = '<p class="ticker-empty">No unverified reported events are available for this area.</p>';
      return;
    }
    const items = rows.map((event) => (
      '<span class="ticker-item"><em>' + escapeHtml(event.place || event.country || "Report") +
      "</em>" + escapeHtml(tickerText(event.title)) + "</span>"
    )).join("");
    els.ticker.innerHTML = '<div class="ticker-move">' + items + items + "</div>";
  }

  function renderStatus() {
    const payload = state.payload || {};
    const stale = !!payload.stale;
    els.live.dataset.state = stale ? "stale" : "live";
    els.liveLabel.textContent = stale ? "Stale" : "Live";
    const deskStampRaw = (payload.snapshot && (payload.snapshot.as_of || payload.snapshot.updated_at)) || "";
    const deskStamp = deskStampRaw ? new Date(deskStampRaw).toLocaleString("en-GB", { timeZone: "Europe/London", day: "2-digit", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" }) + " UK" : "";
    const liveStamp = (payload.live && (payload.live.last_polled_at_uk || payload.live.last_polled_at)) || "";
    els.updated.textContent = "Last updated: " + (payload.generated_at_uk || "waiting") +
      (deskStamp ? " · Desk snapshot " + deskStamp : "") +
      (liveStamp ? " · Live feed " + liveStamp : "");
    if (stale) {
      const reasons = [];
      if (payload.desk_stale) reasons.push("desk snapshot");
      if (payload.live_stale) reasons.push("live reported events");
      els.stale.textContent = "Data is stale: " + (reasons.join(" and ") || "refresh overdue");
      els.stale.classList.remove("hidden");
    } else {
      els.stale.classList.add("hidden");
    }
    if (!payload.has_desk_data) {
      els.empty.textContent = payload.desk_message || els.empty.textContent;
      els.empty.classList.remove("hidden");
    } else {
      els.empty.classList.add("hidden");
    }
    const callout = (payload.snapshot && payload.snapshot.callout) || "";
    if (callout) {
      els.callout.textContent = callout;
      els.callout.classList.remove("hidden");
    } else {
      els.callout.classList.add("hidden");
    }
  }

  function paintCountryChips() {
    document.querySelectorAll("#area-filters .country-chip").forEach((chip) => {
      const areaId = chip.getAttribute("data-area");
      const rating = areaId === "all" ? "" : canonicalRating((areaData(areaId) || {}).rating);
      if (rating) chip.setAttribute("data-rating", rating);
      else chip.removeAttribute("data-rating");
    });
  }

  function renderAll() {
    paintCountryChips();
    renderStatus();
    renderGauges();
    renderSpark();
    renderCounts();
    renderSide();
    renderOps();
    renderRecords();
    renderMap();
    renderTicker();
  }

  async function refresh() {
    try {
      const response = await fetch("/portal/api/admin/ops?tenant=emerald", { credentials: "same-origin" });
      if (response.status === 401) {
        location.href = "/portal/login?next=" + encodeURIComponent(location.pathname || "/admin/ops");
        return;
      }
      if (!response.ok) throw new Error("refresh failed");
      state.payload = await response.json();
      state.refreshMs = Math.max(15, Number(state.payload.refresh_seconds) || 30) * 1000;
      renderAll();
    } catch (err) {
      els.live.dataset.state = "stale";
      els.liveLabel.textContent = "Stale";
      els.stale.textContent = "Data is stale: the dashboard could not refresh";
      els.stale.classList.remove("hidden");
    }
  }

  document.getElementById("area-filters").addEventListener("click", (event) => {
    const button = event.target.closest("[data-area]");
    if (!button) return;
    state.area = button.getAttribute("data-area") || "all";
    document.querySelectorAll("#area-filters .chip").forEach((chip) => {
      chip.classList.toggle("is-active", chip === button);
    });
    renderAll();
  });

  els.fullscreen.addEventListener("click", () => {
    const root = document.documentElement;
    if (!document.fullscreenElement) root.requestFullscreen && root.requestFullscreen();
    else document.exitFullscreen && document.exitFullscreen();
  });

  tickClocks();
  setInterval(tickClocks, 1000);
  ensureMap();
  refresh();
  setInterval(refresh, 30000);
  setInterval(() => {
    if (reducedMotion() || !state.payload) return;
    state.cycle += 1;
    renderSide();
  }, 8000);
})();
