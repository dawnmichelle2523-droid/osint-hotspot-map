(function (global) {
  const RATINGS = { LOW: 1, MEDIUM: 1, HIGH: 1, EXTREME: 1 };
  const PALETTE = [
    { id: "cyan", colour: "#00E5FF" },
    { id: "magenta", colour: "#FF2EC4" },
    { id: "violet", colour: "#A66BFF" },
    { id: "blue", colour: "#2E8BFF" },
    { id: "sand", colour: "#FFB86B" },
    { id: "ivory", colour: "#F5F1E6" },
  ];
  const RATING_COLOUR = { LOW: "#00B050", MEDIUM: "#FFC000", HIGH: "#FF0000", EXTREME: "#000000" };
  const TYPE_LABEL = {
    cyan: "Explosions, IEDs and landmines",
    magenta: "Armed attacks and clashes",
    violet: "Air, drone and missile strikes",
    blue: "Arrests and security operations",
    sand: "Unrest and protest",
    ivory: "Other incidents",
  };

  function ratingOf(value) {
    const key = String(value || "").trim().toUpperCase();
    return RATINGS[key] ? key : "";
  }

  function categoryOf(item) {
    const raw = String((item && (item.kind || item.category)) || "").trim();
    if (!raw || /^incident$/i.test(raw)) return "";
    return raw;
  }

  let assignedTones = {};

  function toneFor(category) {
    const text = String(category || "").toLowerCase();
    if (!text) return "ivory";
    if (/explos|ied|mine|landmine|war remnant|blast/.test(text)) return "cyan";
    if (/air|drone|missile|strike|rocket/.test(text)) return "violet";
    if (/arrest|security operation|raid|detention/.test(text)) return "blue";
    if (/unrest|protest|riot/.test(text)) return "sand";
    if (/attack|clash|shoot|ambush|kidnap|killing|gun/.test(text)) return "magenta";
    return "ivory";
  }

  function precisionOf(item) {
    const raw = String((item && (item.location_precision || item.precision || item.geo_precision)) || "").toLowerCase();
    if (/area/.test(raw)) return "area";
    if (/town|approx/.test(raw)) return "town";
    return "exact";
  }

  function prepare(items) {
    assignedTones = {};
    const used = {};
    (items || []).forEach(function (item) {
      if (ratingOf(item && (item.rating || item.severity))) return;
      const category = categoryOf(item);
      if (!category || assignedTones[category]) return;
      let tone = toneFor(category);
      if (used[tone]) {
        const spare = PALETTE.find(function (entry) { return !used[entry.id]; });
        tone = spare ? spare.id : tone;
      }
      assignedTones[category] = tone;
      used[tone] = true;
    });
  }

  const NEUTRAL = "#F5F1E6";

  function colourFor(tone) {
    const found = PALETTE.find(function (item) { return item.id === tone; });
    return found ? found.colour : NEUTRAL;
  }

  function itemColour(item) {
    return colourFor(toneFor(categoryOf(item)));
  }

  function pinMarkup(item) {
    const tone = toneFor(categoryOf(item));
    const precision = precisionOf(item);
    return '<span class="pin-mark tone-' + tone + " precision-" + precision + '" title="' + (categoryOf(item) || "Security incident").replace(/"/g, "") + '"></span>';
  }

  function isNew(item) {
    const stamp = item && (item.timestamp || item.date);
    if (!stamp) return false;
    const time = new Date(stamp).getTime();
    if (Number.isNaN(time)) return false;
    const age = Date.now() - time;
    return age >= 0 && age <= 12 * 60 * 60 * 1000;
  }

  function reducedMotion() {
    return global.matchMedia && global.matchMedia("(prefers-reduced-motion: reduce)").matches;
  }

  function governorateIcon(item, fallbackRating) {
    const itemRating = ratingOf(item && (item.rating || item.severity));
    const category = categoryOf(item);
    const fallback = ratingOf(fallbackRating);
    const tone = "tone-" + toneFor(category);
    const label = category || itemRating || fallback || "Security incident";
    return L.divIcon({
      className: "ops-pin verified shape-circle governorate-pin " + tone + " precision-" + precisionOf(item),
      html: pinMarkup(item || { kind: label }),
      iconSize: [16, 16],
      iconAnchor: [8, 8],
    });
  }

  function icon(item, layer) {
    const category = categoryOf(item);
    const unverified = layer === "unverified";
    const tone = "tone-" + toneFor(category);
    const precision = precisionOf(item);
    const fresh = isNew(item) && !reducedMotion() ? " is-new" : "";
    const label = category || "Security incident";
    return L.divIcon({
      className: "ops-pin " + (unverified ? "unverified" : "verified") + " shape-circle " + tone + " precision-" + precision + fresh,
      html: pinMarkup(item),
      iconSize: [24, 24],
      iconAnchor: [12, 12],
    });
  }

  function popupBits(item, verifiedLabel) {
    const category = categoryOf(item) || "Type not filed";
    const rating = ratingOf(item && (item.rating || item.severity));
    return {
      category: category,
      rating: rating,
      html: "<br>" + verifiedLabel + "<br>Incident type - " + category + (rating ? "<br>Risk rating - " + rating : ""),
    };
  }

  function legendHtml(items, options) {
    const round = Boolean(options && options.round);
    const rows = items || [];
    const tones = [];
    const seen = {};
    const states = {};
    rows.forEach(function (item) {
      const tone = toneFor(categoryOf(item));
      if (!seen[tone]) {
        seen[tone] = true;
        tones.push(tone);
      }
      states[precisionOf(item)] = true;
    });
    const typeRows = tones.map(function (tone) {
      return '<span><i class="key-pin shape-circle tone-' + tone + '"></i>' + TYPE_LABEL[tone] + "</span>";
    });
    const stateRows = [];
    if (states.exact) stateRows.push('<span><i class="key-pin shape-circle tone-ivory precision-exact"></i>Exact position</span>');
    if (states.town) stateRows.push('<span><i class="key-pin shape-circle tone-ivory precision-town"></i>Town-level</span>');
    if (states.area) stateRows.push('<span><i class="key-pin shape-circle tone-ivory precision-area"></i>Area reference</span>');
    const typeBlock = typeRows.length
      ? '<div><strong>Incident type</strong><div class="legend">' + typeRows.join("") + "</div></div>"
      : "";
    const stateBlock = stateRows.length
      ? '<div><strong>Pin style</strong><div class="legend">' + stateRows.join("") + "</div></div>"
      : "";
    return '<div class="map-key">' + typeBlock + stateBlock + "</div>";
  }

  function clusterIcon(members) {
    const colours = members.map(function (marker) { return marker._pinColour || "#F6F3EC"; });
    const slice = 360 / colours.length;
    const stops = colours.map(function (colour, index) {
      return colour + " " + (index * slice) + "deg " + ((index + 1) * slice) + "deg";
    }).join(", ");
    return L.divIcon({
      className: "ops-cluster",
      html: '<span class="cluster-ring" style="background:conic-gradient(' + stops + ')"><b>' + members.length + "</b></span>",
      iconSize: [32, 32],
      iconAnchor: [16, 16],
    });
  }

  function spread(map, group, members) {
    const centre = members[0].getLatLng();
    const point = map.latLngToLayerPoint(centre);
    members.forEach(function (marker, index) {
      const angle = (Math.PI * 2 * index) / members.length;
      const next = map.layerPointToLatLng([point.x + Math.cos(angle) * 26, point.y + Math.sin(angle) * 26]);
      marker.setLatLng(next);
      group.addLayer(marker);
    });
  }

  function bindCluster(map, group, markers) {
    if (map._pinClusterRedraw) map.off("zoomend", map._pinClusterRedraw);
    function redraw() {
      group.clearLayers();
      const used = {};
      markers.forEach(function (marker, index) {
        if (used[index]) return;
        const members = [marker];
        used[index] = true;
        const origin = map.latLngToLayerPoint(marker.getLatLng());
        markers.forEach(function (other, otherIndex) {
          if (used[otherIndex]) return;
          const point = map.latLngToLayerPoint(other.getLatLng());
          if (origin.distanceTo(point) < 26) {
            members.push(other);
            used[otherIndex] = true;
          }
        });
        if (members.length === 1) {
          group.addLayer(marker);
          return;
        }
        const cluster = L.marker(marker.getLatLng(), { icon: clusterIcon(members), keyboard: true, title: members.length + " incidents" });
        cluster.on("click", function () {
          if (map.getZoom() < 12) map.setView(marker.getLatLng(), Math.min(12, map.getZoom() + 2));
          else {
            group.removeLayer(cluster);
            spread(map, group, members);
          }
        });
        group.addLayer(cluster);
      });
    }
    map._pinClusterRedraw = redraw;
    map.on("zoomend", redraw);
    redraw();
  }

  function watchMarker(marker) {
    marker.on("click", function () {
      const node = marker.getElement();
      document.querySelectorAll(".ops-pin.is-selected").forEach(function (pin) { pin.classList.remove("is-selected"); });
      if (node) node.classList.add("is-selected");
    });
    marker.on("add", function () {
      const node = marker.getElement();
      if (!node) return;
      node.setAttribute("tabindex", "0");
      node.addEventListener("focus", function () { node.classList.add("is-focus"); });
      node.addEventListener("blur", function () { node.classList.remove("is-focus"); });
    });
  }

  global.EmeraldMapPins = {
    ratingOf: ratingOf,
    categoryOf: categoryOf,
    colourFor: colourFor,
    itemColour: itemColour,
    toneFor: toneFor,
    icon: icon,
    governorateIcon: governorateIcon,
    popupBits: popupBits,
    prepare: prepare,
    legendHtml: legendHtml,
    bindCluster: bindCluster,
    watchMarker: watchMarker,
  };
})(window);
