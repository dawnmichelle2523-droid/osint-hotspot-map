(function () {
  const AREA_BOUNDS = {
    all: [[-1.6, -12], [38, 60]],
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
  const RING = { LOW: 0.28, MEDIUM: 0.48, HIGH: 0.72, EXTREME: 0.92 };
  const RING_COLOUR = { LOW: "#00B050", MEDIUM: "#FFC000", HIGH: "#FF0000", EXTREME: "#000000" };
  const RING_TEXT = { LOW: "#04130d", MEDIUM: "#04130d", HIGH: "#FF0000", EXTREME: "#ffffff" };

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
  const RING_COUNTRIES = ["syria", "dez", "me", "iraq", "sudan", "mali", "saudi", "cuba", "lebanon", "uganda", "kenya", "ethiopia", "cameroon", "cotedivoire", "senegal", "madagascar", "egypt", "nigeria", "benin", "rwanda", "ukraine", "iran", "israel", "hormuz"];
  const SECURITY_PIN_KINDS = /security|conflict|attack|clash|crime|protest|unrest|watch|incident|military/i;
  const state = {
    area: "all", view: "picture", payload: null, maps: {}, reportType: "", reportPage: 1, clientSlug: "",
    showSteadyFeeds: false, countryReport: "", assessType: "basic", turnaround: "standard",
    subscriber: false, siteRate: "visit", siteDays: 1, fullBand: "range",
    requestSeq: 0, clientSeq: 0, reportSeq: 0, hormuzSeq: 0, loadSeq: 0,
    clientAbort: null, reportAbort: null, hormuzAbort: null, loadAbort: null, loadInFlight: false,
    openOp: "", section: "overview", sectionPinned: false, openCards: {}, governorate: "", governorateReport: "daily", governorateMap: null,
  };
  const SECTION_TABS = [
    ["flash", "Flash"],
    ["vitals", "Vitals"],
    ["pulse", "Pulse"],
    ["forecast", "Forecast"],
    ["map", "Map"],
    ["journey", "Journey"],
    ["tickers", "Tickers"],
    ["aviation", "Aviation"],
    ["travel", "Travel"],
    ["protests", "Protests"],
    ["weather", "Weather"],
    ["utilities", "Utilities"],
    ["borders", "Borders"],
    ["maritime", "Maritime"],
    ["health-disasters", "Health"],
    ["reports", "Reports"],
  ];
  const COUNTRY_REPORT_LABELS = {
    daily: "Daily briefs",
    flash: "Flash Reports",
    weekly: "Weekly briefs",
    monthly: "Monthly briefs",
    "risk assessment": "Country Threat and Risk Assessment",
  };
  const COUNTRY_REPORT_EMPTY = {
    daily: "No daily briefs have been issued yet.",
    flash: "No flash reports issued",
    weekly: "No weekly briefs have been issued yet.",
    monthly: "No monthly briefs have been issued yet.",
    "risk assessment": "No country threat and risk assessment has been issued yet.",
  };
  const FLASH_EMPTY_NOTE = "Flash reports are issued when an incident meets a defined trigger.";

  function $(id) { return document.getElementById(id); }
  function syriaSite() {
    return !!(document.body && (document.body.classList.contains("syria-site") || document.body.getAttribute("data-site") === "syria" || location.pathname === "/syria" || location.pathname.indexOf("/syria/") === 0));
  }
  function middleEastSite() {
    return !!(document.body && (document.body.classList.contains("middle-east-site") || document.body.getAttribute("data-site") === "middle-east" || location.pathname === "/middle-east" || location.pathname.indexOf("/middle-east/") === 0));
  }
  function ksaSite() {
    return !!(document.body && (document.body.classList.contains("ksa-site") || document.body.getAttribute("data-site") === "ksa" || location.pathname === "/ksa" || location.pathname.indexOf("/ksa/") === 0));
  }
  function iraqSite() {
    return !!(document.body && (document.body.classList.contains("iraq-site") || document.body.getAttribute("data-site") === "iraq" || location.pathname === "/iraq" || location.pathname.indexOf("/iraq/") === 0));
  }
  function sudanSite() {
    return !!(document.body && (document.body.classList.contains("sudan-site") || document.body.getAttribute("data-site") === "sudan" || location.pathname === "/sudan" || location.pathname.indexOf("/sudan/") === 0));
  }
  function kenyaSite() {
    return !!(document.body && (document.body.classList.contains("kenya-site") || document.body.getAttribute("data-site") === "kenya" || location.pathname === "/kenya" || location.pathname.indexOf("/kenya/") === 0));
  }
  function standaloneSite() {
    return syriaSite() || middleEastSite() || ksaSite() || iraqSite() || sudanSite() || kenyaSite() || kenyaSite();
  }
  function operationsApiRoot() {
    if (middleEastSite()) return "/middle-east/api";
    if (ksaSite()) return "/ksa/api";
    if (iraqSite()) return "/iraq/api";
    if (sudanSite()) return "/sudan/api";
    if (kenyaSite()) return "/kenya/api";
    return syriaSite() ? "/syria/api" : "/portal/api/operations";
  }
  function operationsApiUrl(path) {
    return operationsApiRoot() + path;
  }
  function siteHomePath() {
    if (middleEastSite()) return "/middle-east";
    if (ksaSite()) return "/ksa";
    if (iraqSite()) return "/iraq";
    if (sudanSite()) return "/sudan";
    if (kenyaSite()) return "/kenya";
    return syriaSite() ? "/syria" : "/operations";
  }
  function ksaPathParts() {
    return location.pathname.replace(/\/+$/, "").split("/").filter(Boolean);
  }
  function iraqPathParts() {
    return location.pathname.replace(/\/+$/, "").split("/").filter(Boolean);
  }
  function sudanPathParts() {
    return location.pathname.replace(/\/+$/, "").split("/").filter(Boolean);
  }
  function kenyaPathParts() {
    return location.pathname.replace(/\/+$/, "").split("/").filter(Boolean);
  }
  function syriaPathParts() {
    return location.pathname.replace(/\/+$/, "").split("/").filter(Boolean);
  }
  function middleEastPathParts() {
    return location.pathname.replace(/\/+$/, "").split("/").filter(Boolean);
  }
  function escapeHtml(value) {
    return String(value || "").replace(/[&<>"']/g, function (char) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[char];
    });
  }
  function zonedClock(timeZone) {
    return new Intl.DateTimeFormat("en-GB", {
      timeZone: timeZone, hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false,
    }).format(new Date());
  }
  function tickClocks() {
    const date = new Intl.DateTimeFormat("en-GB", {
      timeZone: "Europe/London", day: "numeric", month: "short", year: "numeric",
    }).format(new Date());
    $("clock-uk").textContent = new Intl.DateTimeFormat("en-GB", {
      timeZone: "Europe/London", hour: "2-digit", minute: "2-digit", hour12: false,
    }).format(new Date()) + " UK";
  }
  function formatDay(value) {
    const stamp = String(value || "").slice(0, 10);
    if (!/^\d{4}-\d{2}-\d{2}$/.test(stamp)) return String(value || "");
    const date = new Date(stamp + "T00:00:00Z");
    return new Intl.DateTimeFormat("en-GB", { timeZone: "UTC", day: "numeric", month: "short", year: "numeric" }).format(date);
  }
  function tidyDates(text) {
    return String(text || "").replace(/\b\d{4}-\d{2}-\d{2}\b/g, function (stamp) { return formatDay(stamp); });
  }
  function selectedArea() {
    return state.area === "all" ? "syria" : state.area;
  }
  function mapFitOptions(area) {
    if (area === "israel") return { padding: [8, 8], maxZoom: 8 };
    return { padding: [18, 18], maxZoom: area === "all" ? 5 : 8 };
  }
  function scopedAreas() {
    return (((state.payload || {}).viewer || {}).area_ids) || [];
  }
  function canViewArea(id) {
    const scoped = scopedAreas();
    if (!scoped.length) return true;
    return scoped.indexOf(id) >= 0 || (id === "hormuz" && scoped.indexOf("me") >= 0);
  }
  function showDezOnMainGrid() {
    return canViewArea("dez") && !canViewArea("syria");
  }
  function homeTiles() {
    const scoped = scopedAreas();
    const ids = scoped.length
      ? RING_COUNTRIES.filter(function (id) { return scoped.indexOf(id) >= 0 || (id === "hormuz" && scoped.indexOf("me") >= 0); })
      : RING_COUNTRIES.slice();
    if (showDezOnMainGrid()) return ids;
    return ids.filter(function (id) { return id !== "dez"; });
  }
  function areaIds() {
    if (state.area === "all") return homeTiles().filter(function (id) { return id !== "hormuz"; });
    return [state.area];
  }
  function isHomeScreen() {
    if (standaloneSite()) return false;
    return state.view === "picture" && state.area === "all";
  }
  function areaData(id) {
    return ((state.payload && state.payload.area_data) || {})[id] || {};
  }
  function matchArea(areas) {
    if (state.area === "all") return true;
    return ((areas || [])).indexOf(state.area) >= 0;
  }
  function eventAreas(event) {
    return (event && event.areas) || [];
  }
  function ratingLabel(value) {
    const rating = String(value || "").toUpperCase();
    return RING[rating] ? rating : "Rating pending";
  }
  function isSecurityPin(pin) {
    const kind = String((pin && (pin.kind || pin.category)) || "");
    if (!kind) return true;
    if (/airport|notam|travel|advisory|weather|funeral|utility|infrastructure|health|forecast/i.test(kind)) return false;
    return true;
  }
  function collect(field) {
    const rows = [];
    areaIds().forEach(function (id) {
      (areaData(id)[field] || []).forEach(function (item) { rows.push(item); });
    });
    return rows;
  }
  function sparkSvg(points) {
    if (!points || points.length < 2) return "";
    const max = Math.max.apply(null, points.concat([1]));
    const coords = points.map(function (value, index) {
      const x = 4 + (index * (180 / (points.length - 1)));
      const y = 36 - (Number(value) / max) * 28;
      return x + "," + y;
    }).join(" ");
    return '<svg class="spark" viewBox="0 0 190 42"><polyline fill="none" stroke="#34D399" stroke-width="2.5" points="' + coords + '"></polyline></svg>';
  }
  function showView(name) {
    state.view = name;
    document.querySelectorAll(".tab, .bottom-tab").forEach(function (button) {
      if (!button.dataset.view) return;
      button.classList.toggle("is-active", button.dataset.view === name);
    });
    if ($("more-sheet")) $("more-sheet").classList.add("hidden");
    if ($("menu-more-panel")) $("menu-more-panel").classList.add("hidden");
    if ($("menu-more")) $("menu-more").setAttribute("aria-expanded", "false");
    document.querySelectorAll(".view").forEach(function (panel) {
      panel.classList.toggle("is-active", panel.id === "view-" + name);
    });
    if (name === "picture") renderMap("room-map");
    if (name === "map") renderMap("room-map-full");
    if (name === "reports") renderReports();
    if (name === "risk") renderRisk();
    if (name === "clients") renderClients();
    renderHeadlineTicker();
    if (name === "proposals") renderProposals();
    if (name === "country-reports") {
      showView("picture");
      renderCountryReports();
      return;
    }
    if (name === "request") updateRequestFee();
    if (name === "hormuz") renderHormuzMap();
    if (name === "compliance" && window.EmeraldCompliance) window.EmeraldCompliance.render($("compliance-root"));
    const focused = name === "hormuz" || name === "compliance";
    const home = name === "picture" && state.area === "all";
    if ($("area-filters")) $("area-filters").classList.toggle("hidden", focused || home);
    syncAreaChips();
    if ($("briefs-section")) $("briefs-section").classList.toggle("hidden", focused || home || state.area === "all" || state.area === "hormuz");
    if ($("headline-ticker") && (focused || !collectHeadlineBandItems().length)) $("headline-ticker").classList.add("hidden");
    if ($("headline-ticker")) $("headline-ticker").classList.toggle("is-slim", home);
    if ($("demo-row")) $("demo-row").hidden = home || name !== "picture";
    document.querySelectorAll("#country-report-tabs .chip").forEach(function (chip) {
      chip.classList.toggle("is-active", !!state.countryReport && chip.dataset.countryReport === state.countryReport);
    });
  }

  function areaDisplayName() {
    if (state.governorate && window.EmeraldGovernorates) {
      const shape = window.EmeraldGovernorates.byId(state.governorate);
      if (shape) return shape.name;
    }
    const match = ((state.payload && state.payload.areas) || []).find(function (item) { return item.id === selectedArea(); });
    return (match && match.name) || selectedArea();
  }

  function syncCountryReportTabs() {
    const section = $("briefs-section");
    if (!section) return;
    const show = state.area !== "all" && state.area !== "hormuz" && state.view !== "hormuz" && !state.governorate;
    section.classList.toggle("hidden", !show);
    const open = show && !!state.countryReport;
    if ($("country-screen")) $("country-screen").classList.toggle("is-briefs", open);
    if ($("briefs-panel")) $("briefs-panel").classList.toggle("hidden", !open);
    if ($("briefs-back")) $("briefs-back").classList.toggle("hidden", !open);
    if (!open || state.area !== "dez" || state.countryReport === "risk assessment" || state.countryReport === "flash") hideBriefMonthFilter("dez-month-filter");
    if (!open || !middleEastSite() || state.countryReport === "flash") hideBriefMonthFilter("me-month-filter");
    if (!open || !syriaSite() || state.countryReport === "risk assessment" || state.countryReport === "flash") hideBriefMonthFilter("syria-month-filter");
    if (!open || !ksaSite() || state.countryReport === "risk assessment" || state.countryReport === "flash") hideBriefMonthFilter("ksa-month-filter");
    if (!open || !iraqSite() || state.countryReport === "risk assessment" || state.countryReport === "flash") hideBriefMonthFilter("iraq-month-filter");
    if (!open || !sudanSite() || state.countryReport === "risk assessment" || state.countryReport === "flash") hideBriefMonthFilter("sudan-month-filter");
    if (!open || !kenyaSite() || state.countryReport === "risk assessment" || state.countryReport === "flash") hideBriefMonthFilter("kenya-month-filter");
    if (!open || state.countryReport !== "flash") hideBriefMonthFilter("flash-month-filter");
    document.querySelectorAll("#country-report-tabs .chip").forEach(function (chip) {
      if (middleEastSite() && chip.dataset.countryReport === "risk assessment") {
        chip.hidden = true;
        return;
      }
      chip.hidden = false;
      chip.classList.toggle("is-active", open && chip.dataset.countryReport === state.countryReport);
      chip.textContent = countryReportTabLabel(chip.dataset.countryReport);
    });
    if (open) renderCountryReports();
  }

  function countryReportTabLabel(kind) {
    if (state.area === "dez") {
      if (kind === "risk assessment") return "Deir ez-Zor Threat and Risk Assessment";
      if (kind === "flash") return "Deir ez-Zor Flash Reports";
      if (kind === "weekly") return "Deir ez-Zor Weekly";
      if (kind === "monthly") return "Deir ez-Zor Monthly";
      return "Deir ez-Zor Daily";
    }
    const name = areaDisplayName();
    if (kind === "risk assessment") return name + " Country Threat and Risk Assessment";
    if (kind === "flash") return name + " Flash Reports";
    if (kind === "weekly") return name + " Weekly Brief";
    if (kind === "monthly") return name + " Monthly Brief";
    return name + " Daily Brief";
  }

  function assessmentMarkup(assessment) {
    if (!assessment) return "";
    return '<div class="risk-hero"><div class="score ' + escapeHtml(String(assessment.overall || "").toUpperCase()) + '">' + escapeHtml(assessment.overall) + "</div><div><p>" +
      escapeHtml(assessment.title) + " · " + escapeHtml(assessment.revision) + "</p><p>Trend: " +
      escapeHtml(assessment.trend) + " · Next update: " + escapeHtml(assessment.next_update) + "</p><p>" +
      escapeHtml(assessment.residual) + "</p></div></div><p>" + escapeHtml(assessment.summary) +
      "</p><h3>Key risks</h3><ul>" + (assessment.key_risks || []).map(function (item) { return "<li>" + escapeHtml(item) + "</li>"; }).join("") +
      "</ul><h3>Mitigations</h3><ul>" + (assessment.mitigations || []).map(function (item) { return "<li>" + escapeHtml(item) + "</li>"; }).join("") +
      "</ul><h3>Risk matrix</h3><table><thead><tr><th>Threat</th><th>Rating</th><th>Trend</th><th>Most affected</th></tr></thead><tbody>" +
      (assessment.matrix || []).map(function (item) {
        return "<tr><td>" + escapeHtml(item.threat) + '</td><td><span class="rating-pill ' + escapeHtml(String(item.rating || "").toUpperCase()) + '">' + escapeHtml(item.rating) + "</span></td><td>" + escapeHtml(item.trend) + "</td><td>" + escapeHtml(item.areas) + "</td></tr>";
      }).join("") + "</tbody></table><h3>Risk register</h3><table><thead><tr><th>Risk</th><th>Before controls</th><th>Controls</th><th>After controls</th></tr></thead><tbody>" +
      (assessment.register || []).map(function (item) {
        return "<tr><td>" + escapeHtml(item.risk) + '</td><td><span class="rating-pill ' + escapeHtml(String(item.before || "").toUpperCase()) + '">' + escapeHtml(item.before) + '</span></td><td>' + escapeHtml(item.controls) + '</td><td><span class="rating-pill ' + escapeHtml(String(item.after || "").toUpperCase()) + '">' + escapeHtml(item.after) + "</span></td></tr>";
      }).join("") + "</tbody></table>";
  }

  function formatGbp(value) {
    const amount = Math.round(Number(value) || 0);
    return "£" + amount.toLocaleString("en-GB");
  }

  function requestQuote() {
    let low = 600;
    let high = 600;
    let desk = true;
    let fromPrice = false;
    let label = "Basic trip assessment";
    if (state.assessType === "full") {
      label = "Full country or deployment assessment";
      if (state.fullBand === "low") { low = 1800; high = 1800; }
      else if (state.fullBand === "high") { low = 2400; high = 2400; }
      else { low = 1800; high = 2400; }
    } else if (state.assessType === "site") {
      desk = false;
      if (state.siteRate === "day") {
        const days = Math.max(1, Number(state.siteDays) || 1);
        low = 650 * days;
        high = low;
        label = "Site assessment · £650/day × " + days;
      } else {
        low = 2500;
        high = 2500;
        fromPrice = true;
        label = "Site assessment";
      }
    }
    if (state.subscriber) {
      low *= 0.9;
      high *= 0.9;
    }
    if (state.turnaround === "urgent" && desk) {
      low *= 1.5;
      high *= 1.5;
    }
    const fee = low === high
      ? ((fromPrice ? "From " : "") + formatGbp(low))
      : (formatGbp(low) + "–" + formatGbp(high));
    return { label: label, fee: fee, desk: desk, fromPrice: fromPrice, travel: state.assessType === "site" };
  }

  function updateRequestFee() {
    const quote = requestQuote();
    if ($("request-fee")) $("request-fee").textContent = "Calculated fee: " + quote.fee + (quote.travel ? " plus travel" : "");
    if ($("request-submit")) $("request-submit").textContent = "Pay per assessment · Checkout preview · " + quote.fee;
    if ($("site-rate-wrap")) $("site-rate-wrap").classList.toggle("hidden", state.assessType !== "site");
    if ($("full-band-wrap")) $("full-band-wrap").classList.toggle("hidden", state.assessType !== "full");
    if ($("site-days-wrap")) $("site-days-wrap").classList.toggle("hidden", !(state.assessType === "site" && state.siteRate === "day"));
  }

  function renderRing() {
    const data = areaData(selectedArea());
    const gulfLevels = middleEastSite() ? (((state.payload || {}).gulf_threat_levels) || []) : [];
    const rating = middleEastSite()
      ? normalizeRating(gulfLevels.length ? gulfLevels[0].rating : "")
      : normalizeRating(data.rating);
    const progress = $("ring-progress");
    const circumference = 578;
    const fraction = RING[rating] || 0;
    progress.style.strokeDashoffset = String(circumference - circumference * fraction);
    const stroke = RING_COLOUR[rating] || "#93ABA1";
    progress.style.stroke = stroke;
    progress.style.filter = "none";
    const outline = $("ring-outline");
    if (outline) {
      outline.style.strokeDashoffset = String(circumference - circumference * fraction);
      outline.style.opacity = rating === "EXTREME" ? "1" : "0";
    }
    $("ring-level").textContent = middleEastSite() && !gulfLevels.length ? "" : ratingLabel(rating);
    $("ring-level").style.color = "";
    $("ring-level").className = "lvl " + (rating || "NONE") + (rating === "EXTREME" ? " extreme" : "");
    renderCountryMasthead(rating);
    $("ring-score").textContent = "";
    if ($("ring-score-line")) $("ring-score-line").textContent = data.score_note || "";
    if ($("ring-flag")) $("ring-flag").innerHTML = flagMarkup(selectedArea());
    if ($("ring-country")) {
      $("ring-country").textContent = middleEastSite()
        ? (gulfLevels.length ? "Strait of Hormuz and Arabian Gulf" : "")
        : (state.area === "all" ? "Overall risk" : areaDisplayName());
    }
    $("hero-title").textContent = state.area === "all" ? "Overall picture" : ((state.payload.areas || []).find(function (item) { return item.id === selectedArea(); }) || {}).name || "Overall picture";
    if ($("mobile-title")) $("mobile-title").textContent = state.area === "all" ? "Dashboard" : areaDisplayName();
    $("hero-note").textContent = data.trend_label || data.rating_note || "";
    const counts = { EXTREME: 0, HIGH: 0, MEDIUM: 0, LOW: 0 };
    (data.places || data.ratings || []).forEach(function (item) {
      const key = String(item.rating || "").toUpperCase();
      if (counts[key] != null) counts[key] += 1;
    });
    $("tier-row").innerHTML = Object.keys(counts).filter(function (key) { return counts[key]; }).map(function (key) {
      return '<span class="tier"><i class="' + key + '" style="background:' + RING_COLOUR[key] + '"></i>' + counts[key] + " " + key + "</span>";
    }).join("");
  }

  function renderVitals() {
    let vitals = areaData(selectedArea()).vitals || [];
    const root = $("vital-grid");
    if (!vitals.length) {
      const pins = (areaData(selectedArea()).pins || []).filter(isSecurityPin);
      const liveCount = ((((state.payload || {}).live || {}).events) || []).filter(function (event) {
        return matchArea(eventAreas(event));
      }).length;
      vitals = [
        { label: "Verified incidents", value: String(pins.length), detail: "Desk pins on the map" },
        { label: "Live items", value: String(liveCount), detail: "Classified live feed" },
      ];
    }
    root.hidden = false;
    root.innerHTML = vitals.map(function (item) {
      const tone = item.delta_tone || "steady";
      return '<article class="card vital"><div class="vname">' + escapeHtml(item.label) +
        '</div><div class="vnum">' + escapeHtml(item.value) + '</div><div class="vsub">' +
        escapeHtml(item.detail || "") + "</div>" +
        (item.delta ? '<div class="vcompare"><span class="delta ' + escapeHtml(tone) + '">' + escapeHtml(item.delta) + "</span></div>" : "") +
        "</article>";
    }).join("");
  }

  function tickerTone(kind, rating) {
    const level = String(rating || "").toUpperCase();
    const key = String(kind || "").toLowerCase();
    if (level === "EXTREME" || level === "HIGH" || /security|alert|conflict|crime|attack/.test(key)) return "high";
    if (level === "MEDIUM" || /advisory|protest|aviation|notam|travel/.test(key)) return "amber";
    if (/weather|maritime|flood|storm|heat|fog/.test(key)) return "sky";
    if (/utilit|border|health|steady|normal/.test(key) || level === "LOW") return "teal";
    return "gold";
  }

  function tickerItemHtml(item) {
    const tone = tickerTone(item.kind || item.category || item.section, item.rating || item.status);
    const href = safeUrl(item.source_url);
    const pill = item.rating || item.status || item.kind || item.category || "Update";
    const source = item.source_name || item.source || "";
    const link = href
      ? '<a href="' + escapeHtml(href) + '" target="_blank" rel="noopener noreferrer">' + escapeHtml(source || "Source") + "</a>"
      : (source ? '<span class="ticker-source">' + escapeHtml(source) + "</span>" : "");
    return '<span class="ticker-item"><span class="ticker-pill ' + tone + '">' + escapeHtml(pill) +
      '</span><span class="ticker-title">' + escapeHtml(item.title) + "</span>" + link + "</span>";
  }

  function areaNameById(id) {
    const match = ((state.payload && state.payload.areas) || []).find(function (item) { return item.id === id; });
    return (match && match.name) || id || "";
  }

  function normalizeTickerTitle(value) {
    return String(value || "").toLowerCase().replace(/[^a-z0-9]+/g, " ").trim();
  }

  function severityPillHtml(rating) {
    const level = String(rating || "").toUpperCase();
    if (!RING_COLOUR[level]) return "";
    return '<span class="rating-pill ' + escapeHtml(level) + '">' + escapeHtml(level) + "</span>";
  }

  function liveFeedPriority(event) {
    const rank = { EXTREME: 4, HIGH: 3, MEDIUM: 2, LOW: 1 };
    return rank[String((event && event.rating) || "").toUpperCase()] || 0;
  }

  function primaryLiveArea(event) {
    const ids = (event && event.areas) || [];
    const order = ["dez", "syria", "iraq", "sudan", "mali", "saudi", "cuba", "lebanon", "uganda", "kenya", "ethiopia", "cameroon", "cotedivoire", "senegal", "madagascar", "egypt", "nigeria", "benin", "rwanda", "ukraine", "iran", "israel", "hormuz", "me"];
    for (let index = 0; index < order.length; index += 1) {
      if (ids.indexOf(order[index]) >= 0) return order[index];
    }
    return ids[0] || "";
  }

  function liveFeedAreaLabel(event) {
    if (event && event.area_name) return event.area_name;
    const areaId = primaryLiveArea(event);
    if (areaId) return areaNameById(areaId);
    if (event && event.country) return event.country;
    return "";
  }

  function collectLiveFeedTickerItems() {
    const events = ((((state.payload || {}).live || {}).events) || []).filter(function (event) {
      return event && event.title && matchArea(eventAreas(event));
    }).slice();
    events.sort(function (left, right) {
      const priority = liveFeedPriority(right) - liveFeedPriority(left);
      if (priority) return priority;
      return String(right.timestamp || "").localeCompare(String(left.timestamp || ""));
    });
    const perAreaCap = state.area === "all" ? 3 : 8;
    const overallCap = state.area === "all" ? 12 : 8;
    const perArea = {};
    const picked = [];
    events.forEach(function (event) {
      if (picked.length >= overallCap) return;
      const areaId = primaryLiveArea(event) || state.area;
      perArea[areaId] = (perArea[areaId] || 0) + 1;
      if (perArea[areaId] > perAreaCap) return;
      picked.push({
        kind: "live",
        title: event.title,
        summary: event.summary || "",
        source_name: event.source_name || "",
        source_url: event.source_url || "",
        rating: event.rating,
        timestamp: event.timestamp || "",
        area: areaId,
        areaName: liveFeedAreaLabel(event),
        location_precision: event.location_precision || "",
      });
    });
    return picked;
  }

  function dedupeTickerRows(rows) {
    const seen = {};
    const unique = [];
    (rows || []).forEach(function (row) {
      const key = normalizeTickerTitle(row && row.title);
      if (!key || seen[key]) return;
      seen[key] = true;
      unique.push(row);
    });
    return unique;
  }

  function headlineTickerItemHtml(item) {
    const href = safeUrl(item.source_url);
    const areaHtml = item.areaName ? '<span class="ticker-area">' + escapeHtml(item.areaName) + "</span>" : "";
    const precisionHtml = item.location_precision ? '<span class="ticker-area">' + escapeHtml(item.location_precision) + "</span>" : "";
    const titleText = item.title || item.summary || "";
    const titleHtml = href
      ? '<a class="ticker-title" href="' + escapeHtml(href) + '" target="_blank" rel="noopener noreferrer">' + escapeHtml(titleText) + "</a>"
      : '<span class="ticker-title">' + escapeHtml(titleText) + "</span>";
    return '<span class="ticker-item is-live"><span class="ticker-badge live-feed">LIVE FEED</span>' +
      areaHtml + precisionHtml + titleHtml + severityPillHtml(item.rating) + "</span>";
  }

  function bindTickerPause(root) {
    (root || document).querySelectorAll(".ticker").forEach(function (ticker) {
      if (ticker.dataset.pauseBound) return;
      ticker.dataset.pauseBound = "1";
      const pause = function () { ticker.classList.add("is-paused"); };
      const resume = function () { ticker.classList.remove("is-paused"); };
      ticker.addEventListener("pointerdown", pause);
      ticker.addEventListener("pointerup", resume);
      ticker.addEventListener("pointercancel", resume);
      ticker.addEventListener("mouseenter", pause);
      ticker.addEventListener("mouseleave", resume);
      ticker.addEventListener("touchstart", pause, { passive: true });
      ticker.addEventListener("touchend", resume);
    });
  }

  function deskHeadlineDate(item, areaId) {
    const band = window.EmeraldHeadlineBand;
    const fromSource = band && band.shortDate ? band.shortDate(item && item.source) : "";
    if (fromSource) return fromSource;
    const area = areaData(areaId);
    const pdfDate = area.latest_pdf && (area.latest_pdf.document_date || area.latest_pdf.date);
    return band && band.shortDate ? band.shortDate(pdfDate) : "";
  }

  function collectHeadlineBandItems() {
    const live = collectLiveFeedTickerItems().map(function (item) {
      return {
        tag: "Live",
        title: item.title,
        country: item.areaName,
        area: item.area,
        date: "",
        source_url: item.source_url,
        rating: item.rating,
        detail: item.summary || item.title,
      };
    });
    const desk = [];
    areaIds().forEach(function (areaId) {
      (areaData(areaId).headlines || []).forEach(function (item) {
        if (!item || !item.title) return;
        desk.push({
          tag: "Desk",
          title: item.title,
          country: areaNameById(areaId),
          area: areaId,
          date: deskHeadlineDate(item, areaId),
          source_url: item.source_url || "",
          rating: "",
          detail: item.detail || item.title,
        });
      });
    });
    return dedupeTickerRows(live.concat(desk));
  }

  function openHeadlineBandItem(item) {
    const href = safeUrl(item.source_url);
    if (item.tag === "Live" && href) {
      window.open(href, "_blank", "noopener,noreferrer");
      return;
    }
    if (item.area && item.area !== state.area) selectArea(item.area);
    const list = $("headline-list");
    if (!list) return;
    const cards = list.querySelectorAll(".insight, .expand-card");
    cards.forEach(function (card) {
      if ((card.textContent || "").indexOf(item.title) >= 0) {
        card.classList.add("is-open");
        card.scrollIntoView({ block: "center" });
      }
    });
    if (!cards.length) list.scrollIntoView({ block: "start" });
  }

  function renderHeadlineTicker() {
    const root = $("headline-ticker");
    if (!root || !window.EmeraldHeadlineBand) return;
    const rows = collectHeadlineBandItems();
    window.EmeraldHeadlineBand.render(root, rows, openHeadlineBandItem);
  }

  function renderHeadlines() {
    const rows = collect("headlines").slice(0, 6);
    $("headline-list").innerHTML = rows.map(function (item, index) {
      const open = state.openCards["headline-" + index];
      return '<article class="insight expand-card is-open" data-expand="headline-' + index + '"><div class="num">' + (index + 1) + '</div><div><span class="cat">' +
        escapeHtml(item.source || "Desk finding") + "</span><h4>" + escapeHtml(item.title) + '</h4><p class="expand-body">' +
        escapeHtml(item.detail) + "</p></div></article>";
    }).join("") || '<p class="meta">No headlines for this area.</p>';
    bindExpandCards($("headline-list"));
    renderHeadlineTicker();
  }

  function bindExpandCards(root) {
    if (!root) return;
    root.querySelectorAll("[data-expand]").forEach(function (card) {
      card.addEventListener("click", function () {
        const key = card.dataset.expand;
        state.openCards[key] = !state.openCards[key];
        card.classList.toggle("is-open", !!state.openCards[key]);
      });
    });
  }

  function renderWatch() {
    const data = areaData(selectedArea());
    const watch = (data.watch && data.watch.length) ? data.watch : (data.triggers || []).map(function (item) {
      return { place: item.place, detail: item.trigger };
    });
    $("watch-list").innerHTML = watch.slice(0, 4).map(function (item, index) {
      return '<div class="wp"><span class="tag">' + (index + 1) + "</span><div><b>" + escapeHtml(item.place) +
        "</b> · " + escapeHtml(item.detail) + "</div></div>";
    }).join("") || '<p class="meta">No watch items for this area.</p>';
    $("movement-copy").textContent = data.movement || data.outlook || "Use the latest brief before travel.";
    $("emerald-view").textContent = data.emerald_view || data.outlook || "No Emerald View has been filed for this area.";
  }

  function renderTrend() {
    const days = areaData(selectedArea()).trend_days || areaData(selectedArea()).trend || [];
    const max = Math.max.apply(null, days.map(function (item) { return Number(item.value) || 0; }).concat([1]));
    $("trend-bars").innerHTML = days.length ? days.map(function (item) {
      const height = Math.max(8, Math.round((Number(item.value) / max) * 110));
      return '<div class="bar"><i style="height:' + height + 'px"></i><strong>' + escapeHtml(item.value) +
        "</strong><span>" + escapeHtml(item.label) + "</span></div>";
    }).join("") : '<p class="meta">No 7-day trend has been filed for this area.</p>';
    const places = areaData(selectedArea()).places || [];
    const mapped = places.filter(function (item) { return item.count != null; });
    const mappedMax = Math.max.apply(null, mapped.map(function (item) { return Number(item.count) || 0; }).concat([1]));
    $("mapped-bars").innerHTML = mapped.length ? mapped.slice(0, 7).map(function (item) {
      const width = Math.round((Number(item.count) / mappedMax) * 100);
      return '<div class="hbar"><span>' + escapeHtml(item.name) + '</span><b><i style="width:' + width + '%"></i></b><span>' +
        escapeHtml(item.count) + "</span></div>";
    }).join("") : '<p class="meta">No mapped-item split has been filed for this area.</p>';
  }

  function trendMark(item) {
    const tone = String(item.trend_tone || "").toLowerCase();
    const text = item.trend || "";
    if (!text && item.count == null) return "";
    const arrow = tone === "rising" || /^up\b/i.test(text) ? "▲" : (tone === "falling" || /^down\b/i.test(text) ? "▼" : "▶");
    const countBit = item.count != null ? item.count + " in 7 days" : "";
    const count = countBit && String(text).indexOf(countBit) < 0 ? " · " + countBit : "";
    return '<span class="trend ' + escapeHtml(tone || "steady") + '">' + arrow + " " + escapeHtml(text || "Steady") + escapeHtml(count) + "</span>";
  }

  function renderPlaces() {
    const places = areaData(selectedArea()).places || [];
    if (!places.length) {
      $("place-grid").innerHTML = '<p class="meta">No area vitals have been filed.</p>';
      return;
    }
    const groups = { EXTREME: [], HIGH: [], MEDIUM: [], LOW: [], OTHER: [] };
    places.forEach(function (item) {
      const level = normalizeRating(item.rating) || "OTHER";
      (groups[level] || groups.OTHER).push(item);
    });
    $("place-grid").innerHTML = ["EXTREME", "HIGH", "MEDIUM", "LOW", "OTHER"].filter(function (level) {
      return groups[level].length;
    }).map(function (level) {
      return '<div class="vital-tier"><span class="rating-pill ' + escapeHtml(level === "OTHER" ? "" : level) + '">' +
        escapeHtml(level === "OTHER" ? "Rating pending" : level) + '</span><div class="vital-cards">' +
        groups[level].map(function (item) {
          return '<article class="gov"><div class="grow1"><span class="gname">' + escapeHtml(item.name) + "</span>" +
            trendMark(item) + '</div><div class="gdriver">' + escapeHtml(item.detail) + "</div>" +
            sparkSvg(item.spark) + "</article>";
        }).join("") + "</div></div>";
    }).join("");
  }

  function renderThreats() {
    const threats = areaData(selectedArea()).threats || [];
    $("threat-list").innerHTML = threats.length ? threats.map(function (item) {
      const width = Math.min(100, Math.round((Number(item.score) || 0) / 16 * 100));
      const level = normalizeRating(item.level) || String(item.level || "").toUpperCase();
      return '<div class="th"><div class="thtop"><span class="thname">' + escapeHtml(item.name) +
        '</span><span class="thscore ' + escapeHtml(level) + '">' + escapeHtml(item.score || item.level) +
        '</span></div><div class="thbar"><div class="thfill ' + escapeHtml(level) + '" style="width:' + width + '%"></div></div><div class="meta">' +
        escapeHtml(item.detail) + "</div></div>";
    }).join("") : '<p class="meta">No threat-category scores have been filed for this area.</p>';
  }

  function pulseTone(kind) {
    const key = String(kind || "").toLowerCase();
    if (/protest|teacher/.test(key)) return "protest";
    if (/israeli|entry/.test(key)) return "entry";
    if (/arrest|drug|seizure/.test(key)) return "arrest";
    if (/water|utility/.test(key)) return "utility";
    return "security";
  }

  function renderPulse() {
    const pulse = areaData(selectedArea()).pulse || [];
    $("pulse-list").innerHTML = pulse.length ? pulse.map(function (item) {
      return '<article class="pe"><div class="ptime">' + escapeHtml(item.time) + '</div><div><div class="gname">' +
        escapeHtml(item.place) + ' <span class="pulse-tag ' + pulseTone(item.kind) + '">' + escapeHtml(item.kind) +
        "</span>" + (item.pin ? ' <span class="pulse-pin">pin ' + escapeHtml(item.pin) + "</span>" : "") +
        '</div><div class="gdriver">' + escapeHtml(item.detail) + "</div></div></article>";
    }).join("") : '<p class="meta">No timed pulse has been filed for this area.</p>';
  }

  function renderLists() {
    $("air-list").innerHTML = collect("air").slice(0, 8).map(function (item) {
      return '<article class="item"><strong>' + escapeHtml(item.place) + " · " + escapeHtml(item.status) +
        "</strong><span>" + escapeHtml(item.detail) + "</span></article>";
    }).join("") || '<p class="meta">No airport status for this area.</p>';
    const judgements = [];
    areaIds().forEach(function (id) {
      (areaData(id).judgements || []).forEach(function (text) {
        judgements.push({ title: text, detail: areaData(id).outlook || "" });
      });
    });
    $("judgement-list").innerHTML = judgements.slice(0, 6).map(function (item) {
      return '<article class="item"><strong>' + escapeHtml(item.title) + "</strong><span>" + escapeHtml(item.detail) + "</span></article>";
    }).join("");
    $("schedule-list").innerHTML = ((state.payload || {}).schedule || []).map(function (item) {
      return '<article class="item"><strong>' + escapeHtml(item.run) + "</strong><span>" + escapeHtml(item.when) + "</span></article>";
    }).join("");
    const desks = (((state.payload || {}).picture || {}).desks || []);
    const produced = (((state.payload || {}).picture || {}).produced || []);
    $("desk-list").innerHTML = (desks.length ? desks : produced).slice(0, 8).map(function (item) {
      return '<article class="item"><strong>' + escapeHtml(item.desk || item.title) + "</strong><span>" +
        escapeHtml(item.outcome || item.doc_type || "") + " · " + escapeHtml(item.produced || item.document_date || "") + "</span></article>";
    }).join("") || '<p class="meta">No desk production has been recorded yet.</p>';
  }

  function pinIcon(kind, rating, item) {
    const pins = window.EmeraldMapPins;
    if (pins) return pins.icon(item || { rating: rating }, kind === "unverified" || kind === "live" ? "unverified" : "verified");
    const level = String(rating || "").toUpperCase();
    const rated = RING_COLOUR[level] ? " rated " + level : "";
    return L.divIcon({ className: "ops-pin " + kind + rated, html: "<span></span>", iconSize: [16, 16], iconAnchor: [8, 8] });
  }
  function paintMapKey(id, items) {
    const node = $(id);
    if (node && window.EmeraldMapPins) node.innerHTML = window.EmeraldMapPins.legendHtml(items);
  }
  function clusterMap(map, markers) {
    if (!map.clusterLayer) map.clusterLayer = L.layerGroup().addTo(map);
    window.EmeraldMapPins.bindCluster(map, map.clusterLayer, markers);
  }
  function ensureMap(id) {
    if (state.maps[id] || typeof L === "undefined") return state.maps[id];
    const map = L.map(id, { zoomControl: true, attributionControl: true, worldCopyJump: true }).setView([24, 38], 4);
    L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}", {
      maxZoom: 16, keepBuffer: 6, updateWhenIdle: false, attribution: "Tiles &copy; Esri &mdash; Esri, DeLorme, NAVTEQ",
    }).addTo(map);
    L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Reference/MapServer/tile/{z}/{y}/{x}", {
      maxZoom: 16, keepBuffer: 6, updateWhenIdle: false, attribution: "Tiles &copy; Esri &mdash; Esri, DeLorme, NAVTEQ",
    }).addTo(map);
    map.verified = L.layerGroup().addTo(map);
    map.live = L.layerGroup().addTo(map);
    state.maps[id] = map;
    watchMapSize(map, id);
    return map;
  }
  function watchMapSize(map, id) {
    const node = document.getElementById(id);
    if (!node || node.dataset.sizeWatch) return;
    node.dataset.sizeWatch = "1";
    const refresh = function () {
      if (!map || !node.offsetWidth || !node.offsetHeight) return;
      map.invalidateSize({ pan: false });
      if (id === "room-map-hormuz") return;
      const bounds = AREA_BOUNDS[state.area === "all" ? "all" : state.area] || AREA_BOUNDS.all;
      map.fitBounds(bounds, mapFitOptions(state.area === "all" ? "all" : state.area));
      map.eachLayer(function (layer) { if (layer.redraw) layer.redraw(); });
    };
    if (typeof ResizeObserver !== "undefined") {
      new ResizeObserver(refresh).observe(node);
    }
    window.addEventListener("resize", refresh);
  }
  function hormuzPopup(item) {
    const href = safeUrl(item.source_url);
    const source = href
      ? '<a href="' + escapeHtml(href) + '" target="_blank" rel="noopener noreferrer">' + escapeHtml(item.source_name || "Source") + "</a>"
      : escapeHtml(item.source_name || "Source not linked");
    return "<strong>" + escapeHtml(item.title) + "</strong><br>" +
      escapeHtml(whenLabel(item.date) || item.date || "Date not stated") + "<br>" +
      escapeHtml(item.location || "Location not stated") + "<br>" +
      escapeHtml(item.severity || "Severity not stated") + "<br>" +
      escapeHtml(item.summary || "") + "<br>" + source;
  }

  async function renderHormuzMap() {
    const map = ensureMap("room-map-hormuz");
    if (!map) return;
    map.verified.clearLayers();
    map.live.clearLayers();
    if (map.clusterLayer) map.clusterLayer.clearLayers();
    if ($("hormuz-count")) $("hormuz-count").textContent = "Loading…";
    if ($("hormuz-detail")) $("hormuz-detail").textContent = "Loading…";
    if ($("hormuz-meta")) $("hormuz-meta").textContent = "Loading…";
    const seq = ++state.hormuzSeq;
    if (state.hormuzAbort) state.hormuzAbort.abort();
    state.hormuzAbort = new AbortController();
    let response;
    try {
      response = await fetch(middleEastSite() ? "/middle-east/api/hormuz" : (syriaSite() ? "/syria/api/hormuz" : "/portal/api/operations/hormuz"), { credentials: "same-origin", signal: state.hormuzAbort.signal });
    } catch (err) {
      if (err && err.name === "AbortError") return;
      if ($("hormuz-detail")) $("hormuz-detail").textContent = "The Strait of Hormuz map could not be loaded.";
      return;
    }
    if (seq !== state.hormuzSeq) return;
    const payload = await response.json();
    if (seq !== state.hormuzSeq) return;
    if (!response.ok || !payload.ok) {
      if ($("hormuz-detail")) $("hormuz-detail").textContent = "The Strait of Hormuz map could not be loaded.";
      return;
    }
    state.hormuz = payload;
    const hormuzMarkers = [];
    const hormuzItems = [];
    if (window.EmeraldMapPins) window.EmeraldMapPins.prepare((payload.incidents || []).filter(function (item) { return !item.layer || item.layer === "verified"; }));
    (payload.incidents || []).forEach(function (item) {
      if (item.layer && item.layer !== "verified") return;
      hormuzItems.push(item);
      const marker = L.marker([item.lat, item.lng], { icon: pinIcon("verified", item.severity, item), title: item.title, keyboard: true });
      marker._pinColour = window.EmeraldMapPins ? window.EmeraldMapPins.itemColour(item) : "#F6F3EC";
      const bits = window.EmeraldMapPins ? window.EmeraldMapPins.popupBits(item, "Verified desk incident") : { html: "" };
      marker.bindPopup(hormuzPopup(item) + bits.html);
      marker.on("click", function () {
        if ($("hormuz-detail")) {
          $("hormuz-detail").textContent = [item.title, whenLabel(item.date) || item.date, item.location, bits.category, bits.rating, item.summary, item.source_name || item.source_url].filter(Boolean).join(" — ");
        }
      });
      if (window.EmeraldMapPins) window.EmeraldMapPins.watchMarker(marker);
      hormuzMarkers.push(marker);
    });
    clusterMap(map, hormuzMarkers);
    paintMapKey("hormuz-legend", hormuzItems);
    if ($("hormuz-shown")) $("hormuz-shown").textContent = hormuzItems.length + (hormuzItems.length === 1 ? " incident shown on this map" : " incidents shown on this map");
    if ($("hormuz-count")) $("hormuz-count").textContent = (payload.count || 0) + ((payload.count === 1) ? " incident" : " incidents");
    if ($("hormuz-range")) $("hormuz-range").textContent = "Last 3 months · " + (payload.from || "") + " to " + (payload.to || "");
    if ($("hormuz-meta")) $("hormuz-meta").textContent = "Live security incidents · last 3 months";
    if ($("hormuz-detail")) $("hormuz-detail").textContent = "Select a pin to read the incident detail.";
    const fit = function () {
      map.invalidateSize();
      map.setView(payload.center || [26.55, 56.25], payload.zoom || 8);
    };
    fit();
    setTimeout(fit, 80);
  }

  function renderMap(id) {
    const map = ensureMap(id);
    if (!map) return;
    map.verified.clearLayers();
    map.live.clearLayers();
    if (map.clusterLayer) map.clusterLayer.clearLayers();
    const category = ($("map-category") && $("map-category").value) || "";
    const seen = {};
    const markers = [];
    const shown = [];
    const pending = [];
    areaIds().forEach(function (areaId) {
      (areaData(areaId).pins || []).forEach(function (pin) {
        if (!isSecurityPin(pin)) return;
        if (category && String(pin.kind || "") !== category) return;
        pending.push(pin);
      });
    });
    if (window.EmeraldMapPins) window.EmeraldMapPins.prepare(pending);
    areaIds().forEach(function (areaId) {
      (areaData(areaId).pins || []).forEach(function (pin) {
        if (!isSecurityPin(pin)) return;
        if (category && String(pin.kind || "") !== category) return;
        const key = pin.lat + "," + pin.lng + "," + pin.label;
        if (seen[key]) return;
        seen[key] = true;
        shown.push(pin);
        const marker = L.marker([pin.lat, pin.lng], { icon: pinIcon("verified", pin.rating, pin), title: pin.label, keyboard: true });
        marker._pinColour = window.EmeraldMapPins ? window.EmeraldMapPins.itemColour(pin) : "#F6F3EC";
        const bits = window.EmeraldMapPins ? window.EmeraldMapPins.popupBits(pin, "Verified desk incident") : { html: "<br>Verified desk incident", category: "", rating: "" };
        marker.bindPopup("<strong>" + escapeHtml(pin.label) + "</strong>" + bits.html + "<br>" + escapeHtml(pin.detail || ""));
        marker.on("click", function () {
          if ($("incident-detail")) $("incident-detail").textContent = [pin.label, bits.category, bits.rating, pin.detail || "Verified desk incident"].filter(Boolean).join(" — ");
        });
        if (window.EmeraldMapPins) window.EmeraldMapPins.watchMarker(marker);
        markers.push(marker);
      });
    });
    clusterMap(map, markers);
    paintMapKey(id === "room-map-full" ? "room-map-full-legend" : "room-map-legend", shown);
    const shownLine = $(id === "room-map-full" ? "room-map-full-shown" : "room-map-shown");
    if (shownLine) shownLine.textContent = shown.length + (shown.length === 1 ? " incident shown on this map" : " incidents shown on this map");
    (((state.payload || {}).live || {}).events || []).forEach(function (event) {
      if (!event || !matchArea(eventAreas(event)) || event.lat == null || event.lng == null) return;
    });
    const bounds = AREA_BOUNDS[state.area === "all" ? "all" : state.area] || AREA_BOUNDS.all;
    const fit = function () {
      map.invalidateSize({ pan: false });
      map.fitBounds(bounds, mapFitOptions(state.area === "all" ? "all" : state.area));
      map.eachLayer(function (layer) { if (layer.redraw) layer.redraw(); });
    };
    fit();
    setTimeout(fit, 80);
    setTimeout(fit, 320);
    setTimeout(fit, 700);
    if (window.EmeraldIraqLayers) window.EmeraldIraqLayers.sync(map, id, iraqSite() || state.area === "iraq");
    window.EmeraldIsraelRatings = function () { return areaData("israel").ratings || []; };
    if (window.EmeraldIsraelLayers) window.EmeraldIsraelLayers.sync(map, state.area === "israel");
    const caption = $("map-caption");
    if (caption) {
      caption.textContent = state.area === "israel"
        ? "Verified security incidents. Gaza and West Bank boundaries from geoBoundaries CC BY 4.0"
        : "Verified security incidents";
    }
  }
  function fillCategories() {
    const select = $("map-category");
    if (!select) return;
    const kinds = {};
    areaIds().forEach(function (id) {
      (areaData(id).pins || []).forEach(function (pin) { if (pin.kind) kinds[pin.kind] = true; });
    });
    const current = select.value;
    select.innerHTML = '<option value="">All categories</option>' + Object.keys(kinds).sort().map(function (kind) {
      return '<option value="' + escapeHtml(kind) + '">' + escapeHtml(kind) + "</option>";
    }).join("");
    select.value = current;
  }

  function whenLabel(value) {
    if (!value) return "";
    const text = String(value);
    const date = new Date(text);
    if (Number.isNaN(date.getTime())) return text;
    if (/^\d{4}-\d{2}-\d{2}$/.test(text) || /T00:00:00Z$/.test(text)) {
      return new Intl.DateTimeFormat("en-GB", { timeZone: "UTC", day: "numeric", month: "short", year: "numeric" }).format(date);
    }
    return new Intl.DateTimeFormat("en-GB", {
      timeZone: "Europe/London", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", hour12: false,
    }).format(date) + " UK";
  }

  function safeUrl(value) {
    const text = String(value || "");
    return text.indexOf("https://") === 0 || text.indexOf("http://") === 0 ? text : "";
  }

  function renderOperational() {
    const root = $("operational-feeds");
    if (!root) return;
    const tickers = areaData(selectedArea()).tickers || {};
    const keys = [
      ["aviation", "Aviation & Airspace / NOTAMs"],
      ["travel", "Travel Advisories"],
      ["protests", "Protests & Civil Unrest"],
      ["weather", "Weather"],
      ["utilities", "Utilities & Infrastructure"],
      ["borders", "Land Border Crossings"],
      ["maritime", "Maritime"],
      ["health-disasters", "Natural Disasters & Health"],
    ];
    const toggle = '<div class="op-toolbar"><h2>Operational picture</h2><span class="meta">Each subsection opens in one tap</span></div>';
    const sections = keys.map(function (pair) {
      const key = pair[0];
      const label = pair[1];
      let items = [];
      let status = "Steady";
      let conditions = "";
      if (key === "health-disasters") {
        items = ((tickers.disasters || {}).items || []).concat((tickers.health || {}).items || []);
        status = items.length ? "Updated" : "Steady";
      } else {
        const block = tickers[key] || {};
        items = block.items || [];
        status = block.status || (items.length ? "Updated" : "Steady");
        if (key === "weather") {
          conditions = (block.conditions || []).map(function (row) {
            return '<span class="weather-chip' + (row.sourced ? " is-sourced" : "") + '">' + escapeHtml(row.label) +
              " · " + escapeHtml(row.status || "No sourced report") + "</span>";
          }).join("");
        }
      }
      const open = state.openOp === key;
      const cards = items.length ? items.map(function (item, index) {
        const href = safeUrl(item.source_url);
        const link = href ? '<a class="btn primary" href="' + escapeHtml(href) + '" target="_blank" rel="noopener noreferrer">Open source</a>' : '<span class="meta">' + escapeHtml(item.source_name || "Source not linked") + "</span>";
        const cardKey = "op-" + key + "-" + index;
        const cardOpen = state.openCards[cardKey];
        return '<article class="op-card expand-card' + (cardOpen ? " is-open" : "") + '" data-expand="' + cardKey + '"><div class="phead"><strong>' + escapeHtml(item.title) + '</strong><span class="rating-pill">' + escapeHtml(item.status || status) +
          "</span></div><div class=\"expand-body\"><p>" + escapeHtml(item.summary) + "</p><p class=\"meta\">" + link + (item.timestamp ? " · " + escapeHtml(whenLabel(item.timestamp)) : "") + "</p></div></article>";
      }).join("") : '<p class="meta">No current items in this section.</p>';
      return '<div class="op-card-wrap' + (open ? " is-open" : "") + '"><button type="button" class="op-row" data-op="' + escapeHtml(key) +
        '"><span class="icon-badge" aria-hidden="true">●</span><span class="op-copy"><strong>' + escapeHtml(label) +
        '</strong><span class="meta">' + escapeHtml(status) + "</span></span><span class=\"rating-pill\">" +
        escapeHtml(String(items.length)) + "</span></button><div class=\"op-expand\">" +
        (conditions ? '<div class="weather-conditions">' + conditions + "</div>" : "") + cards + "</div></div>";
    }).join("");
    root.innerHTML = toggle + '<div class="op-stack">' + (sections || '<p class="meta">Steady. No current operational items for this area.</p>') + "</div>";
    root.querySelectorAll("[data-op]").forEach(function (button) {
      button.addEventListener("click", function () {
        state.openOp = state.openOp === button.dataset.op ? "" : button.dataset.op;
        renderOperational();
      });
    });
    bindExpandCards(root);
    root.querySelectorAll("a").forEach(function (link) {
      link.addEventListener("click", function (event) { event.stopPropagation(); });
    });
    bindTickerPause(root);
  }

  function jumpToSection(sectionId) {
    state.section = sectionId || "overview";
    state.sectionPinned = true;
    document.querySelectorAll("#section-rings [data-section-tab]").forEach(function (button) {
      const on = button.dataset.sectionTab === state.section;
      button.classList.toggle("is-active", on);
      if (on) button.setAttribute("aria-current", "true");
      else button.removeAttribute("aria-current");
    });
    const tickerKeys = ["aviation", "travel", "protests", "weather", "utilities", "borders", "maritime", "health-disasters"];
    if (tickerKeys.indexOf(state.section) >= 0) {
      state.openOp = state.section;
      renderOperational();
    }
    writeDeepLink();
    applySectionFocus();
  }

  function sectionTarget(sectionId) {
    if (sectionId === "overview") return $("country-screen");
    const tickerKeys = ["aviation", "travel", "protests", "weather", "utilities", "borders", "maritime", "health-disasters"];
    if (tickerKeys.indexOf(sectionId) >= 0) return $("operational-feeds");
    return document.querySelector('#country-screen [data-section="' + sectionId + '"]');
  }

  function applySectionFocus() {
    const screen = $("country-screen");
    if (!screen) return;
    const focus = state.section && state.section !== "overview" ? state.section : "";
    screen.classList.toggle("is-section-focus", !!focus);
    screen.setAttribute("data-focus", focus || "overview");
    renderFlashPin();
    const target = sectionTarget(state.section);
    if (target && target.id !== "country-screen" && !state.governorate) {
      target.classList.remove("is-empty-panel", "hidden");
      target.hidden = false;
      target.classList.add("is-section-lit");
      setTimeout(function () { target.classList.remove("is-section-lit"); }, 1200);
    }
    if (screen && state.governorate) screen.classList.remove("is-section-lit");
    if (state.section === "journey") {
      const form = $("journey-form");
      const card = $("journey-site-card");
      if (form && card && !card.contains(form)) card.appendChild(form.closest("section") || form);
    }
    if (state.section === "map") {
      const map = state.maps["room-map"];
      if (map) [60, 240, 500, 900].forEach(function (delay) {
        setTimeout(function () {
          map.invalidateSize({ pan: false });
          const bounds = AREA_BOUNDS[state.area === "all" ? "all" : state.area] || AREA_BOUNDS.all;
          map.fitBounds(bounds, mapFitOptions(state.area === "all" ? "all" : state.area));
          map.eachLayer(function (layer) { if (layer.redraw) layer.redraw(); });
          if (window.EmeraldIsraelLayers) window.EmeraldIsraelLayers.sync(map, state.area === "israel");
        }, delay);
      });
    }
    const rings = $("section-rings");
    if (rings && state.section && state.section !== "overview") {
      window.scrollTo(0, Math.max(0, rings.getBoundingClientRect().top + window.scrollY - 8));
    }
  }

  function renderCountryMasthead(rating) {
    const name = $("country-masthead-name");
    const flag = $("country-masthead-flag");
    const line = $("country-masthead-rating");
    if (!name || !flag || !line) return;
    name.textContent = areaDisplayName();
    if (state.governorate && window.EmeraldGovernorates) {
      const govRating = window.EmeraldGovernorates.ratingFor(areaData(subdivisionAreaId()), state.governorate);
      line.innerHTML = govRating
        ? '<span class="risk-level ' + escapeHtml(govRating) + '">' + escapeHtml(govRating) + "</span>" + riskGraphHtml(govRating)
        : riskGraphHtml("");
      const code = TILE_FLAGS[kenyaSite() ? "kenya" : (sudanSite() ? "sudan" : (iraqSite() ? "iraq" : (ksaSite() ? "saudi" : "syria")))];
      flag.hidden = false;
      flag.src = "/static/portal/flags/" + code + ".webp";
      flag.alt = "";
      return;
    }
    const code = TILE_FLAGS[selectedArea()];
    if (code) {
      flag.hidden = false;
      flag.src = "/static/portal/flags/" + code + ".webp";
      flag.alt = "";
    } else if (selectedArea() === "me" || selectedArea() === "hormuz") {
      flag.hidden = false;
      flag.src = selectedArea() === "me" ? "/static/portal/maps/middle-east.svg" : "/static/portal/maps/hormuz.svg";
    } else {
      flag.hidden = true;
    }
    if (middleEastSite()) {
      const levels = ((state.payload || {}).gulf_threat_levels) || [];
      line.innerHTML = levels.length
        ? levels.map(function (item) {
            return '<span class="gulf-threat-level"><span class="gulf-threat-name">' + escapeHtml(item.label) +
              '</span><span class="risk-level ' + escapeHtml(item.rating) + '">' + escapeHtml(item.rating) + "</span></span>";
          }).join("")
        : "";
      return;
    }
    const missingRating = sudanSite() ? "Rating pending" : "Not rated";
    line.innerHTML = '<span class="risk-level ' + escapeHtml(rating || "NONE") + '">' + escapeHtml(rating || missingRating) + "</span>" + riskGraphHtml(rating);
  }

  function markSectionInView() {
    const screen = $("country-screen");
    if (!screen || screen.hidden) return;
    const rings = $("section-rings");
    const stickyBottom = rings ? rings.getBoundingClientRect().bottom : 120;
    const sections = Array.from(screen.querySelectorAll("[data-section]")).filter(function (node) {
      return !node.hidden && node.getClientRects().length;
    });
    let current = state.section;
    let best = 0;
    const mast = $("country-masthead");
    const mastVisible = mast && mast.getBoundingClientRect().bottom > 80;
    if (mastVisible && (!state.section || state.section === "overview")) current = "overview";
    else sections.forEach(function (node) {
      const rect = node.getBoundingClientRect();
      const visible = Math.min(rect.bottom, window.innerHeight) - Math.max(rect.top, stickyBottom);
      if (visible > best) {
        best = visible;
        current = node.dataset.section;
      }
    });
    if (state.sectionPinned) current = state.section;
    else if (current) state.section = current;
    document.querySelectorAll("#section-rings [data-section-tab]").forEach(function (button) {
      const on = button.dataset.sectionTab === state.section;
      button.classList.toggle("is-active", on);
      if (on) button.setAttribute("aria-current", "true");
      else button.removeAttribute("aria-current");
    });
    revealActiveSectionTab();
  }

  function revealActiveSectionTab() {
    const rings = $("section-rings");
    const active = rings && rings.querySelector(".section-ring.is-active");
    if (!rings || !active) return;
    const left = active.offsetLeft;
    const right = left + active.offsetWidth;
    if (left < rings.scrollLeft + 8) rings.scrollLeft = Math.max(0, left - 12);
    else if (right > rings.scrollLeft + rings.clientWidth - 8) rings.scrollLeft = right - rings.clientWidth + 12;
  }

  function hideEmptyPanels() {
    document.querySelectorAll("#country-screen .card, #country-screen .forecast-strip, #country-screen .day-forecast, #country-screen .journey-site").forEach(function (panel) {
      const text = (panel.textContent || "").replace(/\s+/g, " ").trim();
      const empty = !text
        || (/No forecast data filed yet/i.test(text) && !panel.querySelector(".week-day, .day-card"))
        || (/^No (journey|sourced|matching|filed|current)/i.test(text) && text.length < 90);
      panel.classList.toggle("is-empty-panel", empty && !panel.querySelector(".room-map, .vital, img, svg, canvas"));
    });
  }

  function renderSectionRings() {
    const root = $("section-rings");
    if (!root) return;
    const tabs = [["overview", "Overview"]].concat(SECTION_TABS);
    root.innerHTML = tabs.map(function (pair) {
      const on = state.section === pair[0];
      return '<button type="button" class="section-ring' + (on ? " is-active" : "") + '" data-section-tab="' + pair[0] + '"' + (on ? ' aria-current="true"' : "") + ">" +
        "<span>" + pair[1] + "</span></button>";
    }).join("");
    root.querySelectorAll("[data-section-tab]").forEach(function (button) {
      button.addEventListener("click", function () { jumpToSection(button.dataset.sectionTab); });
    });
  }

  function freshnessLabel(documentDate) {
    if (!documentDate) return "Not yet issued";
    const today = new Intl.DateTimeFormat("en-CA", { timeZone: "Europe/London", year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date());
    const stamp = String(documentDate).slice(0, 10);
    if (stamp === today) return "Issued today";
    const yesterdayDate = new Date(Date.now() - 86400000);
    const yesterday = new Intl.DateTimeFormat("en-CA", { timeZone: "Europe/London", year: "numeric", month: "2-digit", day: "2-digit" }).format(yesterdayDate);
    if (stamp === yesterday) return "Issued yesterday";
    return "Issued " + stamp;
  }

  function latestSlot(countryName, docType) {
    return ((state.payload || {}).country_slots || []).find(function (slot) {
      return slot.country === countryName && slot.doc_type === docType;
    }) || null;
  }

  function changeGlyph(marker) {
    if (marker === "up") return "▲";
    if (marker === "down") return "▼";
    if (marker === "steady") return "●";
    return "";
  }

  function storedLevel(value) {
    const key = String(value || "").trim().toUpperCase();
    return RING[key] ? key : "";
  }

  function flagMarkup(id) {
    if (id === "me") return '<img class="tile-flag" src="/static/portal/maps/middle-east.svg" alt="">';
    if (id === "hormuz") return '<img class="tile-flag" src="/static/portal/maps/hormuz.svg" alt="">';
    const files = FLAG_FILES[id] || [];
    if (!files.length) return "";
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
    const glowId = "tile-glow-" + id;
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
      '<rect width="160" height="120" fill="#071A14"/>' +
      grid + neighbours + focus + "</svg>";
  }

  function tileChangeHtml(change, pdf) {
    if (change.marker) {
      return '<span class="change-marker ' + escapeHtml(change.marker) + '" title="' + escapeHtml(change.label || "") + '">' + changeGlyph(change.marker) + "</span>";
    }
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
    if (pdf.open_path) {
      return '<button type="button" class="pdf-btn" data-pdf="' + escapeHtml(pdf.open_path) + '">' + escapeHtml(pdf.label || "Open latest PDF") + "</button>";
    }
    return '<button type="button" class="pdf-btn" disabled>No report on file</button>';
  }

  function renderCountryRings() {
    const root = $("country-rings");
    if (!root) return;
    const tiles = homeTiles();
    if (!tiles.length) {
      root.innerHTML = '<p class="meta">No countries are linked to this client home yet.</p>';
      return;
    }
    root.innerHTML = tiles.map(function (id, index) {
      const data = areaData(id);
      const rating = storedLevel(data.rating);
      const name = areaNameById(id);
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
      button.addEventListener("click", function () {
        selectArea(button.dataset.area);
      });
    });
  }

  function renderExecStrip() {
    const root = $("exec-strip");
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
          escapeHtml(item.name) + " · " + escapeHtml(item.previous) + " to " + escapeHtml(item.rating) +
          (item.at_uk ? " · " + escapeHtml(item.at_uk) : "") + "</button>";
      }).join("") : "<span>No rating changes in the last 24 hours</span>") +
      '<div class="exec-tripwires hidden" id="tripwire-list">' + (tripwires.length ? tripwires.map(function (item) {
        return '<button type="button" class="exec-link" data-area="' + escapeHtml(item.area) + '">' +
          escapeHtml(item.name) + " · " + escapeHtml(item.trigger) + "</button>";
      }).join("") : "") + "</div>";
    root.querySelectorAll("[data-area]").forEach(function (button) {
      button.addEventListener("click", function () { selectArea(button.dataset.area); });
    });
    const jump = $("tripwire-jump");
    if (jump) jump.addEventListener("click", function () {
      const list = $("tripwire-list");
      if (list) {
        list.classList.toggle("hidden");
        if (!list.classList.contains("hidden")) list.scrollIntoView({ behavior: "smooth", block: "nearest" });
      }
    });
  }

  function renderFlashPin() {
    const root = $("flash-pin");
    if (!root) return;
    const areaId = selectedArea();
    const alerts = ((state.payload || {}).flash_alerts || []).filter(function (item) {
      const areas = item.areas || [];
      return !areas.length || areas.indexOf(areaId) >= 0;
    });
    const active = alerts.filter(function (item) { return item.status !== "resolved"; });
    if (!active.length) {
      if (state.section !== "flash") {
        root.classList.add("hidden");
        root.innerHTML = "";
        return;
      }
      const last = alerts[0];
      root.classList.remove("hidden");
      root.innerHTML = '<div class="phead"><h3>Flash alerts</h3></div><p>No active flash alerts</p>' +
        (last ? "<article><strong>" + escapeHtml(last.title) + "</strong><p>" + escapeHtml(last.detail || "") + "</p></article>" : "");
      return;
    }
    root.classList.remove("hidden");
    root.innerHTML = active.map(function (item) {
      const extreme = String(item.severity || "").toUpperCase() === "EXTREME";
      const trail = (item.updates || []).map(function (row) {
        return "<li>" + escapeHtml(whenLabel(row.at) || row.at || "") + " · " + escapeHtml(row.text) + "</li>";
      }).join("");
      return '<article class="flash-alert' + (extreme ? " extreme" : "") + (item.status === "resolved" ? " resolved" : "") + '">' +
        '<div class="phead"><h3>Flash Alert</h3><span class="rating-pill ' + escapeHtml(String(item.severity || "HIGH").toUpperCase()) + '">' +
        escapeHtml(item.status === "resolved" ? "Resolved" : (item.severity || "HIGH")) + "</span></div>" +
        "<strong>" + escapeHtml(item.title) + "</strong><p>" + escapeHtml(item.detail) + "</p>" +
        '<p class="meta">' + escapeHtml(whenLabel(item.created_at) || item.created_at || "") +
        (item.updated_at ? " · Updated " + escapeHtml(whenLabel(item.updated_at) || item.updated_at) : "") + "</p>" +
        (trail ? '<ol class="flash-trail">' + trail + "</ol>" : "") + "</article>";
    }).join("");
    root.classList.toggle("extreme", alerts.some(function (item) { return String(item.severity || "").toUpperCase() === "EXTREME" && item.status !== "resolved"; }));
  }

  function renderJourneySite() {
    const root = $("journey-site-card");
    if (!root) return;
    const data = areaData(selectedArea());
    const journey = data.journey || {};
    const sites = data.sites || [];
    const hospitals = journey.hospitals || [];
    const contacts = journey.emergency_contacts || [];
    const empty = !journey.primary_airport && !journey.notam_status && !journey.route_risk && !hospitals.length && !contacts.length && !sites.length;
    root.innerHTML = '<div class="phead"><h3>Journey and site check</h3><span class="meta">Filed airport, route, hospital and contact data</span></div>' +
      (empty ? '<p class="meta">No journey or site check has been filed for this country.</p>' :
        '<div class="journey-grid">' +
        '<article class="item"><strong>Primary airport</strong><span>' + escapeHtml(journey.primary_airport || "Not filed") + "</span></article>" +
        '<article class="item"><strong>NOTAM status</strong><span>' + escapeHtml(journey.notam_status || "Not filed") +
        (journey.notam_detail ? " · " + escapeHtml(journey.notam_detail) : "") + "</span></article>" +
        '<article class="item"><strong>Airport to site route</strong><span>' + escapeHtml(journey.route_risk || "Not filed") +
        (journey.route_detail ? " · " + escapeHtml(journey.route_detail) : "") + "</span></article>" +
        "</div>" +
        (hospitals.length ? "<h3>Nearest trauma hospitals</h3>" + hospitals.map(function (item) {
          return '<article class="item"><strong>' + escapeHtml(item.name) + "</strong><span>" + escapeHtml(item.distance || "Distance not filed") +
            (item.detail ? " · " + escapeHtml(item.detail) : "") + "</span></article>";
        }).join("") : '<p class="meta">No trauma hospitals have been filed for this country.</p>') +
        (contacts.length ? "<h3>24-hour emergency contacts</h3>" + contacts.map(function (item) {
          return '<article class="item"><strong>' + escapeHtml(item.label) + "</strong><span>" + escapeHtml(item.phone || "Number not filed") +
            " · " + escapeHtml(item.hours || "24-hour") + "</span></article>";
        }).join("") : '<p class="meta">No 24-hour emergency contacts have been filed for this country.</p>') +
        (sites.length ? "<h3>Sites</h3>" + sites.map(function (item) {
          return '<article class="item"><strong>' + escapeHtml(item.name) + "</strong><span>" + escapeHtml(item.place || "") +
            (item.detail ? " · " + escapeHtml(item.detail) : "") + "</span></article>";
        }).join("") : ""));
  }

  function renderCountryFreshness() {
    const root = $("country-freshness");
    if (!root) return;
    const area = areaData(selectedArea());
    const freshness = area.freshness || {};
    const rating = storedLevel(area.rating);
    const change = area.change || {};
    const pdf = area.latest_pdf || {};
    const changeText = change.marker ? ((changeGlyph(change.marker) + " " + (change.label || "")).trim()) : (change.label || "");
    const reportText = pdf.daily_issued ? "Daily brief issued" : "Daily brief not yet issued";
    const showChange = changeText && changeText !== reportText && changeText !== "Daily brief not yet issued";
    const gulfLevels = middleEastSite() ? (((state.payload || {}).gulf_threat_levels) || []) : [];
    const ratingChip = middleEastSite()
      ? gulfLevels.map(function (item) {
          return '<span class="freshness-chip rating-chip ' + escapeHtml(item.rating) + '">' +
            escapeHtml(item.label) + " - " + escapeHtml(item.rating) + "</span>";
        }).join("")
      : '<span class="freshness-chip rating-chip ' + escapeHtml(rating || "NONE") + '">' + escapeHtml(rating || (sudanSite() ? "Rating pending" : "Not rated")) + "</span>";
    root.innerHTML = ratingChip +
      (showChange ? '<span class="freshness-chip">' + escapeHtml(changeText) + "</span>" : "") +
      '<span class="freshness-chip">' + escapeHtml(reportText) + "</span>" +
      '<span class="freshness-chip">' + escapeHtml(freshness.desk_verified_label || "Desk verified time not filed") + "</span>" +
      '<span class="freshness-chip">' + escapeHtml(freshness.live_feed_label || "Live feed time not available") + "</span>" +
      (freshness.desk_stale ? '<span class="freshness-chip stale">Desk data is older than 24 hours</span>' : "");
    syncStickyOffsets();
  }

  function syncStickyOffsets() {
    const toolbar = document.querySelector("#country-screen .country-toolbar");
    const rings = $("section-rings");
    if (!toolbar || !rings) return;
    const header = document.querySelector(".site-header");
    const headerHeight = header ? Math.ceil(header.getBoundingClientRect().height) : 72;
    const toolbarHeight = Math.ceil(toolbar.getBoundingClientRect().height) || 56;
    const ringsHeight = Math.ceil(rings.getBoundingClientRect().height) || 84;
    document.documentElement.style.setProperty("--site-header-h", headerHeight + "px");
    document.documentElement.style.setProperty("--country-toolbar-h", toolbarHeight + "px");
    document.documentElement.style.setProperty("--section-rings-h", ringsHeight + "px");
  }

  function scheduleStickyOffsets() {
    syncStickyOffsets();
    requestAnimationFrame(syncStickyOffsets);
  }

  function renderCountryPdfRow() {
    const root = $("country-pdf-row");
    if (!root) return;
    const pdf = areaData(selectedArea()).latest_pdf;
    const button = $("country-pdf-btn");
    if (!pdf || !pdf.open_path) {
      root.innerHTML = '<p class="meta">No matching PDF has been filed for this country.</p>';
      if (button) {
        button.classList.add("hidden");
        button.removeAttribute("href");
        button.setAttribute("aria-disabled", "true");
      }
      scheduleStickyOffsets();
      return;
    }
    root.innerHTML = '<a class="btn primary" href="' + escapeHtml(pdf.open_path) + '">' + escapeHtml(pdf.label || "Open latest PDF") + "</a>" +
      '<p class="meta">' + escapeHtml(pdf.title || "Latest report") + (pdf.document_date ? " · " + escapeHtml(pdf.document_date) : "") + "</p>";
    if (button) {
      button.classList.remove("hidden");
      button.href = pdf.open_path;
      button.textContent = pdf.label || "Open latest PDF";
      button.removeAttribute("aria-disabled");
    }
    scheduleStickyOffsets();
  }

  function renderClientHomeChrome() {
    const viewer = (state.payload || {}).viewer || {};
    const client = viewer.client || {};
    if ($("home-title")) $("home-title").textContent = viewer.home === "client" ? ((client.name || "Client") + " home") : "Country risk";
    if ($("home-meta")) $("home-meta").textContent = viewer.home === "client" ? "Countries, sites, forecasts and reports for this client" : "Choose a country to see its live picture, maps and reports.";
    const legend = $("home-legend");
    if (legend) {
      const counts = ((state.payload || {}).executive || {}).counts || {};
      legend.innerHTML = [["EXTREME", "Extreme", "#000000"], ["HIGH", "High", "#FF0000"], ["MEDIUM", "Medium", "#FFC000"], ["LOW", "Low", "#00B050"]].map(function (row) {
        return '<span><i style="background:' + row[2] + (row[0] === "EXTREME" ? ";border:1px solid #fff" : "") + '"></i>' + String(counts[row[0]] || 0) + " " + row[1] + "</span>";
      }).join("");
    }
    const extra = $("client-home-extra");
    if (extra) {
      if (viewer.home !== "client") {
        extra.innerHTML = "";
      } else {
        const featured = (state.payload || {}).featured_reports || [];
        const alerts = ((state.payload || {}).flash_alerts || []).filter(function (item) { return item.status !== "resolved"; });
        const featuredHtml = featured.length ? '<div class="featured-pdfs">' + featured.map(function (item) {
          const briefTitle = tidyDates(item.title || "");
          const briefDay = item.document_date ? formatDay(item.document_date) : "";
          const briefMeta = briefTitle + (briefDay && briefTitle.indexOf(briefDay) < 0 ? " · " + briefDay : "");
          return '<article class="featured-pdf"><strong>' + escapeHtml(item.heading || briefTitle) + "</strong>" +
            '<span class="meta">' + escapeHtml(briefMeta) + "</span>" +
            (item.open_path ? '<a class="btn primary" href="' + escapeHtml(item.open_path) + '">Open latest PDF</a>' : '<span class="tile-meta">Daily brief not yet issued</span>') +
            (item.area ? '<button type="button" class="btn" data-area="' + escapeHtml(item.area) + '">Open ' + escapeHtml(areaNameById(item.area)) + "</button>" : "") +
            "</article>";
        }).join("") + "</div>" : '<p class="meta">No featured briefs are filed for this client yet.</p>';
        extra.innerHTML = (alerts.length ? alerts.map(function (item) {
          return '<article class="item flash-pin' + (String(item.severity).toUpperCase() === "EXTREME" ? " extreme" : "") + '"><strong>Flash Alert · ' +
            escapeHtml(item.title) + "</strong><span>" + escapeHtml(item.detail) + "</span></article>";
        }).join("") : "") + featuredHtml;
        extra.querySelectorAll("[data-area]").forEach(function (button) {
          button.addEventListener("click", function () { selectArea(button.dataset.area); });
        });
      }
    }
    const wrap = $("client-switcher-wrap");
    const select = $("client-switcher");
    if (!wrap || !select) return;
    const directory = ((state.payload || {}).client_switcher || {}).clients || [];
    if (!viewer.can_switch || !directory.length) {
      wrap.classList.add("hidden");
      return;
    }
    wrap.classList.remove("hidden");
    const current = viewer.client_slug || "";
    select.innerHTML = '<option value="">Full portfolio</option>' + directory.map(function (item) {
      return '<option value="' + escapeHtml(item.slug) + '"' + (item.slug === current ? " selected" : "") + ">" + escapeHtml(item.name) + "</option>";
    }).join("");
  }

  function hourBuckets() {
    const buckets = [];
    for (let hour = 0; hour < 24; hour += 1) buckets.push(0);
    const today = new Intl.DateTimeFormat("en-CA", { timeZone: "Europe/London", year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date());
    function addStamp(value) {
      if (!value) return;
      const date = new Date(value);
      if (Number.isNaN(date.getTime())) return;
      const day = new Intl.DateTimeFormat("en-CA", { timeZone: "Europe/London", year: "numeric", month: "2-digit", day: "2-digit" }).format(date);
      if (day !== today) return;
      const hour = Number(new Intl.DateTimeFormat("en-GB", { timeZone: "Europe/London", hour: "2-digit", hour12: false }).format(date));
      if (hour >= 0 && hour < 24) buckets[hour] += 1;
    }
    areaIds().forEach(function (id) {
      (areaData(id).pins || []).forEach(function (pin) {
        if (isSecurityPin(pin)) addStamp(pin.timestamp || pin.date);
      });
      (areaData(id).pulse || []).forEach(function (item) { addStamp(item.timestamp || item.time); });
    });
    ((((state.payload || {}).live || {}).events) || []).forEach(function (event) {
      if (matchArea(eventAreas(event))) addStamp(event.timestamp);
    });
    return buckets;
  }

  function renderTodayPulse() {
    const buckets = hourBuckets();
    const filedPulse = areaData(selectedArea()).pulse || [];
    filedPulse.forEach(function (item) {
      const match = String(item.time || "").match(/^(\d{1,2}):(\d{2})$/);
      if (!match) return;
      const hour = Number(match[1]);
      if (hour >= 0 && hour < 24) buckets[hour] += 1;
    });
    const total = buckets.reduce(function (sum, value) { return sum + value; }, 0);
    if ($("pulse-total")) $("pulse-total").textContent = String(total);
    const max = Math.max.apply(null, buckets.concat([1]));
    if ($("hour-strip")) {
      $("hour-strip").innerHTML = buckets.map(function (value) {
        const height = Math.max(6, Math.round((value / max) * 84));
        return '<i class="' + (value ? "is-hot" : "") + '" style="height:' + height + 'px" title="' + value + '"></i>';
      }).join("");
    }
    const cats = { Conflict: 0, Security: 0, Protest: 0, Crime: 0 };
    ((((state.payload || {}).live || {}).events) || []).forEach(function (event) {
      if (!matchArea(eventAreas(event))) return;
      const key = String(event.category || "Security");
      if (cats[key] == null) cats.Security += 1;
      else cats[key] += 1;
    });
    areaIds().forEach(function (id) {
      (areaData(id).pins || []).forEach(function (pin) {
        if (!isSecurityPin(pin)) return;
        const key = String(pin.kind || "Security");
        if (/protest/i.test(key)) cats.Protest += 1;
        else if (/crime/i.test(key)) cats.Crime += 1;
        else if (/conflict|clash/i.test(key)) cats.Conflict += 1;
        else cats.Security += 1;
      });
      (areaData(id).pulse || []).forEach(function (item) {
        const key = String(item.kind || "Security");
        if (/protest|sit-in/i.test(key)) cats.Protest += 1;
        else if (/drug|seizure|arrest|crime/i.test(key)) cats.Crime += 1;
        else if (/shell|ied|gunfire|clash|conflict/i.test(key)) cats.Conflict += 1;
        else cats.Security += 1;
      });
    });
    const catMax = Math.max.apply(null, Object.keys(cats).map(function (key) { return cats[key]; }).concat([1]));
    if ($("category-split")) {
      $("category-split").innerHTML = Object.keys(cats).map(function (key) {
        const width = Math.round((cats[key] / catMax) * 100);
        return '<div class="hbar"><span>' + escapeHtml(key) + '</span><b><i style="width:' + width + '%"></i></b><span>' + cats[key] + "</span></div>";
      }).join("");
    }
    const rating = String(areaData(selectedArea()).rating || "").toUpperCase();
    const positions = { LOW: 8, MEDIUM: 36, HIGH: 64, EXTREME: 90 };
    if ($("threat-gauge")) {
      $("threat-gauge").innerHTML = '<div class="phead"><h3>Threat threshold</h3><span class="rating-pill ' + escapeHtml(rating) + '">' +
        escapeHtml(ratingLabel(rating)) + '</span></div><div class="threshold-bar"><i style="left:' + (positions[rating] || 0) + '%"></i></div>' +
        '<div class="hour-labels"><span>LOW</span><span>MEDIUM</span><span>HIGH</span><span>EXTREME</span></div>';
    }
  }

  function forecastIcon(kind) {
    const stroke = {
      rain: "#7DD3FC", fog: "#C9D8D1", heat: "#FBBF24", wind: "#6EE7B7", protest: "#6EE7B7",
      fuel: "#FBBF24", building: "#C9D8D1", crowd: "#FCD34D", warning: "#FF0000", health: "#00B050",
      traffic: "#FBBF24", holiday: "#C9D8D1", office: "#C9D8D1", security: "#FF0000",
    }[kind] || "#93ABA1";
    const paths = {
      rain: '<path d="M7 15a5 5 0 1 1 1-9 6 6 0 0 1 11 2 4 4 0 0 1 0 8H7z"/><path d="M8 19v2M12 18v3M16 19v2"/>',
      fog: '<path d="M4 10h16M6 14h12M5 18h14"/>',
      heat: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M2 12h2M20 12h2"/>',
      wind: '<path d="M4 10h11a3 3 0 1 0-3-3M4 14h13a3 3 0 1 1-3 3"/>',
      protest: '<path d="M4 10v4h3l6 4V6L7 10H4z"/><path d="M16 9a4 4 0 0 1 0 6"/>',
      fuel: '<path d="M12 3c3 4 6 7 6 11a6 6 0 1 1-12 0c0-4 3-7 6-11z"/>',
      building: '<path d="M5 20V6l7-3 7 3v14"/><path d="M9 20v-6h6v6"/>',
      crowd: '<circle cx="9" cy="8" r="2.5"/><circle cx="16" cy="9" r="2"/><path d="M4 19c.5-3 2.5-5 5-5s4.5 2 5 5M14 19c.3-2 1.6-3.5 3.5-3.5 1.6 0 2.8 1 3.5 2.5"/>',
      warning: '<path d="M12 4 3 20h18L12 4z"/><path d="M12 10v4M12 17h.01"/>',
      health: '<path d="M12 5v14M5 12h14"/>',
      traffic: '<path d="M4 16h16M7 16V9h10v7M9 9V6h6v3"/>',
      holiday: '<path d="M5 20V6l7-3 7 3v14"/><path d="M9 11h6"/>',
      office: '<rect x="5" y="4" width="14" height="16" rx="1"/><path d="M9 8h2M13 8h2M9 12h2M13 12h2M9 16h6"/>',
      security: '<path d="M12 3 5 6v6c0 4 3 7 7 9 4-2 7-5 7-9V6l-7-3z"/>',
    };
    return '<svg class="forecast-svg" viewBox="0 0 24 24" fill="none" stroke="' + stroke + '" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">' +
      (paths[kind] || '<circle cx="12" cy="12" r="8"/>') + "</svg>";
  }

  function forecastLevelClass(level) {
    const key = String(level || "").toUpperCase();
    if (key === "HIGHEST RISK" || key === "EXTREME" || key === "HIGH") return "highest";
    if (key === "HIGH CAUTION") return "high-caution";
    if (key === "CAUTION" || key === "MEDIUM") return "caution";
    if (key === "LOW") return "low";
    return "caution";
  }

  function areaForecast() {
    return areaData(selectedArea()).forecast || {};
  }

  function renderForecastStrip() {
    const root = $("forecast-strip");
    const daysRoot = $("day-forecast");
    if (!root) return;
    const forecast = areaForecast();
    const days = forecast.days || [];
    if (!days.length) {
      root.innerHTML = '<div class="phead"><h3>The week on a page</h3><span class="meta">No forecast data filed yet</span></div>' +
        '<p class="meta">No sourced forecast has been filed for this country.</p>';
      if (daysRoot) daysRoot.innerHTML = "";
      return;
    }
    root.innerHTML = '<div class="phead"><h3>' + escapeHtml(forecast.title || "The week on a page") +
      '</h3><span class="meta">' + escapeHtml([forecast.period, forecast.timezone_label].filter(Boolean).join(" · ")) +
      "</span></div>" +
      (forecast.bottom_line ? '<div class="bottom-line"><span>Bottom line</span><p>' + escapeHtml(forecast.bottom_line) + "</p></div>" : "") +
      '<div class="week-strip">' + days.map(function (day) {
        const tone = forecastLevelClass(day.level);
        return '<article class="week-day ' + tone + '"><strong>' + escapeHtml(day.label) +
          '</strong><span class="forecast-pill ' + tone + '">' + escapeHtml(day.level || "Filed") + "</span></article>";
      }).join("") + "</div>";
    if (!daysRoot) return;
    daysRoot.innerHTML = '<div class="phead"><h3>Day by day</h3><span class="meta">Forecast activity that might affect operations</span></div>' +
      '<div class="day-grid">' + days.map(function (day) {
        const tone = forecastLevelClass(day.level);
        const items = (day.items || []).map(function (item) {
          return '<li>' + forecastIcon(item.symbol) + "<span>" + escapeHtml(item.text) + "</span></li>";
        }).join("");
        return '<article class="day-card ' + tone + '"><header><span>' + escapeHtml(day.label) +
          '</span><span class="forecast-pill ' + tone + '">' + escapeHtml(day.level || "Filed") +
          "</span></header>" + (items ? "<ul>" + items + "</ul>" : '<p class="meta">No filed items for this day.</p>') +
          (day.areas ? '<p class="day-areas">Areas · ' + escapeHtml(day.areas) + "</p>" : "") +
          (day.advice ? '<div class="day-advice">' + escapeHtml(day.advice) + "</div>" : "") +
          "</article>";
      }).join("") + "</div>";
  }

  function normalizeRating(value) {
    const key = String(value || "").trim().toUpperCase();
    if (RING[key]) return key;
    if (key.indexOf("EXTREME") >= 0 || key.indexOf("CRITICAL") >= 0 || key.indexOf("SEVERE") >= 0) return "EXTREME";
    if (key.indexOf("HIGH") >= 0) return "HIGH";
    if (key.indexOf("MEDIUM") >= 0 || key.indexOf("MODERATE") >= 0 || key.indexOf("ELEVATED") >= 0) return "MEDIUM";
    if (key.indexOf("LOW") >= 0) return "LOW";
    return "";
  }

  function paintCountryChips() {
    document.querySelectorAll("#area-filters .country-chip").forEach(function (chip) {
      const areaId = chip.dataset.area;
      const hideDez = areaId === "dez" && !showDezOnMainGrid() && state.area !== "dez";
      chip.hidden = hideDez || (areaId !== "all" && !canViewArea(areaId) && state.area !== areaId);
      const rating = areaId === "all" ? "" : normalizeRating(areaData(areaId).rating);
      if (rating) chip.setAttribute("data-rating", rating);
      else chip.removeAttribute("data-rating");
    });
  }

  function syncAreaChips() {
    const row = $("area-filters");
    if (!row) return;
    const wanted = state.area === "hormuz" ? "all" : state.area;
    let active = null;
    row.querySelectorAll(".country-chip").forEach(function (chip) {
      const on = chip.dataset.area === wanted;
      chip.classList.toggle("is-active", on);
      if (on) {
        chip.setAttribute("aria-current", "true");
        active = chip;
      } else {
        chip.removeAttribute("aria-current");
      }
    });
    if (active && window.matchMedia("(max-width: 860px)").matches) revealAreaChip(row, active);
  }

  function revealAreaChip(row, chip) {
    const left = chip.offsetLeft;
    const right = left + chip.offsetWidth;
    if (left < row.scrollLeft + 8) row.scrollLeft = Math.max(0, left - 12);
    else if (right > row.scrollLeft + row.clientWidth - 8) row.scrollLeft = right - row.clientWidth + 12;
  }

  function renderFeedStatus() {
    const live = ((state.payload || {}).live) || {};
    const byArea = live.by_area || {};
    const areaId = selectedArea();
    const row = byArea[areaId] || {};
    const checked = row.last_checked_uk || live.last_checked_uk || live.last_polled_at_uk || "";
    const text = (row.label || (row.count ? row.count + " live items" : "No new live items")) + (checked ? " · Last checked " + checked : "");
    if ($("area-feed-status")) $("area-feed-status").textContent = text;
  }

  function writeDeepLink() {
    if (syriaSite()) {
      let path = "/syria";
      if (state.governorate) path += "/" + state.governorate;
      else if (state.view === "map") path += "/map";
      else if (state.view === "compliance") path += "/compliance";
      else if (state.countryReport === "daily") path += "/daily";
      else if (state.countryReport === "flash") path += "/flash";
      else if (state.countryReport === "weekly") path += "/weekly";
      else if (state.countryReport === "monthly") path += "/monthly";
      else if (state.countryReport === "risk assessment") path += "/tra";
      if (location.pathname !== path) history.replaceState(null, "", path);
      return;
    }
    if (middleEastSite()) {
      let path = "/middle-east";
      if (state.view === "map") path += "/map";
      else if (state.view === "hormuz") path += "/hormuz";
      else if (state.countryReport === "daily") path += "/daily";
      else if (state.countryReport === "flash") path += "/flash";
      else if (state.countryReport === "weekly") path += "/weekly";
      else if (state.countryReport === "monthly") path += "/monthly";
      if (location.pathname !== path) history.replaceState(null, "", path);
      return;
    }
    if (ksaSite()) {
      let path = "/ksa";
      if (state.governorate) path += "/" + state.governorate;
      else if (state.view === "map") path += "/map";
      else if (state.view === "compliance") path += "/compliance";
      else if (state.countryReport === "daily") path += "/daily";
      else if (state.countryReport === "flash") path += "/flash";
      else if (state.countryReport === "weekly") path += "/weekly";
      else if (state.countryReport === "monthly") path += "/monthly";
      else if (state.countryReport === "risk assessment") path += "/tra";
      if (location.pathname !== path) history.replaceState(null, "", path);
      return;
    }
    if (kenyaSite()) {
      let path = "/kenya";
      if (state.governorate) path += "/" + state.governorate;
      else if (state.view === "map") path += "/map";
      else if (state.view === "compliance") path += "/compliance";
      else if (state.countryReport === "daily") path += "/daily";
      else if (state.countryReport === "flash") path += "/flash";
      else if (state.countryReport === "weekly") path += "/weekly";
      else if (state.countryReport === "monthly") path += "/monthly";
      else if (state.countryReport === "risk assessment") path += "/tra";
      if (location.pathname !== path) history.replaceState(null, "", path);
      return;
    }
    if (sudanSite()) {
      let path = "/sudan";
      if (state.governorate) path += "/" + state.governorate;
      else if (state.view === "map") path += "/map";
      else if (state.view === "compliance") path += "/compliance";
      else if (state.countryReport === "daily") path += "/daily";
      else if (state.countryReport === "flash") path += "/flash";
      else if (state.countryReport === "weekly") path += "/weekly";
      else if (state.countryReport === "monthly") path += "/monthly";
      else if (state.countryReport === "risk assessment") path += "/tra";
      if (location.pathname !== path) history.replaceState(null, "", path);
      return;
    }
    if (iraqSite()) {
      let path = "/iraq";
      if (state.governorate) path += "/" + state.governorate;
      else if (state.view === "map") path += "/map";
      else if (state.view === "compliance") path += "/compliance";
      else if (state.countryReport === "daily") path += "/daily";
      else if (state.countryReport === "flash") path += "/flash";
      else if (state.countryReport === "weekly") path += "/weekly";
      else if (state.countryReport === "monthly") path += "/monthly";
      else if (state.countryReport === "risk assessment") path += "/tra";
      if (location.pathname !== path) history.replaceState(null, "", path);
      return;
    }
    const hash = state.area && state.area !== "all"
      ? "#" + state.area + (state.governorate ? "/" + state.governorate : (state.section && state.section !== "overview" ? "/" + state.section : ""))
      : "";
    const next = location.pathname + location.search.replace(/([?&])area=[^&]*/g, "").replace(/[?&]$/, "") + hash;
    if (location.pathname + location.search + location.hash !== next) history.replaceState(null, "", next || location.pathname);
  }

  function readDeepLink() {
    if (syriaSite()) return "syria";
    if (middleEastSite()) return "me";
    if (ksaSite()) return "saudi";
    if (iraqSite()) return "iraq";
    if (sudanSite()) return "sudan";
    if (kenyaSite()) return "kenya";
    const params = new URLSearchParams(location.search);
    const fromQuery = params.get("area") || "";
    const parts = (location.hash || "").replace(/^#/, "").split("/");
    const fromHash = parts[0];
    const wanted = fromQuery || fromHash;
    if (wanted === "deir-ez-zor") return "dez";
    if (wanted && (RING_COUNTRIES.indexOf(wanted) >= 0 || wanted === "all")) return wanted;
    return "all";
  }

  function readGovernorateLink() {
    if (syriaSite()) {
      const parts = syriaPathParts();
      if (parts[0] === "syria" && parts[1] && window.EmeraldGovernorates && window.EmeraldGovernorates.byId(parts[1])) return parts[1];
    }
    if (ksaSite()) {
      const parts = ksaPathParts();
      if (parts[0] === "ksa" && parts[1] && window.EmeraldGovernorates && window.EmeraldGovernorates.byId(parts[1])) return parts[1];
    }
    if (iraqSite()) {
      const parts = iraqPathParts();
      if (parts[0] === "iraq" && parts[1] && window.EmeraldGovernorates && window.EmeraldGovernorates.byId(parts[1])) return parts[1];
    }
    if (sudanSite()) {
      const parts = sudanPathParts();
      if (parts[0] === "sudan" && parts[1] && window.EmeraldGovernorates && window.EmeraldGovernorates.byId(parts[1])) return parts[1];
    }
    if (kenyaSite()) {
      const parts = kenyaPathParts();
      if (parts[0] === "kenya" && parts[1] && window.EmeraldGovernorates && window.EmeraldGovernorates.byId(parts[1])) return parts[1];
    }
    const parts = (location.hash || "").replace(/^#/, "").split("/");
    if (parts[0] === "syria" && parts[1] && window.EmeraldGovernorates && window.EmeraldGovernorates.byId(parts[1])) return parts[1];
    return "";
  }

  function syriaReportTabFromPath() {
    if (!syriaSite()) return "";
    const parts = syriaPathParts();
    const key = parts[1] || "";
    if (key === "daily" || key === "flash" || key === "weekly" || key === "monthly") return key;
    if (key === "tra" || key === "risk" || key === "assessment") return "risk assessment";
    return "";
  }

  function middleEastReportTabFromPath() {
    if (!middleEastSite()) return "";
    const parts = middleEastPathParts();
    const key = parts[1] || "";
    if (key === "daily" || key === "flash" || key === "weekly" || key === "monthly") return key;
    return "";
  }

  function ksaReportTabFromPath() {
    if (!ksaSite()) return "";
    const parts = ksaPathParts();
    const key = parts[1] || "";
    if (key === "daily" || key === "flash" || key === "weekly" || key === "monthly") return key;
    if (key === "tra" || key === "risk" || key === "assessment") return "risk assessment";
    return "";
  }

  function iraqReportTabFromPath() {
    if (!iraqSite()) return "";
    const parts = iraqPathParts();
    const key = parts[1] || "";
    if (key === "daily" || key === "flash" || key === "weekly" || key === "monthly") return key;
    if (key === "tra" || key === "risk" || key === "assessment") return "risk assessment";
    return "";
  }

  function sudanReportTabFromPath() {
    if (!sudanSite()) return "";
    const parts = sudanPathParts();
    const key = parts[1] || "";
    if (key === "daily" || key === "flash" || key === "weekly" || key === "monthly") return key;
    if (key === "tra" || key === "risk" || key === "assessment") return "risk assessment";
    return "";
  }

  function kenyaReportTabFromPath() {
    if (!kenyaSite()) return "";
    const parts = kenyaPathParts();
    const key = parts[1] || "";
    if (key === "daily" || key === "flash" || key === "weekly" || key === "monthly") return key;
    if (key === "tra" || key === "risk" || key === "assessment") return "risk assessment";
    return "";
  }

  function selectArea(areaId) {
    if (syriaSite()) areaId = "syria";
    if (middleEastSite()) areaId = areaId === "hormuz" ? "hormuz" : "me";
    if (ksaSite()) areaId = "saudi";
    if (iraqSite()) areaId = "iraq";
    if (sudanSite()) areaId = "sudan";
    if (kenyaSite()) areaId = "kenya";
    if (areaId === "hormuz") {
      state.area = "hormuz";
      writeDeepLink();
      showView("hormuz");
      return;
    }
    state.area = areaId || "all";
    state.governorate = "";
    state.section = "overview";
    state.sectionPinned = false;
    syncAreaChips();
    if (state.area !== "all") window.scrollTo(0, 0);
    if (state.view !== "picture" && state.view !== "country-reports") showView("picture");
    state.countryReport = "";
    writeDeepLink();
    renderPicture();
    syncCountryReportTabs();
    if (state.view === "map") renderMap("room-map-full");
    if (state.view === "reports") renderReports();
    if (state.view === "risk") renderRisk();
    syncCountryReportTabs();
  }

  function revealCountryRating() {
    window.scrollTo(0, 0);
  }

  function renderPicture() {
    const payload = state.payload || {};
    if ($("room-skeleton")) $("room-skeleton").hidden = !!payload.ok;
    if ($("room-ready")) $("room-ready").hidden = !payload.ok;
    $("status-pill").textContent = payload.callout ? "Live operations picture" : (payload.ok ? "Live operations picture" : "Loading");
    if ($("date-label")) $("date-label").textContent = "";
    const home = isHomeScreen();
    if ($("home-screen")) $("home-screen").hidden = !home;
    if ($("country-screen")) {
      $("country-screen").hidden = home;
      $("country-screen").setAttribute("data-area", home ? "all" : state.area);
    }
    if ($("area-filters")) $("area-filters").classList.toggle("hidden", home || state.view === "hormuz");
    if ($("headline-ticker")) {
      $("headline-ticker").classList.toggle("is-slim", home);
      if (state.view === "hormuz" || !collectHeadlineBandItems().length) $("headline-ticker").classList.add("hidden");
    }
    if ($("briefs-section")) $("briefs-section").classList.toggle("hidden", home || state.area === "all" || state.area === "hormuz" || state.view === "hormuz" || !!state.governorate);
    renderGovernorates();
    if ($("demo-row")) $("demo-row").hidden = home || !!state.governorate;
    if ($("syria-site-link")) $("syria-site-link").classList.toggle("hidden", standaloneSite() || state.area !== "syria");
    if ($("syria-site-country-link")) $("syria-site-country-link").classList.toggle("hidden", standaloneSite() || state.area !== "syria");
    if ($("middle-east-site-link")) $("middle-east-site-link").classList.toggle("hidden", standaloneSite() || state.area !== "me");
    if ($("middle-east-site-country-link")) $("middle-east-site-country-link").classList.toggle("hidden", standaloneSite() || state.area !== "me");
    if (syriaSite()) {
      if ($("home-screen")) $("home-screen").hidden = true;
      if ($("country-screen")) $("country-screen").hidden = false;
      if ($("area-filters")) $("area-filters").classList.add("hidden");
      if ($("mobile-title")) $("mobile-title").textContent = "Syria";
      document.querySelectorAll('.tab[data-view="picture"], .bottom-tab[data-view="picture"]').forEach(function (button) {
        button.textContent = "Syria";
      });
    }
    if (middleEastSite()) {
      if ($("home-screen")) $("home-screen").hidden = true;
      if ($("country-screen")) $("country-screen").hidden = false;
      if ($("area-filters")) $("area-filters").classList.add("hidden");
      if ($("mobile-title")) $("mobile-title").textContent = "Middle East";
      document.querySelectorAll('.tab[data-view="picture"], .bottom-tab[data-view="picture"]').forEach(function (button) {
        button.textContent = "Middle East";
      });
    }
    if (ksaSite()) {
      if ($("home-screen")) $("home-screen").hidden = true;
      if ($("country-screen")) $("country-screen").hidden = false;
      if ($("area-filters")) $("area-filters").classList.add("hidden");
      if ($("mobile-title")) $("mobile-title").textContent = "Saudi Arabia";
      document.querySelectorAll('.tab[data-view="picture"], .bottom-tab[data-view="picture"]').forEach(function (button) {
        button.textContent = "Saudi Arabia";
      });
    }
    if (kenyaSite()) {
      if ($("home-screen")) $("home-screen").hidden = true;
      if ($("country-screen")) $("country-screen").hidden = false;
      if ($("area-filters")) $("area-filters").classList.add("hidden");
      if ($("mobile-title")) $("mobile-title").textContent = "Kenya";
      document.querySelectorAll('.tab[data-view="picture"], .bottom-tab[data-view="picture"]').forEach(function (button) {
        button.textContent = "Kenya";
      });
    }
    if (sudanSite()) {
      if ($("home-screen")) $("home-screen").hidden = true;
      if ($("country-screen")) $("country-screen").hidden = false;
      if ($("area-filters")) $("area-filters").classList.add("hidden");
      if ($("mobile-title")) $("mobile-title").textContent = "Sudan";
      document.querySelectorAll('.tab[data-view="picture"], .bottom-tab[data-view="picture"]').forEach(function (button) {
        button.textContent = "Sudan";
      });
    }
    if (iraqSite()) {
      if ($("home-screen")) $("home-screen").hidden = true;
      if ($("country-screen")) $("country-screen").hidden = false;
      if ($("area-filters")) $("area-filters").classList.add("hidden");
      if ($("mobile-title")) $("mobile-title").textContent = "Iraq";
      document.querySelectorAll('.tab[data-view="picture"], .bottom-tab[data-view="picture"]').forEach(function (button) {
        button.textContent = "Iraq";
      });
    }
    paintCountryChips();
    syncAreaChips();
    renderCountryRings();
    renderExecStrip();
    renderClientHomeChrome();
    if (home) return;
    revealCountryRating();
    renderSectionRings();
    applySectionFocus();
    renderFlashPin();
    renderJourneySite();
    renderCountryFreshness();
    renderCountryPdfRow();
    if (window.EmeraldStarlink) window.EmeraldStarlink.render(state.area, areaData(state.area), areaData("syria"));
    renderRing();
    renderVitals();
    renderTodayPulse();
    renderForecastStrip();
    renderFeedStatus();
    renderHeadlines();
    renderWatch();
    renderTrend();
    renderPlaces();
    renderThreats();
    renderPulse();
    renderLists();
    renderOperational();
    hideEmptyPanels();
    applySectionFocus();
    markSectionInView();
    if (payload.demonstration) {
      $("staff-demo").textContent = payload.demonstration.staff_tracking.detail;
      $("journey-demo").textContent = payload.demonstration.journey_monitoring.detail;
    }
    fillCategories();
    renderMap("room-map");
    renderGovernorates();
  }

  function coverCard(item, clientName) {
    const brand = middleEastSite() || ksaSite() || iraqSite() || sudanSite() || kenyaSite()
      ? "/static/portal/brand/middle-east/esg-logo-light.png"
      : (syriaSite() ? "/static/portal/brand/syria/emerald-solutions-syria-logo.png" : "/static/emerald-georiskglobal-light-horizontal.png");
    const brandAlt = middleEastSite() || ksaSite() || iraqSite() || sudanSite() || kenyaSite() ? "Emerald Solutions Group" : (syriaSite() ? "Emerald Solutions Syria" : "Emerald GeoRiskGlobal");
    return '<article class="report-cover"><div class="cover-top"><img src="' + brand + '" alt="' + brandAlt + '">' +
      (clientName ? '<span class="wordmark">' + escapeHtml(clientName) + "</span>" : "") +
      "</div><h3>" + escapeHtml(item.title) + "</h3><p>" + escapeHtml(item.region) + " · " +
      escapeHtml(item.doc_type_label || item.doc_type) + " · " + escapeHtml(item.document_date) +
      '</p><div class="report-actions"><a class="btn primary" href="' + escapeHtml(item.open_path) +
      '">Open</a><a class="btn" href="' + escapeHtml(item.download_path) + '">Download</a></div></article>';
  }

  function renderCountrySlots() {
    const slots = (state.payload || {}).country_slots || [];
    const root = $("country-slots");
    if (!root) return;
    const countries = {};
    slots.forEach(function (slot) {
      countries[slot.country] = countries[slot.country] || [];
      countries[slot.country].push(slot);
    });
    root.innerHTML = Object.keys(countries).map(function (country) {
      return "<section><h3>" + escapeHtml(country) + '</h3><div class="slot-grid">' + countries[country].map(function (slot) {
        if (!slot.issued || !slot.document) {
          return '<article class="slot-card empty-slot"><strong>' + escapeHtml(slot.label) +
            "</strong><p>Not yet issued</p></article>";
        }
        return coverCard(slot.document);
      }).join("") + "</div></section>";
    }).join("");
  }

  function dateLabel(entry) {
    if (entry && typeof entry === "object") return [entry.date, entry.event].filter(Boolean).join(" — ");
    return entry || "";
  }

  function documentGroups(item) {
    const groups = item.document_groups || [];
    if (!groups.length) return item.files_pending || item.documents_to_follow ? '<p class="meta">Documents to follow</p>' : "";
    return groups.map(function (group) {
      const rows = (group.documents || []).map(function (doc) {
        const actions = doc.uploaded
          ? '<span><a class="btn primary" href="' + escapeHtml(doc.open_path) + '">Open</a> <a class="btn" href="' + escapeHtml(doc.download_path) + '">Download</a></span>'
          : '<span>File not yet uploaded</span>';
        return '<div class="doc-row"><div><strong>' + escapeHtml(doc.title) + "</strong></div>" + actions + "</div>";
      }).join("");
      return '<div class="doc-group"><h4>' + escapeHtml(group.category) + "</h4>" + rows + "</div>";
    }).join("");
  }

  function proposalBody(item) {
    const details = [];
    if (item.date) details.push('<p class="meta">' + escapeHtml(item.date) + "</p>");
    if (item.summary) details.push("<p><strong>Summary</strong> " + escapeHtml(item.summary) + "</p>");
    if ((item.scope || []).length) {
      details.push("<p><strong>Scope</strong></p><ul>" + item.scope.map(function (line) {
        return "<li>" + escapeHtml(line) + "</li>";
      }).join("") + "</ul>");
    }
    if ((item.locations || []).length) details.push("<p><strong>Locations</strong> " + escapeHtml(item.locations.join("; ")) + "</p>");
    if ((item.key_dates || []).length) {
      details.push("<p><strong>Key dates</strong></p><ul>" + item.key_dates.map(function (entry) {
        return "<li>" + escapeHtml(dateLabel(entry)) + "</li>";
      }).join("") + "</ul>");
    }
    if (item.commercial_headline) details.push('<div class="commercial"><strong>Commercial headline</strong><p>' + escapeHtml(item.commercial_headline) + "</p></div>");
    if (item.commercial_note) details.push('<div class="commercial"><strong>Commercial note</strong><p>' + escapeHtml(item.commercial_note) + "</p></div>");
    if ((item.emerald_references || []).length) details.push("<p><strong>References</strong> " + escapeHtml(item.emerald_references.join("; ")) + "</p>");
    if (item.status) details.push("<p><strong>Status</strong> " + escapeHtml(item.status) + "</p>");
    if ((item.excluded_documents || []).length) {
      details.push("<p><strong>Not included</strong> " + escapeHtml(item.excluded_documents.map(function (entry) {
        return (entry.count ? entry.count + " " : "") + (entry.reason || "document");
      }).join("; ")) + "</p>");
    }
    details.push(documentGroups(item));
    return details.join("");
  }

  function proposalCard(item) {
    const nested = (item.items || []).map(function (child) {
      return '<div class="proposal-item"><div class="phead"><h3>' + escapeHtml(child.title) +
        '</h3><span class="meta">' + escapeHtml(child.reference || "") + "</span></div>" + proposalBody(child) + "</div>";
    }).join("");
    return '<article class="card panel"><div class="phead"><h3>' + escapeHtml(item.title) +
      '</h3><span class="meta">' + escapeHtml(item.kind === "rfq" ? "RFQ" : "Proposal") +
      (item.reference ? " · " + escapeHtml(item.reference) : "") + "</span></div><p>" +
      escapeHtml(item.client_name || item.subtitle || "") + "</p>" +
      (item.documents_to_follow && !(item.items || []).length ? '<p class="meta">Documents to follow</p>' : proposalBody(item) + nested) +
      "</article>";
  }

  function renderProposals() {
    const rows = (state.payload || {}).proposals || [];
    $("proposal-list").innerHTML = rows.map(proposalCard).join("") || '<p class="meta">No proposals or RFQs are listed.</p>';
  }

  function renderClients() {
    const directory = (state.payload || {}).client_directory || {};
    function cards(rows) {
      return (rows || []).map(function (item) {
        const logo = item.logo ? '<img class="client-logo" src="' + escapeHtml(item.logo) + '" alt="">' : "";
        return '<button class="client-card" type="button" data-client="' + escapeHtml(item.slug) + '">' + logo +
          "<strong>" + escapeHtml(item.name) + "</strong><p>" + escapeHtml(item.entity) + "</p><p>" +
          escapeHtml((item.areas || []).join(", ") || "Areas to be confirmed") + "</p></button>";
      }).join("") || '<p class="meta">No clients in this group.</p>';
    }
    $("client-main").innerHTML = cards(directory.clients);
    $("client-weekly").innerHTML = cards(directory.weekly_recipients);
    $("client-directory").classList.remove("hidden");
    $("client-section").classList.add("hidden");
  }

  async function openClient(slug) {
    const seq = ++state.clientSeq;
    state.clientSlug = slug;
    if (state.clientAbort) state.clientAbort.abort();
    state.clientAbort = new AbortController();
    $("client-directory").classList.add("hidden");
    $("client-section").classList.remove("hidden");
    $("client-section").innerHTML = '<p class="meta">Loading…</p>';
    let response;
    try {
      response = await fetch(operationsApiRoot() + "/clients/" + encodeURIComponent(slug), {
        credentials: "same-origin", signal: state.clientAbort.signal,
      });
    } catch (err) {
      if (err && err.name === "AbortError") return;
      return;
    }
    if (seq !== state.clientSeq || state.clientSlug !== slug) return;
    const payload = await response.json();
    if (seq !== state.clientSeq || state.clientSlug !== slug) return;
    if (!response.ok || !payload.ok) return;
    const client = payload.client || {};
    const brand = (client.branding || {}).logo || "/static/emerald-georiskglobal-dark-horizontal.png";
    const brandAlt = (client.branding || {}).logo_alt || "Emerald GeoRiskGlobal";
    const logo = client.logo ? '<img class="client-logo" src="' + escapeHtml(client.logo) + '" alt="">' : "";
    let body = '<div class="cobrand"><img src="' + escapeHtml(brand) + '" alt="' + escapeHtml(brandAlt) + '"><span>+</span>' + logo +
      '</div><div class="phead"><h3>' + escapeHtml(client.name) + '</h3><button class="btn" type="button" id="client-back">Back to clients</button></div>' +
      "<p>" + escapeHtml(client.context || "") + "</p>";
    if ((payload.proposals || []).length) {
      body += '<div class="phead"><h3>Proposals and RFQs</h3></div>' + payload.proposals.map(proposalCard).join("");
    }
    if (payload.onboarding) {
      body += '<div class="empty">This client section is ready. Areas and reports will appear here once they are assigned.</div>';
    } else {
      body += '<div class="slot-grid">' + (payload.slots || []).map(function (slot) {
        if (!slot.issued || !slot.document) {
          return '<article class="slot-card empty-slot"><strong>' + escapeHtml(slot.country) + " · " + escapeHtml(slot.label) +
            "</strong><p>Not yet issued</p></article>";
        }
        return coverCard(slot.document, client.name);
      }).join("") + "</div>";
      const areas = payload.area_data || {};
      Object.keys(areas).forEach(function (areaId) {
        const area = areas[areaId] || {};
        body += '<article class="item"><strong>' + escapeHtml(area.name || areaId) +
          '</strong><span class="rating-pill ' + escapeHtml(String(area.rating || "").toUpperCase()) + '">' + escapeHtml(area.rating || "No rating stated") +
          "</span><span>" + escapeHtml(area.rating_note || area.outlook || "") + "</span></article>";
      });
    }
    $("client-section").innerHTML = body;
    $("client-directory").classList.add("hidden");
    $("client-section").classList.remove("hidden");
    $("client-back").addEventListener("click", renderClients);
  }

  async function renderReports() {
    renderCountrySlots();
    const params = new URLSearchParams();
    params.set("page", String(state.reportPage || 1));
    params.set("page_size", "12");
    if (state.reportType) params.set("type", state.reportType);
    if ($("report-q").value) params.set("q", $("report-q").value);
    if ($("report-client").value) params.set("client", $("report-client").value);
    if ($("report-region") && $("report-region").value) params.set("region", $("report-region").value);
    if ($("report-month") && $("report-month").value) params.set("month", $("report-month").value);
    if ($("report-from").value) params.set("from", $("report-from").value);
    if ($("report-to").value) params.set("to", $("report-to").value);
    const response = await fetch(operationsApiRoot() + "/library?" + params.toString(), { credentials: "same-origin" });
    const listing = await response.json();
    if (!response.ok || !listing.ok) return;
    const pageItems = listing.documents || [];
    const select = $("report-client");
    const current = select.value;
    select.innerHTML = '<option value="">All clients</option>' + (listing.client_names || []).map(function (name) {
      return '<option value="' + escapeHtml(name) + '">' + escapeHtml(name) + "</option>";
    }).join("");
    select.value = current;
    const regionSelect = $("report-region");
    if (regionSelect) {
      const regionCurrent = regionSelect.value;
      regionSelect.innerHTML = '<option value="">All countries</option>' + (listing.regions || []).map(function (name) {
        return '<option value="' + escapeHtml(name) + '">' + escapeHtml(name) + "</option>";
      }).join("");
      regionSelect.value = regionCurrent;
    }
    const pages = listing.pages || 1;
    if (state.reportPage > pages) {
      state.reportPage = pages;
      return renderReports();
    }
    if ($("report-page")) $("report-page").textContent = "Page " + (listing.page || 1) + " of " + pages + " · " + (listing.count || 0) + " reports";
    const groups = {};
    pageItems.forEach(function (item) {
      const label = item.client || "General issue";
      groups[label] = groups[label] || [];
      groups[label].push(item);
    });
    const labels = Object.keys(groups).sort(function (a, b) {
      if (a === "General issue") return -1;
      if (b === "General issue") return 1;
      return a.localeCompare(b);
    });
    $("client-sections").innerHTML = labels.length ? labels.map(function (label) {
      return '<section class="client-section"><h3>' + escapeHtml(label) + '</h3><div class="slot-grid">' + groups[label].map(function (item) {
        return coverCard(item, label === "General issue" ? "" : label);
      }).join("") + "</div></section>";
    }).join("") : '<p class="empty">No reports match these filters.</p>';
  }

  function renderRisk() {
    const assessment = ((state.payload || {}).assessments || {})[state.area === "all" ? "saudi" : state.area];
    $("risk-subtitle").textContent = assessment ? (assessment.issued || "") : "Select an area";
    if (!assessment) {
      $("risk-empty").classList.remove("hidden");
      $("risk-body").innerHTML = "";
      return;
    }
    $("risk-empty").classList.add("hidden");
    $("risk-body").innerHTML = assessmentMarkup(assessment);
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

  function briefReturnFrom() {
    if (state.governorate) return (kenyaSite() ? "kenya/" : (sudanSite() ? "sudan/" : (iraqSite() ? "iraq/" : (ksaSite() ? "ksa/" : "syria/")))) + state.governorate;
    if (state.area === "dez") return "dez";
    return "";
  }

  function briefRow(item) {
    let openPath = item.open_path || "";
    const from = briefReturnFrom();
    if (from && openPath) openPath += (openPath.indexOf("?") >= 0 ? "&" : "?") + "from=" + encodeURIComponent(from);
    const downloadPath = item.download_path || openPath;
    return '<article class="briefs-doc">' +
      '<a class="briefs-doc-open" href="' + escapeHtml(openPath) + '">' +
        '<span class="briefs-icon" aria-hidden="true">PDF</span>' +
        "<strong>" + escapeHtml(standaloneSite() ? (item.filename || item.title) : item.title) + "</strong>" +
        '<span class="briefs-doc-date">' + escapeHtml(briefDate(item.document_date)) + "</span>" +
      "</a>" +
      '<a class="btn" href="' + escapeHtml(downloadPath) + '">Download</a>' +
      "</article>";
  }

  function flashEmptyMarkup() {
    return '<div class="empty flash-empty"><strong>No flash reports issued</strong><span>' + escapeHtml(FLASH_EMPTY_NOTE) + "</span></div>";
  }

  function flashIssueZone() {
    if (iraqSite() || state.area === "iraq") return { timeZone: "Asia/Baghdad", label: "Baghdad" };
    if (ksaSite() || state.area === "saudi") return { timeZone: "Asia/Riyadh", label: "Riyadh" };
    if (middleEastSite() || state.area === "me") return { timeZone: "Asia/Riyadh", label: "Riyadh" };
    if (sudanSite() || state.area === "sudan") return { timeZone: "Africa/Khartoum", label: "Khartoum" };
    if (kenyaSite() || state.area === "kenya") return { timeZone: "Africa/Nairobi", label: "Nairobi" };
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

  function flashIssueTime(item) {
    const zone = flashIssueZone();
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

  function flashAlertBadge() {
    return '<span class="flash-alert-badge" aria-hidden="true"><svg viewBox="0 0 16 16" width="18" height="18" focusable="false"><circle cx="8" cy="8" r="7" fill="#FF0000"></circle><path d="M8 4.1v4.8" stroke="#fff" stroke-width="1.7" stroke-linecap="round"></path><circle cx="8" cy="11.3" r="0.9" fill="#fff"></circle></svg></span>';
  }

  function flashRow(item) {
    let openPath = item.open_path || "";
    const from = briefReturnFrom();
    if (from && openPath) openPath += (openPath.indexOf("?") >= 0 ? "&" : "?") + "from=" + encodeURIComponent(from);
    const downloadPath = item.download_path || openPath;
    return '<article class="briefs-doc flash-doc">' +
      '<a class="briefs-doc-open" href="' + escapeHtml(openPath) + '">' +
        flashAlertBadge() +
        '<span class="flash-doc-copy">' +
          "<strong>" + escapeHtml(item.filename || item.title) + "</strong>" +
          '<span class="flash-headline">' + escapeHtml(item.title || "") + "</span>" +
          '<span class="briefs-doc-date">Issued - ' + escapeHtml(flashIssueTime(item)) + "</span>" +
        "</span>" +
      "</a>" +
      '<a class="btn" href="' + escapeHtml(downloadPath) + '">Download</a>' +
      "</article>";
  }

  async function renderCountryReports() {
    const country = state.area === "dez" ? "Deir ez-Zor" : areaDisplayName();
    const kind = state.countryReport || "daily";
    const seq = ++state.reportSeq;
    if (state.reportAbort) state.reportAbort.abort();
    state.reportAbort = new AbortController();
    $("country-report-list").innerHTML = "<p>Loading briefs.</p>";
    const documents = [];
    let page = 1;
    let pages = 1;
    try {
      do {
        const params = new URLSearchParams();
        params.set("region", country);
        params.set("type", kind);
        if (state.area === "dez") params.set("governorate", "deir-ez-zor");
        params.set("page", String(page));
        params.set("page_size", "100");
        const response = await fetch(operationsApiRoot() + "/library?" + params.toString(), {
          credentials: "same-origin", signal: state.reportAbort.signal,
        });
        if (seq !== state.reportSeq || (state.countryReport || "daily") !== kind || (state.area === "dez" ? "Deir ez-Zor" : areaDisplayName()) !== country) return;
        const listing = await response.json();
        if (seq !== state.reportSeq || (state.countryReport || "daily") !== kind || (state.area === "dez" ? "Deir ez-Zor" : areaDisplayName()) !== country) return;
        if (!response.ok || !listing.ok) {
          $("country-report-list").innerHTML = '<p class="empty">These reports could not be loaded.</p>';
          return;
        }
        (listing.documents || []).forEach(function (item) { documents.push(item); });
        pages = Number(listing.pages) || 1;
        page += 1;
      } while (page <= pages);
    } catch (err) {
      if (err && err.name === "AbortError") return;
      $("country-report-list").innerHTML = '<p class="empty">These reports could not be loaded.</p>';
      return;
    }
    if (seq !== state.reportSeq || (state.countryReport || "daily") !== kind) return;
    documents.sort(function (a, b) {
      if (kind === "flash") {
        const byIssued = String(b.created_at || b.updated_at || "").localeCompare(String(a.created_at || a.updated_at || ""));
        if (byIssued) return byIssued;
      }
      return String(b.document_date || "").localeCompare(String(a.document_date || ""));
    });
    if (kind === "flash") {
      hideBriefMonthFilter("dez-month-filter");
      hideBriefMonthFilter("me-month-filter");
      hideBriefMonthFilter("syria-month-filter");
      hideBriefMonthFilter("ksa-month-filter");
      hideBriefMonthFilter("iraq-month-filter");
      hideBriefMonthFilter("sudan-month-filter");
      hideBriefMonthFilter("kenya-month-filter");
      if (!documents.length) {
        hideBriefMonthFilter("flash-month-filter");
        $("country-report-list").innerHTML = flashEmptyMarkup();
        return;
      }
      renderBriefMonthList(documents, {
        scope: (standaloneSite() ? (middleEastSite() ? "middle-east" : (kenyaSite() ? "kenya" : (sudanSite() ? "sudan" : (iraqSite() ? "iraq" : (ksaSite() ? "ksa" : "syria"))))) : (state.area || "country")) + "-flash",
        kind: kind,
        selectId: "flash-month",
        filterId: "flash-month-filter",
        list: $("country-report-list"),
        rowHtml: flashRow,
        includeUpcoming: middleEastSite(),
      });
      return;
    }
    if (middleEastSite() || ksaSite() || iraqSite() || sudanSite() || kenyaSite() || (syriaSite() && kind !== "risk assessment")) {
      if (!documents.length) {
        hideBriefMonthFilter(middleEastSite() ? "me-month-filter" : (kenyaSite() ? "kenya-month-filter" : (sudanSite() ? "sudan-month-filter" : (iraqSite() ? "iraq-month-filter" : (ksaSite() ? "ksa-month-filter" : "syria-month-filter")))));
        $("country-report-list").innerHTML = '<p class="empty">' + escapeHtml(COUNTRY_REPORT_EMPTY[kind] || "None has been issued yet.") + "</p>";
        return;
      }
      if ((ksaSite() || iraqSite() || sudanSite() || kenyaSite()) && kind === "risk assessment") {
        hideBriefMonthFilter(kenyaSite() ? "kenya-month-filter" : (sudanSite() ? "sudan-month-filter" : (iraqSite() ? "iraq-month-filter" : "ksa-month-filter")));
        $("country-report-list").innerHTML = documents.map(briefRow).join("");
        return;
      }
      renderBriefMonthList(documents, {
        scope: middleEastSite() ? "middle-east" : (kenyaSite() ? "kenya" : (sudanSite() ? "sudan" : (iraqSite() ? "iraq" : (ksaSite() ? "ksa" : "syria")))),
        kind: kind,
        selectId: middleEastSite() ? "me-month" : (kenyaSite() ? "kenya-month" : (sudanSite() ? "sudan-month" : (iraqSite() ? "iraq-month" : (ksaSite() ? "ksa-month" : "syria-month")))),
        filterId: middleEastSite() ? "me-month-filter" : (kenyaSite() ? "kenya-month-filter" : (sudanSite() ? "sudan-month-filter" : (iraqSite() ? "iraq-month-filter" : (ksaSite() ? "ksa-month-filter" : "syria-month-filter")))),
        list: $("country-report-list"),
        rowHtml: briefRow,
        includeUpcoming: middleEastSite(),
      });
      return;
    }
    if (!documents.length) {
      hideBriefMonthFilter("flash-month-filter");
      $("country-report-list").innerHTML = '<p class="empty">' + escapeHtml(COUNTRY_REPORT_EMPTY[kind] || "None has been issued yet.") + "</p>";
      return;
    }
    if (state.area === "dez" && kind !== "risk assessment") {
      renderBriefMonthList(documents, {
        scope: "dez",
        kind: kind,
        selectId: "dez-month",
        filterId: "dez-month-filter",
        list: $("country-report-list"),
        rowHtml: briefRow,
      });
      return;
    }
    hideBriefMonthFilter("dez-month-filter");
    hideBriefMonthFilter("me-month-filter");
    hideBriefMonthFilter("syria-month-filter");
    hideBriefMonthFilter("flash-month-filter");
    $("country-report-list").innerHTML = documents.map(briefRow).join("");
  }

  function subdivisionAreaId() {
    if (kenyaSite()) return "kenya";
    if (sudanSite()) return "sudan";
    if (iraqSite()) return "iraq";
    return ksaSite() ? "saudi" : "syria";
  }

  function governoratePins() {
    if (kenyaSite()) return areaData("kenya").pins || [];
    if (sudanSite()) return areaData("sudan").pins || [];
    if (iraqSite()) return areaData("iraq").pins || [];
    if (ksaSite()) return areaData("saudi").pins || [];
    return (areaData("syria").pins || []).concat(areaData("dez").pins || []);
  }

  function governorateEvents() {
    return (((state.payload || {}).live || {}).events || []);
  }

  function governorateListed(governorateId) {
    const api = window.EmeraldGovernorates;
    if (!api) return [];
    return api.listedIncidents(governorateId, areaData(subdivisionAreaId()), governoratePins(), governorateEvents());
  }

  function renderGovernorateMap(governorateId, incidents) {
    const node = $("governorate-map");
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
    const rating = window.EmeraldGovernorates.ratingFor(areaData(subdivisionAreaId()), governorateId);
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
    if ($("governorate-map-key") && window.EmeraldMapPins) {
      $("governorate-map-key").innerHTML = window.EmeraldMapPins.legendHtml(incidents.filter(function (pin) {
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

  function governorateReportName(governorateId) {
    const shape = window.EmeraldGovernorates && window.EmeraldGovernorates.byId(governorateId);
    return (shape && shape.name) || (ksaSite() ? "Region" : (kenyaSite() ? "County" : (sudanSite() ? "State" : "Governorate")));
  }

  function governorateTabLabel(governorateId, kind, count) {
    const word = kind === "weekly" ? "Weekly" : kind === "monthly" ? "Monthly" : kind === "risk assessment" ? "Country Threat and Risk Assessment" : "Daily";
    const label = (ksaSite() || iraqSite() || sudanSite() || kenyaSite())
      ? governorateReportName(governorateId) + " " + (kind === "risk assessment" ? word : word + " Brief")
      : governorateReportName(governorateId) + " " + word;
    return count == null ? label : label + " - " + count;
  }

  function monthHeading(value) {
    const text = String(value || "").slice(0, 7);
    const match = /^(\d{4})-(\d{2})$/.exec(text);
    if (!match) return "Date not stated";
    const months = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
    return (months[Number(match[2]) - 1] || "Date not stated") + " " + match[1];
  }

  function briefMonthKey(item) {
    const key = String((item && item.document_date) || "").slice(0, 7);
    return /^\d{4}-\d{2}$/.test(key) ? key : "unknown";
  }

  function shiftMonthKey(key, delta) {
    const match = /^(\d{4})-(\d{2})$/.exec(String(key || ""));
    if (!match) return "";
    const date = new Date(Date.UTC(Number(match[1]), Number(match[2]) - 1 + Number(delta || 0), 1));
    return date.getUTCFullYear() + "-" + String(date.getUTCMonth() + 1).padStart(2, "0");
  }

  function currentMonthKey() {
    const parts = new Intl.DateTimeFormat("en-GB", {
      timeZone: "Europe/London",
      year: "numeric",
      month: "2-digit",
    }).formatToParts(new Date());
    const year = (parts.find(function (part) { return part.type === "year"; }) || {}).value;
    const month = (parts.find(function (part) { return part.type === "month"; }) || {}).value;
    return year && month ? year + "-" + month : "";
  }

  function upcomingMonthKeys() {
    const current = currentMonthKey();
    const keys = [];
    if (current) {
      keys.push(shiftMonthKey(current, 1));
      keys.push(current);
    }
    if (keys.indexOf("2027-01") < 0) keys.push("2027-01");
    return keys.filter(Boolean);
  }

  function briefMonthOptions(documents, includeUpcoming) {
    const counts = {};
    documents.forEach(function (item) {
      const key = briefMonthKey(item);
      counts[key] = (counts[key] || 0) + 1;
    });
    if (includeUpcoming) {
      upcomingMonthKeys().forEach(function (key) {
        if (counts[key] == null) counts[key] = 0;
      });
    }
    const keys = Object.keys(counts).filter(function (key) { return key !== "unknown"; }).sort().reverse();
    if (counts.unknown) keys.push("unknown");
    return keys.map(function (key) {
      return { key: key, count: counts[key] || 0, label: monthHeading(key) + " (" + (counts[key] || 0) + ")" };
    });
  }

  function emptyMonthNote(monthKey, kind) {
    const label = monthHeading(monthKey);
    if (kind === "risk assessment") return label + " assessments will appear here once issued.";
    if (kind === "flash") return label + " flash reports will appear here once issued.";
    return label + " briefs will appear here once issued.";
  }

  function briefStoreKey(scope, kind) {
    return "emerald-brief-month:" + scope + ":" + kind;
  }

  function rememberedBriefMonth(scope, kind) {
    try { return sessionStorage.getItem(briefStoreKey(scope, kind)) || ""; }
    catch (err) { return ""; }
  }

  function rememberBriefMonth(scope, kind, month) {
    try { sessionStorage.setItem(briefStoreKey(scope, kind), month); }
    catch (err) {}
  }

  function rememberedBriefTab(scope) {
    try { return sessionStorage.getItem("emerald-brief-tab:" + scope) || ""; }
    catch (err) { return ""; }
  }

  function rememberBriefTab(scope, kind) {
    try { sessionStorage.setItem("emerald-brief-tab:" + scope, kind); }
    catch (err) {}
  }

  function chosenBriefMonth(documents, scope, kind, includeUpcoming) {
    const options = briefMonthOptions(documents, includeUpcoming);
    const saved = rememberedBriefMonth(scope, kind);
    if (saved === "all") return "all";
    if (saved && options.some(function (item) { return item.key === saved && item.count > 0; })) return saved;
    const withDocs = options.find(function (item) { return item.key !== "unknown" && item.count > 0; });
    if (withDocs) return withDocs.key;
    return "all";
  }

  function hideBriefMonthFilter(filterId) {
    if ($(filterId)) $(filterId).classList.add("hidden");
  }

  function paintBriefMonthDocuments(documents, month, config) {
    if (month === "all") {
      const options = briefMonthOptions(documents, config.includeUpcoming);
      config.list.innerHTML = options.map(function (option) {
        const rows = documents.filter(function (item) { return briefMonthKey(item) === option.key; });
        const body = rows.length
          ? rows.map(config.rowHtml).join("")
          : '<p class="empty">' + escapeHtml(emptyMonthNote(option.key, config.kind)) + "</p>";
        return '<section class="briefs-month"><h3>' + escapeHtml(monthHeading(option.key)) + "</h3>" + body + "</section>";
      }).join("") || '<p class="empty">No reports in this month.</p>';
      return;
    }
    const visible = documents.filter(function (item) { return briefMonthKey(item) === month; });
    config.list.innerHTML = visible.length
      ? visible.map(config.rowHtml).join("")
      : '<p class="empty">' + escapeHtml(emptyMonthNote(month, config.kind)) + "</p>";
  }

  function renderBriefMonthList(documents, config) {
    const filter = $(config.filterId);
    const select = $(config.selectId);
    const options = briefMonthOptions(documents, config.includeUpcoming);
    const month = chosenBriefMonth(documents, config.scope, config.kind, config.includeUpcoming);
    rememberBriefMonth(config.scope, config.kind, month);
    rememberBriefTab(config.scope, config.kind);
    if (filter && select && options.length) {
      filter.classList.remove("hidden");
      select.innerHTML = '<option value="all"' + (month === "all" ? " selected" : "") + ">All months</option>" +
        options.map(function (item) {
          return '<option value="' + item.key + '"' + (item.key === month ? " selected" : "") + ">" + escapeHtml(item.label) + "</option>";
        }).join("");
      select.onchange = function () {
        rememberBriefMonth(config.scope, config.kind, select.value || "all");
        paintBriefMonthDocuments(documents, select.value || "all", config);
      };
    } else if (filter) {
      filter.classList.add("hidden");
    }
    paintBriefMonthDocuments(documents, month, config);
  }

  function portalUserKey() {
    return document.body.getAttribute("data-portal-user") || "";
  }

  function opsCacheKey() {
    const user = portalUserKey();
    return user ? "emerald-ops-cache:" + user + (middleEastSite() ? ":middle-east" : (syriaSite() ? ":syria" : (ksaSite() ? ":ksa" : (iraqSite() ? ":iraq" : (sudanSite() ? ":sudan" : (kenyaSite() ? ":kenya" : "")))))) : "";
  }

  function clearPortalCaches() {
    try {
      Object.keys(sessionStorage).forEach(function (key) {
        if (key.indexOf("emerald-ops-cache:") === 0 || key.indexOf("emerald-gov-docs:") === 0) sessionStorage.removeItem(key);
      });
    } catch (err) {}
  }

  function readOpsCache() {
    const key = opsCacheKey();
    if (!key) return null;
    try {
      const raw = sessionStorage.getItem(key);
      const cached = raw ? JSON.parse(raw) : null;
      if (!cached || !cached.payload || !cached.payload.ok) return null;
      if (cached.user && cached.user !== portalUserKey()) return null;
      return cached.payload;
    } catch (err) {
      return null;
    }
  }

  function writeOpsCache(payload) {
    const key = opsCacheKey();
    if (!key || !payload || !payload.ok) return;
    try {
      sessionStorage.setItem(key, JSON.stringify({ user: portalUserKey(), payload: payload }));
    } catch (err) {}
  }

  function govDocsCacheKey(governorateId) {
    const user = portalUserKey();
    return user ? "emerald-gov-docs:" + user + ":" + governorateId : "";
  }

  function readGovDocsCache(governorateId) {
    const key = govDocsCacheKey(governorateId);
    if (!key) return null;
    try {
      const raw = sessionStorage.getItem(key);
      return raw ? JSON.parse(raw) : null;
    } catch (err) {
      return null;
    }
  }

  function writeGovDocsCache(governorateId, loaded) {
    const key = govDocsCacheKey(governorateId);
    if (!key) return;
    try { sessionStorage.setItem(key, JSON.stringify(loaded)); }
    catch (err) {}
  }

  async function fetchGovernorateDocuments(governorateId) {
    const documents = [];
    let page = 1;
    let pages = 1;
    do {
      const params = new URLSearchParams();
      params.set("governorate", governorateId);
      params.set("page", String(page));
      params.set("page_size", "100");
      const response = await fetch(operationsApiRoot() + "/library?" + params.toString(), { credentials: "same-origin" });
      const listing = await response.json();
      if (!response.ok || !listing.ok) throw new Error("reports");
      (listing.documents || []).forEach(function (item) { documents.push(item); });
      pages = Number(listing.pages) || 1;
      page += 1;
    } while (page <= pages);
    documents.sort(function (a, b) {
      return String(b.document_date || "").localeCompare(String(a.document_date || ""));
    });
    const loaded = { daily: [], weekly: [], monthly: [], "risk assessment": [] };
    documents.forEach(function (item) {
      const kind = String(item.doc_type || "").toLowerCase();
      if (loaded[kind]) loaded[kind].push(item);
    });
    return loaded;
  }

  async function renderGovernorateBriefs(governorateId) {
    const root = $("governorate-briefs");
    const tabs = $("governorate-report-tabs");
    if (!root) return;
    const kind = state.governorateReport || "daily";
    if ($("governorate-reports-title")) $("governorate-reports-title").textContent = governorateReportName(governorateId) + " reports";
    if (tabs) {
      tabs.querySelectorAll("[data-gov-report]").forEach(function (button) {
        button.classList.toggle("is-active", button.dataset.govReport === kind);
        button.textContent = governorateTabLabel(governorateId, button.dataset.govReport);
      });
    }
    const seq = (state.govBriefSeq = (state.govBriefSeq || 0) + 1);
    function paint(loaded) {
      if (seq !== state.govBriefSeq || state.governorate !== governorateId || (state.governorateReport || "daily") !== kind) return;
      const counts = {
        daily: (loaded.daily || []).length,
        weekly: (loaded.weekly || []).length,
        monthly: (loaded.monthly || []).length,
      };
      if (tabs) {
        tabs.querySelectorAll("[data-gov-report]").forEach(function (button) {
          button.textContent = governorateTabLabel(governorateId, button.dataset.govReport, counts[button.dataset.govReport]);
        });
      }
      const documents = loaded[kind] || [];
      const empty = "No " + governorateReportName(governorateId) + " " + kind + " reports have been issued yet.";
      if (!documents.length) {
        hideBriefMonthFilter("governorate-month-filter");
        root.innerHTML = '<p class="empty">' + escapeHtml(empty) + "</p>";
        return;
      }
      if ((ksaSite() || iraqSite() || sudanSite() || kenyaSite()) && kind === "risk assessment") {
        hideBriefMonthFilter("governorate-month-filter");
        root.innerHTML = documents.map(briefRow).join("");
        return;
      }
      renderBriefMonthList(documents, {
        scope: (kenyaSite() ? "kenya/" : (sudanSite() ? "sudan/" : (iraqSite() ? "iraq/" : (ksaSite() ? "ksa/" : "syria/")))) + governorateId,
        kind: kind,
        selectId: "governorate-month",
        filterId: "governorate-month-filter",
        list: root,
        rowHtml: briefRow,
      });
    }
    const cached = (state.govDocs && state.govDocs[governorateId]) || readGovDocsCache(governorateId);
    if (cached) {
      state.govDocs = state.govDocs || {};
      state.govDocs[governorateId] = cached;
      paint(cached);
    } else {
      root.innerHTML = "<p>Loading briefs.</p>";
    }
    try {
      const loaded = await fetchGovernorateDocuments(governorateId);
      if (seq !== state.govBriefSeq || state.governorate !== governorateId || (state.governorateReport || "daily") !== kind) return;
      state.govDocs = state.govDocs || {};
      state.govDocs[governorateId] = loaded;
      writeGovDocsCache(governorateId, loaded);
      paint(loaded);
    } catch (err) {
      if (seq !== state.govBriefSeq || state.governorate !== governorateId) return;
      if (!cached) root.innerHTML = '<p class="empty">These reports could not be loaded.</p>';
    }
  }

  function openGovernorate(governorateId) {
    if (governorateId === "deir-ez-zor") {
      if (!canViewArea("dez")) return;
      selectArea("dez");
      return;
    }
    if (ksaSite()) {
      if (!canViewArea("saudi")) return;
      state.area = "saudi";
      state.governorate = governorateId;
      state.governorateReport = rememberedBriefTab("ksa/" + governorateId) || "daily";
      state.countryReport = "";
      writeDeepLink();
      renderPicture();
      return;
    }
    if (kenyaSite()) {
      if (!canViewArea("kenya")) return;
      state.area = "kenya";
      state.governorate = governorateId;
      state.governorateReport = rememberedBriefTab("kenya/" + governorateId) || "daily";
      state.countryReport = "";
      writeDeepLink();
      renderPicture();
      return;
    }
    if (sudanSite()) {
      if (!canViewArea("sudan")) return;
      state.area = "sudan";
      state.governorate = governorateId;
      state.governorateReport = rememberedBriefTab("sudan/" + governorateId) || "daily";
      state.countryReport = "";
      writeDeepLink();
      renderPicture();
      return;
    }
    if (iraqSite()) {
      if (!canViewArea("iraq")) return;
      state.area = "iraq";
      state.governorate = governorateId;
      state.governorateReport = rememberedBriefTab("iraq/" + governorateId) || "daily";
      state.countryReport = "";
      writeDeepLink();
      renderPicture();
      return;
    }
    if (!canViewArea("syria")) return;
    state.area = "syria";
    state.governorate = governorateId;
    state.governorateReport = rememberedBriefTab("syria/" + governorateId) || "daily";
    state.countryReport = "";
    writeDeepLink();
    renderPicture();
  }

  function renderGovernorates() {
    const section = $("governorates-section");
    const view = $("governorate-view");
    const screen = $("country-screen");
    const grid = $("governorate-grid");
    const api = window.EmeraldGovernorates;
    const onSyria = state.area === "syria" && canViewArea("syria");
    const onKsa = ksaSite() && state.area === "saudi" && canViewArea("saudi");
    const onIraq = iraqSite() && state.area === "iraq" && canViewArea("iraq");
    const onSudan = sudanSite() && state.area === "sudan" && canViewArea("sudan");
    const onKenya = kenyaSite() && state.area === "kenya" && canViewArea("kenya");
    if (screen) screen.classList.toggle("is-governorate", !!state.governorate);
    if ($("dez-back-syria")) $("dez-back-syria").classList.toggle("hidden", !(state.area === "dez" && canViewArea("syria")));
    if (section) section.classList.toggle("hidden", !(onSyria || onKsa || onIraq || onSudan || onKenya) || !!state.governorate);
    if (view) view.classList.toggle("hidden", !state.governorate);
    if ($("governorate-tra-tab")) $("governorate-tra-tab").classList.toggle("hidden", !(ksaSite() || iraqSite() || sudanSite() || kenyaSite()));
    if ($("briefs-section") && state.governorate) $("briefs-section").classList.add("hidden");
    if (!api || !grid) return;
    if (onSyria && !state.governorate) {
      grid.innerHTML = api.gridHtml(areaData("syria"), {
        pins: governoratePins(),
        events: governorateEvents(),
        dezRating: storedLevel(areaData("dez").rating),
        canDez: canViewArea("dez"),
      });
      grid.querySelectorAll("[data-governorate]").forEach(function (button) {
        button.addEventListener("click", function () { openGovernorate(button.getAttribute("data-governorate")); });
      });
    }
    if (onKsa && !state.governorate) {
      grid.innerHTML = api.gridHtml(areaData("saudi"), {
        pins: governoratePins(),
        events: governorateEvents(),
        canDez: false,
      });
      grid.querySelectorAll("[data-governorate]").forEach(function (button) {
        button.addEventListener("click", function () { openGovernorate(button.getAttribute("data-governorate")); });
      });
    }
    if (onIraq && !state.governorate) {
      const iraqOptions = {
        pins: governoratePins(),
        events: governorateEvents(),
        canDez: false,
      };
      grid.innerHTML =
        '<div class="governorate-group"><h3>Kurdistan Region</h3><div class="governorate-grid">' +
        api.gridHtml(areaData("iraq"), Object.assign({ ids: ["duhok", "erbil", "sulaymaniyah", "halabja"] }, iraqOptions)) +
        '</div></div><div class="governorate-group"><h3>Federal governorates</h3><div class="governorate-grid">' +
        api.gridHtml(areaData("iraq"), Object.assign({ ids: ["baghdad", "basra", "nineveh", "kirkuk", "anbar", "diyala", "salah-ad-din", "babil", "karbala", "najaf", "wasit", "qadisiyyah", "maysan", "dhi-qar", "muthanna"] }, iraqOptions)) +
        "</div></div>";
      grid.querySelectorAll("[data-governorate]").forEach(function (button) {
        button.addEventListener("click", function () { openGovernorate(button.getAttribute("data-governorate")); });
      });
    }
    if (onSudan && !state.governorate) {
      const sudanOptions = { pins: governoratePins(), events: governorateEvents(), canDez: false };
      const groups = [
        ["Khartoum", ["khartoum"]],
        ["Central", ["al-jazirah", "white-nile", "sennar", "blue-nile"]],
        ["Eastern", ["red-sea", "kassala", "al-qadarif"]],
        ["Northern", ["river-nile", "northern"]],
        ["Kordofan", ["north-kordofan", "south-kordofan", "west-kordofan"]],
        ["Darfur", ["north-darfur", "south-darfur", "west-darfur", "central-darfur", "east-darfur"]],
      ];
      grid.innerHTML = groups.map(function (group) {
        return '<div class="governorate-group"><h3>' + group[0] + '</h3><div class="governorate-grid">' +
          api.gridHtml(areaData("sudan"), Object.assign({ ids: group[1] }, sudanOptions)) +
          "</div></div>";
      }).join("");
      grid.querySelectorAll("[data-governorate]").forEach(function (button) {
        button.addEventListener("click", function () { openGovernorate(button.getAttribute("data-governorate")); });
      });
    }
    if (onKenya && !state.governorate) {
      const kenyaOptions = { pins: governoratePins(), events: governorateEvents(), canDez: false };
      const groups = [
        ["Nairobi", ["nairobi"]],
        ["Central", ["kiambu", "kirinyaga", "muranga", "nyandarua", "nyeri"]],
        ["Coast", ["kilifi", "kwale", "lamu", "mombasa", "taita-taveta", "tana-river"]],
        ["Eastern", ["embu", "isiolo", "kitui", "machakos", "makueni", "marsabit", "meru", "tharaka-nithi"]],
        ["North Eastern", ["garissa", "mandera", "wajir"]],
        ["Nyanza", ["homa-bay", "kisii", "kisumu", "migori", "nyamira", "siaya"]],
        ["Rift Valley", ["baringo", "bomet", "elgeyo-marakwet", "kajiado", "kericho", "laikipia", "nakuru", "nandi", "narok", "samburu", "trans-nzoia", "turkana", "uasin-gishu", "west-pokot"]],
        ["Western", ["bungoma", "busia", "kakamega", "vihiga"]],
      ];
      grid.innerHTML = groups.map(function (group) {
        return '<div class="governorate-group"><h3>' + group[0] + '</h3><div class="governorate-grid">' +
          api.gridHtml(areaData("kenya"), Object.assign({ ids: group[1] }, kenyaOptions)) +
          "</div></div>";
      }).join("");
      grid.querySelectorAll("[data-governorate]").forEach(function (button) {
        button.addEventListener("click", function () { openGovernorate(button.getAttribute("data-governorate")); });
      });
    }
    if (!state.governorate) return;
    const shape = api.byId(state.governorate);
    if ($("country-masthead-name") && shape) $("country-masthead-name").textContent = shape.name;
    if ($("governorate-centre")) $("governorate-centre").textContent = api.centreLabel(shape);
    const incidents = governorateListed(state.governorate);
    const period = api.periodFor(areaData(subdivisionAreaId()), state.governorate);
    if ($("governorate-period")) {
      $("governorate-period").textContent = api.countLabel(incidents.length || null, period);
    }
    if ($("governorate-incidents")) {
      $("governorate-incidents").innerHTML = incidents.length
        ? incidents.map(api.incidentHtml).join("")
        : '<p class="empty">No recent security incidents have been filed.</p>';
    }
    renderGovernorateBriefs(state.governorate);
    renderGovernorateMap(state.governorate, incidents);
  }

  function keepLivePayload(nextPayload) {
    const previous = ((state.payload || {}).live) || {};
    const incoming = (nextPayload && nextPayload.live) || {};
    const previousCount = ((previous.events || []).length) + ((previous.operational || []).length);
    const incomingCount = ((incoming.events || []).length) + ((incoming.operational || []).length);
    if (previousCount && !incomingCount) {
      nextPayload.live = previous;
    }
    return nextPayload;
  }

  async function loadLive() {
    const client = new URLSearchParams(location.search).get("client");
    try {
      const response = await fetch(operationsApiRoot() + "/live" + (client ? ("?client=" + encodeURIComponent(client)) : ""), { credentials: "same-origin" });
      if (!response.ok || !state.payload) return;
      const body = await response.json();
      if (!body || !body.live) return;
      state.payload.live = body.live;
      renderHeadlineTicker();
      if (!isHomeScreen()) renderMap("room-map");
    } catch (err) {
      return;
    }
  }

  async function load() {
    if (state.loadInFlight) return;
    state.loadInFlight = true;
    const seq = ++state.loadSeq;
    if (state.loadAbort) state.loadAbort.abort();
    state.loadAbort = new AbortController();
    let response;
    try {
      const client = new URLSearchParams(location.search).get("client");
      response = await fetch(operationsApiRoot() + (client ? ("?client=" + encodeURIComponent(client)) : ""), { credentials: "same-origin", signal: state.loadAbort.signal });
    } catch (err) {
      state.loadInFlight = false;
      if (err && err.name === "AbortError") return;
      return;
    }
    if (seq !== state.loadSeq) {
      state.loadInFlight = false;
      return;
    }
    if (response.status === 401) {
      state.loadInFlight = false;
      location.href = "/portal/login?next=" + encodeURIComponent(siteHomePath());
      return;
    }
    const payload = keepLivePayload(await response.json());
    if (seq !== state.loadSeq) {
      state.loadInFlight = false;
      return;
    }
    writeOpsCache(payload);
    if (!response.ok || !payload.ok) {
      state.loadInFlight = false;
      return;
    }
    state.payload = payload;
    if (!state.deepLinkApplied) {
      state.area = readDeepLink();
      state.governorate = readGovernorateLink();
      if (state.governorate) state.governorateReport = rememberedBriefTab((kenyaSite() ? "kenya/" : (sudanSite() ? "sudan/" : (iraqSite() ? "iraq/" : (ksaSite() ? "ksa/" : "syria/")))) + state.governorate) || "daily";
      if (state.area === "dez" && !state.governorate) state.countryReport = rememberedBriefTab("dez") || "";
      if (syriaSite()) {
        state.area = "syria";
        const tab = syriaReportTabFromPath();
        if (tab) state.countryReport = tab;
        const parts = syriaPathParts();
        if (parts[1] === "map") state.view = "map";
        if (parts[1] === "compliance") state.view = "compliance";
      } else if (middleEastSite()) {
        state.area = "me";
        const tab = middleEastReportTabFromPath();
        if (tab) state.countryReport = tab;
        if (state.countryReport === "risk assessment") state.countryReport = "";
        const parts = middleEastPathParts();
        if (parts[1] === "map") state.view = "map";
        if (parts[1] === "hormuz") state.view = "hormuz";
      } else if (ksaSite()) {
        state.area = "saudi";
        const tab = ksaReportTabFromPath();
        if (tab) state.countryReport = tab;
        const parts = ksaPathParts();
        if (parts[1] === "map") state.view = "map";
        if (parts[1] === "compliance") state.view = "compliance";
      } else if (iraqSite()) {
        state.area = "iraq";
        const tab = iraqReportTabFromPath();
        if (tab) state.countryReport = tab;
        const parts = iraqPathParts();
        if (parts[1] === "map") state.view = "map";
        if (parts[1] === "compliance") state.view = "compliance";
      } else if (sudanSite()) {
        state.area = "sudan";
        const tab = sudanReportTabFromPath();
        if (tab) state.countryReport = tab;
        const parts = sudanPathParts();
        if (parts[1] === "map") state.view = "map";
        if (parts[1] === "compliance") state.view = "compliance";
      } else if (kenyaSite()) {
        state.area = "kenya";
        const tab = kenyaReportTabFromPath();
        if (tab) state.countryReport = tab;
        const parts = kenyaPathParts();
        if (parts[1] === "map") state.view = "map";
        if (parts[1] === "compliance") state.view = "compliance";
      } else if (state.area !== "all" && !canViewArea(state.area)) {
        state.area = canViewArea("dez") && !canViewArea("syria") ? "dez" : "all";
        state.governorate = "";
      }
      if (state.governorate && !canViewArea(kenyaSite() ? "kenya" : (sudanSite() ? "sudan" : (iraqSite() ? "iraq" : (ksaSite() ? "saudi" : "syria"))))) state.governorate = "";
      state.section = state.governorate ? "overview" : (((location.hash || "").replace(/^#/, "").split("/")[1]) || "overview");
      state.sectionPinned = state.section !== "overview";
      state.deepLinkApplied = true;
      if (state.area === "hormuz") showView("hormuz");
    }
    renderPicture();
    if (syriaSite() && (state.view === "map" || state.view === "compliance")) showView(state.view);
    if (middleEastSite() && (state.view === "map" || state.view === "hormuz")) showView(state.view);
    if (ksaSite() && (state.view === "map" || state.view === "compliance")) showView(state.view);
    if (iraqSite() && (state.view === "map" || state.view === "compliance")) showView(state.view);
    if (sudanSite() && (state.view === "map" || state.view === "compliance")) showView(state.view);
    if (kenyaSite() && (state.view === "map" || state.view === "compliance")) showView(state.view);
    if (state.view === "reports") renderReports();
    if (state.view === "risk") renderRisk();
    if (state.view === "country-reports") renderCountryReports();
    if (state.view === "map") renderMap("room-map-full");
    if (state.view === "hormuz") renderHormuzMap();
    syncCountryReportTabs();
    renderHeadlineTicker();
    state.loadInFlight = false;
    loadLive();
  }

  const menuMore = $("menu-more");
  const menuPanel = $("menu-more-panel");
  if (menuMore && menuPanel) {
    menuMore.addEventListener("click", function () {
      const open = menuPanel.classList.toggle("hidden") === false;
      menuMore.setAttribute("aria-expanded", open ? "true" : "false");
    });
  }
  document.querySelectorAll(".tabs .tab, .bottom-nav .bottom-tab, #more-sheet .tab").forEach(function (button) {
    button.addEventListener("click", function () {
      if (button.dataset.more) {
        $("more-sheet").classList.toggle("hidden");
        return;
      }
      if (button.dataset.view) {
        showView(button.dataset.view);
        if (standaloneSite()) writeDeepLink();
      }
    });
  });
  document.querySelectorAll("#area-filters .chip").forEach(function (button) {
    button.addEventListener("click", function () {
      selectArea(button.dataset.area);
    });
  });
  if ($("alert-bell")) {
    $("alert-bell").addEventListener("click", function () {
      const ticker = $("headline-ticker");
      if (ticker) ticker.scrollIntoView({ behavior: "smooth", block: "start" });
    });
  }
  document.querySelectorAll("#governorate-report-tabs [data-gov-report]").forEach(function (button) {
    button.addEventListener("click", function () {
      state.governorateReport = button.dataset.govReport || "daily";
      if (state.governorate) rememberBriefTab("syria/" + state.governorate, state.governorateReport);
      if (state.governorate) renderGovernorateBriefs(state.governorate);
    });
  });
  document.querySelectorAll("#country-report-tabs .chip").forEach(function (button) {
    button.addEventListener("click", function () {
      if (state.area === "all") return;
      state.countryReport = button.dataset.countryReport;
      if (state.area === "dez") rememberBriefTab("dez", state.countryReport);
      if (state.view !== "picture") showView("picture");
      syncCountryReportTabs();
      writeDeepLink();
    });
  });
  document.querySelectorAll("#report-tabs .chip").forEach(function (button) {
    button.addEventListener("click", function () {
      state.reportType = button.dataset.type;
      document.querySelectorAll("#report-tabs .chip").forEach(function (chip) {
        chip.classList.toggle("is-active", chip === button);
      });
      renderReports();
    });
  });
  $("report-apply").addEventListener("click", function () { state.reportPage = 1; renderReports(); });
  $("report-prev").addEventListener("click", function () { state.reportPage = Math.max(1, state.reportPage - 1); renderReports(); });
  $("report-next").addEventListener("click", function () { state.reportPage += 1; renderReports(); });
  document.getElementById("view-clients").addEventListener("click", function (event) {
    const button = event.target.closest("[data-client]");
    if (button) openClient(button.dataset.client);
  });
  $("map-category").addEventListener("change", function () { renderMap(state.view === "map" ? "room-map-full" : "room-map"); });
  $("fullscreen-btn").addEventListener("click", function () {
    if (!document.fullscreenElement) document.documentElement.requestFullscreen();
    else document.exitFullscreen();
  });
  $("journey-form").addEventListener("submit", function (event) {
    event.preventDefault();
    const form = event.currentTarget;
    const area = areaData(form.area.value);
    $("journey-result").innerHTML = '<article class="item"><strong>' + escapeHtml(form.origin.value) + " to " +
      escapeHtml(form.destination.value) + "</strong><span>Current area rating: " + escapeHtml(area.rating || "No rating stated") +
      ". " + escapeHtml(area.movement || area.rating_note || area.outlook || "Use the latest brief before travel.") + "</span></article>";
  });
  document.querySelectorAll("#assessment-types .assess-card").forEach(function (button) {
    button.addEventListener("click", function () {
      state.assessType = button.dataset.assess;
      document.querySelectorAll("#assessment-types .assess-card").forEach(function (card) {
        const active = card === button;
        card.classList.toggle("is-active", active);
        card.setAttribute("aria-selected", active ? "true" : "false");
      });
      updateRequestFee();
    });
  });
  document.querySelectorAll("#turnaround-toggle .chip").forEach(function (button) {
    button.addEventListener("click", function () {
      state.turnaround = button.dataset.turnaround;
      document.querySelectorAll("#turnaround-toggle .chip").forEach(function (chip) {
        chip.classList.toggle("is-active", chip === button);
      });
      updateRequestFee();
    });
  });
  document.querySelectorAll("#site-rate-toggle .chip").forEach(function (button) {
    button.addEventListener("click", function () {
      state.siteRate = button.dataset.siteRate;
      document.querySelectorAll("#site-rate-toggle .chip").forEach(function (chip) {
        chip.classList.toggle("is-active", chip === button);
      });
      updateRequestFee();
    });
  });
  document.querySelectorAll("#full-band-toggle .chip").forEach(function (button) {
    button.addEventListener("click", function () {
      state.fullBand = button.dataset.fullBand;
      document.querySelectorAll("#full-band-toggle .chip").forEach(function (chip) {
        chip.classList.toggle("is-active", chip === button);
      });
      updateRequestFee();
    });
  });
  $("subscriber-discount").addEventListener("change", function () {
    state.subscriber = $("subscriber-discount").checked;
    updateRequestFee();
  });
  $("site-days").addEventListener("input", function () {
    state.siteDays = $("site-days").value;
    updateRequestFee();
  });
  $("request-form").addEventListener("submit", function (event) {
    event.preventDefault();
    const form = event.currentTarget;
    const quote = requestQuote();
    $("request-status").textContent = "Checkout preview prepared on this screen only. No card has been charged and no email has been sent.";
    $("request-summary").classList.remove("hidden");
    $("request-summary").innerHTML =
      "<h3>Order summary · checkout preview</h3>" +
      "<p><strong>Assessment</strong> " + escapeHtml(quote.label) + "</p>" +
      "<p><strong>Turnaround</strong> " + escapeHtml(state.turnaround === "urgent" ? "Urgent 24-hour turnaround" : "Standard") + "</p>" +
      "<p><strong>Subscriber discount</strong> " + (state.subscriber ? "Existing subscriber · 10% off" : "Not applied") + "</p>" +
      "<p><strong>Area or site</strong> " + escapeHtml(form.site.value) + "</p>" +
      "<p><strong>Purpose</strong> " + escapeHtml(form.purpose.value) + "</p>" +
      (form.notes.value ? "<p><strong>Notes</strong> " + escapeHtml(form.notes.value) + "</p>" : "") +
      "<p class=\"fee-live\"><strong>Preview fee</strong> " + escapeHtml(quote.fee) + (quote.travel ? " plus travel" : "") + "</p>" +
      "<p class=\"meta\">All prices in GBP, excluding VAT and travel expenses. Billing is not connected. This preview does not charge a card or send email.</p>";
  });
  if ($("commercial-to-request")) {
    $("commercial-to-request").addEventListener("click", function () { showView("request"); });
  }
  fetch("/portal/api/bootstrap", { credentials: "same-origin" }).then(function (response) { return response.json(); }).then(function (payload) {
    const syriaOnly = !!(payload.user && payload.user.role === "viewer" && payload.user.scope === "syria");
    const middleEastOnly = !!(payload.user && payload.user.role === "viewer" && payload.user.scope === "me");
    const ksaOnly = !!(payload.user && payload.user.role === "viewer" && payload.user.scope === "ksa");
    const iraqOnly = !!(payload.user && payload.user.role === "viewer" && payload.user.scope === "iraq");
    const sudanOnly = !!(payload.user && payload.user.role === "viewer" && payload.user.scope === "sudan");
    const kenyaOnly = !!(payload.user && payload.user.role === "viewer" && payload.user.scope === "kenya");
    const scopedOnly = syriaOnly || middleEastOnly || ksaOnly || iraqOnly || sudanOnly || kenyaOnly;
    if (!standaloneSite() && payload.user && (payload.user.role === "admin" || payload.user.role === "viewer") && !scopedOnly) $("admin-ops-link").hidden = false;
    if (standaloneSite() && $("operations-room-link") && payload.user && !scopedOnly && (payload.user.role === "admin" || payload.user.role === "viewer")) {
      $("operations-room-link").hidden = false;
    }
  }).catch(function () {});

  syncAreaChips();
  if ($("briefs-back")) $("briefs-back").addEventListener("click", function () {
    state.countryReport = "";
    syncCountryReportTabs();
  });
  if ($("back-to-countries")) $("back-to-countries").addEventListener("click", function () {
    if (state.area === "dez" && canViewArea("syria") && !showDezOnMainGrid()) {
      selectArea("syria");
      showView("picture");
      return;
    }
    if (syriaSite()) {
      selectArea("syria");
      showView("picture");
      return;
    }
    if (middleEastSite()) {
      selectArea("me");
      showView("picture");
      return;
    }
    if (ksaSite()) {
      selectArea("saudi");
      showView("picture");
      return;
    }
    if (iraqSite()) {
      selectArea("iraq");
      showView("picture");
      return;
    }
    if (sudanSite()) {
      selectArea("sudan");
      showView("picture");
      return;
    }
    if (kenyaSite()) {
      selectArea("kenya");
      showView("picture");
      return;
    }
    selectArea("all");
    showView("picture");
  });
  if ($("governorate-back")) $("governorate-back").addEventListener("click", function () { selectArea(kenyaSite() ? "kenya" : (sudanSite() ? "sudan" : (iraqSite() ? "iraq" : (ksaSite() ? "saudi" : "syria")))); });
  if ($("dez-back-syria")) $("dez-back-syria").addEventListener("click", function () { selectArea("syria"); });
  if ($("client-switcher")) $("client-switcher").addEventListener("change", function () {
    const slug = $("client-switcher").value;
    const url = new URL(location.href);
    if (slug) url.searchParams.set("client", slug);
    else url.searchParams.delete("client");
    location.href = url.pathname + url.search + url.hash;
  });
  window.addEventListener("resize", function () { scheduleStickyOffsets(); });
  window.addEventListener("hashchange", function () {
    state.area = readDeepLink();
    state.governorate = readGovernorateLink();
    if (syriaSite()) {
      state.area = "syria";
    } else if (middleEastSite()) {
      state.area = "me";
    } else if (ksaSite()) {
      state.area = "saudi";
    } else if (iraqSite()) {
      state.area = "iraq";
    } else if (sudanSite()) {
      state.area = "sudan";
    } else if (kenyaSite()) {
      state.area = "kenya";
    } else if (state.area !== "all" && state.payload && !canViewArea(state.area)) {
      state.area = "all";
      state.governorate = "";
    }
    state.section = state.governorate ? "overview" : (((location.hash || "").replace(/^#/, "").split("/")[1]) || "overview");
    state.sectionPinned = state.section !== "overview";
    syncAreaChips();
    renderPicture();
  });
  if (location.pathname.indexOf("/operations/commercial") >= 0 || location.hash === "#view-commercial" || location.hash === "#commercial") {
    showView("commercial");
  }
  syncCountryReportTabs();
  updateRequestFee();
  window.addEventListener("scroll", markSectionInView, { passive: true });
  tickClocks();
  setInterval(tickClocks, 1000);
  document.querySelectorAll('a[href="/portal/logout"]').forEach(function (link) {
    link.addEventListener("click", clearPortalCaches);
  });
  const cachedPayload = readOpsCache();
  if (cachedPayload) {
    state.payload = cachedPayload;
    state.area = readDeepLink();
    state.governorate = readGovernorateLink();
    if (state.governorate) state.governorateReport = rememberedBriefTab((kenyaSite() ? "kenya/" : (sudanSite() ? "sudan/" : (iraqSite() ? "iraq/" : (ksaSite() ? "ksa/" : "syria/")))) + state.governorate) || "daily";
    if (state.area === "dez" && !state.governorate) state.countryReport = rememberedBriefTab("dez") || "";
    if (syriaSite()) {
      state.area = "syria";
      const tab = syriaReportTabFromPath();
      if (tab) state.countryReport = tab;
      const parts = syriaPathParts();
      if (parts[1] === "map") state.view = "map";
      if (parts[1] === "compliance") state.view = "compliance";
    } else if (middleEastSite()) {
      state.area = "me";
      const tab = middleEastReportTabFromPath();
      if (tab) state.countryReport = tab;
      if (state.countryReport === "risk assessment") state.countryReport = "";
      const parts = middleEastPathParts();
      if (parts[1] === "map") state.view = "map";
      if (parts[1] === "hormuz") state.view = "hormuz";
    } else if (ksaSite()) {
      state.area = "saudi";
      const tab = ksaReportTabFromPath();
      if (tab) state.countryReport = tab;
      const parts = ksaPathParts();
      if (parts[1] === "map") state.view = "map";
      if (parts[1] === "compliance") state.view = "compliance";
    } else if (iraqSite()) {
      state.area = "iraq";
      const tab = iraqReportTabFromPath();
      if (tab) state.countryReport = tab;
      const parts = iraqPathParts();
      if (parts[1] === "map") state.view = "map";
      if (parts[1] === "compliance") state.view = "compliance";
    } else if (sudanSite()) {
      state.area = "sudan";
      const tab = sudanReportTabFromPath();
      if (tab) state.countryReport = tab;
      const parts = sudanPathParts();
      if (parts[1] === "map") state.view = "map";
      if (parts[1] === "compliance") state.view = "compliance";
    } else if (kenyaSite()) {
      state.area = "kenya";
      const tab = kenyaReportTabFromPath();
      if (tab) state.countryReport = tab;
      const parts = kenyaPathParts();
      if (parts[1] === "map") state.view = "map";
      if (parts[1] === "compliance") state.view = "compliance";
    }
    state.deepLinkApplied = true;
    renderPicture();
    if (syriaSite() && (state.view === "map" || state.view === "compliance")) showView(state.view);
    if (middleEastSite() && (state.view === "map" || state.view === "hormuz")) showView(state.view);
    if (ksaSite() && (state.view === "map" || state.view === "compliance")) showView(state.view);
    if (iraqSite() && (state.view === "map" || state.view === "compliance")) showView(state.view);
    if (sudanSite() && (state.view === "map" || state.view === "compliance")) showView(state.view);
    if (kenyaSite() && (state.view === "map" || state.view === "compliance")) showView(state.view);
    syncCountryReportTabs();
  }
  load();
  setInterval(load, 30000);
})();
