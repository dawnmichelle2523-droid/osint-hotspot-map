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
    kenya: [[-4.8, 33.8], [5.6, 41.95]],
    ethiopia: [[3.3, 32.9], [15.0, 48.1]],
    cameroon: [[1.6, 8.4], [13.2, 16.3]],
    cotedivoire: [[4.2, -8.7], [10.9, -2.4]],
    senegal: [[12.2, -17.7], [16.8, -11.2]],
    madagascar: [[-25.7, 43.1], [-11.8, 50.6]],
    egypt: [[21.9, 24.6], [31.8, 37.0]],
    nigeria: [[4.1, 2.6], [14.0, 14.8]],
    benin: [[6.1, 0.7], [12.5, 3.9]],
    rwanda: [[-3.0, 28.7], [-1.0, 31.0]],
    ukraine: [[44.2, 22.1], [52.4, 40.3]],
    iran: [[25.1, 44.1], [39.7, 63.3]],
    israel: [[29.48, 34.18], [33.34, 35.92]],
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
    section: "overview",
    countryReport: "", governorateReport: "daily",
    governorate: "",
    governorateMap: null,
    briefDocs: null,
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

  const RING_COUNTRIES = ["syria", "dez", "me", "iraq", "sudan", "mali", "saudi", "cuba", "lebanon", "uganda", "kenya", "ethiopia", "cameroon", "cotedivoire", "senegal", "madagascar", "egypt", "nigeria", "benin", "rwanda", "ukraine", "iran", "israel", "hormuz"];
  const FLAGS = {
    syria: "🇸🇾", dez: "🇸🇾", me: "🌍", iraq: "🇮🇶", sudan: "🇸🇩", mali: "🇲🇱",
    saudi: "🇸🇦", cuba: "🇨🇺", lebanon: "🇱🇧", uganda: "🇺🇬", kenya: "🇰🇪", ethiopia: "🇪🇹", cameroon: "🇨🇲", cotedivoire: "🇨🇮", senegal: "🇸🇳", madagascar: "🇲🇬", egypt: "🇪🇬", nigeria: "🇳🇬", benin: "🇧🇯", rwanda: "🇷🇼", ukraine: "🇺🇦", iran: "🇮🇷", israel: "🇮🇱", hormuz: "🌊",
  };
  const FLAG_FILES = {
    syria: ["sy"], dez: ["sy"], iraq: ["iq"], sudan: ["sd"], mali: ["ml", "ci"],
    saudi: ["sa"], cuba: ["cu"], lebanon: ["lb"], uganda: ["ug"], kenya: ["ke"],
    ethiopia: ["et"], cameroon: ["cm"], cotedivoire: ["ci"], senegal: ["sn"], madagascar: ["mg"], egypt: ["eg"], nigeria: ["ng"], benin: ["bj"], rwanda: ["rw"], ukraine: ["ua"], iran: ["ir"], israel: ["il"],
  };
  const TILE_FLAGS = {
    syria: "sy", dez: "sy", iraq: "iq", sudan: "sd", mali: "mlci",
    saudi: "sa", cuba: "cu", lebanon: "lb", uganda: "ug", kenya: "ke",
    ethiopia: "et", cameroon: "cm", cotedivoire: "ci", senegal: "sn", madagascar: "mg", egypt: "eg", nigeria: "ng", benin: "bj", rwanda: "rw", ukraine: "ua", iran: "ir", israel: "il",
  };
  const RING = { LOW: 0.28, MEDIUM: 0.48, HIGH: 0.72, EXTREME: 0.92 };

  function mapFitOptions(area) {
    if (area === "israel") return { padding: [8, 8], maxZoom: 8 };
    return { padding: [18, 18], maxZoom: area === "all" ? 5 : 8 };
  }

  function areaIds() {
    if (state.area === "all") return ["syria", "dez", "me", "iraq", "sudan", "mali", "saudi", "cuba", "lebanon", "uganda", "kenya", "ethiopia", "cameroon", "cotedivoire", "senegal", "madagascar", "egypt", "nigeria", "benin", "rwanda", "ukraine", "iran", "israel"];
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
      const code = TILE_FLAGS[id];
      const flag = code
        ? '<img class="gauge-flag" src="/static/portal/flags/' + code + '.webp" alt="">'
        : "";
      return (
        '<article class="gauge' + (level === "EXTREME" ? " extreme" : "") + (flag ? " has-flag" : "") + '">' + flag + gaugeSvg(score, level || rating) +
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
    const coords = values.map((value, index) => {
      const x = values.length === 1 ? 160 : 16 + (index / (values.length - 1)) * 288;
      const y = 108 - (value / max) * 78;
      return { x: x, y: y, label: (trend[index] && trend[index].label) || "", value: value };
    });
    const line = coords.map((point) => point.x.toFixed(1) + "," + point.y.toFixed(1)).join(" ");
    const fill = "16,118 " + line + " " + coords[coords.length - 1].x.toFixed(1) + ",118";
    els.spark.setAttribute("viewBox", "0 0 320 140");
    els.spark.innerHTML =
      '<polygon fill="rgba(246,243,236,0.22)" points="' + fill + '"></polygon>' +
      '<polyline fill="none" stroke="#f6f3ec" stroke-width="2.5" points="' + line + '"></polyline>' +
      coords.map((point) => (
        '<text x="' + point.x.toFixed(1) + '" y="134" text-anchor="middle" fill="#f6f3ec" font-size="11">' +
        escapeHtml(point.label) + "</text>"
      )).join("");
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
    const headlineBlock = els.headlines && els.headlines.closest(".side-block");
    const triggerBlock = els.triggers && els.triggers.closest(".side-block");
    const airBlock = els.air && els.air.closest(".side-block");
    if (headlineBlock) headlineBlock.hidden = false;
    if (triggerBlock) triggerBlock.hidden = false;
    if (airBlock) airBlock.hidden = false;
    fillList(els.headlines, headlines, "No headlines filed for this country", (item) => (
      "<li><strong>" + escapeHtml(item.title) + "</strong><span>" +
      escapeHtml(item.area) + " · " + escapeHtml(item.detail) + "</span></li>"
    ));
    fillList(els.triggers, triggers, "No tripwires filed for this country", (item) => (
      "<li><strong>" + escapeHtml(item.place) + " · " + escapeHtml(item.status) + "</strong><span>" +
      escapeHtml(item.trigger) + "</span></li>"
    ));
    fillList(els.air, uniqueAir, "No airport entries filed for this country", (item) => (
      "<li><strong>" + escapeHtml(item.place) + " · " + escapeHtml(item.status) +
      "</strong><span>" + escapeHtml(item.detail) + "</span></li>"
    ));
  }

  function headlineBandItems() {
    const live = (((state.payload && state.payload.live) || {}).events || []).filter(function (event) {
      return event && event.title && matchArea((event && event.areas) || []);
    }).map(function (event) {
      const areaId = ((event.areas || [])[0]) || state.area;
      const area = areaData(areaId);
      return {
        tag: "Live",
        title: event.title,
        country: (area && area.name) || event.country || "",
        area: areaId,
        date: "",
        source_url: event.source_url || "",
        rating: event.rating || "",
        detail: event.summary || event.title,
      };
    });
    const desk = [];
    areaIds().forEach(function (id) {
      const area = areaData(id);
      (area.headlines || []).forEach(function (item) {
        if (!item || !item.title) return;
        desk.push({
          tag: "Desk",
          title: item.title,
          country: area.name || id,
          area: id,
          date: (window.EmeraldHeadlineBand && window.EmeraldHeadlineBand.shortDate)
            ? window.EmeraldHeadlineBand.shortDate(item.source)
            : "",
          source_url: item.source_url || "",
          rating: "",
          detail: item.detail || item.title,
        });
      });
    });
    const seen = {};
    return live.concat(desk).filter(function (item) {
      const key = String(item.title || "").toLowerCase();
      if (!key || seen[key]) return false;
      seen[key] = true;
      return true;
    });
  }

  function renderHeadlineBand() {
    const root = document.getElementById("headline-ticker");
    if (!root || !window.EmeraldHeadlineBand) return;
    root.classList.toggle("is-slim", state.area === "all");
    window.EmeraldHeadlineBand.render(root, headlineBandItems(), function (item) {
      if (item.tag === "Live" && item.source_url && /^https?:/i.test(item.source_url)) {
        window.open(item.source_url, "_blank", "noopener,noreferrer");
        return;
      }
      if (item.area && item.area !== state.area) selectOpsArea(item.area);
      const list = document.getElementById("headline-list");
      if (list) list.scrollIntoView({ block: "center" });
    });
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

  function pinIcon(kind, rating, item) {
    if (window.EmeraldMapPins) return window.EmeraldMapPins.icon(item || { rating: rating }, kind);
    const level = canonicalRating(rating);
    const rated = level ? " rated " + level : "";
    return L.divIcon({
      className: "ops-pin " + kind + rated,
      html: "<span></span>",
      iconSize: [16, 16],
      iconAnchor: [8, 8],
    });
  }

  function ensureMap() {
    if (state.map || typeof L === "undefined") return;
    state.map = L.map("ops-map", { zoomControl: true, attributionControl: true, worldCopyJump: true }).setView([24, 38], 4);
    L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}", {
      maxZoom: 16,
      keepBuffer: 6,
      updateWhenIdle: false,
      attribution: "Tiles &copy; Esri &mdash; Esri, DeLorme, NAVTEQ",
    }).addTo(state.map);
    L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Reference/MapServer/tile/{z}/{y}/{x}", {
      maxZoom: 16,
      keepBuffer: 6,
      updateWhenIdle: false,
      attribution: "Tiles &copy; Esri &mdash; Esri, DeLorme, NAVTEQ",
    }).addTo(state.map);
    state.verifiedLayer = L.layerGroup().addTo(state.map);
    state.liveLayer = L.layerGroup().addTo(state.map);
    state.map.fitBounds(AREA_BOUNDS.all, { padding: [12, 12] });
    const node = document.getElementById("ops-map");
    const refresh = function () {
      if (!state.map || !node || !node.offsetHeight) return;
      state.map.invalidateSize({ pan: false });
      const bounds = AREA_BOUNDS[state.area] || AREA_BOUNDS.all;
      state.map.fitBounds(bounds, mapFitOptions(state.area));
      state.map.eachLayer(function (layer) { if (layer.redraw) layer.redraw(); });
    };
    if (node && typeof ResizeObserver !== "undefined") new ResizeObserver(refresh).observe(node);
    window.addEventListener("resize", refresh);
  }

  function renderMap() {
    ensureMap();
    if (!state.map) return;
    state.verifiedLayer.clearLayers();
    state.liveLayer.clearLayers();
    if (state.clusterLayer) state.clusterLayer.clearLayers();
    const seen = {};
    const markers = [];
    const shown = [];
    const pending = [];
    areaIds().forEach((id) => {
      (areaData(id).pins || []).forEach((pin) => {
        if (state.area === "all" && id === "syria" && /deir ez-zor|al-omar/i.test(pin.label || "")) return;
        pending.push(pin);
      });
    });
    (((state.payload && state.payload.live) || {}).events || []).forEach((event) => {
      if (!matchArea((event && event.areas) || []) || event.lat == null || event.lng == null) return;
      pending.push(event);
    });
    if (window.EmeraldMapPins) window.EmeraldMapPins.prepare(pending);
    areaIds().forEach((id) => {
      (areaData(id).pins || []).forEach((pin) => {
        if (state.area === "all" && id === "syria" && /deir ez-zor|al-omar/i.test(pin.label || "")) return;
        const key = pin.lat + "," + pin.lng + "," + pin.label;
        if (seen[key]) return;
        seen[key] = true;
        shown.push(pin);
        const marker = L.marker([pin.lat, pin.lng], { icon: pinIcon("verified", pin.rating, pin), title: pin.label, keyboard: true });
        marker._pinColour = window.EmeraldMapPins ? window.EmeraldMapPins.itemColour(pin) : "#F6F3EC";
        const bits = window.EmeraldMapPins ? window.EmeraldMapPins.popupBits(pin, "Verified desk finding") : { html: "<br>Verified desk finding" };
        marker.bindPopup(
          "<strong>" + escapeHtml(pin.label) + "</strong>" + bits.html + "<br>" +
          escapeHtml(pin.detail || "")
        );
        if (window.EmeraldMapPins) window.EmeraldMapPins.watchMarker(marker);
        markers.push(marker);
      });
    });
    const live = ((state.payload && state.payload.live) || {}).events || [];
    live.forEach((event) => {
      if (!matchArea((event && event.areas) || []) || event.lat == null || event.lng == null) return;
      shown.push(event);
      const marker = L.marker([event.lat, event.lng], { icon: pinIcon("unverified", event.rating || event.severity, event), title: event.title, keyboard: true });
      marker._pinColour = window.EmeraldMapPins ? window.EmeraldMapPins.itemColour(event) : "#F6F3EC";
      const bits = window.EmeraldMapPins ? window.EmeraldMapPins.popupBits(event, "Unverified reported event") : { html: "<br>Unverified reported event" };
      marker.bindPopup(
        "<strong>" + escapeHtml(event.place || event.country) + "</strong>" + bits.html +
        (event.location_precision ? "<br>Location precision: " + escapeHtml(event.location_precision) : "") + "<br>" +
        escapeHtml(event.title)
      );
      if (window.EmeraldMapPins) window.EmeraldMapPins.watchMarker(marker);
      markers.push(marker);
    });
    if (!state.clusterLayer) state.clusterLayer = L.layerGroup().addTo(state.map);
    if (window.EmeraldMapPins) window.EmeraldMapPins.bindCluster(state.map, state.clusterLayer, markers);
    const legend = document.getElementById("ops-map-legend");
    if (legend && window.EmeraldMapPins) legend.innerHTML = window.EmeraldMapPins.legendHtml(shown);
    const shownLine = document.getElementById("ops-map-shown");
    if (shownLine) shownLine.textContent = shown.length + (shown.length === 1 ? " incident shown on this map" : " incidents shown on this map");
    const bounds = AREA_BOUNDS[state.area] || AREA_BOUNDS.all;
    const liveCount = live.filter((event) => matchArea((event && event.areas) || [])).length;
    els.caption.textContent = "Verified desk pins and unverified reported events. Live reported events in view: " + liveCount + ". Positions are approximate.";
    const fit = () => {
      if (!state.map) return;
      state.map.invalidateSize({ pan: false });
      state.map.fitBounds(bounds, mapFitOptions(state.area));
      state.map.eachLayer(function (layer) { if (layer.redraw) layer.redraw(); });
    };
    fit();
    window.EmeraldIsraelRatings = function () { return areaData("israel").ratings || []; };
    if (window.EmeraldIsraelLayers) window.EmeraldIsraelLayers.sync(state.map, state.area === "israel");
    if (state.area === "israel" && els.caption) {
      els.caption.textContent = "Verified desk pins and unverified reported events. Live reported events in view: " + liveCount + ". Positions are approximate. Gaza and West Bank boundaries from geoBoundaries CC BY 4.0.";
    }
    setTimeout(fit, 80);
    setTimeout(fit, 300);
    setTimeout(fit, 700);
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
    els.liveLabel.textContent = stale ? "Desk" : "Live";
    const deskStampRaw = (payload.snapshot && (payload.snapshot.as_of || payload.snapshot.updated_at)) || "";
    const deskStamp = deskStampRaw ? new Date(deskStampRaw).toLocaleString("en-GB", { timeZone: "Europe/London", day: "2-digit", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" }) + " UK" : "";
    const liveStamp = (payload.live && (payload.live.last_polled_at_uk || payload.live.last_polled_at)) || "";
    els.updated.textContent = "Updated " + (payload.generated_at_uk || "waiting");
    els.updated.title = [deskStamp ? "Desk snapshot " + deskStamp : "", liveStamp ? "Live feed " + liveStamp : ""].filter(Boolean).join(" · ");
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
      chip.hidden = areaId === "dez" && state.area !== "dez";
      const rating = areaId === "all" ? "" : canonicalRating((areaData(areaId) || {}).rating);
      if (rating) chip.setAttribute("data-rating", rating);
      else chip.removeAttribute("data-rating");
    });
  }

  function changeGlyph(marker) {
    if (marker === "up") return "▲";
    if (marker === "down") return "▼";
    if (marker === "steady") return "●";
    return "";
  }

  function storedLevel(value) {
    const key = String(value || "").trim().toUpperCase();
    return RING_COLOUR[key] ? key : "";
  }

  function flagMarkup(id) {
    if (id === "me") return '<img class="tile-flag" src="/static/portal/maps/middle-east.svg" alt="">';
    if (id === "hormuz") return '<img class="tile-flag" src="/static/portal/maps/hormuz.svg" alt="">';
    const files = FLAG_FILES[id] || [];
    return '<span class="tile-flags' + (files.length > 1 ? " stacked" : "") + '">' + files.map(function (code) {
      return '<img class="tile-flag" src="/static/portal/flags/' + code + '.svg" alt="">';
    }).join("") + "</span>";
  }

  function tileMediaMarkup(id, index) {
    const lazy = index >= 4 ? ' loading="lazy"' : ' loading="eager"';
    if (id === "me" || id === "hormuz") {
      const src = id === "me" ? "/static/portal/maps/middle-east.svg" : "/static/portal/maps/hormuz.svg";
      return '<img class="tile-flag tile-map-img" src="' + src + '" width="640" height="800" alt="" decoding="async"' + lazy + ">";
    }
    const code = TILE_FLAGS[id];
    if (!code) return "";
    return '<img class="tile-flag cloth" src="/static/portal/flags/' + code + '.webp" srcset="/static/portal/flags/' + code + '-sm.webp 360w, /static/portal/flags/' + code + '.webp 640w" sizes="(max-width: 860px) 46vw, (max-width: 1100px) 30vw, 280px" width="640" height="800" alt="" decoding="async"' + lazy + ">";
  }

  function riskGraphHtml(rating) {
    const order = ["LOW", "MEDIUM", "HIGH", "EXTREME"];
    const index = order.indexOf(rating);
    const colour = RING_COLOUR[rating] || "rgba(11,59,45,.16)";
    const bars = order.map(function (_level, position) {
      const on = index >= 0 && position <= index;
      return '<i class="' + (on ? "on" : "") + '" style="--bar:' + (on ? colour : "rgba(11,59,45,.16)") + '"></i>';
    }).join("");
    return '<span class="risk-graph' + (rating === "EXTREME" ? " extreme" : "") + '" aria-hidden="true">' + bars + "</span>";
  }

  function silhouetteSvg(id) {
    const data = ((window.EMERALD_SILHOUETTES || {})[id]) || { focus: [], neighbours: [] };
    const glowId = "ops-tile-glow-" + id;
    const grid = '<g stroke="rgba(110,231,183,.16)" stroke-width="0.7">' +
      [20, 40, 60, 80, 100, 120, 140].map(function (n) { return '<line x1="' + n + '" y1="0" x2="' + n + '" y2="120"/>'; }).join("") +
      [20, 40, 60, 80, 100].map(function (n) { return '<line x1="0" y1="' + n + '" x2="160" y2="' + n + '"/>'; }).join("") +
      "</g>";
    const neighbours = (data.neighbours || []).map(function (d) {
      return '<path d="' + d + '" fill="none" stroke="rgba(110,231,183,.28)" stroke-width="1"/>';
    }).join("");
    const focus = (data.focus || []).map(function (d) {
      return '<path d="' + d + '" fill="rgba(16,185,129,.16)" stroke="#34D399" stroke-width="2.2" filter="url(#' + glowId + ')"/>';
    }).join("");
    return '<svg class="tile-map" viewBox="0 0 160 120" preserveAspectRatio="xMidYMid meet" aria-hidden="true">' +
      '<defs><filter id="' + glowId + '" x="-20%" y="-20%" width="140%" height="140%"><feGaussianBlur stdDeviation="1.4" result="blur"/><feMerge><feMergeNode in="blur"/><feMergeNode in="SourceGraphic"/></feMerge></filter></defs>' +
      '<rect width="160" height="120" fill="#071A14"/>' + grid + neighbours + focus + "</svg>";
  }

  function tileChangeHtml(change, pdf) {
    if (change.marker) return '<span class="change-marker ' + escapeHtml(change.marker) + '">' + changeGlyph(change.marker) + "</span>";
    if (!pdf.daily_issued) return '<span class="tile-meta">Daily brief not yet issued</span>';
    return '<span class="tile-meta">' + escapeHtml(change.label || "No daily counts filed") + "</span>";
  }

  function tileTimesHtml(freshness) {
    const desk = freshness.desk_verified_uk ? ("Desk " + freshness.desk_verified_uk) : "Desk time not filed";
    const live = freshness.live_feed_uk ? ("Live " + freshness.live_feed_uk) : "Live time not filed";
    const stale = freshness.desk_stale ? " · Desk older than 24 hours" : "";
    return '<span class="tile-meta tile-times">' + escapeHtml(desk + " · " + live + stale) + "</span>";
  }

  function tilePdfHtml(pdf) {
    if (pdf.open_path) return '<button type="button" class="pdf-btn" data-pdf="' + escapeHtml(pdf.open_path) + '">' + escapeHtml(pdf.label || "Open latest PDF") + "</button>";
    return '<button type="button" class="pdf-btn" disabled>No report on file</button>';
  }

  function renderHomeVisibility() {
    const home = state.area === "all";
    const homeRoot = document.getElementById("ops-home");
    const toolbar = document.getElementById("country-toolbar");
    const grid = document.getElementById("ops-country-grid");
    const bottom = document.getElementById("ops-bottom");
    const records = document.getElementById("ops-records");
    const ticker = document.getElementById("ops-ticker");
    const filters = document.getElementById("area-filters");
    const flash = document.getElementById("flash-pin");
    const journey = document.getElementById("journey-site-card");
    const rings = document.getElementById("section-rings");
    if (homeRoot) homeRoot.classList.toggle("hidden", !home);
    const mast = document.getElementById("ops-country-masthead");
    const briefs = document.getElementById("ops-briefs");
    const showBriefs = !home && state.area !== "hormuz" && !state.governorate;
    if (mast) mast.classList.toggle("hidden", home);
    if (briefs) briefs.classList.toggle("hidden", !showBriefs);
    const govSection = document.getElementById("ops-governorates");
    const govView = document.getElementById("ops-governorate-view");
    if (govSection) govSection.classList.toggle("hidden", home || state.area !== "syria" || !!state.governorate);
    if (govView) govView.classList.toggle("hidden", !state.governorate);
    const dezBack = document.getElementById("ops-dez-back-syria");
    if (dezBack) dezBack.classList.toggle("hidden", state.area !== "dez");
    if (toolbar) toolbar.classList.toggle("hidden", home);
    if (grid) grid.classList.toggle("hidden", home);
    if (bottom) bottom.classList.toggle("hidden", home);
    if (records) records.classList.toggle("hidden", home);
    if (ticker) ticker.classList.toggle("hidden", home);
    if (filters) filters.classList.toggle("hidden", home);
    if (flash) flash.classList.toggle("hidden", home);
    if (journey) journey.classList.toggle("hidden", home);
    if (rings) rings.classList.toggle("hidden", home);
  }

  function homeTiles() {
    return RING_COUNTRIES.filter(function (id) { return id !== "dez"; });
  }

  function renderCountryRings() {
    const root = document.getElementById("country-rings");
    if (!root) return;
    root.innerHTML = homeTiles().map(function (id, index) {
      const data = areaData(id);
      const rating = storedLevel(data.rating);
      const name = data.name || id;
      return '<button type="button" class="country-tile" data-area="' + id + '" aria-label="Open ' + escapeHtml(name) + ", " + escapeHtml(rating || "Not rated") + '">' +
        '<span class="tile-media">' + tileMediaMarkup(id, index) + "</span>" +
        '<span class="cname">' + escapeHtml(name) + "</span>" +
        '<span class="tile-rating">' +
          '<span class="risk-level ' + escapeHtml(rating || "NONE") + '">' + escapeHtml(rating || "Not rated") + "</span>" +
          riskGraphHtml(rating) +
        "</span>" +
        '<span class="tile-open">Open →</span>' +
        "</button>";
    }).join("");
    root.querySelectorAll("[data-area]").forEach(function (button) {
      button.addEventListener("click", function () { selectOpsArea(button.getAttribute("data-area")); });
    });
  }

  function renderExecStrip() {
    const root = document.getElementById("exec-strip");
    if (!root) return;
    const executive = (state.payload || {}).executive || {};
    const counts = executive.counts || {};
    const changes = executive.changes || [];
    const tripwires = executive.tripwires || [];
    root.innerHTML = ["EXTREME", "HIGH", "MEDIUM", "LOW"].map(function (rating) {
        const colour = rating === "EXTREME" ? "#000000" : rating === "HIGH" ? "#FF0000" : rating === "MEDIUM" ? "#FFC000" : "#00B050";
        const label = rating === "EXTREME" ? "Extreme" : rating === "HIGH" ? "High" : rating === "MEDIUM" ? "Medium" : "Low";
        return '<span><i style="background:' + colour + (rating === "EXTREME" ? ";border:1px solid #0b3b2d" : "") + '"></i>' + String(counts[rating] || 0) + " " + label + "</span>";
      }).join("") +
      '<button type="button" class="exec-link" id="tripwire-jump">Active tripwires · ' + String(executive.tripwire_count || tripwires.length || 0) + "</button>" +
      (changes.length ? changes.map(function (item) {
        return '<button type="button" class="exec-link" data-area="' + escapeHtml(item.area) + '">' +
          escapeHtml(item.name) + " · " + escapeHtml(item.previous) + " to " + escapeHtml(item.rating) + "</button>";
      }).join("") : "<span>No rating changes in the last 24 hours</span>") +
      '<div class="exec-tripwires hidden" id="tripwire-list">' + (tripwires.length ? tripwires.map(function (item) {
        return '<button type="button" class="exec-link" data-area="' + escapeHtml(item.area) + '">' +
          escapeHtml(item.name) + " · " + escapeHtml(item.trigger) + "</button>";
      }).join("") : "") + "</div>";
    root.querySelectorAll("[data-area]").forEach(function (button) {
      button.addEventListener("click", function () { selectOpsArea(button.getAttribute("data-area")); });
    });
    const jump = document.getElementById("tripwire-jump");
    if (jump) jump.addEventListener("click", function () {
      const list = document.getElementById("tripwire-list");
      if (list) list.classList.toggle("hidden");
    });
  }

  function renderFlashAndJourney() {
    const flash = document.getElementById("flash-pin");
    const journeyRoot = document.getElementById("journey-site-card");
    const freshnessRoot = document.getElementById("country-freshness");
    const area = areaData(state.area === "all" ? "syria" : state.area);
    const alerts = ((state.payload || {}).flash_alerts || []).filter(function (item) {
      const areas = item.areas || [];
      return state.area === "all" || !areas.length || areas.indexOf(state.area) >= 0;
    });
    const activeAlerts = alerts.filter(function (item) { return item.status !== "resolved"; });
    if (flash) {
      const showFlash = state.area !== "all" && (activeAlerts.length || state.section === "flash");
      flash.classList.toggle("hidden", !showFlash);
      flash.classList.toggle("extreme", activeAlerts.some(function (item) { return String(item.severity || "").toUpperCase() === "EXTREME"; }));
      if (!activeAlerts.length) {
        const last = alerts[0];
        flash.innerHTML = '<div class="panel-head"><h2>Flash alerts</h2></div><p>No active flash alerts</p>' +
          (last ? "<article><strong>" + escapeHtml(last.title) + "</strong><p>" + escapeHtml(last.detail || "") + "</p></article>" : "");
      } else flash.innerHTML = activeAlerts.map(function (item) {
        const trail = (item.updates || []).map(function (row) {
          return "<li>" + escapeHtml(row.at || "") + " · " + escapeHtml(row.text) + "</li>";
        }).join("");
        return "<article><div class=\"panel-head\"><h2>Flash Alert</h2><p>" + escapeHtml(item.status === "resolved" ? "Resolved" : (item.severity || "HIGH")) +
          "</p></div><strong>" + escapeHtml(item.title) + "</strong><p>" + escapeHtml(item.detail) + "</p>" +
          (trail ? "<ol>" + trail + "</ol>" : "") + "</article>";
      }).join("");
    }
    if (journeyRoot) {
      const journey = area.journey || {};
      const sites = area.sites || [];
      const filed = Boolean(journey.primary_airport || journey.notam_status || (journey.hospitals || []).length || (journey.emergency_contacts || []).length || sites.length);
      journeyRoot.classList.toggle("hidden", state.area === "all" || (!filed && state.section !== "journey"));
      journeyRoot.innerHTML = '<div class="panel-head"><h2>Journey and site check</h2></div>' +
        (!(journey.primary_airport || journey.notam_status || (journey.hospitals || []).length || (journey.emergency_contacts || []).length || sites.length)
          ? "<p>No journey or site check has been filed for this country.</p>"
          : '<div class="journey-grid"><article><strong>Primary airport</strong><p>' + escapeHtml(journey.primary_airport || "Not filed") +
            "</p></article><article><strong>NOTAM status</strong><p>" + escapeHtml(journey.notam_status || "Not filed") +
            "</p></article><article><strong>Airport to site route</strong><p>" + escapeHtml(journey.route_risk || "Not filed") +
            "</p></article></div>" +
            ((journey.hospitals || []).map(function (item) {
              return "<p><strong>" + escapeHtml(item.name) + "</strong> · " + escapeHtml(item.distance || "Distance not filed") + "</p>";
            }).join("") || "<p>No trauma hospitals have been filed for this country.</p>") +
            ((journey.emergency_contacts || []).map(function (item) {
              return "<p><strong>" + escapeHtml(item.label) + "</strong> · " + escapeHtml(item.phone || "Number not filed") + "</p>";
            }).join("") || "<p>No 24-hour emergency contacts have been filed for this country.</p>"));
      journeyRoot.innerHTML += '<form id="ops-journey-form" class="journey-form"><label>From <input name="origin" required></label> <label>To <input name="destination" required></label> <button class="btn" type="submit">Check route</button></form><div id="ops-journey-result"></div>';
      const form = document.getElementById("ops-journey-form");
      if (form) form.addEventListener("submit", function (event) {
        event.preventDefault();
        const area = areaData(state.area);
        document.getElementById("ops-journey-result").innerHTML = "<article><strong>" + escapeHtml(form.origin.value) + " to " + escapeHtml(form.destination.value) +
          "</strong><span>Current area rating: " + escapeHtml(area.rating || "No rating stated") + ". " +
          escapeHtml(area.rating_note || "Use the latest brief before travel.") + "</span></article>";
      });
    }
    if (freshnessRoot) {
      const freshness = area.freshness || {};
      const rating = storedLevel(area.rating);
      const change = area.change || {};
      const pdf = area.latest_pdf || {};
      const changeText = change.marker ? ((changeGlyph(change.marker) + " " + (change.label || "")).trim()) : (change.label || "");
      const reportText = pdf.daily_issued ? "Daily brief issued" : "Daily brief not yet issued";
      const showChange = changeText && changeText !== reportText && changeText !== "Daily brief not yet issued";
      freshnessRoot.innerHTML = '<span class="freshness-chip">' + escapeHtml(rating || "Not rated") + "</span>" +
        (showChange ? '<span class="freshness-chip">' + escapeHtml(changeText) + "</span>" : "") +
        '<span class="freshness-chip">' + escapeHtml(reportText) + "</span>" +
        '<span class="freshness-chip">' + escapeHtml(freshness.desk_verified_label || "Desk verified time not filed") +
        '</span><span class="freshness-chip">' + escapeHtml(freshness.live_feed_label || "Live feed time not available") + "</span>" +
        (freshness.desk_stale ? '<span class="freshness-chip stale">Desk data is older than 24 hours</span>' : "");
    }
    const pdfBtn = document.getElementById("country-pdf-btn");
    const pdf = area.latest_pdf || {};
    if (pdfBtn) {
      if (pdf.open_path) {
        pdfBtn.classList.remove("hidden");
        pdfBtn.href = pdf.open_path;
      } else {
        pdfBtn.classList.add("hidden");
      }
    }
    renderOpsSectionRings();
    syncOpsStickyOffsets();
    requestAnimationFrame(syncOpsStickyOffsets);
  }

  function syncOpsStickyOffsets() {
    const toolbar = document.getElementById("country-toolbar");
    const rings = document.getElementById("section-rings");
    if (!toolbar || !rings) return;
    const header = document.querySelector(".ops-top");
    document.documentElement.style.setProperty("--site-header-h", (header ? Math.ceil(header.getBoundingClientRect().height) : 72) + "px");
    document.documentElement.style.setProperty("--country-toolbar-h", Math.ceil(toolbar.getBoundingClientRect().height) + "px");
    document.documentElement.style.setProperty("--section-rings-h", Math.ceil(rings.getBoundingClientRect().height) + "px");
  }

  function renderOpsSectionRings() {
    const root = document.getElementById("section-rings");
    if (!root) return;
    const tabs = [
      ["overview", "Overview"], ["flash", "Flash"], ["vitals", "Vitals"], ["map", "Map"], ["journey", "Journey"],
      ["headlines", "Headlines"], ["triggers", "Tripwires"], ["air", "Air"],
    ];
    root.innerHTML = tabs.map(function (pair) {
      const on = state.section === pair[0];
      return '<button type="button" class="section-ring' + (on ? " is-active" : "") + '" data-section-tab="' + pair[0] + '"' + (on ? ' aria-current="true"' : "") + "><span>" + pair[1] + "</span></button>";
    }).join("");
    root.querySelectorAll("[data-section-tab]").forEach(function (button) {
      button.addEventListener("click", function () {
        openOpsSection(button.getAttribute("data-section-tab"));
      });
    });
  }

  function writeOpsHash() {
    const hash = state.area !== "all" ? "#" + state.area + (state.section && state.section !== "overview" ? "/" + state.section : "") : "";
    if ((location.hash || "") !== hash) history.pushState(null, "", location.pathname + hash);
  }

  function openOpsSection(sectionId) {
    state.section = sectionId || "overview";
    document.querySelectorAll("#section-rings [data-section-tab]").forEach(function (button) {
      const on = button.getAttribute("data-section-tab") === state.section;
      button.classList.toggle("is-active", on);
      if (on) button.setAttribute("aria-current", "true");
      else button.removeAttribute("aria-current");
    });
    writeOpsHash();
    applyOpsSectionFocus();
  }

  function applyOpsSectionFocus() {
    const shell = document.querySelector(".ops-shell");
    if (!shell || state.area === "all") return;
    const focus = state.section && state.section !== "overview" ? state.section : "";
    shell.classList.toggle("is-section-focus", !!focus);
    shell.setAttribute("data-focus", focus || "overview");
    renderFlashAndJourney();
    if (state.map) {
      setTimeout(function () {
        state.map.invalidateSize({ pan: false });
        const bounds = AREA_BOUNDS[state.area] || AREA_BOUNDS.all;
        state.map.fitBounds(bounds, mapFitOptions(state.area));
        state.map.eachLayer(function (layer) { if (layer.redraw) layer.redraw(); });
      }, 80);
    }
    const mapPanel = document.getElementById("section-map");
    if (focus === "map" && state.map) {
      setTimeout(function () {
        state.map.invalidateSize({ pan: false });
        const bounds = AREA_BOUNDS[state.area] || AREA_BOUNDS.all;
        state.map.fitBounds(bounds, mapFitOptions(state.area));
        state.map.eachLayer(function (layer) { if (layer.redraw) layer.redraw(); });
        if (window.EmeraldIsraelLayers) window.EmeraldIsraelLayers.sync(state.map, state.area === "israel");
      }, 40);
    }
    if (mapPanel && focus === "map") mapPanel.scrollIntoView({ block: "start" });
    const rings = document.getElementById("section-rings");
    if (rings && focus) rings.scrollIntoView({ block: "start" });
  }

  function syncAreaChips() {
    const row = document.getElementById("area-filters");
    if (!row) return;
    let active = null;
    row.querySelectorAll(".country-chip").forEach((chip) => {
      const on = chip.getAttribute("data-area") === state.area;
      chip.classList.toggle("is-active", on);
      if (on) {
        chip.setAttribute("aria-current", "true");
        active = chip;
      } else {
        chip.removeAttribute("aria-current");
      }
    });
    if (!active || !window.matchMedia("(max-width: 860px)").matches) return;
    const left = active.offsetLeft;
    const right = left + active.offsetWidth;
    if (left < row.scrollLeft + 8) row.scrollLeft = Math.max(0, left - 12);
    else if (right > row.scrollLeft + row.clientWidth - 8) row.scrollLeft = right - row.clientWidth + 12;
  }

  function selectOpsArea(areaId) {
    state.area = areaId || "all";
    state.countryReport = "";
    state.governorate = "";
    state.briefDocs = null;
    syncAreaChips();
    if (state.area !== "all") window.scrollTo(0, 0);
    state.section = "overview";
    const hash = state.area !== "all" ? "#" + state.area : "";
    history.replaceState(null, "", location.pathname + hash);
    renderAll();
  }

  const BRIEF_EMPTY = {
    daily: "No daily briefs have been issued yet.",
    flash: "No flash reports issued",
    weekly: "No weekly briefs have been issued yet.",
    monthly: "No monthly briefs have been issued yet.",
    "risk assessment": "No country threat and risk assessment has been issued yet.",
  };
  const FLASH_EMPTY_NOTE = "Flash reports are issued when an incident meets a defined trigger.";

  function briefType(value) {
    const text = String(value || "").trim().toLowerCase();
    const aliases = {
      daily: "daily", "daily brief": "daily",
      flash: "flash", "flash report": "flash", "flash reports": "flash",
      weekly: "weekly", "weekly brief": "weekly",
      monthly: "monthly", "monthly brief": "monthly",
      "risk assessment": "risk assessment", "risk assessments": "risk assessment",
      "threat and risk assessment": "risk assessment",
      "country threat and risk assessment": "risk assessment",
      tra: "risk assessment", ra: "risk assessment", risk: "risk assessment",
    };
    return aliases[text] || text;
  }

  function briefRegion(value) {
    const text = String(value || "").trim().toLowerCase();
    const aliases = {
      dez: "deir ez-zor", "deir ezzor": "deir ez-zor", "deir ez zor": "deir ez-zor",
      me: "middle east", ksa: "saudi arabia", saudi: "saudi arabia",
      irq: "iraq", sdn: "sudan", ug: "uganda", ke: "kenya", kenyan: "kenya",
      et: "ethiopia", eth: "ethiopia", ethiopian: "ethiopia", cm: "cameroon", cmr: "cameroon", cameroonian: "cameroon", cameroun: "cameroon", ci: "cotedivoire", civ: "cotedivoire", "ivory coast": "cotedivoire", "côte d'ivoire": "cotedivoire", "côte d’ivoire": "cotedivoire", "cote d'ivoire": "cotedivoire", "cote divoire": "cotedivoire", ivorian: "cotedivoire", sn: "senegal", sen: "senegal", senegalese: "senegal", sénégal: "senegal", mg: "madagascar", mdg: "madagascar", malagasy: "madagascar", eg: "egypt", egy: "egypt", egyptian: "egypt", ng: "nigeria", nga: "nigeria", nigerian: "nigeria", bj: "benin", ben: "benin", beninese: "benin", bénin: "benin", rw: "rwanda", rwa: "rwanda", rwandan: "rwanda", rwandese: "rwanda", ua: "ukraine", ukr: "ukraine", ukrainian: "ukraine", kiev: "ukraine", ir: "iran", irn: "iran", iranian: "iran", il: "israel", isr: "israel", israeli: "israel",
      mali: "mali & côte d'ivoire", "mali and cote d'ivoire": "mali & côte d'ivoire",
    };
    return aliases[text] || text;
  }

  function briefDate(value) {
    if (value && typeof value === "object") return "";
    const text = String(value || "").slice(0, 10);
    const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(text);
    if (!match) return text;
    const months = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
    const month = months[Number(match[2]) - 1];
    if (!month) return text;
    return String(Number(match[3])) + " " + month + " " + match[1];
  }

  function opsCountryReportTabLabel(kind) {
    if (state.area === "dez") {
      if (kind === "risk assessment") return "Deir ez-Zor Threat and Risk Assessment";
      if (kind === "flash") return "Deir ez-Zor Flash Reports";
      if (kind === "weekly") return "Deir ez-Zor Weekly";
      if (kind === "monthly") return "Deir ez-Zor Monthly";
      return "Deir ez-Zor Daily";
    }
    const name = (areaData(state.area) && areaData(state.area).name) || state.area;
    if (kind === "risk assessment") return name + " Country Threat and Risk Assessment";
    if (kind === "flash") return name + " Flash Reports";
    if (kind === "weekly") return name + " Weekly Brief";
    if (kind === "monthly") return name + " Monthly Brief";
    return name + " Daily Brief";
  }

  function renderOpsBriefs() {
    const mastName = document.getElementById("ops-country-name");
    const mastRating = document.getElementById("ops-country-rating");
    const area = areaData(state.area);
    const rating = storedLevel(area.rating);
    if (mastName) mastName.textContent = area.name || state.area;
    if (mastRating) mastRating.innerHTML = '<span class="risk-level ' + escapeHtml(rating || "NONE") + '">' + escapeHtml(rating || "Not rated") + "</span>" + riskGraphHtml(rating);
    const shell = document.querySelector(".ops-shell");
    const open = !!state.countryReport && state.area !== "hormuz";
    if (shell) {
      shell.classList.toggle("is-briefs", open);
      shell.classList.toggle("is-governorate", !!state.governorate);
    }
    document.querySelectorAll("#ops-brief-tabs .chip").forEach(function (chip) {
      chip.classList.toggle("is-active", open && chip.dataset.countryReport === state.countryReport);
      chip.textContent = opsCountryReportTabLabel(chip.dataset.countryReport);
    });
    const back = document.getElementById("ops-briefs-back");
    const list = document.getElementById("ops-briefs-list");
    if (back) back.classList.toggle("hidden", !open);
    if (list) list.classList.toggle("hidden", !open);
    if (!open || state.area !== "dez" || state.countryReport === "risk assessment" || state.countryReport === "flash") opsHideBriefMonthFilter("ops-dez-month-filter");
    if (!open || state.countryReport !== "flash") opsHideBriefMonthFilter("ops-flash-month-filter");
    if (!open || !list) return;
    if (!state.briefDocs) {
      list.innerHTML = "<p>Loading briefs.</p>";
      const seq = (state.briefSeq = (state.briefSeq || 0) + 1);
      const area = state.area;
      const kind = state.countryReport;
      fetch("/portal/api/admin/library" + (state.area === "dez" ? "?include_governorates=1" : ""), { credentials: "same-origin" }).then(function (response) {
        if (response.status === 401) {
          location.href = "/portal/login?next=" + encodeURIComponent(location.pathname || "/admin/ops");
          return null;
        }
        return response.json();
      }).then(function (payload) {
        if (!payload) return;
        if (seq !== state.briefSeq || state.area !== area || state.countryReport !== kind) return;
        state.briefDocs = payload.documents || [];
        renderOpsBriefs();
      }).catch(function () {
        if (seq !== state.briefSeq) return;
        list.innerHTML = "<p>These briefs could not be loaded.</p>";
      });
      return;
    }
    const country = area.name || state.area;
    const kind = state.countryReport;
    const docs = state.briefDocs.filter(function (item) {
      if (briefType(item.doc_type) !== kind) return false;
      if (state.area === "dez") {
        const gov = String(item.governorate || "").toLowerCase();
        return briefRegion(item.region) === "deir ez-zor" || gov === "deir-ez-zor";
      }
      if (item.governorate || item.routed_governorate) return false;
      return briefRegion(item.region) === briefRegion(country);
    }).sort(function (a, b) {
      if (kind === "flash") {
        const byIssued = String(b.created_at || b.updated_at || "").localeCompare(String(a.created_at || a.updated_at || ""));
        if (byIssued) return byIssued;
      }
      return String(b.document_date || "").localeCompare(String(a.document_date || ""));
    });
    if (kind === "flash") {
      opsHideBriefMonthFilter("ops-dez-month-filter");
      if (!docs.length) {
        opsHideBriefMonthFilter("ops-flash-month-filter");
        list.innerHTML = '<div class="empty flash-empty"><strong>No flash reports issued</strong><span>' + escapeHtml(FLASH_EMPTY_NOTE) + "</span></div>";
        return;
      }
      opsRenderBriefMonthList(docs, {
        scope: (state.area || "country") + "-flash",
        kind: kind,
        selectId: "ops-flash-month",
        filterId: "ops-flash-month-filter",
        list: list,
        rowHtml: opsFlashRow,
      });
      return;
    }
    if (state.area === "dez" && kind !== "risk assessment" && docs.length) {
      opsRenderBriefMonthList(docs, {
        scope: "dez",
        kind: kind,
        selectId: "ops-dez-month",
        filterId: "ops-dez-month-filter",
        list: list,
      });
      return;
    }
    opsHideBriefMonthFilter("ops-dez-month-filter");
    opsHideBriefMonthFilter("ops-flash-month-filter");
    list.innerHTML = docs.length
      ? docs.map(opsBriefRow).join("")
      : "<p>" + escapeHtml(BRIEF_EMPTY[kind] || "None has been issued yet.") + "</p>";
  }

  function opsBriefRow(item) {
    let openPath = "/admin/library/" + encodeURIComponent(item.id);
    const from = state.governorate ? "syria/" + state.governorate : (state.area === "dez" ? "dez" : "");
    if (from) openPath += "?from=" + encodeURIComponent(from);
    const downloadPath = "/api/v1/library/" + encodeURIComponent(item.id) + "/file?download=1";
    return '<article class="briefs-doc">' +
      '<a class="briefs-doc-open" href="' + openPath + '">' +
        '<span class="briefs-icon" aria-hidden="true">PDF</span>' +
        "<strong>" + escapeHtml(item.title) + "</strong>" +
        "<span>" + escapeHtml(briefDate(item.document_date)) + "</span>" +
      "</a>" +
      '<a class="btn" href="' + downloadPath + '">Download</a>' +
      "</article>";
  }

  function opsFlashIssueZone() {
    if (state.area === "iraq") return { timeZone: "Asia/Baghdad", label: "Baghdad" };
    if (state.area === "saudi" || state.area === "me") return { timeZone: "Asia/Riyadh", label: "Riyadh" };
    if (state.area === "sudan") return { timeZone: "Africa/Khartoum", label: "Khartoum" };
    if (state.area === "kenya") return { timeZone: "Africa/Nairobi", label: "Nairobi" };
    if (state.area === "uganda") return { timeZone: "Africa/Kampala", label: "Kampala" };
    if (state.area === "ethiopia") return { timeZone: "Africa/Addis_Ababa", label: "Addis Ababa" };
    if (state.area === "cameroon") return { timeZone: "Africa/Douala", label: "Yaoundé" };
    if (state.area === "cotedivoire") return { timeZone: "Africa/Abidjan", label: "Abidjan" };
    if (state.area === "senegal") return { timeZone: "Africa/Dakar", label: "Dakar" };
    if (state.area === "madagascar") return { timeZone: "Indian/Antananarivo", label: "Antananarivo" };
    if (state.area === "egypt") return { timeZone: "Africa/Cairo", label: "Cairo" };
    if (state.area === "nigeria") return { timeZone: "Africa/Lagos", label: "Lagos" };
    if (state.area === "benin") return { timeZone: "Africa/Porto-Novo", label: "Cotonou" };
    if (state.area === "rwanda") return { timeZone: "Africa/Kigali", label: "Kigali" };
    if (state.area === "ukraine") return { timeZone: "Europe/Kyiv", label: "Kyiv" };
    if (state.area === "iran") return { timeZone: "Asia/Tehran", label: "Tehran" };
    if (state.area === "israel") return { timeZone: "Asia/Jerusalem", label: "Jerusalem" };
    if (state.area === "lebanon") return { timeZone: "Asia/Beirut", label: "Beirut" };
    if (state.area === "cuba") return { timeZone: "America/Havana", label: "Havana" };
    if (state.area === "mali") return { timeZone: "Africa/Bamako", label: "Bamako" };
    return { timeZone: "Asia/Damascus", label: "Damascus" };
  }

  function opsFlashIssueTime(item) {
    const zone = opsFlashIssueZone();
    const raw = String((item && (item.created_at || item.updated_at)) || "");
    const date = raw ? new Date(raw) : null;
    if (!date || isNaN(date.getTime())) return briefDate(item && item.document_date);
    const parts = new Intl.DateTimeFormat("en-GB", {
      timeZone: zone.timeZone,
      day: "numeric",
      month: "short",
      year: "numeric",
      hour: "2-digit",
      minute: "2-digit",
      hour12: false,
    }).formatToParts(date);
    const value = function (type) {
      return ((parts.find(function (part) { return part.type === type; }) || {}).value) || "";
    };
    return value("day") + " " + value("month") + " " + value("year") + ", " + value("hour") + ":" + value("minute") + " " + zone.label;
  }

  function opsFlashRow(item) {
    let openPath = "/admin/library/" + encodeURIComponent(item.id);
    const from = state.governorate ? "syria/" + state.governorate : (state.area === "dez" ? "dez" : "");
    if (from) openPath += "?from=" + encodeURIComponent(from);
    const downloadPath = "/api/v1/library/" + encodeURIComponent(item.id) + "/file?download=1";
    return '<article class="briefs-doc flash-doc">' +
      '<a class="briefs-doc-open" href="' + openPath + '">' +
        '<span class="flash-alert-badge" aria-hidden="true"><svg viewBox="0 0 16 16" width="18" height="18" focusable="false"><circle cx="8" cy="8" r="7" fill="#FF0000"></circle><path d="M8 4.1v4.8" stroke="#fff" stroke-width="1.7" stroke-linecap="round"></path><circle cx="8" cy="11.3" r="0.9" fill="#fff"></circle></svg></span>' +
        '<span class="flash-doc-copy">' +
          "<strong>" + escapeHtml(item.filename || item.title) + "</strong>" +
          '<span class="flash-headline">' + escapeHtml(item.title || "") + "</span>" +
          '<span class="briefs-doc-date">Issued - ' + escapeHtml(opsFlashIssueTime(item)) + "</span>" +
        "</span>" +
      "</a>" +
      '<a class="btn" href="' + downloadPath + '">Download</a>' +
      "</article>";
  }

  function opsMonthHeading(value) {
    const match = /^(\d{4})-(\d{2})$/.exec(String(value || "").slice(0, 7));
    if (!match) return "Date not stated";
    const months = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
    return (months[Number(match[2]) - 1] || "Date not stated") + " " + match[1];
  }

  function opsBriefMonthKey(item) {
    const key = String((item && item.document_date) || "").slice(0, 7);
    return /^\d{4}-\d{2}$/.test(key) ? key : "unknown";
  }

  function opsBriefMonthOptions(documents) {
    const counts = {};
    documents.forEach(function (item) {
      const key = opsBriefMonthKey(item);
      counts[key] = (counts[key] || 0) + 1;
    });
    const keys = Object.keys(counts).filter(function (key) { return key !== "unknown"; }).sort().reverse();
    if (counts.unknown) keys.push("unknown");
    return keys.map(function (key) {
      return { key: key, label: opsMonthHeading(key) + " (" + counts[key] + ")" };
    });
  }

  function opsRememberedBriefMonth(scope, kind) {
    try { return sessionStorage.getItem("emerald-brief-month:" + scope + ":" + kind) || ""; }
    catch (err) { return ""; }
  }

  function opsRememberBriefMonth(scope, kind, month) {
    try { sessionStorage.setItem("emerald-brief-month:" + scope + ":" + kind, month); }
    catch (err) {}
  }

  function opsRememberedBriefTab(scope) {
    try { return sessionStorage.getItem("emerald-brief-tab:" + scope) || ""; }
    catch (err) { return ""; }
  }

  function opsRememberBriefTab(scope, kind) {
    try { sessionStorage.setItem("emerald-brief-tab:" + scope, kind); }
    catch (err) {}
  }

  function opsChosenBriefMonth(documents, scope, kind) {
    const options = opsBriefMonthOptions(documents);
    const saved = opsRememberedBriefMonth(scope, kind);
    if (saved === "all") return "all";
    if (saved && options.some(function (item) { return item.key === saved; })) return saved;
    return options.length ? options[0].key : "all";
  }

  function opsHideBriefMonthFilter(filterId) {
    const filter = document.getElementById(filterId);
    if (filter) filter.classList.add("hidden");
  }

  function opsRenderBriefMonthList(documents, config) {
    const filter = document.getElementById(config.filterId);
    const select = document.getElementById(config.selectId);
    const options = opsBriefMonthOptions(documents);
    const month = opsChosenBriefMonth(documents, config.scope, config.kind);
    const rowHtml = config.rowHtml || opsBriefRow;
    opsRememberBriefMonth(config.scope, config.kind, month);
    opsRememberBriefTab(config.scope, config.kind);
    if (filter && select && options.length) {
      filter.classList.remove("hidden");
      select.innerHTML = '<option value="all"' + (month === "all" ? " selected" : "") + ">All months</option>" +
        options.map(function (item) {
          return '<option value="' + item.key + '"' + (item.key === month ? " selected" : "") + ">" + escapeHtml(item.label) + "</option>";
        }).join("");
      select.onchange = function () {
        opsRememberBriefMonth(config.scope, config.kind, select.value || "all");
        const visible = select.value === "all" ? documents : documents.filter(function (item) { return opsBriefMonthKey(item) === select.value; });
        config.list.innerHTML = visible.map(rowHtml).join("");
      };
    } else if (filter) {
      filter.classList.add("hidden");
    }
    const visible = month === "all" ? documents : documents.filter(function (item) { return opsBriefMonthKey(item) === month; });
    config.list.innerHTML = visible.length ? visible.map(rowHtml).join("") : "<p>No reports in this month.</p>";
  }

  function opsGovernoratePins() {
    const syria = areaData("syria");
    const dez = areaData("dez");
    const syriaPins = Array.isArray(syria.governorate_pins) ? syria.governorate_pins : (syria.pins || []);
    const dezPins = Array.isArray(dez.governorate_pins) ? dez.governorate_pins : (dez.pins || []);
    return syriaPins.concat(dezPins);
  }

  function opsGovernorateListed(governorateId) {
    const api = window.EmeraldGovernorates;
    if (!api) return [];
    return api.listedIncidents(
      governorateId,
      areaData("syria"),
      opsGovernoratePins(),
      (((state.payload || {}).live || {}).events || [])
    );
  }

  function renderOpsGovernorateMap(governorateId, incidents) {
    const node = document.getElementById("ops-governorate-map");
    const shape = window.EmeraldGovernorates && window.EmeraldGovernorates.byId(governorateId);
    if (!node || !shape || typeof L === "undefined") return;
    if (!state.governorateMap) {
      state.governorateMap = L.map(node, { zoomControl: true, attributionControl: true, worldCopyJump: true });
      L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}", {
        maxZoom: 16, attribution: "Tiles &copy; Esri &mdash; Esri, DeLorme, NAVTEQ",
      }).addTo(state.governorateMap);
      L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Reference/MapServer/tile/{z}/{y}/{x}", {
        maxZoom: 16, attribution: "Tiles &copy; Esri &mdash; Esri, DeLorme, NAVTEQ",
      }).addTo(state.governorateMap);
      state.governorateMap.verified = L.layerGroup().addTo(state.governorateMap);
      state.governorateMap.outline = L.layerGroup().addTo(state.governorateMap);
      state.governorateMap.clusterLayer = L.layerGroup().addTo(state.governorateMap);
    }
    const map = state.governorateMap;
    map.verified.clearLayers();
    map.outline.clearLayers();
    if (map.clusterLayer) map.clusterLayer.clearLayers();
    const rating = window.EmeraldGovernorates.ratingFor(areaData("syria"), governorateId);
    const tone = window.EmeraldGovernorates.outlineStyle(rating);
    (shape.rings || []).forEach(function (ring) {
      L.polygon(ring.map(function (point) { return [point[1], point[0]]; }), {
        color: tone.stroke, weight: 2, fillColor: tone.stroke, fillOpacity: 0.08,
      }).addTo(map.outline);
    });
    if (window.EmeraldMapPins) window.EmeraldMapPins.prepare(incidents);
    const markers = [];
    incidents.forEach(function (pin) {
      if (pin.lat == null || pin.lng == null) return;
      const icon = window.EmeraldMapPins
        ? window.EmeraldMapPins.governorateIcon(pin, rating)
        : pinIcon("verified", pin.rating || pin.severity || rating, pin);
      const marker = L.marker([pin.lat, pin.lng], { icon: icon, title: pin.label || pin.title || "Security incident", keyboard: true });
      marker._pinColour = window.EmeraldMapPins ? window.EmeraldMapPins.itemColour(pin) : "#F6F3EC";
      marker.bindPopup("<strong>" + escapeHtml(pin.label || pin.title || "Security incident") + "</strong>");
      if (window.EmeraldMapPins) window.EmeraldMapPins.watchMarker(marker);
      markers.push(marker);
    });
    const keyNode = document.getElementById("ops-governorate-map-key");
    if (keyNode && window.EmeraldMapPins) {
      keyNode.innerHTML = window.EmeraldMapPins.legendHtml(incidents.filter(function (pin) {
        return pin && pin.lat != null && pin.lng != null;
      }), { round: true });
    }
    const fit = function () {
      map.invalidateSize();
      map.fitBounds(shape.bounds, { padding: [8, 8], maxZoom: 11 });
      if (window.EmeraldMapPins) window.EmeraldMapPins.bindCluster(map, map.clusterLayer, markers);
      else markers.forEach(function (marker) { marker.addTo(map.verified); });
    };
    fit();
    setTimeout(fit, 80);
  }

  function opsGovernorateName(governorateId) {
    const shape = window.EmeraldGovernorates && window.EmeraldGovernorates.byId(governorateId);
    return (shape && shape.name) || "Governorate";
  }

  function renderOpsGovernorateBriefs(governorateId) {
    const briefRoot = document.getElementById("ops-governorate-briefs");
    const tabs = document.getElementById("ops-governorate-report-tabs");
    const kind = state.governorateReport || "daily";
    const name = opsGovernorateName(governorateId);
    const title = document.getElementById("ops-governorate-reports-title");
    if (title) title.textContent = name + " reports";
    if (tabs) {
      tabs.querySelectorAll("[data-gov-report]").forEach(function (button) {
        const word = button.dataset.govReport === "weekly" ? "Weekly" : button.dataset.govReport === "monthly" ? "Monthly" : "Daily";
        button.classList.toggle("is-active", button.dataset.govReport === kind);
        button.textContent = name + " " + word;
      });
    }
    if (!briefRoot) return;
    const seq = (state.govBriefSeq = (state.govBriefSeq || 0) + 1);
    function paint(byKind) {
      if (seq !== state.govBriefSeq || state.governorate !== governorateId || (state.governorateReport || "daily") !== kind) return;
      if (tabs) {
        tabs.querySelectorAll("[data-gov-report]").forEach(function (button) {
          const word = button.dataset.govReport === "weekly" ? "Weekly" : button.dataset.govReport === "monthly" ? "Monthly" : "Daily";
          button.textContent = name + " " + word + " - " + (byKind[button.dataset.govReport] || []).length;
        });
      }
      const docs = byKind[kind] || [];
      if (!docs.length) {
        opsHideBriefMonthFilter("ops-governorate-month-filter");
        briefRoot.innerHTML = "<p>No " + name + " " + kind + " reports have been issued yet.</p>";
        return;
      }
      opsRenderBriefMonthList(docs, {
        scope: "syria/" + governorateId,
        kind: kind,
        selectId: "ops-governorate-month",
        filterId: "ops-governorate-month-filter",
        list: briefRoot,
      });
    }
    const cached = state.govDocs && state.govDocs[governorateId];
    if (cached) paint(cached);
    else briefRoot.innerHTML = "<p>Loading briefs.</p>";
    fetch("/portal/api/admin/library?governorate=" + encodeURIComponent(governorateId), { credentials: "same-origin" })
      .then(function (response) { return response.json(); })
      .then(function (payload) {
        if (seq !== state.govBriefSeq || state.governorate !== governorateId || (state.governorateReport || "daily") !== kind) return;
        const byKind = { daily: [], weekly: [], monthly: [] };
        (payload.documents || []).forEach(function (item) {
          const reportKind = String(item.doc_type || "").toLowerCase();
          if (byKind[reportKind]) byKind[reportKind].push(item);
        });
        Object.keys(byKind).forEach(function (reportKind) {
          byKind[reportKind].sort(function (a, b) {
            return String(b.document_date || "").localeCompare(String(a.document_date || ""));
          });
        });
        state.govDocs = state.govDocs || {};
        state.govDocs[governorateId] = byKind;
        paint(byKind);
      })
      .catch(function () {
        if (seq !== state.govBriefSeq || state.governorate !== governorateId) return;
        if (!cached) briefRoot.innerHTML = "<p>These briefs could not be loaded.</p>";
      });
  }

  function renderOpsGovernorates() {
    const api = window.EmeraldGovernorates;
    const grid = document.getElementById("ops-governorate-grid");
    const shell = document.querySelector(".ops-shell");
    if (shell) shell.classList.toggle("is-governorate", !!state.governorate);
    if (!api || !grid) return;
    if (state.area === "syria" && !state.governorate) {
      grid.innerHTML = api.gridHtml(areaData("syria"), {
        pins: opsGovernoratePins(),
        events: (((state.payload || {}).live || {}).events || []),
        dezRating: storedLevel(areaData("dez").rating),
        canDez: true,
      });
      grid.querySelectorAll("[data-governorate]").forEach(function (button) {
        button.addEventListener("click", function () {
          const id = button.getAttribute("data-governorate");
          if (id === "deir-ez-zor") {
            selectOpsArea("dez");
            return;
          }
          state.area = "syria";
          state.governorate = id;
          state.governorateReport = opsRememberedBriefTab("syria/" + id) || "daily";
          history.replaceState(null, "", location.pathname + "#syria/" + id);
          renderAll();
        });
      });
    }
    if (!state.governorate) return;
    const shape = api.byId(state.governorate);
    const mastName = document.getElementById("ops-country-name");
    const mastRating = document.getElementById("ops-country-rating");
    if (mastName && shape) mastName.textContent = shape.name;
    const rating = api.ratingFor(areaData("syria"), state.governorate);
    if (mastRating) {
      mastRating.innerHTML = rating
        ? '<span class="risk-level ' + rating + '">' + rating + "</span>" + riskGraphHtml(rating)
        : "";
    }
    const centreNode = document.getElementById("ops-governorate-centre");
    if (centreNode) centreNode.textContent = api.centreLabel(shape);
    const incidents = opsGovernorateListed(state.governorate);
    const period = api.periodFor(areaData("syria"), state.governorate);
    const periodNode = document.getElementById("ops-governorate-period");
    if (periodNode) periodNode.textContent = api.countLabel(incidents.length || null, period);
    const incidentRoot = document.getElementById("ops-governorate-incidents");
    if (incidentRoot) {
      incidentRoot.innerHTML = incidents.length
        ? incidents.map(api.incidentHtml).join("")
        : "<p>No recent security incidents have been filed.</p>";
    }
    renderOpsGovernorateBriefs(state.governorate);
    renderOpsGovernorateMap(state.governorate, incidents);
  }

  function renderAll() {
    renderHomeVisibility();
    paintCountryChips();
    syncAreaChips();
    const shell = document.querySelector(".ops-shell");
    if (shell) shell.setAttribute("data-country", state.area);
    renderStatus();
    renderExecStrip();
    renderCountryRings();
    renderHeadlineBand();
    if (state.area === "all") {
      state.countryReport = "";
      return;
    }
    renderOpsBriefs();
    renderOpsGovernorates();
    applyOpsSectionFocus();
    renderFlashAndJourney();
    if (window.EmeraldStarlink) window.EmeraldStarlink.render(state.area, areaData(state.area), areaData("syria"));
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
      opsWriteCache(state.payload);
      const loading = document.getElementById("ops-loading-label");
      if (loading) loading.hidden = true;
      renderAll();
    } catch (err) {
      els.live.dataset.state = "stale";
      els.liveLabel.textContent = "Stale";
      els.stale.textContent = "Data is stale: the dashboard could not refresh";
      els.stale.classList.remove("hidden");
    }
  }

  document.querySelectorAll("#ops-governorate-report-tabs [data-gov-report]").forEach(function (button) {
    button.addEventListener("click", function () {
      state.governorateReport = button.dataset.govReport || "daily";
      if (state.governorate) opsRememberBriefTab("syria/" + state.governorate, state.governorateReport);
      if (state.governorate) renderOpsGovernorateBriefs(state.governorate);
    });
  });
  document.querySelectorAll("#ops-brief-tabs .chip").forEach(function (button) {
    button.addEventListener("click", function () {
      if (state.area === "all" || state.area === "hormuz") return;
      state.countryReport = button.dataset.countryReport;
      if (state.area === "dez") opsRememberBriefTab("dez", state.countryReport);
      renderOpsBriefs();
    });
  });
  const briefsBack = document.getElementById("ops-briefs-back");
  if (briefsBack) briefsBack.addEventListener("click", function () {
    state.countryReport = "";
    renderOpsBriefs();
  });

  document.getElementById("area-filters").addEventListener("click", (event) => {
    const button = event.target.closest("[data-area]");
    if (!button) return;
    selectOpsArea(button.getAttribute("data-area") || "all");
  });
  const back = document.getElementById("back-to-countries");
  if (back) back.addEventListener("click", function () {
    if (state.area === "dez") {
      selectOpsArea("syria");
      return;
    }
    selectOpsArea("all");
  });
  const govBack = document.getElementById("ops-governorate-back");
  if (govBack) govBack.addEventListener("click", function () { selectOpsArea("syria"); });
  const dezBack = document.getElementById("ops-dez-back-syria");
  if (dezBack) dezBack.addEventListener("click", function () { selectOpsArea("syria"); });
  const startParts = (location.hash || "").replace(/^#/, "").split("/");
  if (startParts[0] === "deir-ez-zor") state.area = "dez";
  else if (startParts[0] && RING_COUNTRIES.indexOf(startParts[0]) >= 0) state.area = startParts[0];
  if (startParts[0] === "syria" && startParts[1] && window.EmeraldGovernorates && window.EmeraldGovernorates.byId(startParts[1])) {
    state.governorate = startParts[1];
    state.governorateReport = opsRememberedBriefTab("syria/" + startParts[1]) || "daily";
  } else if (startParts[1]) state.section = startParts[1];
  if (state.area === "dez") state.countryReport = opsRememberedBriefTab("dez") || "";
  syncAreaChips();
  window.addEventListener("hashchange", function () {
    const parts = (location.hash || "").replace(/^#/, "").split("/");
    state.area = parts[0] === "deir-ez-zor" ? "dez" : (RING_COUNTRIES.indexOf(parts[0]) >= 0 ? parts[0] : "all");
    state.governorate = (parts[0] === "syria" && parts[1] && window.EmeraldGovernorates && window.EmeraldGovernorates.byId(parts[1])) ? parts[1] : "";
    state.section = state.governorate ? "overview" : (parts[1] || "overview");
    state.countryReport = "";
    state.briefDocs = null;
    syncAreaChips();
    renderAll();
  });
  window.addEventListener("popstate", function () {
    const parts = (location.hash || "").replace(/^#/, "").split("/");
    state.area = parts[0] === "deir-ez-zor" ? "dez" : (RING_COUNTRIES.indexOf(parts[0]) >= 0 ? parts[0] : "all");
    state.governorate = (parts[0] === "syria" && parts[1] && window.EmeraldGovernorates && window.EmeraldGovernorates.byId(parts[1])) ? parts[1] : "";
    state.countryReport = "";
    state.section = state.governorate ? "overview" : (parts[1] || "overview");
    syncAreaChips();
    renderAll();
  });

  function setCompliance(open) {
    const panel = document.getElementById("ops-compliance");
    const more = document.getElementById("ops-more-sheet");
    const moreBtn = document.getElementById("ops-more-btn");
    if (more) more.classList.add("hidden");
    if (moreBtn) moreBtn.setAttribute("aria-expanded", "false");
    if (!panel) return;
    if (open && window.EmeraldCompliance) window.EmeraldCompliance.render(panel);
    panel.classList.toggle("hidden", !open);
    document.body.classList.toggle("compliance-open", open);
    const desk = document.getElementById("ops-compliance-btn");
    if (desk) desk.classList.toggle("is-active", open);
    if (open) renderHomeVisibility();
    else renderAll();
  }

  const complianceBtn = document.getElementById("ops-compliance-btn");
  if (complianceBtn) complianceBtn.addEventListener("click", function () {
    setCompliance(document.getElementById("ops-compliance").classList.contains("hidden"));
  });
  const complianceMore = document.getElementById("ops-compliance-more");
  if (complianceMore) complianceMore.addEventListener("click", function () { setCompliance(true); });
  const moreBtn = document.getElementById("ops-more-btn");
  const moreSheet = document.getElementById("ops-more-sheet");
  if (moreBtn && moreSheet) {
    moreBtn.addEventListener("click", function () {
      const open = moreSheet.classList.toggle("hidden") === false;
      moreBtn.setAttribute("aria-expanded", open ? "true" : "false");
    });
  }
  document.querySelectorAll("#area-filters .country-chip").forEach(function (chip) {
    chip.addEventListener("click", function () { setCompliance(false); });
  });

  els.fullscreen.addEventListener("click", () => {
    const root = document.documentElement;
    if (!document.fullscreenElement) root.requestFullscreen && root.requestFullscreen();
    else document.exitFullscreen && document.exitFullscreen();
  });

  function opsUserKey() {
    return document.body.getAttribute("data-portal-user") || "";
  }
  function opsWriteCache(payload) {
    const user = opsUserKey();
    if (!user || !payload) return;
    try { sessionStorage.setItem("emerald-ops-cache:" + user, JSON.stringify({ user: user, payload: payload })); }
    catch (err) {}
  }
  function opsClearCaches() {
    try {
      Object.keys(sessionStorage).forEach(function (key) {
        if (key.indexOf("emerald-ops-cache:") === 0 || key.indexOf("emerald-gov-docs:") === 0) sessionStorage.removeItem(key);
      });
    } catch (err) {}
  }
  document.querySelectorAll('a[href="/portal/logout"]').forEach(function (link) {
    link.addEventListener("click", opsClearCaches);
  });
  try {
    const user = opsUserKey();
    const raw = user ? sessionStorage.getItem("emerald-ops-cache:" + user) : "";
    const cached = raw ? JSON.parse(raw) : null;
    if (cached && cached.user === user && cached.payload) {
      state.payload = cached.payload;
      const loading = document.getElementById("ops-loading-label");
      if (loading) loading.hidden = true;
      renderAll();
    }
  } catch (err) {}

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
