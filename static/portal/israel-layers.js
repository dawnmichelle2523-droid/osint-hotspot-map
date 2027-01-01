(function () {
  const FILE = "/data/israel-layers/gaza-west-bank.geojson";
  const RISK = { LOW: "#00B050", MEDIUM: "#FFC000", HIGH: "#FF0000", EXTREME: "#000000" };
  const FALLBACK = { Gaza: "EXTREME", "West Bank": "HIGH" };
  const state = { data: null, loading: null, maps: {} };

  function israelRatings() {
    const ops = window.EmeraldIsraelRatings;
    if (typeof ops === "function") return ops() || [];
    return [];
  }

  function ratingFor(place) {
    const key = String(place || "").toLowerCase();
    const rows = israelRatings();
    for (let i = 0; i < rows.length; i += 1) {
      const name = String((rows[i] && rows[i].place) || "").toLowerCase();
      if (!name) continue;
      if (name === key || name.indexOf(key) >= 0 || key.indexOf(name) >= 0) {
        const level = String(rows[i].rating || "").toUpperCase();
        if (RISK[level]) return level;
      }
    }
    return FALLBACK[place] || "";
  }

  function styleFor(place) {
    const level = ratingFor(place);
    if (level === "EXTREME") {
      return { color: "#F5F7F5", weight: 3, fillColor: "#000000", fillOpacity: 0.94 };
    }
    const colour = RISK[level] || "#FF0000";
    return { color: colour, weight: 1.5, fillColor: colour, fillOpacity: 0.42 };
  }

  function load() {
    if (state.data) return Promise.resolve(state.data);
    if (state.loading) return state.loading;
    state.loading = fetch(FILE, { credentials: "same-origin" }).then(function (response) {
      if (!response.ok) throw new Error("israel-layers");
      return response.json();
    }).then(function (payload) {
      state.data = payload;
      return payload;
    }).catch(function () {
      state.loading = null;
      return null;
    });
    return state.loading;
  }

  function clear(map) {
    if (map && map._israelAreas) {
      map.removeLayer(map._israelAreas);
      map._israelAreas = null;
    }
  }

  function draw(map) {
    if (!map || !state.data || typeof L === "undefined") return;
    clear(map);
    const group = L.geoJSON(state.data, {
      style: function (feature) {
        return styleFor((feature.properties && feature.properties.name) || "");
      },
      onEachFeature: function (feature, layer) {
        const name = (feature.properties && feature.properties.name) || "";
        const level = ratingFor(name);
        layer.bindTooltip(name, {
          permanent: true,
          direction: "center",
          className: "israel-area-label" + (level === "EXTREME" ? " extreme" : ""),
          opacity: 1,
        });
      },
    });
    group.addTo(map);
    map._israelAreas = group;
    if (map.attributionControl && !map._israelAttribution) {
      map.attributionControl.addAttribution("Gaza and West Bank geoBoundaries CC BY 4.0");
      map._israelAttribution = true;
    }
  }

  function sync(map, visible) {
    if (!map) return;
    state.maps[map._leaflet_id || "map"] = map;
    if (!visible) {
      clear(map);
      return;
    }
    load().then(function (payload) {
      if (!payload) return;
      draw(map);
    });
  }

  window.EmeraldIsraelLayers = { sync: sync, ratingFor: ratingFor };
})();
