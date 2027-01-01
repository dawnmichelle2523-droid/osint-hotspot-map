(function (global) {
  const ASSETS = {
    adm1: "/static/portal/maps/iraq-adm1.geojson",
    adm2: "/static/portal/maps/iraq-adm2.geojson",
    fcdo: "/static/portal/maps/iraq-fcdo-zones.json",
    energy: "/static/portal/maps/iraq-energy.geojson",
    article140: "/static/portal/maps/iraq-article140.geojson",
  };
  const DEFAULTS = {
    base: true,
    districts: false,
    fcdo: true,
    incidents: true,
    energy: false,
    article140: false,
  };
  const state = {
    layers: Object.assign({}, DEFAULTS),
    cache: {},
    loading: null,
    maps: {},
    onChange: null,
  };

  function iraqActive() {
    const body = document.body;
    if (body && (body.classList.contains("iraq-site") || body.getAttribute("data-site") === "iraq")) return true;
    const path = location.pathname || "";
    if (path === "/iraq" || path.indexOf("/iraq/") === 0) return true;
    return false;
  }

  function pinsEnabled() {
    return !!state.layers.incidents;
  }

  function fetchJson(key) {
    if (state.cache[key]) return Promise.resolve(state.cache[key]);
    return fetch(ASSETS[key], { credentials: "same-origin" }).then(function (response) {
      if (!response.ok) throw new Error("Layer unavailable");
      return response.json();
    }).then(function (payload) {
      state.cache[key] = payload;
      return payload;
    });
  }

  function loadNeeded() {
    const jobs = [fetchJson("adm1"), fetchJson("fcdo"), fetchJson("energy"), fetchJson("article140")];
    if (state.layers.districts) jobs.push(fetchJson("adm2"));
    return Promise.all(jobs);
  }

  function mapKey(map) {
    return map && map._container && map._container.id ? map._container.id : "map";
  }

  function panelHost(map) {
    const node = map && map.getContainer && map.getContainer();
    const frame = node ? node.parentElement : null;
    return frame && frame.parentElement ? frame.parentElement : frame;
  }

  function ensurePanel(map, onChange) {
    const host = panelHost(map);
    if (!host) return null;
    let panel = host.querySelector('.iraq-layer-panel[data-map="' + mapKey(map) + '"]');
    if (panel) return panel;
    panel = document.createElement("div");
    panel.className = "iraq-layer-panel";
    panel.setAttribute("data-map", mapKey(map));
    panel.innerHTML =
      '<button class="iraq-layer-toggle" type="button" aria-expanded="true">Map layers</button>' +
      '<div class="iraq-layer-body">' +
      '<ul class="iraq-layer-list">' +
      '<li><label><input type="checkbox" data-layer="base"> Base - Iraq governorates</label>' +
      '<div class="iraq-layer-sub"><label><input type="checkbox" data-layer="districts"> Districts - ADM2</label></div></li>' +
      '<li><label><input type="checkbox" data-layer="fcdo"> FCDO travel advice zones</label></li>' +
      '<li><label><input type="checkbox" data-layer="incidents"> Incident pins</label></li>' +
      '<li><label><input type="checkbox" data-layer="energy"> Oil and energy infrastructure</label></li>' +
      '<li><label><input type="checkbox" data-layer="article140"> Kurdistan disputed territories - indicative</label></li>' +
      "</ul>" +
      '<div class="iraq-layer-legend" id="iraq-layer-legend-' + mapKey(map) + '"></div>' +
      '<p class="iraq-layer-note">Kurdistan Region - Duhok, Erbil, Sulaymaniyah and Halabja. Halabja is shown on the district layer.</p>' +
      "</div>";
    const frame = map.getContainer() && map.getContainer().parentElement;
    if (frame && frame.parentElement === host) host.insertBefore(panel, frame.nextSibling);
    else host.appendChild(panel);
    const toggle = panel.querySelector(".iraq-layer-toggle");
    toggle.addEventListener("click", function () {
      const open = panel.classList.toggle("is-collapsed") === false;
      toggle.setAttribute("aria-expanded", open ? "true" : "false");
    });
    panel.querySelectorAll("input[data-layer]").forEach(function (input) {
      input.checked = !!state.layers[input.dataset.layer];
      input.addEventListener("change", function () {
        state.layers[input.dataset.layer] = !!input.checked;
        if (input.dataset.layer === "districts" && input.checked) state.layers.base = true;
        syncChecks(panel);
        if (typeof onChange === "function") onChange();
        else if (typeof state.onChange === "function") state.onChange();
      });
    });
    return panel;
  }

  function syncChecks(panel) {
    if (!panel) return;
    panel.querySelectorAll("input[data-layer]").forEach(function (input) {
      input.checked = !!state.layers[input.dataset.layer];
    });
  }

  function hidePanels() {
    document.querySelectorAll(".iraq-layer-panel").forEach(function (panel) {
      panel.hidden = true;
    });
  }

  function ensureGroups(map) {
    if (map.iraqOverlays) return map.iraqOverlays;
    map.iraqOverlays = {
      base: L.layerGroup().addTo(map),
      districts: L.layerGroup().addTo(map),
      fcdo: L.layerGroup().addTo(map),
      energy: L.layerGroup().addTo(map),
      article140: L.layerGroup().addTo(map),
    };
    return map.iraqOverlays;
  }

  function clearGroups(map) {
    if (!map || !map.iraqOverlays) return;
    Object.keys(map.iraqOverlays).forEach(function (key) {
      map.iraqOverlays[key].clearLayers();
    });
  }

  function ensurePatterns(map) {
    const svg = map.getPanes().overlayPane.querySelector("svg");
    if (!svg) return;
    const key = mapKey(map);
    if (svg.querySelector("#iraq-hatch-red-" + key)) return;
    const defs = document.createElementNS("http://www.w3.org/2000/svg", "defs");
    defs.innerHTML =
      '<pattern id="iraq-hatch-red-' + key + '" patternUnits="userSpaceOnUse" width="8" height="8" patternTransform="rotate(35)">' +
      '<rect width="8" height="8" fill="#FF0000" fill-opacity="0.18"></rect>' +
      '<path d="M0 0 V8" stroke="#FF0000" stroke-width="2"></path></pattern>' +
      '<pattern id="iraq-hatch-amber-' + key + '" patternUnits="userSpaceOnUse" width="8" height="8" patternTransform="rotate(35)">' +
      '<rect width="8" height="8" fill="#FFC000" fill-opacity="0.18"></rect>' +
      '<path d="M0 0 V8" stroke="#FFC000" stroke-width="2"></path></pattern>';
    svg.insertBefore(defs, svg.firstChild);
  }

  function popup(title, lines) {
    return "<strong>" + title + "</strong>" + (lines || []).filter(Boolean).map(function (line) {
      return "<br>" + line;
    }).join("");
  }

  function drawBase(map, adm1) {
    const group = map.iraqOverlays.base;
    L.geoJSON(adm1, {
      style: function (feat) {
        const kri = feat && feat.properties && feat.properties.kurdistan_region;
        return {
          color: kri ? "#7dd3c0" : "#d5e4dc",
          weight: kri ? 1.6 : 1.1,
          fillColor: kri ? "#0b5a41" : "#1c2422",
          fillOpacity: 0.18,
        };
      },
      onEachFeature: function (feat, layer) {
        const props = feat.properties || {};
        const kri = props.kurdistan_region ? "Kurdistan Region" : "Federal Iraq";
        layer.bindPopup(popup(props.name, [kri, "OCHA COD-AB ADM1"]));
        if (props.name) {
          layer.bindTooltip(props.name, { permanent: false, direction: "center", className: "iraq-map-label", opacity: 0.95 });
        }
      },
    }).addTo(group);
  }

  function drawDistricts(map, adm2) {
    const group = map.iraqOverlays.districts;
    L.geoJSON(adm2, {
      style: function (feat) {
        const halabja = feat && feat.properties && feat.properties.halabja;
        return {
          color: halabja ? "#7dd3c0" : "rgba(213, 228, 220, 0.7)",
          weight: halabja ? 1.4 : 0.7,
          dashArray: "3 3",
          fillOpacity: 0.02,
        };
      },
      onEachFeature: function (feat, layer) {
        const props = feat.properties || {};
        const extra = props.halabja ? "Kurdistan Region - Halabja" : (props.parent_name || "");
        layer.bindPopup(popup(props.name, [extra, "OCHA COD-AB ADM2"]));
      },
    }).addTo(group);
  }

  function drawFcdo(map, fcdo) {
    const group = map.iraqOverlays.fcdo;
    const key = mapKey(map);
    L.geoJSON(fcdo, {
      style: function (feat) {
        const all = feat && feat.properties && feat.properties.level === "all-travel";
        return {
          color: all ? "#FF0000" : "#FFC000",
          weight: 1,
          fillColor: "url(#iraq-hatch-" + (all ? "red" : "amber") + "-" + key + ")",
          fillOpacity: 1,
        };
      },
      onEachFeature: function (feat, layer) {
        const props = feat.properties || {};
        layer.bindPopup(popup(props.name, [
          "Source - FCDO Iraq travel advice",
          "As of - " + (fcdo.as_of || ""),
          "Advice updated - " + (fcdo.advice_updated || ""),
        ]));
      },
    }).addTo(group);
    ensurePatterns(map);
  }

  function energyIcon() {
    return L.divIcon({
      className: "iraq-energy-marker",
      html: "<span></span>",
      iconSize: [12, 12],
      iconAnchor: [6, 6],
    });
  }

  function drawEnergy(map, energy) {
    const group = map.iraqOverlays.energy;
    L.geoJSON(energy, {
      style: function () {
        return { color: "#7dd3c0", weight: 2.4, opacity: 0.95 };
      },
      pointToLayer: function (feat, latlng) {
        return L.marker(latlng, { icon: energyIcon(), title: (feat.properties || {}).name, keyboard: true });
      },
      onEachFeature: function (feat, layer) {
        const props = feat.properties || {};
        layer.bindPopup(popup(props.name, [props.kind, "OpenStreetMap - ODbL"]));
      },
    }).addTo(group);
  }

  function drawArticle(map, article) {
    const group = map.iraqOverlays.article140;
    L.geoJSON(article, {
      style: function () {
        return {
          color: "#e6c36a",
          weight: 2,
          dashArray: "6 4",
          fillColor: "#e6c36a",
          fillOpacity: 0.16,
        };
      },
      onEachFeature: function (feat, layer) {
        const props = feat.properties || {};
        layer.bindPopup(popup(props.name, ["Article 140 disputed territory - indicative", "Not a legal delimitation"]));
        layer.bindTooltip((props.name || "") + " - indicative", { className: "iraq-map-label", opacity: 0.95 });
      },
    }).addTo(group);
  }

  function paintLegend(map, fcdo) {
    const node = document.getElementById("iraq-layer-legend-" + mapKey(map));
    if (!node) return;
    const rows = [];
    if (state.layers.base) rows.push('<div class="iraq-legend-row"><i class="iraq-swatch base"></i>Governorates</div>');
    if (state.layers.districts) rows.push('<div class="iraq-legend-row"><i class="iraq-swatch district"></i>Districts</div>');
    if (state.layers.fcdo) {
      rows.push('<div class="iraq-legend-row"><i class="iraq-swatch fcdo-all"></i>FCDO - Advise against all travel</div>');
      rows.push('<div class="iraq-legend-row"><i class="iraq-swatch fcdo-essential"></i>FCDO - Advise against all but essential travel</div>');
    }
    if (state.layers.incidents) rows.push('<div class="iraq-legend-row"><i class="iraq-swatch incident"></i>Security incident pins</div>');
    if (state.layers.energy) {
      rows.push('<div class="iraq-legend-row"><i class="iraq-swatch energy"></i>Oilfields and facilities</div>');
      rows.push('<div class="iraq-legend-row"><i class="iraq-swatch pipeline"></i>Kirkuk-Ceyhan pipeline</div>');
    }
    if (state.layers.article140) rows.push('<div class="iraq-legend-row"><i class="iraq-swatch article"></i>Article 140 - indicative</div>');
    const source = fcdo
      ? '<p>FCDO source - <a href="' + fcdo.source_url + '" target="_blank" rel="noopener noreferrer">GOV.UK Iraq travel advice</a>. As of ' + (fcdo.as_of || "") + ". Advice updated " + (fcdo.advice_updated || "") + ".</p>"
      : "";
    node.innerHTML = "<h4>Legend</h4>" + rows.join("") + source +
      "<p>Boundaries - OCHA COD-AB, CC BY-IGO. Energy - OpenStreetMap, ODbL.</p>";
  }

  function applyAttribution(map) {
    if (!map.attributionControl || map._iraqAttrib) return;
    map.attributionControl.addAttribution("Iraq boundaries © OCHA COD-AB, CC BY-IGO");
    map.attributionControl.addAttribution("Energy © OpenStreetMap contributors, ODbL");
    map._iraqAttrib = true;
  }

  function draw(map) {
    const groups = ensureGroups(map);
    clearGroups(map);
    if (state.layers.base && state.cache.adm1) drawBase(map, state.cache.adm1);
    if (state.layers.districts && state.cache.adm2) drawDistricts(map, state.cache.adm2);
    if (state.layers.article140 && state.cache.article140) drawArticle(map, state.cache.article140);
    if (state.layers.fcdo && state.cache.fcdo) drawFcdo(map, state.cache.fcdo);
    if (state.layers.energy && state.cache.energy) drawEnergy(map, state.cache.energy);
    paintLegend(map, state.cache.fcdo);
    applyAttribution(map);
    setTimeout(function () {
      ensurePatterns(map);
      if (state.layers.fcdo) {
        const key = mapKey(map);
        map.iraqOverlays.fcdo.eachLayer(function (layer) {
          if (!layer.setStyle || !layer.feature) return;
          const all = layer.feature.properties && layer.feature.properties.level === "all-travel";
          layer.setStyle({ fillColor: "url(#iraq-hatch-" + (all ? "red" : "amber") + "-" + key + ")", fillOpacity: 1 });
        });
      }
    }, 40);
  }

  function setPinsVisible(map, visible) {
    if (!map) return;
    const layers = [map.clusterLayer, map.verified, map.live];
    layers.forEach(function (layer) {
      if (!layer) return;
      if (visible) {
        if (!map.hasLayer(layer)) map.addLayer(layer);
      } else if (map.hasLayer(layer)) {
        map.removeLayer(layer);
      }
    });
  }

  function sync(map, options) {
    options = options || {};
    if (!map || typeof L === "undefined") return;
    const active = !!options.active;
    const panel = ensurePanel(map, options.onChange);
    if (panel) panel.hidden = !active;
    if (!active) {
      clearGroups(map);
      setPinsVisible(map, true);
      return;
    }
    state.onChange = options.onChange || state.onChange;
    state.maps[mapKey(map)] = map;
    setPinsVisible(map, state.layers.incidents);
    const seq = (map._iraqSeq || 0) + 1;
    map._iraqSeq = seq;
    loadNeeded().then(function () {
      if (map._iraqSeq !== seq) return;
      draw(map);
      setPinsVisible(map, state.layers.incidents);
    }).catch(function () {
      if (panel) {
        const note = panel.querySelector(".iraq-layer-note");
        if (note) note.textContent = "Iraq overlay layers could not be loaded.";
      }
    });
  }

  global.EmeraldIraqLayers = {
    iraqActive: iraqActive,
    pinsEnabled: pinsEnabled,
    sync: sync,
    hidePanels: hidePanels,
    layers: state.layers,
  };
})(window);
