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
    "al-hasakah": ["al-hasakah", "al hasakah", "hasakah"],
    daraa: ["daraa", "dar'a"],
    quneitra: ["quneitra"],
    "as-suwayda": ["as-suwayda", "as suwayda", "sweida"],
  };

  function list() {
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

  function ratingFor(area, governorateId) {
    const row = filed(area)[governorateId] || {};
    const rating = String(row.rating || "").toUpperCase();
    return rating === "LOW" || rating === "MEDIUM" || rating === "HIGH" || rating === "EXTREME" ? rating : "";
  }

  function filedCount(area, governorateId) {
    const row = filed(area)[governorateId] || {};
    if (row.incident_count == null || row.incident_count === "") return null;
    const value = Number(row.incident_count);
    return Number.isFinite(value) ? value : null;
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

  function tileHtml(item, rating, count) {
    const bits = [];
    if (rating) bits.push('<span class="risk-level ' + rating + '">' + rating + "</span>");
    if (count != null) bits.push('<span class="tile-meta">' + count + (count === 1 ? " recent incident" : " recent incidents") + "</span>");
    return '<button type="button" class="governorate-tile" data-governorate="' + item.id + '" aria-label="Open ' + item.name + '">' +
      '<span class="governorate-media"><svg viewBox="0 0 160 120" aria-hidden="true"><rect width="160" height="120" fill="#071A14"/><path d="' + item.path + '" fill="rgba(16,185,129,.16)" stroke="#34D399" stroke-width="2.2"/></svg></span>' +
      '<span class="cname">' + item.name + "</span>" +
      (bits.length ? '<span class="governorate-meta">' + bits.join("") + "</span>" : "") +
      "</button>";
  }

  window.EmeraldGovernorates = {
    list: list,
    byId: byId,
    normalize: normalize,
    ratingFor: ratingFor,
    filedCount: filedCount,
    incidentsFor: incidentsFor,
    tileHtml: tileHtml,
  };
})();
