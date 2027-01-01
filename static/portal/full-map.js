(function () {
  const AREAS = [
    ["all", "All areas"],
    ["syria", "Syria"],
    ["dez", "Deir ez-Zor"],
    ["me", "Middle East"],
    ["iraq", "Iraq"],
    ["sudan", "Sudan"],
    ["mali", "Mali & Côte d'Ivoire"],
    ["saudi", "Saudi Arabia"],
    ["cuba", "Cuba"],
    ["lebanon", "Lebanon"],
    ["uganda", "Uganda"],
    ["kenya", "Kenya"],
    ["hormuz", "Strait of Hormuz"],
  ];
  const AREA_BOUNDS = {
    all: [[-5.0, -90.0], [38.0, 62.0]],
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
    hormuz: [[25.8, 55.4], [27.3, 57.2]],
  };
  const RISK = { LOW: "#00B050", MEDIUM: "#FFC000", HIGH: "#FF0000", EXTREME: "#000000" };
  const state = {
    open: false,
    map: null,
    payload: null,
    area: "all",
    category: "",
    opener: null,
    keyOpen: true,
  };

  function $(id) { return document.getElementById(id); }
  function escapeHtml(value) {
    return String(value || "").replace(/[&<>"']/g, function (char) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[char];
    });
  }
  function adminPage() {
    return location.pathname.indexOf("/admin/ops") === 0;
  }
  function currentArea() {
    const hash = (location.hash || "").replace(/^#/, "").split("/")[0];
    if (hash === "deir-ez-zor") return "dez";
    if (hash && AREAS.some(function (row) { return row[0] === hash; })) return hash;
    if (window.EmeraldFullMapArea) return window.EmeraldFullMapArea;
    return "all";
  }
  function payloadUrl() {
    return adminPage() ? "/portal/api/admin/ops" : "/portal/api/operations";
  }
  function areaData(id) {
    return ((state.payload && state.payload.area_data) || {})[id] || {};
  }
  function isSecurityPin(pin) {
    const kind = String((pin && (pin.kind || pin.category)) || "");
    if (!kind) return true;
    return !/airport|notam|travel|advisory|weather|funeral|utility|infrastructure|health|forecast/i.test(kind);
  }
  function pinCategory(item) {
    return String((item && (item.kind || item.category)) || "").trim();
  }
  function collectItems() {
    const items = [];
    const seen = {};
    const areaIds = state.area === "all"
      ? AREAS.map(function (row) { return row[0]; }).filter(function (id) { return id !== "all"; })
      : [state.area];
    areaIds.forEach(function (areaId) {
      (areaData(areaId).pins || []).forEach(function (pin) {
        if (!pin || pin.lat == null || pin.lng == null || !isSecurityPin(pin)) return;
        if (state.category && pinCategory(pin) !== state.category) return;
        const key = "desk:" + pin.lat + "," + pin.lng + "," + (pin.label || pin.title || "");
        if (seen[key]) return;
        seen[key] = true;
        items.push({ item: pin, layer: "verified", area: areaId });
      });
    });
    (((state.payload || {}).live || {}).events || []).forEach(function (event) {
      if (!event || event.lat == null || event.lng == null) return;
      const areas = event.areas || [];
      if (state.area !== "all" && areas.indexOf(state.area) < 0) return;
      if (state.category && pinCategory(event) !== state.category) return;
      const key = "live:" + event.lat + "," + event.lng + "," + (event.title || "");
      if (seen[key]) return;
      seen[key] = true;
      items.push({ item: event, layer: "unverified", area: areas[0] || "" });
    });
    return items;
  }
  function fillCategories(items) {
    const select = $("full-map-category");
    if (!select) return;
    const kinds = {};
    items.forEach(function (row) {
      const kind = pinCategory(row.item);
      if (kind) kinds[kind] = true;
    });
    const current = state.category;
    select.innerHTML = '<option value="">All categories</option>' + Object.keys(kinds).sort().map(function (kind) {
      return '<option value="' + escapeHtml(kind) + '">' + escapeHtml(kind) + "</option>";
    }).join("");
    select.value = kinds[current] ? current : "";
    state.category = select.value;
  }
  function ensureMap() {
    if (state.map || typeof L === "undefined" || !$("full-map-canvas")) return state.map;
    const map = L.map("full-map-canvas", { zoomControl: false, attributionControl: true, worldCopyJump: true }).setView([22, 10], 3);
    L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}", {
      maxZoom: 16, attribution: "Tiles &copy; Esri &mdash; Esri, DeLorme, NAVTEQ",
    }).addTo(map);
    L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Reference/MapServer/tile/{z}/{y}/{x}", {
      maxZoom: 16, attribution: "Tiles &copy; Esri &mdash; Esri, DeLorme, NAVTEQ",
    }).addTo(map);
    map.clusterLayer = L.layerGroup().addTo(map);
    state.map = map;
    return map;
  }
  function fitMap(items) {
    const map = state.map;
    if (!map) return;
    map.invalidateSize();
    if (state.area !== "all" && AREA_BOUNDS[state.area]) {
      map.fitBounds(AREA_BOUNDS[state.area], { padding: [24, 24], maxZoom: 8 });
      return;
    }
    const bounds = L.latLngBounds(AREA_BOUNDS.all);
    items.forEach(function (row) {
      bounds.extend([row.item.lat, row.item.lng]);
    });
    bounds.extend([23.1136, -82.3666]);
    map.fitBounds(bounds, { padding: [28, 28], maxZoom: 5 });
  }
  function paint() {
    const map = ensureMap();
    if (!map) return;
    const items = collectItems();
    fillCategories(collectItemsForCategories());
    const markers = [];
    const shown = [];
    if (window.EmeraldMapPins) window.EmeraldMapPins.prepare(items.map(function (row) { return row.item; }));
    items.forEach(function (row) {
      const item = row.item;
      shown.push(item);
      const icon = window.EmeraldMapPins
        ? window.EmeraldMapPins.icon(item, row.layer)
        : undefined;
      const marker = L.marker([item.lat, item.lng], {
        icon: icon,
        title: item.label || item.title || "Security incident",
        keyboard: true,
      });
      marker._pinColour = window.EmeraldMapPins ? window.EmeraldMapPins.itemColour(item) : "#F6F3EC";
      const bits = window.EmeraldMapPins
        ? window.EmeraldMapPins.popupBits(item, row.layer === "verified" ? "Verified desk incident" : "Unverified reported event")
        : { html: "" };
      const source = item.source_url
        ? '<br><a href="' + escapeHtml(item.source_url) + '" target="_blank" rel="noopener noreferrer">' + escapeHtml(item.source_name || "Source") + "</a>"
        : "";
      marker.bindPopup("<strong>" + escapeHtml(item.label || item.title || "Security incident") + "</strong>" + bits.html + source);
      if (window.EmeraldMapPins) window.EmeraldMapPins.watchMarker(marker);
      markers.push(marker);
    });
    if (window.EmeraldMapPins) window.EmeraldMapPins.bindCluster(map, map.clusterLayer, markers);
    else markers.forEach(function (marker) { marker.addTo(map.clusterLayer); });
    if ($("full-map-count")) {
      $("full-map-count").textContent = shown.length + (shown.length === 1 ? " incident shown" : " incidents shown");
    }
    if ($("full-map-key") && window.EmeraldMapPins) {
      $("full-map-key").innerHTML = window.EmeraldMapPins.legendHtml(shown);
    }
    if (window.EmeraldIraqLayers) window.EmeraldIraqLayers.sync(map, "full-map-canvas", state.area === "iraq");
    const redraw = function () { fitMap(items); };
    redraw();
    setTimeout(redraw, 80);
    setTimeout(redraw, 280);
  }
  function collectItemsForCategories() {
    const previous = state.category;
    state.category = "";
    const items = collectItems();
    state.category = previous;
    return items;
  }
  function loadPayload() {
    if (window.EmeraldOpsPayload && window.EmeraldOpsPayload.ok) {
      state.payload = window.EmeraldOpsPayload;
      return Promise.resolve(state.payload);
    }
    return fetch(payloadUrl(), { credentials: "same-origin" }).then(function (response) {
      return response.json();
    }).then(function (payload) {
      state.payload = payload;
      return payload;
    });
  }
  function setOpen(open) {
    const overlay = $("full-map-overlay");
    if (!overlay) return;
    state.open = open;
    overlay.classList.toggle("hidden", !open);
    overlay.hidden = !open;
    document.body.classList.toggle("full-map-open", open);
    if (open) {
      loadPayload().then(function () { paint(); }).catch(function () {
        if ($("full-map-count")) $("full-map-count").textContent = "The map could not be loaded.";
      });
      if ($("full-map-close")) $("full-map-close").focus();
      if (overlay.requestFullscreen) {
        overlay.requestFullscreen().catch(function () {});
      }
    } else {
      if (document.fullscreenElement && document.exitFullscreen) document.exitFullscreen().catch(function () {});
      if (state.opener && state.opener.focus) state.opener.focus();
    }
  }
  function openFrom(button) {
    state.opener = button || null;
    const wanted = (button && button.getAttribute("data-full-map-area")) || "";
    if (wanted) state.area = wanted;
    else state.area = currentArea();
    if ($("full-map-country")) $("full-map-country").value = state.area;
    setOpen(true);
  }
  function close() { setOpen(false); }

  function mount() {
    const overlay = $("full-map-overlay");
    if (!overlay || overlay.dataset.ready) return;
    overlay.dataset.ready = "1";
    const country = $("full-map-country");
    if (country) {
      country.innerHTML = AREAS.map(function (row) {
        return '<option value="' + row[0] + '">' + escapeHtml(row[1]) + "</option>";
      }).join("");
      country.addEventListener("change", function () {
        state.area = country.value || "all";
        paint();
      });
    }
    if ($("full-map-category")) {
      $("full-map-category").addEventListener("change", function () {
        state.category = $("full-map-category").value || "";
        paint();
      });
    }
    if ($("full-map-close")) $("full-map-close").addEventListener("click", close);
    if ($("full-map-key-toggle")) {
      $("full-map-key-toggle").addEventListener("click", function () {
        state.keyOpen = !state.keyOpen;
        if ($("full-map-key")) $("full-map-key").classList.toggle("hidden", !state.keyOpen);
        $("full-map-key-toggle").setAttribute("aria-expanded", state.keyOpen ? "true" : "false");
        if (state.map) setTimeout(function () { state.map.invalidateSize(); }, 40);
      });
    }
    if ($("full-map-zoom-in")) $("full-map-zoom-in").addEventListener("click", function () { if (state.map) state.map.zoomIn(); });
    if ($("full-map-zoom-out")) $("full-map-zoom-out").addEventListener("click", function () { if (state.map) state.map.zoomOut(); });
    document.addEventListener("click", function (event) {
      const button = event.target.closest("[data-full-map-open]");
      if (button) openFrom(button);
    });
    document.addEventListener("keydown", function (event) {
      if (event.key === "Escape" && state.open) {
        event.preventDefault();
        close();
      }
    });
    window.addEventListener("resize", function () {
      if (state.open && state.map) {
        state.map.invalidateSize();
        fitMap(collectItems());
      }
    });
    window.addEventListener("orientationchange", function () {
      if (state.open && state.map) setTimeout(function () {
        state.map.invalidateSize();
        fitMap(collectItems());
      }, 180);
    });
  }

  window.EmeraldFullMap = { mount: mount, open: openFrom, close: close, risk: RISK, allBounds: AREA_BOUNDS.all };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", mount);
  else mount();
})();
