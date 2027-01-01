(function () {
  const FILES = {
    admin: "/data/iraq-layers/01-admin-boundaries.geojson",
    fcdo: "/data/iraq-layers/02-fcdo-travel-advice.geojson",
    energy: "/data/iraq-layers/04-oil-energy.geojson",
    disputed: "/data/iraq-layers/05-kurdistan-disputed-territories.geojson",
  };
  const RISK = { LOW: "#00B050", MEDIUM: "#FFC000", HIGH: "#FF0000", EXTREME: "#000000" };
  const state = {
    visible: false,
    open: false,
    layers: { base: true, districts: false, fcdo: false, incidents: true, energy: false, disputed: false },
    data: {},
    maps: {},
  };

  function iraqView(force) {
    if (typeof force === "boolean") return force;
    const body = document.body;
    const iraqSite = !!(body && (body.classList.contains("iraq-site") || body.getAttribute("data-site") === "iraq" || location.pathname === "/iraq" || location.pathname.indexOf("/iraq/") === 0));
    if (iraqSite) return true;
    const hash = (location.hash || "").replace(/^#/, "").split("/")[0];
    const area = new URLSearchParams(location.search).get("area") || hash;
    return area === "iraq";
  }

  function load(name) {
    if (state.data[name]) return Promise.resolve(state.data[name]);
    return fetch(FILES[name], { credentials: "same-origin" }).then(function (response) {
      if (!response.ok) throw new Error("layer");
      return response.json();
    }).then(function (payload) {
      state.data[name] = payload;
      return payload;
    });
  }

  function patternIds(map) {
    if (!map._iraqPatternKey) map._iraqPatternKey = "iraq-hatch-" + String(Object.keys(state.maps).length + 1) + "-" + Math.random().toString(36).slice(2, 7);
    return { all: map._iraqPatternKey + "-all", essential: map._iraqPatternKey + "-essential" };
  }

  function ensurePatterns(map) {
    const svg = map.getPanes().overlayPane.querySelector("svg");
    const ids = patternIds(map);
    if (!svg || svg.querySelector("#" + ids.all)) return ids;
    const defs = document.createElementNS("http://www.w3.org/2000/svg", "defs");
    defs.innerHTML = [
      '<pattern id="' + ids.all + '" patternUnits="userSpaceOnUse" width="8" height="8">',
      '<path d="M-2,2 l4,-4 M0,8 l8,-8 M6,10 l4,-4" stroke="#FF0000" stroke-width="1.6"/>',
      "</pattern>",
      '<pattern id="' + ids.essential + '" patternUnits="userSpaceOnUse" width="8" height="8">',
      '<path d="M-2,2 l4,-4 M0,8 l8,-8 M6,10 l4,-4" stroke="#FFC000" stroke-width="1.6"/>',
      "</pattern>",
    ].join("");
    svg.insertBefore(defs, svg.firstChild);
    return ids;
  }

  function syncPanels() {
    document.querySelectorAll(".iraq-layer-panel input[data-layer]").forEach(function (input) {
      input.checked = !!state.layers[input.getAttribute("data-layer")];
    });
    document.querySelectorAll(".iraq-layer-card").forEach(function (card) {
      card.hidden = !state.open;
    });
    document.querySelectorAll(".iraq-layer-toggle").forEach(function (button) {
      button.setAttribute("aria-expanded", state.open ? "true" : "false");
    });
  }

  function panelFor(mapId) {
    const mapNode = document.getElementById(mapId);
    const frame = mapNode && mapNode.parentElement;
    if (!frame) return null;
    let panel = frame.querySelector(".iraq-layer-panel");
    if (panel) return panel;
    panel = document.createElement("div");
    panel.className = "iraq-layer-panel";
    panel.innerHTML = [
      '<button type="button" class="iraq-layer-toggle" aria-expanded="false">Layers</button>',
      '<div class="iraq-layer-card" hidden>',
      "<h4>Iraq overlays</h4>",
      '<label><input type="checkbox" data-layer="base" checked> Base - governorates</label>',
      '<label><input type="checkbox" data-layer="districts"> Districts - optional</label>',
      '<label><input type="checkbox" data-layer="fcdo"> FCDO travel advice</label>',
      '<label><input type="checkbox" data-layer="incidents" checked> Security incidents</label>',
      '<label><input type="checkbox" data-layer="energy"> Oil and energy</label>',
      '<label><input type="checkbox" data-layer="disputed"> Disputed territories - indicative</label>',
      '<div class="iraq-layer-legend">',
      "<p>Legend</p>",
      '<div><i class="iraq-swatch base"></i>Governorate boundary</div>',
      '<div><i class="iraq-swatch fcdo-all"></i>FCDO - advise against all travel</div>',
      '<div><i class="iraq-swatch fcdo-essential"></i>FCDO - advise against all but essential travel</div>',
      '<div><i class="iraq-swatch energy"></i>Oil field or facility</div>',
      '<div><i class="iraq-swatch disputed"></i>Article 140 - indicative</div>',
      '<div><i class="iraq-swatch risk-low"></i>LOW - #00B050</div>',
      '<div><i class="iraq-swatch risk-medium"></i>MEDIUM - #FFC000</div>',
      '<div><i class="iraq-swatch risk-high"></i>HIGH - #FF0000</div>',
      '<div><i class="iraq-swatch risk-extreme"></i>EXTREME - #000000</div>',
      "</div>",
      '<p class="iraq-layer-attr">OCHA CC BY-IGO. FCDO as of 22 Dec 2026. GEM CC BY 4.0. Kurdistan Region - Duhok, Erbil, Sulaymaniyah, Halabja.</p>',
      "</div>",
    ].join("");
    frame.appendChild(panel);
    const button = panel.querySelector(".iraq-layer-toggle");
    const card = panel.querySelector(".iraq-layer-card");
    button.addEventListener("click", function () {
      state.open = !state.open;
      syncPanels();
    });
    panel.querySelectorAll("input[data-layer]").forEach(function (input) {
      input.addEventListener("change", function () {
        state.layers[input.getAttribute("data-layer")] = input.checked;
        syncPanels();
        Object.keys(state.maps).forEach(function (id) { paint(state.maps[id], id); });
      });
    });
    return panel;
  }

  function setIncidents(map, on) {
    [map.clusterLayer, map.verified, map.live].forEach(function (group) {
      if (!group) return;
      if (on && !map.hasLayer(group)) group.addTo(map);
      if (!on && map.hasLayer(group)) map.removeLayer(group);
    });
  }

  function paint(map, mapId) {
    if (!map || typeof L === "undefined") return;
    const panel = panelFor(mapId);
    if (panel) {
      panel.hidden = !state.visible;
      syncPanels();
    }
    if (!state.visible) {
      ["admin", "districts", "fcdo", "energy", "disputed"].forEach(function (key) {
        if (map["_iraq_" + key]) map.removeLayer(map["_iraq_" + key]);
      });
      setIncidents(map, true);
      return;
    }
    ensurePatterns(map);
    setIncidents(map, state.layers.incidents);
    Promise.all([load("admin"), load("fcdo"), load("energy"), load("disputed")]).then(function () {
      drawAdmin(map);
      drawFcdo(map);
      drawEnergy(map);
      drawDisputed(map);
    }).catch(function () {});
  }

  function replaceGroup(map, key, group) {
    if (map["_iraq_" + key]) map.removeLayer(map["_iraq_" + key]);
    map["_iraq_" + key] = group;
    if (group) group.addTo(map);
  }

  function drawAdmin(map) {
    const data = state.data.admin;
    if (!state.layers.base && !state.layers.districts) {
      replaceGroup(map, "admin", null);
      return;
    }
    const group = L.geoJSON(data, {
      filter: function (feature) {
        const level = feature.properties && feature.properties.admin_level;
        if (level === 1) return state.layers.base;
        return state.layers.districts;
      },
      style: function (feature) {
        const district = feature.properties && feature.properties.admin_level === 2;
        const krg = feature.properties && feature.properties.kurdistan_region;
        return {
          color: krg ? "#7dcea0" : "#f6f3ec",
          weight: district ? 0.8 : 1.4,
          fillColor: krg ? "#0b5a41" : "#12352b",
          fillOpacity: district ? 0.04 : 0.08,
        };
      },
      onEachFeature: function (feature, layer) {
        const props = feature.properties || {};
        const bits = [props.name];
        if (props.governorate) bits.push(props.governorate);
        if (props.kurdistan_region) bits.push("Kurdistan Region");
        layer.bindTooltip(bits.join(" - "), { sticky: true });
      },
    });
    replaceGroup(map, "admin", group);
  }

  function drawFcdo(map) {
    if (!state.layers.fcdo) {
      replaceGroup(map, "fcdo", null);
      return;
    }
    const ids = patternIds(map);
    const group = L.geoJSON(state.data.fcdo, {
      style: function (feature) {
        const all = feature.properties && feature.properties.zone === "all-travel";
        return {
          color: all ? "#FF0000" : "#FFC000",
          weight: 1,
          fillColor: all ? "url(#" + ids.all + ")" : "url(#" + ids.essential + ")",
          fillOpacity: 0.55,
        };
      },
      onEachFeature: function (feature, layer) {
        layer.bindTooltip((feature.properties && feature.properties.name) || "FCDO zone", { sticky: true });
      },
    });
    replaceGroup(map, "fcdo", group);
    setTimeout(function () { ensurePatterns(map); }, 40);
  }

  function drawEnergy(map) {
    if (!state.layers.energy) {
      replaceGroup(map, "energy", null);
      return;
    }
    const group = L.geoJSON(state.data.energy, {
      pointToLayer: function (feature, latlng) {
        return L.circleMarker(latlng, { radius: 6, color: "#f6f3ec", weight: 1, fillColor: "#0b5a41", fillOpacity: 0.95 });
      },
      style: function () {
        return { color: "#7dcea0", weight: 3, opacity: 0.95 };
      },
      onEachFeature: function (feature, layer) {
        const props = feature.properties || {};
        layer.bindTooltip(props.name || "Energy site", { sticky: true, className: "iraq-energy-label" });
      },
    });
    replaceGroup(map, "energy", group);
  }

  function drawDisputed(map) {
    if (!state.layers.disputed) {
      replaceGroup(map, "disputed", null);
      return;
    }
    const group = L.geoJSON(state.data.disputed, {
      style: function () {
        return { color: "#7dcea0", weight: 1.4, dashArray: "5 4", fillColor: "#0b5a41", fillOpacity: 0.16 };
      },
      onEachFeature: function (feature, layer) {
        const props = feature.properties || {};
        layer.bindTooltip((props.name || "Disputed area") + " - indicative", { sticky: true });
      },
    });
    replaceGroup(map, "disputed", group);
  }

  function sync(map, mapId, force) {
    if (!map) return;
    state.maps[mapId] = map;
    state.visible = iraqView(force);
    paint(map, mapId);
  }

  window.EmeraldIraqLayers = { sync: sync, risk: RISK };
})();
