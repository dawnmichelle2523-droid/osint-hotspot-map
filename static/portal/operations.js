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
  };
  const RING = { LOW: 0.28, MEDIUM: 0.48, HIGH: 0.72, EXTREME: 0.92 };
  const RING_COLOUR = { LOW: "#00B050", MEDIUM: "#FFC000", HIGH: "#FF0000", EXTREME: "#000000" };
  const RING_TEXT = { LOW: "#00B050", MEDIUM: "#FFC000", HIGH: "#FF0000", EXTREME: "#F3F7F5" };

  const state = {
    area: "syria", view: "picture", payload: null, maps: {}, reportType: "", reportPage: 1, clientSlug: "",
    showSteadyFeeds: false, countryReport: "", assessType: "basic", turnaround: "standard",
    subscriber: false, siteRate: "visit", siteDays: 1, fullBand: "range",
  };
  const COUNTRY_REPORT_LABELS = {
    daily: "Daily",
    weekly: "Weekly",
    monthly: "Monthly",
    "risk assessment": "Country Threat and Risk Assessment",
  };

  function $(id) { return document.getElementById(id); }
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
    $("clock-uk").textContent = zonedClock("Europe/London") + " UK";
  }
  function selectedArea() {
    return state.area === "all" ? "syria" : state.area;
  }
  function areaIds() {
    return state.area === "all" ? ["syria", "dez", "me", "iraq", "sudan", "mali", "saudi", "cuba", "lebanon"] : [state.area];
  }
  function areaData(id) {
    return ((state.payload && state.payload.area_data) || {})[id] || {};
  }
  function matchArea(areas) {
    if (state.area === "all") return true;
    return (areas || []).indexOf(state.area) >= 0;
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
    document.querySelectorAll(".tab").forEach(function (button) {
      button.classList.toggle("is-active", button.dataset.view === name);
    });
    document.querySelectorAll(".view").forEach(function (panel) {
      panel.classList.toggle("is-active", panel.id === "view-" + name);
    });
    if (name === "picture") renderMap("room-map");
    if (name === "map") renderMap("room-map-full");
    if (name === "reports") renderReports();
    if (name === "risk") renderRisk();
    if (name === "clients") renderClients();
    if (name === "proposals") renderProposals();
    if (name === "country-reports") renderCountryReports();
    if (name === "request") updateRequestFee();
    if (name === "hormuz") renderHormuzMap();
    const focused = name === "hormuz";
    if ($("area-filters")) $("area-filters").classList.toggle("hidden", focused);
    if ($("country-report-tabs")) $("country-report-tabs").classList.toggle("hidden", focused || state.area === "all");
    if ($("headline-ticker")) $("headline-ticker").classList.toggle("hidden", focused);
    document.querySelectorAll("#country-report-tabs .chip").forEach(function (chip) {
      chip.classList.toggle("is-active", name === "country-reports" && chip.dataset.countryReport === state.countryReport);
    });
  }

  function areaDisplayName() {
    const match = ((state.payload && state.payload.areas) || []).find(function (item) { return item.id === selectedArea(); });
    return (match && match.name) || selectedArea();
  }

  function syncCountryReportTabs() {
    const nav = $("country-report-tabs");
    if (!nav) return;
    const show = state.area !== "all" && state.view !== "hormuz";
    nav.classList.toggle("hidden", !show);
    if (!show && state.view === "country-reports") showView("picture");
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
    const rating = String(data.rating || "").toUpperCase();
    const progress = $("ring-progress");
    const circumference = 578;
    const fraction = RING[rating] || 0;
    progress.style.strokeDashoffset = String(circumference - circumference * fraction);
    const stroke = RING_COLOUR[rating] || "#93ABA1";
    progress.style.stroke = stroke;
    progress.style.filter = rating === "EXTREME" ? "none" : "";
    const outline = $("ring-outline");
    if (outline) {
      outline.style.strokeDashoffset = String(circumference - circumference * fraction);
      outline.style.opacity = rating === "EXTREME" ? "1" : "0";
    }
    $("ring-level").textContent = rating || "—";
    $("ring-level").style.color = RING_TEXT[rating] || "#F3F7F5";
    $("ring-level").classList.toggle("extreme", rating === "EXTREME");
    $("ring-score").textContent = data.score_note || "";
    $("hero-title").textContent = state.area === "all" ? "Overall picture" : ((state.payload.areas || []).find(function (item) { return item.id === selectedArea(); }) || {}).name || "Overall picture";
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
    const vitals = areaData(selectedArea()).vitals || [];
    const root = $("vital-grid");
    if (!vitals.length) {
      root.innerHTML = "";
      root.hidden = true;
      return;
    }
    root.hidden = false;
    root.innerHTML = vitals.map(function (item) {
      const tone = item.delta_tone || "steady";
      return '<article class="card vital"><div class="vtop"><div class="vname">' + escapeHtml(item.label) +
        "</div>" + (item.delta ? '<span class="delta ' + escapeHtml(tone) + '">' + escapeHtml(item.delta) + "</span>" : "") +
        '</div><div class="vnum">' + escapeHtml(item.value) + '</div><div class="vsub">' + escapeHtml(item.detail) + "</div>" +
        sparkSvg(item.spark) + "</article>";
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
    const order = ["dez", "syria", "iraq", "sudan", "mali", "saudi", "cuba", "lebanon", "hormuz", "me"];
    for (let index = 0; index < order.length; index += 1) {
      if (ids.indexOf(order[index]) >= 0) return order[index];
    }
    return ids[0] || "";
  }

  function liveFeedAreaLabel(event) {
    if (event && event.country) return event.country;
    const areaId = primaryLiveArea(event);
    return areaId ? areaNameById(areaId) : "";
  }

  function collectVerifiedBriefHeadlines() {
    const rows = [];
    areaIds().forEach(function (id) {
      const rating = areaData(id).rating;
      (areaData(id).headlines || []).forEach(function (item) {
        if (!item || !item.title) return;
        rows.push({
          kind: "brief",
          title: item.title,
          source: item.source || "Brief",
          rating: item.rating || rating,
          area: id,
          areaName: areaNameById(id),
        });
      });
    });
    return rows;
  }

  function collectLiveFeedTickerItems() {
    const events = ((((state.payload || {}).live || {}).events) || []).filter(function (event) {
      return event && event.title && matchArea(event.areas);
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

  function interleaveTickerRows(briefs, liveItems) {
    const mixed = [];
    const total = Math.max(briefs.length, liveItems.length);
    for (let index = 0; index < total; index += 1) {
      if (index < briefs.length) mixed.push(briefs[index]);
      if (index < liveItems.length) mixed.push(liveItems[index]);
    }
    return mixed;
  }

  function headlineTickerItemHtml(item) {
    const href = safeUrl(item.source_url);
    const showArea = state.area === "all" && item.areaName;
    const areaHtml = showArea ? '<span class="ticker-area">' + escapeHtml(item.areaName) + "</span>" : "";
    const titleText = item.title || item.summary || "";
    const titleHtml = href
      ? '<a class="ticker-title" href="' + escapeHtml(href) + '" target="_blank" rel="noopener noreferrer">' + escapeHtml(titleText) + "</a>"
      : '<span class="ticker-title">' + escapeHtml(titleText) + "</span>";
    if (item.kind === "live") {
      return '<span class="ticker-item is-live"><span class="ticker-badge live-feed">LIVE FEED</span>' +
        areaHtml + titleHtml + severityPillHtml(item.rating) + "</span>";
    }
    if (item.kind === "alert") {
      return tickerItemHtml(item);
    }
    return '<span class="ticker-item is-brief"><span class="ticker-badge brief">' +
      escapeHtml(item.source || "Brief") + "</span>" + areaHtml + titleHtml +
      (severityPillHtml(item.rating) || '<span class="ticker-pill gold">Verified</span>') + "</span>";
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

  function renderHeadlineTicker() {
    const track = $("headline-ticker-track");
    if (!track) return;
    const briefs = dedupeTickerRows(collectVerifiedBriefHeadlines());
    const liveItems = dedupeTickerRows(collectLiveFeedTickerItems()).filter(function (item) {
      const key = normalizeTickerTitle(item.title);
      return !briefs.some(function (brief) { return normalizeTickerTitle(brief.title) === key; });
    });
    const rows = interleaveTickerRows(briefs, liveItems);
    (((state.payload || {}).alerts) || []).forEach(function (alert) {
      if (state.area !== "all" && alert.area && alert.area !== state.area) return;
      rows.push({
        title: alert.title,
        kind: "alert",
        rating: "HIGH",
        status: "Alert",
        source: alert.when,
      });
    });
    const uniqueRows = dedupeTickerRows(rows);
    const items = uniqueRows.length
      ? uniqueRows.map(headlineTickerItemHtml).join("")
      : '<span class="ticker-item"><span class="ticker-pill steady">Steady</span> No current headlines for this area</span>';
    track.innerHTML = items + items;
    const seconds = Math.max(28, Math.min(64, Math.max(uniqueRows.length, 1) * 3.4));
    track.style.animationDuration = seconds + "s";
    bindTickerPause($("headline-ticker"));
  }

  function renderHeadlines() {
    const rows = collect("headlines").slice(0, 3);
    $("headline-list").innerHTML = rows.map(function (item, index) {
      return '<article class="insight"><div class="num">' + (index + 1) + '</div><div><span class="cat">' +
        escapeHtml(item.source || "Desk finding") + "</span><h4>" + escapeHtml(item.title) + "</h4><p>" +
        escapeHtml(item.detail) + "</p></div></article>";
    }).join("") || '<p class="meta">No headlines for this area.</p>';
    renderHeadlineTicker();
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

  function renderPlaces() {
    const places = areaData(selectedArea()).places || [];
    $("place-grid").innerHTML = places.length ? places.map(function (item) {
      return '<article class="gov"><div class="grow1"><span class="rating-pill ' + escapeHtml(String(item.rating || "").toUpperCase()) + '">' +
        escapeHtml(item.rating || "—") + '</span><span class="gname">' + escapeHtml(item.name) +
        '</span><span class="trend ' + escapeHtml(item.trend_tone || "steady") + '">' + escapeHtml(item.trend) +
        '</span></div><div class="gdriver">' + escapeHtml(item.detail) + "</div>" + sparkSvg(item.spark) + "</article>";
    }).join("") : '<p class="meta">No area vitals have been filed.</p>';
  }

  function renderThreats() {
    const threats = areaData(selectedArea()).threats || [];
    $("threat-list").innerHTML = threats.length ? threats.map(function (item) {
      const width = Math.min(100, Math.round((Number(item.score) || 0) / 16 * 100));
      const level = String(item.level || "").toUpperCase();
      return '<div class="th"><div class="thtop"><span class="thname">' + escapeHtml(item.name) +
        '</span><span class="rating-pill ' + escapeHtml(String(item.level || "").toUpperCase()) + '">' + escapeHtml(item.score || item.level) +
        '</span></div><div class="thbar"><div class="thfill ' + escapeHtml(level) + '" style="width:' + width + '%"></div></div><div class="meta">' +
        escapeHtml(item.detail) + "</div></div>";
    }).join("") : '<p class="meta">No threat-category scores have been filed for this area.</p>';
  }

  function renderPulse() {
    const pulse = areaData(selectedArea()).pulse || [];
    $("pulse-list").innerHTML = pulse.length ? pulse.map(function (item) {
      return '<article class="pe"><div class="ptime">' + escapeHtml(item.time) + '</div><div><div class="gname">' +
        escapeHtml(item.place) + " · " + escapeHtml(item.kind) + '</div><div class="gdriver">' +
        escapeHtml(item.detail) + "</div></div></article>";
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

  function pinIcon(kind, rating) {
    const level = String(rating || "").toUpperCase();
    const rated = RING_COLOUR[level] ? " rated " + level : "";
    return L.divIcon({ className: "ops-pin " + kind + rated, html: "<span></span>", iconSize: [14, 14], iconAnchor: [7, 7] });
  }
  function ensureMap(id) {
    if (state.maps[id] || typeof L === "undefined") return state.maps[id];
    const map = L.map(id, { zoomControl: false, attributionControl: true, worldCopyJump: true }).setView([24, 38], 4);
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 16, attribution: "&copy; OpenStreetMap contributors",
    }).addTo(map);
    map.verified = L.layerGroup().addTo(map);
    map.live = L.layerGroup().addTo(map);
    state.maps[id] = map;
    return map;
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
    const response = await fetch("/portal/api/operations/hormuz", { credentials: "same-origin" });
    const payload = await response.json();
    if (!response.ok || !payload.ok) {
      if ($("hormuz-detail")) $("hormuz-detail").textContent = "The Strait of Hormuz map could not be loaded.";
      return;
    }
    state.hormuz = payload;
    (payload.incidents || []).forEach(function (item) {
      const layer = item.layer === "verified" ? "verified" : "live";
      const marker = L.marker([item.lat, item.lng], { icon: pinIcon(layer, item.severity), title: item.title });
      marker.bindPopup(hormuzPopup(item));
      marker.on("click", function () {
        if ($("hormuz-detail")) {
          $("hormuz-detail").textContent = [item.title, whenLabel(item.date) || item.date, item.location, item.severity, item.summary, item.source_name || item.source_url].filter(Boolean).join(" — ");
        }
      });
      marker.addTo(layer === "verified" ? map.verified : map.live);
    });
    if ($("hormuz-count")) $("hormuz-count").textContent = (payload.count || 0) + ((payload.count === 1) ? " incident" : " incidents");
    if ($("hormuz-range")) $("hormuz-range").textContent = "Last 3 months · " + (payload.from || "") + " to " + (payload.to || "");
    if ($("hormuz-meta")) $("hormuz-meta").textContent = "Live security incidents · last 3 months";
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
    const category = ($("map-category") && $("map-category").value) || "";
    const seen = {};
    areaIds().forEach(function (areaId) {
      (areaData(areaId).pins || []).forEach(function (pin) {
        if (category && String(pin.kind || "") !== category) return;
        const key = pin.lat + "," + pin.lng + "," + pin.label;
        if (seen[key]) return;
        seen[key] = true;
        const marker = L.marker([pin.lat, pin.lng], { icon: pinIcon("verified", pin.rating), title: pin.label });
        marker.bindPopup("<strong>" + escapeHtml(pin.label) + "</strong><br>Verified desk incident<br>" + escapeHtml(pin.detail || ""));
        marker.on("click", function () {
          if ($("incident-detail")) $("incident-detail").textContent = pin.label + " — " + (pin.detail || "Verified desk incident");
        });
        marker.addTo(map.verified);
      });
    });
    (((state.payload || {}).live || {}).events || []).forEach(function (event) {
      if (!matchArea(event.areas) || event.lat == null || event.lng == null) return;
      if (category && String(event.category || "") !== category) return;
      const marker = L.marker([event.lat, event.lng], { icon: pinIcon("live", event.rating), title: event.title });
      marker.bindPopup("<strong>" + escapeHtml(event.place || event.country) + "</strong><br>Unverified live report<br>" + escapeHtml(event.title));
      marker.addTo(map.live);
    });
    const bounds = AREA_BOUNDS[state.area === "all" ? "all" : state.area] || AREA_BOUNDS.all;
    const fit = function () {
      map.invalidateSize();
      map.fitBounds(bounds, { padding: [18, 18], maxZoom: state.area === "all" ? 5 : 8 });
    };
    fit();
    setTimeout(fit, 80);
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
    const keys = ["aviation", "travel", "protests", "borders", "utilities", "weather", "disasters", "health"].filter(function (key) {
      return tickers[key];
    });
    const visible = keys.filter(function (key) {
      return key === "weather" || state.showSteadyFeeds || (((tickers[key] || {}).items) || []).length;
    });
    const toggle = '<div class="op-toolbar"><h2>Operational picture</h2><button type="button" class="btn" id="steady-feeds-toggle">' +
      (state.showSteadyFeeds ? "Hide steady sections" : "Show steady sections") + "</button></div>";
    const sections = visible.map(function (key) {
      const block = tickers[key] || {};
      const items = block.items || [];
      const ticker = items.length ? items.map(function (item) {
        return tickerItemHtml({
          title: item.title,
          source_name: item.source_name,
          source_url: item.source_url,
          kind: key,
          status: item.status || block.status,
          rating: item.rating,
        });
      }).join("") : '<span class="ticker-item"><span class="ticker-pill teal">Steady</span> No current items</span>';
      const conditions = key === "weather" ? ((block.conditions || []).map(function (row) {
        return '<span class="weather-chip' + (row.sourced ? " is-sourced" : "") + '">' + escapeHtml(row.label) +
          " · " + escapeHtml(row.status || "No sourced report") + "</span>";
      }).join("")) : "";
      const cards = items.length ? items.map(function (item) {
        const href = safeUrl(item.source_url);
        const link = href ? '<a href="' + escapeHtml(href) + '" target="_blank" rel="noopener noreferrer">' + escapeHtml(item.source_name || "Source") + "</a>" : '<span class="meta">' + escapeHtml(item.source_name || "Source not linked") + "</span>";
        return '<article class="op-card"><div class="phead"><strong>' + escapeHtml(item.title) + '</strong><span class="rating-pill">' + escapeHtml(item.status || block.status || "Steady") +
          "</span></div><p>" + escapeHtml(item.summary) + "</p><p class=\"meta\">" + link + (item.timestamp ? " · " + escapeHtml(whenLabel(item.timestamp)) : "") + "</p></article>";
      }).join("") : '<p class="meta">Steady. No current items in this section.</p>';
      return '<section class="card panel op-section"><div class="phead"><h3>' + escapeHtml(block.label || key) + '</h3><span class="rating-pill">' + escapeHtml(block.status || "Steady") +
        '</span></div>' + (conditions ? '<div class="weather-conditions">' + conditions + "</div>" : "") + '<div class="ticker" tabindex="0" aria-live="off"><div class="ticker-track">' + ticker + ticker + "</div></div><div class=\"op-cards\">" + cards + "</div></section>";
    }).join("");
    root.innerHTML = toggle + (sections || '<p class="meta">Steady. No current operational items for this area.</p>');
    bindTickerPause(root);
    const button = $("steady-feeds-toggle");
    if (button) {
      button.addEventListener("click", function () {
        state.showSteadyFeeds = !state.showSteadyFeeds;
        renderOperational();
      });
    }
  }

  function renderPicture() {
    const payload = state.payload || {};
    $("status-pill").textContent = payload.callout ? "Live operations picture" : "Waiting for data";
    $("date-label").textContent = payload.generated_at_uk || "";
    renderRing();
    renderVitals();
    renderHeadlines();
    renderWatch();
    renderTrend();
    renderPlaces();
    renderThreats();
    renderPulse();
    renderLists();
    renderOperational();
    if (payload.demonstration) {
      $("staff-demo").textContent = payload.demonstration.staff_tracking.detail;
      $("journey-demo").textContent = payload.demonstration.journey_monitoring.detail;
    }
    fillCategories();
    renderMap("room-map");
  }

  function coverCard(item, clientName) {
    const brand = "/static/emerald-georiskglobal-dark-horizontal.png";
    return '<article class="report-cover"><div class="cover-top"><img src="' + brand + '" alt="Emerald GeoRiskGlobal">' +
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
    const response = await fetch("/portal/api/operations/clients/" + encodeURIComponent(slug), { credentials: "same-origin" });
    const payload = await response.json();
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
    const response = await fetch("/portal/api/operations/library?" + params.toString(), { credentials: "same-origin" });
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

  async function renderCountryReports() {
    const country = areaDisplayName();
    const kind = state.countryReport || "daily";
    const label = COUNTRY_REPORT_LABELS[kind] || kind;
    $("country-report-title").textContent = country + " · " + label;
    $("country-report-meta").textContent = "Reports for the selected country";
    const assessmentRoot = $("country-report-assessment");
    if (kind === "risk assessment") {
      const assessment = ((state.payload || {}).assessments || {})[selectedArea()];
      if (assessment) {
        assessmentRoot.classList.remove("hidden");
        assessmentRoot.innerHTML = "<h3>Structured weekly risk assessment</h3>" + assessmentMarkup(assessment);
      } else {
        assessmentRoot.classList.remove("hidden");
        assessmentRoot.innerHTML = '<p class="empty">No structured weekly risk assessment has been filed for this country.</p>';
      }
    } else {
      assessmentRoot.classList.add("hidden");
      assessmentRoot.innerHTML = "";
    }
    const params = new URLSearchParams();
    params.set("region", country);
    params.set("type", kind);
    params.set("page_size", "40");
    const response = await fetch("/portal/api/operations/library?" + params.toString(), { credentials: "same-origin" });
    const listing = await response.json();
    if (!response.ok || !listing.ok) {
      $("country-report-list").innerHTML = '<p class="empty">These reports could not be loaded.</p>';
      return;
    }
    const documents = listing.documents || [];
    $("country-report-list").innerHTML = documents.length
      ? documents.map(function (item) { return coverCard(item, item.client || ""); }).join("")
      : '<p class="empty">No ' + escapeHtml(label.toLowerCase()) + " reports have been issued for " + escapeHtml(country) + ".</p>";
  }

  async function load() {
    const response = await fetch("/portal/api/operations", { credentials: "same-origin" });
    if (response.status === 401) {
      location.href = "/portal/login?next=/operations";
      return;
    }
    const payload = await response.json();
    if (!response.ok || !payload.ok) return;
    state.payload = payload;
    renderPicture();
    if (state.view === "reports") renderReports();
    if (state.view === "risk") renderRisk();
    if (state.view === "country-reports") renderCountryReports();
    if (state.view === "map") renderMap("room-map-full");
    if (state.view === "hormuz") renderHormuzMap();
    syncCountryReportTabs();
  }

  document.querySelectorAll(".tabs .tab").forEach(function (button) {
    button.addEventListener("click", function () { showView(button.dataset.view); });
  });
  document.querySelectorAll("#area-filters .chip").forEach(function (button) {
    button.addEventListener("click", function () {
      state.area = button.dataset.area;
      document.querySelectorAll("#area-filters .chip").forEach(function (chip) {
        chip.classList.toggle("is-active", chip === button);
      });
      renderPicture();
      syncCountryReportTabs();
      if (state.view === "map") renderMap("room-map-full");
      if (state.view === "reports") renderReports();
      if (state.view === "risk") renderRisk();
      if (state.view === "country-reports") renderCountryReports();
    });
  });
  document.querySelectorAll("#country-report-tabs .chip").forEach(function (button) {
    button.addEventListener("click", function () {
      if (state.area === "all") return;
      state.countryReport = button.dataset.countryReport;
      showView("country-reports");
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
    if (payload.user && (payload.user.role === "admin" || payload.user.role === "viewer")) $("admin-ops-link").hidden = false;
  }).catch(function () {});

  document.querySelector('#area-filters [data-area="syria"]').classList.add("is-active");
  document.querySelector('#area-filters [data-area="all"]').classList.remove("is-active");
  if (location.pathname.indexOf("/operations/commercial") >= 0 || location.hash === "#view-commercial" || location.hash === "#commercial") {
    showView("commercial");
  }
  syncCountryReportTabs();
  updateRequestFee();
  tickClocks();
  setInterval(tickClocks, 1000);
  load();
  setInterval(load, 30000);
})();
