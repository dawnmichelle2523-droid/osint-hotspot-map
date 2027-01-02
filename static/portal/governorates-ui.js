(function () {
  const ALIASES = {
    damascus: ["damascus"],
    "rif-dimashq": ["rif dimashq", "rural damascus"],
    aleppo: ["aleppo"],
    idlib: ["idlib", "idleb"],
    latakia: ["latakia", "lattakia"],
    tartus: ["tartus", "tartous"],
    hama: ["hama"],
    homs: ["homs"],
    raqqa: ["raqqa", "ar-raqqa"],
    "deir-ez-zor": ["deir ez-zor", "deir ezzor", "deir ez zor", "dez"],
    "al-hasakah": ["al-hasakah", "al hasakah", "hasakah", "hassakeh"],
    daraa: ["daraa", "dar'a"],
    quneitra: ["quneitra"],
    "as-suwayda": ["as-suwayda", "as suwayda", "sweida", "suwayda", "suweida"],
    riyadh: ["riyadh", "ar riyad", "riyadh region"],
    makkah: ["makkah", "mecca", "makkah region"],
    madinah: ["madinah", "medina", "al madinah", "madinah region"],
    qassim: ["qassim", "al qassim", "al-qassim", "qasim"],
    "eastern-province": ["eastern province", "eastern region", "ash sharqiyah"],
    asir: ["asir", "aseer", "asir region"],
    tabuk: ["tabuk", "tabuk region"],
    hail: ["hail", "ha'il", "hayel", "hail region"],
    "northern-borders": ["northern borders", "northern borders region"],
    jazan: ["jazan", "jizan", "gizan"],
    najran: ["najran", "najran region"],
    "al-bahah": ["al bahah", "al-bahah", "baha", "al baha"],
    "al-jawf": ["al jawf", "al-jawf", "jouf", "al jouf"],
    baghdad: ["baghdad"],
    basra: ["basra", "basrah", "al basrah"],
    nineveh: ["nineveh", "ninewa", "ninawa", "mosul"],
    erbil: ["erbil", "irbil", "hawler", "arbil"],
    sulaymaniyah: ["sulaymaniyah", "sulaimaniyah", "al sulaimaniyah", "slemani"],
    duhok: ["duhok", "dohuk", "dahuk"],
    kirkuk: ["kirkuk", "tamim"],
    anbar: ["anbar", "al anbar"],
    diyala: ["diyala"],
    "salah-ad-din": ["salah ad din", "salah al din", "salahuddin", "salah ad-din"],
    babil: ["babil", "babylon", "babel"],
    karbala: ["karbala", "kerbala"],
    najaf: ["najaf", "an najaf"],
    wasit: ["wasit", "wassit"],
    qadisiyyah: ["qadisiyyah", "qadisiyah", "al qadisiyah", "diwaniyah"],
    maysan: ["maysan", "missan"],
    "dhi-qar": ["dhi qar", "thi qar", "dhi-qar"],
    muthanna: ["muthanna", "al muthanna"],
    halabja: ["halabja", "halabcha", "halabjah", "helebce"],
    khartoum: ["khartoum", "khartum"],
    "al-jazirah": ["al jazirah", "al jazira", "gezira", "al gezira"],
    "white-nile": ["white nile"], sennar: ["sennar", "sinnar"], "blue-nile": ["blue nile"],
    "river-nile": ["river nile"], northern: ["northern", "northern state"],
    "red-sea": ["red sea"], kassala: ["kassala"], "al-qadarif": ["al qadarif", "gedaref", "gadarif"],
    "north-kordofan": ["north kordofan"], "south-kordofan": ["south kordofan"], "west-kordofan": ["west kordofan"],
    "north-darfur": ["north darfur"], "south-darfur": ["south darfur"], "west-darfur": ["west darfur"],
    "central-darfur": ["central darfur"], "east-darfur": ["east darfur"],
    nairobi: ["nairobi"], kiambu: ["kiambu"], kirinyaga: ["kirinyaga"], muranga: ["muranga", "murang'a"],
    nyandarua: ["nyandarua"], nyeri: ["nyeri"], kilifi: ["kilifi"], kwale: ["kwale"], lamu: ["lamu"],
    mombasa: ["mombasa"], "taita-taveta": ["taita taveta", "taita"], "tana-river": ["tana river"],
    embu: ["embu"], isiolo: ["isiolo"], kitui: ["kitui"], machakos: ["machakos"], makueni: ["makueni"],
    marsabit: ["marsabit"], meru: ["meru"], "tharaka-nithi": ["tharaka-nithi", "tharaka nithi", "tharaka"],
    garissa: ["garissa"], mandera: ["mandera"], wajir: ["wajir"], "homa-bay": ["homa bay", "homabay"],
    kisii: ["kisii"], kisumu: ["kisumu"], migori: ["migori"], nyamira: ["nyamira"], siaya: ["siaya"],
    baringo: ["baringo"], bomet: ["bomet"], "elgeyo-marakwet": ["elgeyo-marakwet", "elgeyo marakwet"],
    kajiado: ["kajiado"], kericho: ["kericho"], laikipia: ["laikipia"], nakuru: ["nakuru"], nandi: ["nandi"],
    narok: ["narok"], samburu: ["samburu"], "trans-nzoia": ["trans nzoia"], turkana: ["turkana"],
    "uasin-gishu": ["uasin gishu"], "west-pokot": ["west pokot"], bungoma: ["bungoma"], busia: ["busia"],
    kakamega: ["kakamega"], vihiga: ["vihiga"],
  };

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

  function list() {
    if (kenyaSite()) return window.KENYA_COUNTIES || [];
    if (sudanSite()) return window.SUDAN_STATES || [];
    if (iraqSite()) return window.IRAQ_GOVERNORATES || [];
    if (ksaSite()) return window.SAUDI_REGIONS || [];
    return window.SYRIA_GOVERNORATES || [];
  }

  function byId(id) {
    return list().find(function (item) { return item.id === id; }) || null;
  }

  function fold(value) {
    return String(value || "").trim().toLowerCase().replace(/[_-]+/g, " ").replace(/\s+/g, " ");
  }

  function normalize(value) {
    const text = fold(value);
    if (!text) return "";
    const slug = text.replace(/\s+/g, "-");
    if (byId(slug)) return slug;
    const ids = Object.keys(ALIASES);
    for (let i = 0; i < ids.length; i += 1) {
      const id = ids[i];
      if (fold(id) === text) return id;
      if ((ALIASES[id] || []).some(function (alias) { return fold(alias) === text; })) return id;
    }
    return "";
  }

  function matchText(value) {
    const haystack = " " + fold(value) + " ";
    const rows = [];
    Object.keys(ALIASES).forEach(function (id) {
      (ALIASES[id] || []).concat([id.replace(/-/g, " ")]).forEach(function (alias) {
        rows.push({ id: id, alias: fold(alias) });
      });
    });
    rows.sort(function (a, b) { return b.alias.length - a.alias.length; });
    for (let i = 0; i < rows.length; i += 1) {
      if (rows[i].alias && haystack.indexOf(" " + rows[i].alias + " ") >= 0) return rows[i].id;
    }
    return "";
  }

  function inBounds(lat, lng, bounds) {
    if (!bounds || lat == null || lng == null) return false;
    return lat >= bounds[0][0] && lat <= bounds[1][0] && lng >= bounds[0][1] && lng <= bounds[1][1];
  }

  function inRing(lng, lat, ring) {
    let inside = false;
    for (let i = 0, j = ring.length - 1; i < ring.length; j = i, i += 1) {
      const xi = ring[i][0];
      const yi = ring[i][1];
      const xj = ring[j][0];
      const yj = ring[j][1];
      const crosses = ((yi > lat) !== (yj > lat)) && (lng < ((xj - xi) * (lat - yi)) / ((yj - yi) || 1e-12) + xi);
      if (crosses) inside = !inside;
    }
    return inside;
  }

  function inShape(lat, lng, shape) {
    if (!shape || lat == null || lng == null || Number.isNaN(lat) || Number.isNaN(lng)) return false;
    if (!inBounds(lat, lng, shape.bounds)) return false;
    const excluded = shape.exclude_rings || [];
    if (excluded.some(function (ring) { return ring.length >= 3 && inRing(lng, lat, ring); })) return false;
    const rings = shape.rings || [];
    if (!rings.length) return true;
    return rings.some(function (ring) { return ring.length >= 3 && inRing(lng, lat, ring); });
  }

  function itemGovernorate(item) {
    const tagged = normalize(item && (item.governorate || item.place));
    if (tagged) return tagged;
    return matchText([item && item.governorate, item && item.place, item && item.location_name, item && item.label, item && item.title, item && item.location].filter(Boolean).join(" "));
  }

  function filed(area) {
    return ((area || {}).governorates) || {};
  }

  function ratingOf(value) {
    const rating = String(value || "").trim().toUpperCase();
    if (rating === "SEVERE" || rating === "CRITICAL") return "EXTREME";
    if (rating === "MODERATE") return "MEDIUM";
    return rating === "LOW" || rating === "MEDIUM" || rating === "HIGH" || rating === "EXTREME" ? rating : "";
  }

  function outlineStyle(rating) {
    if (rating === "EXTREME") return { stroke: "#F4F1EA", fill: "#04130d" };
    if (rating === "HIGH") return { stroke: "#FF0000", fill: "rgba(255,0,0,.18)" };
    if (rating === "MEDIUM") return { stroke: "#FFC000", fill: "rgba(255,192,0,.18)" };
    if (rating === "LOW") return { stroke: "#00B050", fill: "rgba(0,176,80,.18)" };
    return { stroke: "#34D399", fill: "rgba(16,185,129,.16)" };
  }

  function placeRow(area, governorateId) {
    const rows = [].concat((area && area.places) || [], (area && area.ratings) || []);
    for (let i = 0; i < rows.length; i += 1) {
      const item = rows[i] || {};
      if (normalize(item.name || item.place) === governorateId) return item;
    }
    return {};
  }

  function ratingFor(area, governorateId) {
    const row = filed(area)[governorateId] || {};
    return ratingOf(row.rating) || ratingOf(placeRow(area, governorateId).rating);
  }

  function filedCount(area, governorateId) {
    const row = filed(area)[governorateId] || {};
    const source = row.incident_count != null && row.incident_count !== "" ? row.incident_count : placeRow(area, governorateId).count;
    if (source == null || source === "") return null;
    const value = Number(source);
    return Number.isFinite(value) ? value : null;
  }

  function loadedList(area, governorateId) {
    const row = filed(area)[governorateId];
    if (!row || !Object.prototype.hasOwnProperty.call(row, "incidents") || !Array.isArray(row.incidents)) return null;
    return row.incidents.slice();
  }

  function periodFor(area, governorateId) {
    const row = filed(area)[governorateId] || {};
    return String(row.period || "").trim();
  }

  function isSecurityIncident(item) {
    const kind = String((item && (item.kind || item.category)) || "");
    if (!kind) return true;
    return !/airport|notam|travel|advisory|weather|funeral|utility|infrastructure|health|forecast/i.test(kind);
  }

  function incidentStamp(item) {
    const date = String((item && (item.date || item.timestamp || item.when)) || "");
    const time = String((item && item.time) || "").replace(":", ".");
    return date + " " + time;
  }

  function sortIncidents(rows) {
    return (rows || []).slice().sort(function (a, b) {
      return incidentStamp(b).localeCompare(incidentStamp(a));
    });
  }

  function listedIncidents(governorateId, area, pins, events) {
    const loaded = loadedList(area, governorateId);
    if (loaded) return sortIncidents(loaded.filter(isSecurityIncident));
    return sortIncidents(incidentsFor(governorateId, pins, events, isSecurityIncident));
  }

  function tileCount(governorateId, incidents) {
    if (governorateId === "deir-ez-zor") return null;
    const count = (incidents || []).length;
    return count ? count : null;
  }

  function escapeText(value) {
    return String(value || "").replace(/[&<>"']/g, function (char) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[char];
    });
  }

  function safeHref(value) {
    const text = String(value || "");
    return text.indexOf("https://") === 0 || text.indexOf("http://") === 0 ? text : "";
  }

  function incidentHtml(item) {
    const meta = incidentMeta(item);
    const href = safeHref(item && item.source_url);
    const source = item && item.source_name ? String(item.source_name) : "";
    const sourceHtml = href
      ? '<p><a href="' + escapeText(href) + '" target="_blank" rel="noopener noreferrer">' + escapeText(source || "Source") + "</a></p>"
      : (source ? "<p>" + escapeText(source) + "</p>" : "");
    return '<article class="governorate-incident"><strong>' + escapeText((item && (item.label || item.title)) || "Security incident") +
      "</strong>" + (meta ? "<p>" + escapeText(meta) + "</p>" : "") +
      "<p>" + escapeText((item && (item.detail || item.summary)) || "") + "</p>" + sourceHtml + "</article>";
  }

  function countLabel(count, period) {
    if (count == null) return "";
    const noun = count === 1 ? " recent incident" : " recent incidents";
    return String(count) + noun + (period ? " - " + period : "");
  }

  function centreLabel(shape) {
    const centre = shape && shape.centre;
    if (!centre || centre.length < 2) return "";
    const lat = Number(centre[0]);
    const lng = Number(centre[1]);
    if (!Number.isFinite(lat) || !Number.isFinite(lng)) return "";
    return Math.abs(lat).toFixed(2) + (lat >= 0 ? " N" : " S") + ", " + Math.abs(lng).toFixed(2) + (lng >= 0 ? " E" : " W");
  }

  function damascusTime(value) {
    const text = String(value || "").trim();
    if (!text) return "";
    if (/^\d{4}-\d{2}-\d{2}$/.test(text)) {
      const day = new Date(text + "T00:00:00Z");
      if (Number.isNaN(day.getTime())) return "";
      return new Intl.DateTimeFormat("en-GB", { timeZone: "UTC", day: "numeric", month: "short", year: "numeric" }).format(day);
    }
    const date = new Date(text);
    if (Number.isNaN(date.getTime())) return "";
    const parts = new Intl.DateTimeFormat("en-GB", {
      timeZone: kenyaSite() ? "Africa/Nairobi" : (sudanSite() ? "Africa/Khartoum" : (iraqSite() ? "Asia/Baghdad" : (ksaSite() ? "Asia/Riyadh" : "Asia/Damascus"))),
      day: "numeric",
      month: "short",
      year: "numeric",
      hour: "2-digit",
      minute: "2-digit",
      hour12: false,
    }).formatToParts(date);
    const pick = function (type) {
      const found = parts.find(function (part) { return part.type === type; });
      return found ? found.value : "";
    };
    const hour = pick("hour") === "24" ? "00" : pick("hour");
    return pick("day") + " " + pick("month") + " " + pick("year") + ", " + hour + "." + pick("minute");
  }

  function localTime(value) {
    const text = String(value || "").trim();
    const match = /^(\d{1,2})[:.](\d{2})$/.exec(text);
    if (!match) return "";
    const hour = Number(match[1]);
    const minute = Number(match[2]);
    if (hour > 23 || minute > 59) return "";
    return String(hour).padStart(2, "0") + "." + match[2];
  }

  function incidentWhen(item) {
    const date = String((item && item.date) || "");
    if (/^\d{4}-\d{2}-\d{2}$/.test(date)) {
      const day = damascusTime(date);
      const time = localTime(item.time);
      return time ? day + ", " + time : day;
    }
    return damascusTime((item && (item.timestamp || item.date || item.when)) || "");
  }

  function incidentMeta(item) {
    const bits = [];
    const when = incidentWhen(item || {});
    const place = (item && (item.place || item.location_name || item.location)) || "";
    if (when) bits.push(when);
    if (place) bits.push(place);
    else if (item && item.lat != null && item.lng != null && item.lat !== "" && item.lng !== "") {
      bits.push(Number(item.lat).toFixed(4) + ", " + Number(item.lng).toFixed(4));
    }
    return bits.join(" - ");
  }

  function incidentsFor(governorateId, pins, events, isSecurity) {
    const shape = byId(governorateId);
    const rows = [];
    const seen = {};
    (pins || []).concat(events || []).forEach(function (item) {
      if (!item) return;
      if (isSecurity && !isSecurity(item)) return;
      const matched = itemGovernorate(item);
      const inside = shape && inShape(Number(item.lat), Number(item.lng), shape);
      if (matched !== governorateId && !( !matched && inside )) return;
      const key = [item.id || "", item.lat, item.lng, item.label || item.title || ""].join("|");
      if (seen[key]) return;
      seen[key] = true;
      rows.push(item);
    });
    return rows;
  }

  function tileRating(area, governorateId, dezRating) {
    return ratingFor(area, governorateId) || (governorateId === "deir-ez-zor" ? ratingOf(dezRating) : "");
  }

  function gridHtml(area, options) {
    const opts = options || {};
    const pins = opts.pins || [];
    const events = opts.events || [];
    const canDez = opts.canDez !== false;
    return list().filter(function (item) {
      if (opts.ids && opts.ids.indexOf(item.id) < 0) return false;
      return item.id !== "deir-ez-zor" || canDez;
    }).map(function (item) {
      const rating = tileRating(area, item.id, opts.dezRating);
      const incidents = listedIncidents(item.id, area, pins, events);
      return tileHtml(item, rating, tileCount(item.id, incidents), periodFor(area, item.id), incidents);
    }).join("");
  }

  function projectPoint(view, lat, lng) {
    if (!view || lat == null || lng == null || lat === "" || lng === "") return null;
    const x = Number(view.offsetX) + (Number(lng) - Number(view.minLng)) * Number(view.scale);
    const y = Number(view.offsetY) + (Number(view.maxLat) - Number(lat)) * Number(view.scale);
    if (!Number.isFinite(x) || !Number.isFinite(y)) return null;
    return [x, y];
  }

  function tileMapHtml(item, tone, incidents) {
    if (!item || !item.view) {
      return '<svg viewBox="0 0 160 120" preserveAspectRatio="xMidYMid meet" aria-hidden="true"><rect width="160" height="120" fill="#071A14"/><path d="' + item.path + '" fill="' + tone.fill + '" stroke="' + tone.stroke + '" stroke-width="2.2"/></svg>';
    }
    const neighbours = (item.neighbours || []).map(function (path) {
      return '<path d="' + path + '" fill="none" stroke="rgba(110,231,183,.28)" stroke-width="1"/>';
    }).join("");
    const dots = (incidents || []).map(function (incident) {
      const point = projectPoint(item.view, incident && incident.lat, incident && incident.lng);
      if (!point || point[0] < 0 || point[0] > 160 || point[1] < 0 || point[1] > 120) return "";
      return '<circle cx="' + point[0].toFixed(1) + '" cy="' + point[1].toFixed(1) + '" r="2.2" fill="#F6F3EC" stroke="#071A14" stroke-width="0.8"/>';
    }).join("");
    return '<svg viewBox="0 0 160 120" preserveAspectRatio="xMidYMid meet" aria-hidden="true"><rect width="160" height="120" fill="#071A14"/>' +
      neighbours +
      '<path d="' + item.path + '" fill="' + tone.fill + '" stroke="' + tone.stroke + '" stroke-width="2.2"/>' +
      dots +
      "</svg>";
  }

  function tileHtml(item, rating, count, period, incidents) {
    const tone = outlineStyle(rating);
    const countLine = count == null ? "" : (count === 1 ? "1 incident" : count + " incidents");
    const periodLine = count == null ? "" : String(period || "").trim();
    const kurdistan = item.group === "kurdistan";
    const flag = kurdistan
      ? '<img class="country-flag" src="/static/portal/flags/4x3/kurdistan.svg" width="24" height="18" alt="Kurdistan flag">'
      : "";
    return '<button type="button" class="governorate-tile" data-governorate="' + item.id + '" aria-label="Open ' + item.name + (rating ? ", " + rating : "") + '">' +
      '<span class="governorate-media">' + tileMapHtml(item, tone, incidents) + "</span>" +
      '<span class="cname">' + flag + item.name + "</span>" +
      '<span class="governorate-meta">' +
        (rating ? '<span class="risk-level ' + rating + '">' + rating + "</span>" : '<span class="risk-level is-empty" aria-hidden="true"></span>') +
        '<span class="governorate-count">' + countLine + "</span>" +
        '<span class="governorate-period-line">' + escapeText(periodLine) + "</span>" +
      "</span>" +
      "</button>";
  }

  window.EmeraldGovernorates = {
    list: list,
    byId: byId,
    normalize: normalize,
    outlineStyle: outlineStyle,
    ratingFor: ratingFor,
    filedCount: filedCount,
    incidentsFor: incidentsFor,
    listedIncidents: listedIncidents,
    tileCount: tileCount,
    periodFor: periodFor,
    isSecurityIncident: isSecurityIncident,
    centreLabel: centreLabel,
    incidentMeta: incidentMeta,
    incidentHtml: incidentHtml,
    countLabel: countLabel,
    tileHtml: tileHtml,
    tileRating: tileRating,
    gridHtml: gridHtml,
  };
})();
