(function () {
  const RATING_COLOUR = { LOW: "#00B050", MEDIUM: "#FFC000", HIGH: "#FF0000", EXTREME: "#000000" };
  const REGION_BOUNDS = {
    world: [[-35, -20], [55, 60]],
    "middle-east": [[12, 32], [38, 60]],
    "east-africa": [[-26, 22], [23, 52]],
    "west-central-africa": [[4, -18], [26, 16]],
    "europe-americas": [[19, -86], [53, 41]],
  };
  const ADMIN_TO_ID = {
    Syria: "syria", Iraq: "iraq", "Saudi Arabia": "saudi", Iran: "iran", Israel: "israel",
    Lebanon: "lebanon", Jordan: "jordan", Kuwait: "kuwait", Qatar: "qatar",
    "United Arab Emirates": "uae", Oman: "oman", Yemen: "yemen", Palestine: "westbank",
    Egypt: "egypt", Sudan: "sudan", Kenya: "kenya", Uganda: "uganda", Ethiopia: "ethiopia",
    Rwanda: "rwanda", Madagascar: "madagascar", Nigeria: "nigeria", Cameroon: "cameroon",
    Benin: "benin", Mali: "mali", Senegal: "senegal", "Ivory Coast": "cotedivoire",
    Ukraine: "ukraine", Cuba: "cuba", Bahrain: "bahrain", Gaza: "gaza", "West Bank": "westbank",
  };

  const state = {
    payload: null,
    region: "world",
    window: "24h",
    changedOnly: false,
    map: null,
    countriesLayer: null,
    overlayLayer: null,
    markerLayer: null,
    mapLoading: false,
  };

  function escapeHtml(value) {
    return String(value || "").replace(/[&<>"']/g, (char) => ({
      "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
    }[char]));
  }

  function pad(value) {
    return String(value).padStart(2, "0");
  }

  function tickClock() {
    const parts = new Intl.DateTimeFormat("en-GB", {
      timeZone: "Europe/London",
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
      hour12: false,
    }).formatToParts(new Date());
    const lookup = {};
    parts.forEach((part) => { lookup[part.type] = part.value; });
    const node = document.getElementById("clock-uk");
    if (node) node.textContent = pad(lookup.hour) + ":" + pad(lookup.minute) + ":" + pad(lookup.second);
  }

  function globalData() {
    return (state.payload && state.payload.global) || { countries: [], advisory_changes: [], official_alerts: [], source_health: [] };
  }

  function countries() {
    return globalData().countries || [];
  }

  function visibleCountries() {
    return countries().filter(function (item) {
      if (state.region !== "world" && item.region !== state.region) return false;
      if (state.changedOnly && !item.changed_today) return false;
      return true;
    });
  }

  function ratingChip(rating, label) {
    const level = rating || "";
    return '<span class="rating-chip ' + escapeHtml(level || "NONE") + '">' + escapeHtml(label || level || "Not rated") + "</span>";
  }

  function riskGraphHtml(rating, mini) {
    const order = ["LOW", "MEDIUM", "HIGH", "EXTREME"];
    const index = order.indexOf(rating);
    const colours = { LOW: "#00B050", MEDIUM: "#FFC000", HIGH: "#FF0000", EXTREME: "#000000" };
    const colour = colours[rating] || "";
    const bars = order.map(function (_level, position) {
      const on = index >= 0 && position <= index;
      return '<i class="' + (on ? "on" : "") + '" style="--bar:' + (on ? colour : "rgba(243,247,245,.14)") + '"></i>';
    }).join("");
    return '<span class="risk-graph' + (mini ? " mini" : "") + (rating === "EXTREME" ? " extreme" : "") + '" aria-hidden="true">' + bars + "</span>";
  }

  function incidentRing(label) {
    const missing = !label || label === "—";
    const value = missing ? 0 : Math.max(0, Number(label) || 0);
    const radius = 18;
    const circ = 2 * Math.PI * radius;
    const portion = missing ? 0 : Math.min(1, value / 12);
    const offset = circ - portion * circ;
    return '<span class="incident-ring" aria-label="Today\'s incidents ' + escapeHtml(missing ? "not filed" : label) + '">' +
      '<svg viewBox="0 0 48 48" aria-hidden="true">' +
      '<circle cx="24" cy="24" r="18" fill="none" stroke="rgba(243,247,245,.14)" stroke-width="5"></circle>' +
      '<circle cx="24" cy="24" r="18" fill="none" stroke="#6EE7B7" stroke-width="5" stroke-linecap="round" ' +
      'stroke-dasharray="' + circ.toFixed(2) + '" stroke-dashoffset="' + offset.toFixed(2) + '" transform="rotate(-90 24 24)"></circle>' +
      "</svg><strong>" + escapeHtml(missing ? "—" : label) + "</strong></span>";
  }

  function toneClass(kind, value) {
    const text = String(value || "").toLowerCase();
    if (kind === "movement") {
      if (text.indexOf("essential") >= 0) return "tone-high";
      if (text.indexOf("control") >= 0) return "tone-medium";
      if (text.indexOf("normal") >= 0) return "tone-low";
    }
    if (kind === "trend") {
      if (text.indexOf("ris") >= 0 || text.indexOf("wors") >= 0) return "tone-high";
      if (text.indexOf("fall") >= 0 || text.indexOf("eas") >= 0 || text.indexOf("improv") >= 0) return "tone-low";
      if (text.indexOf("steady") >= 0) return "tone-steady";
    }
    return "tone-muted";
  }

  function regionCountries() {
    return countries().filter(function (item) {
      return state.region === "world" || item.region === state.region;
    });
  }

  function sumFiled(rows, key) {
    let total = 0;
    let seen = false;
    rows.forEach(function (item) {
      if (item[key] == null || item[key] === "") return;
      seen = true;
      total += Number(item[key]) || 0;
    });
    return seen ? String(total) : "—";
  }

  function countryById(id) {
    return countries().find(function (item) { return item.id === id; }) || null;
  }

  const FLAG_CODE = {
    syria: "sy", iraq: "iq", saudi: "sa", iran: "ir", israel: "il", lebanon: "lb",
    jordan: "jo", kuwait: "kw", bahrain: "bh", qatar: "qa", uae: "ae", oman: "om",
    yemen: "ye", gaza: "ps", westbank: "ps", egypt: "eg", sudan: "sd", kenya: "ke",
    uganda: "ug", ethiopia: "et", rwanda: "rw", madagascar: "mg", nigeria: "ng",
    cameroon: "cm", benin: "bj", mali: "ml", senegal: "sn", cotedivoire: "ci",
    ukraine: "ua", cuba: "cu",
  };

  function flagAlt(item) {
    if (!item) return "Flag";
    if (item.id === "gaza" || item.id === "westbank") return "Palestinian flag";
    return (item.name || "Country") + " flag";
  }

  function flagHtml(item) {
    const code = item && FLAG_CODE[item.id];
    if (!code) return "";
    return '<img class="country-flag" src="/static/portal/flags/4x3/' + code + '.svg" width="24" height="18" alt="' + escapeHtml(flagAlt(item)) + '">';
  }

  function nameWithFlag(item) {
    return '<span class="name-with-flag">' + flagHtml(item) + "<span>" + escapeHtml(item.name) + "</span></span>";
  }

  function popupHtml(country) {
    return '<div class="map-popup">' + flagHtml(country) + "<strong>" + escapeHtml(country.name) + "</strong>" +
      ratingChip(country.rating, country.rating_label) +
      '<button type="button" class="map-popup-open" data-open-country="' + escapeHtml(country.id) + '">Open country</button></div>';
  }

  function renderCountries() {
    const root = document.getElementById("country-list");
    if (!root) return;
    const rows = visibleCountries();
    if (!rows.length) {
      root.innerHTML = '<p class="empty">No countries match this filter.</p>';
      return;
    }
    root.innerHTML = rows.map(function (item) {
      const brief = item.brief_path
        ? '<a href="' + escapeHtml(item.brief_path) + '">' + escapeHtml(item.brief_label || "Open latest brief") + "</a>"
        : '<span class="meta-line">No brief on file</span>';
      return '<article class="country-row" id="country-' + escapeHtml(item.id) + '">' +
        "<div><p class=\"country-name\">" + nameWithFlag(item) + "</p>" +
        '<p class="meta-line">' + escapeHtml(item.movement_today_label || "—") +
        (item.rating_raised_uk ? " · Raised " + escapeHtml(item.rating_raised_uk) : "") + "</p>" +
        brief + "</div>" +
        '<span class="row-rating">' + ratingChip(item.rating, item.rating_label) + riskGraphHtml(item.rating, true) + "</span>" +
        "</article>";
    }).join("");
  }

  function windowStart(key) {
    const now = Date.now();
    if (key === "7d") return now - 7 * 24 * 60 * 60 * 1000;
    if (key === "30d") return now - 30 * 24 * 60 * 60 * 1000;
    return now - 24 * 60 * 60 * 1000;
  }

  function renderAdvisories() {
    const root = document.getElementById("advisory-list");
    if (!root) return;
    const start = windowStart(state.window);
    const rows = (globalData().advisory_changes || []).filter(function (item) {
      const stamp = Date.parse(item.at || "");
      return !item.at || isNaN(stamp) || stamp >= start;
    });
    if (!rows.length) {
      root.innerHTML = "<li class=\"empty\">No advisory level changes in this window.</li>";
      return;
    }
    root.innerHTML = rows.map(function (item) {
      const chip = (item.body || "US") + " - " + (item.new_level || "Level");
      const named = countryById(item.country);
      return '<li class="change-row"><span class="advisory-chip">' + escapeHtml(chip) + "</span>" +
        "<strong>" + escapeHtml((named && named.name) || item.country_name || "Country") + "</strong>" +
        '<span class="meta-line">' + escapeHtml(item.previous_level || "—") + " to " + escapeHtml(item.new_level || "—") +
        " · " + escapeHtml(item.at_uk || "Time not filed") + "</span></li>";
    }).join("");
  }

  function alertHtml(item) {
    return '<li class="alert-row"><strong>' + escapeHtml(item.title) + "</strong>" +
      '<span class="meta-line">' + escapeHtml(item.source || "Official source") +
      " · " + escapeHtml(item.kind || "statement") +
      " · " + escapeHtml(item.at_uk || "Time not filed") + "</span>" +
      (item.detail ? "<span>" + escapeHtml(item.detail) + "</span>" : "") +
      "</li>";
  }

  function renderAlerts() {
    const verified = document.getElementById("verified-alerts");
    const unverified = document.getElementById("unverified-alerts");
    const filed = globalData().verified_alerts || [];
    const open = globalData().unverified_alerts || [];
    if (verified) verified.innerHTML = filed.length ? filed.map(alertHtml).join("") : '<li class="empty">No filed official statements in this snapshot.</li>';
    if (unverified) unverified.innerHTML = open.length ? open.map(alertHtml).join("") : '<li class="empty">No unverified statements are listed.</li>';
  }

  function renderTiles() {
    const root = document.getElementById("tile-grid");
    if (!root) return;
    const rows = visibleCountries();
    if (!rows.length) {
      root.innerHTML = '<p class="empty">No country tiles match this filter.</p>';
      return;
    }
    root.innerHTML = rows.map(function (item) {
      const brief = item.brief_path
        ? '<a class="tile-brief" href="' + escapeHtml(item.brief_path) + '">' + escapeHtml(item.brief_label || "Open latest brief") + "</a>"
        : '<span class="meta-line">No brief on file</span>';
      return '<article class="risk-tile" data-country="' + escapeHtml(item.id) + '">' +
        "<h3>" + nameWithFlag(item) + "</h3>" +
        '<div class="tile-rating">' + ratingChip(item.rating, item.rating_label) + riskGraphHtml(item.rating, false) + "</div>" +
        '<div class="tile-figures">' +
          '<div class="figure-card ring-card"><p>Today\'s incidents</p>' + incidentRing(item.incidents_today_label) + "</div>" +
          '<div class="figure-card"><p>Killed</p><strong class="big-number">' + escapeHtml(item.killed_label || "—") + "</strong></div>" +
          '<div class="figure-card"><p>Injured</p><strong class="big-number">' + escapeHtml(item.injured_label || "—") + "</strong></div>" +
        "</div>" +
        '<div class="tile-labels">' +
          '<span class="short-label ' + toneClass("movement", item.movement_label) + '">' + escapeHtml(item.movement_label || "—") + "</span>" +
          '<span class="short-label ' + toneClass("trend", item.trend_label) + '">' + escapeHtml(item.trend_label || "—") + "</span>" +
        "</div>" +
        '<p class="tile-bottom">' + escapeHtml(item.bottom_line_label || "—") + "</p>" +
        brief +
        "</article>";
    }).join("");
  }

  function renderSources() {
    const root = document.getElementById("source-list");
    if (!root) return;
    const rows = globalData().source_health || [];
    if (!rows.length) {
      root.innerHTML = '<p class="empty">No official source checks have been filed yet.</p>';
      return;
    }
    root.innerHTML = rows.map(function (item) {
      return '<article class="source-chip"><strong>' + escapeHtml(item.source) + "</strong><span>Last checked " +
        escapeHtml(item.last_checked_uk || "Not checked") + "</span></article>";
    }).join("");
  }

  function renderFigureStrip() {
    const root = document.getElementById("figure-strip");
    if (!root) return;
    const rows = regionCountries();
    const counts = { EXTREME: 0, HIGH: 0, MEDIUM: 0, LOW: 0 };
    rows.forEach(function (item) {
      if (counts[item.rating] != null) counts[item.rating] += 1;
    });
    const changed = rows.filter(function (item) { return item.changed_today; }).length;
    const cards = [
      ["Countries", String(rows.length), ""],
      ["Extreme", String(counts.EXTREME), "EXTREME"],
      ["High", String(counts.HIGH), "HIGH"],
      ["Medium", String(counts.MEDIUM), "MEDIUM"],
      ["Low", String(counts.LOW), "LOW"],
      ["Incidents today", sumFiled(rows, "incidents_today"), ""],
      ["Killed", sumFiled(rows, "killed"), ""],
      ["Injured", sumFiled(rows, "injured"), ""],
      ["Changed today", String(changed), ""],
    ];
    root.innerHTML = cards.map(function (card) {
      return '<article class="figure-card headline-card' + (card[2] ? " rating-" + card[2] : "") + '">' +
        "<p>" + escapeHtml(card[0]) + "</p><strong class=\"big-number\">" + escapeHtml(card[1]) + "</strong></article>";
    }).join("");
  }

  function renderLegend() {
    const root = document.getElementById("map-legend");
    if (!root) return;
    root.innerHTML = ["LOW", "MEDIUM", "HIGH", "EXTREME"].map(function (level) {
      return ratingChip(level, level);
    }).join("") + ratingChip("", "Not rated");
  }

  function styleFor(feature) {
    const props = (feature && feature.properties) || {};
    const id = props.id || ADMIN_TO_ID[props.ADMIN] || ADMIN_TO_ID[props.name] || "";
    const country = countryById(id);
    const rating = country && country.rating;
    const covered = !!country;
    const inRegion = !country || state.region === "world" || country.region === state.region;
    return {
      color: rating === "EXTREME" ? "#F3F7F5" : "#0b1f18",
      weight: covered ? 1.2 : 0.4,
      fillColor: rating ? RATING_COLOUR[rating] : (covered ? "#1b3a30" : "#10241c"),
      fillOpacity: covered && inRegion ? (rating ? 0.82 : 0.45) : 0.18,
    };
  }

  function hideLevantChooser() {
    const chooser = document.getElementById("levant-chooser");
    if (chooser) chooser.classList.add("hidden");
  }

  function showLevantChooser() {
    const chooser = document.getElementById("levant-chooser");
    if (chooser) chooser.classList.remove("hidden");
  }

  function openCountry(id, options) {
    const country = countryById(id);
    if (!country) return;
    const opts = options || {};
    if (!opts.skipChooser && (id === "israel" || id === "gaza" || id === "westbank") && state.map && state.map.getZoom() < 7) {
      showLevantChooser();
      return;
    }
    hideLevantChooser();
    if (country.ops_area) {
      location.href = "/admin/ops#" + country.ops_area;
      return;
    }
    const tile = document.querySelector('.risk-tile[data-country="' + id + '"]');
    const row = document.getElementById("country-" + id);
    (tile || row) && (tile || row).scrollIntoView({ block: "center" });
  }

  function bindLayer(feature, layer) {
    const props = (feature && feature.properties) || {};
    const id = props.id || ADMIN_TO_ID[props.ADMIN] || ADMIN_TO_ID[props.name] || "";
    const country = countryById(id);
    const name = (country && country.name) || props.name || props.ADMIN || "Country";
    const rating = country ? country.rating_label : "";
    const flag = country ? flagHtml(country) : "";
    if (country) {
      layer.bindPopup(popupHtml(country));
      layer.on("click", function () {
        if ((country.id === "israel" || country.id === "gaza" || country.id === "westbank") && state.map && state.map.getZoom() < 7) {
          showLevantChooser();
        }
      });
    } else {
      layer.bindTooltip(name + (rating ? " · " + rating : ""), { sticky: true });
    }
  }

  function ensureMap() {
    if (state.map || typeof L === "undefined") return;
    state.map = L.map("global-map", { zoomControl: true, attributionControl: true, worldCopyJump: true }).setView([20, 20], 2);
    L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}", {
      maxZoom: 8,
      attribution: "Tiles &copy; Esri",
    }).addTo(state.map);
  }

  function fitRegion() {
    if (!state.map) return;
    const bounds = REGION_BOUNDS[state.region] || REGION_BOUNDS.world;
    state.map.invalidateSize();
    state.map.fitBounds(bounds, { padding: [12, 12], maxZoom: state.region === "world" ? 3 : 5 });
  }

  const SMALL_MARKERS = {
    bahrain: [26.07, 50.55],
    westbank: [31.95, 35.28],
    gaza: [31.42, 34.38],
  };

  function markerRadius() {
    return window.matchMedia && window.matchMedia("(max-width: 720px)").matches ? 6 : 6;
  }

  function paintMarkers() {
    if (!state.map) return;
    if (!state.markerLayer) state.markerLayer = L.layerGroup().addTo(state.map);
    state.markerLayer.clearLayers();
    if (state.region === "world" || (state.map && state.map.getZoom() < 5)) return;
    Object.keys(SMALL_MARKERS).forEach(function (id) {
      const country = countryById(id);
      if (!country) return;
      if (country.region !== state.region) return;
      const rating = country.rating || "";
      const marker = L.circleMarker(SMALL_MARKERS[id], {
        radius: markerRadius(),
        color: rating === "EXTREME" ? "#F3F7F5" : "#0b1f18",
        weight: 1.5,
        fillColor: rating ? RATING_COLOUR[rating] : "#1b3a30",
        fillOpacity: 0.95,
        bubblingMouseEvents: false,
      });
      marker.bindPopup(popupHtml(country));
      marker.on("click", function () {
        if ((id === "gaza" || id === "westbank") && state.map && state.map.getZoom() < 7) {
          showLevantChooser();
        }
      });
      marker.bringToFront();
      marker.addTo(state.markerLayer);
    });
  }

  function paintMap() {
    ensureMap();
    if (!state.map) return;
    if (state.countriesLayer) state.countriesLayer.setStyle(styleFor);
    if (state.overlayLayer) {
      state.overlayLayer.setStyle(styleFor);
      state.overlayLayer.bringToFront();
    }
    paintMarkers();
    fitRegion();
  }

  function loadMap() {
    ensureMap();
    if (!state.map || state.countriesLayer || state.mapLoading) {
      paintMap();
      return;
    }
    state.mapLoading = true;
    Promise.all([
      fetch("/static/world-countries.geojson", { cache: "force-cache" }).then(function (response) { return response.json(); }),
      fetch("/static/portal/global-overlays.geojson", { cache: "force-cache" }).then(function (response) { return response.json(); }),
    ]).then(function (pair) {
      state.countriesLayer = L.geoJSON(pair[0], {
        style: styleFor,
        onEachFeature: bindLayer,
        filter: function (feature) {
          const admin = ((feature.properties || {}).ADMIN) || "";
          return admin !== "Palestine";
        },
      }).addTo(state.map);
      state.overlayLayer = L.geoJSON(pair[1], { style: styleFor, onEachFeature: bindLayer }).addTo(state.map);
      state.mapLoading = false;
      paintMap();
    }).catch(function () {
      state.mapLoading = false;
      const node = document.getElementById("global-map");
      if (node) node.insertAdjacentHTML("beforeend", '<p class="empty">The world map could not be loaded.</p>');
    });
  }

  function renderStatus() {
    const payload = state.payload || {};
    const updated = document.getElementById("last-updated");
    if (updated) updated.textContent = "Updated " + (payload.generated_at_uk || "waiting");
    const loading = document.getElementById("global-loading");
    if (loading) loading.classList.add("hidden");
    const empty = document.getElementById("global-empty");
    const rated = countries().some(function (item) { return !!item.rating; });
    if (empty) empty.classList.toggle("hidden", rated);
  }

  function renderAll() {
    renderStatus();
    renderFigureStrip();
    renderCountries();
    renderAdvisories();
    renderAlerts();
    renderTiles();
    renderSources();
    renderLegend();
    loadMap();
  }

  async function refresh() {
    try {
      const response = await fetch("/portal/api/admin/global?tenant=emerald", { credentials: "same-origin" });
      if (response.status === 401) {
        location.href = "/portal/login?next=" + encodeURIComponent(location.pathname || "/admin/global");
        return;
      }
      if (response.status === 404) {
        location.href = "/admin/ops";
        return;
      }
      if (!response.ok) throw new Error("refresh failed");
      state.payload = await response.json();
      renderAll();
    } catch (err) {
      const loading = document.getElementById("global-loading");
      if (loading) loading.textContent = "The global picture could not be refreshed.";
    }
  }

  document.getElementById("region-tabs").addEventListener("click", function (event) {
    const button = event.target.closest("[data-region]");
    if (!button) return;
    state.region = button.getAttribute("data-region") || "world";
    hideLevantChooser();
    document.querySelectorAll("#region-tabs .tab").forEach(function (tab) {
      const on = tab === button;
      tab.classList.toggle("is-active", on);
      if (on) tab.setAttribute("aria-current", "true");
      else tab.removeAttribute("aria-current");
    });
    renderFigureStrip();
    renderCountries();
    renderTiles();
    paintMap();
  });
  document.getElementById("advisory-windows").addEventListener("click", function (event) {
    const button = event.target.closest("[data-window]");
    if (!button) return;
    state.window = button.getAttribute("data-window") || "24h";
    document.querySelectorAll("#advisory-windows .tab").forEach(function (tab) {
      const on = tab === button;
      tab.classList.toggle("is-active", on);
      if (on) tab.setAttribute("aria-current", "true");
      else tab.removeAttribute("aria-current");
    });
    renderAdvisories();
  });
  document.getElementById("changed-today").addEventListener("click", function () {
    state.changedOnly = !state.changedOnly;
    const button = document.getElementById("changed-today");
    button.setAttribute("aria-pressed", state.changedOnly ? "true" : "false");
    button.classList.toggle("is-active", state.changedOnly);
    renderFigureStrip();
    renderCountries();
    renderTiles();
  });
  document.addEventListener("click", function (event) {
    const button = event.target.closest("[data-open-country]");
    if (!button) return;
    openCountry(button.getAttribute("data-open-country"), { skipChooser: true });
  });
  const levantChooser = document.getElementById("levant-chooser");
  if (levantChooser) {
    levantChooser.addEventListener("click", function (event) {
      const button = event.target.closest("[data-levant]");
      if (!button) return;
      openCountry(button.getAttribute("data-levant"), { skipChooser: true });
    });
  }

  tickClock();
  setInterval(tickClock, 1000);
  refresh();
  setInterval(refresh, 30000);
})();
