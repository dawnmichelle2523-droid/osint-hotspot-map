(function (global) {
  const RATINGS = { LOW: 1, MEDIUM: 1, HIGH: 1, EXTREME: 1 };
  const PALETTE = [
    { id: "blue", colour: "#2563EB" },
    { id: "orange", colour: "#EA580C" },
    { id: "violet", colour: "#7C3AED" },
    { id: "cyan", colour: "#06B6D4" },
    { id: "pink", colour: "#DB2777" },
    { id: "indigo", colour: "#4338CA" },
  ];
  const RATING_COLOUR = { LOW: "#00B050", MEDIUM: "#FFC000", HIGH: "#FF0000", EXTREME: "#000000" };
  const KNOWN = {
    "israeli military activity": "blue",
    "armed attack": "pink",
    "attack or clash": "violet",
    "strike": "cyan",
    "killing, crime or arrest": "orange",
    "ied or war remnant": "indigo",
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
    if (!category) return "neutral";
    if (assignedTones[category]) return assignedTones[category];
    const known = KNOWN[category.toLowerCase()];
    if (known) return known;
    let hash = 0;
    for (let i = 0; i < category.length; i += 1) hash = (hash + category.charCodeAt(i) * (i + 1)) % PALETTE.length;
    return PALETTE[hash].id;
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

  const NEUTRAL = "#94A3B8";

  function colourFor(tone) {
    if (!tone || tone === "neutral") return NEUTRAL;
    const found = PALETTE.find(function (item) { return item.id === tone; });
    return found ? found.colour : NEUTRAL;
  }

  function itemColour(item) {
    const rating = ratingOf(item && (item.rating || item.severity));
    if (rating) return RATING_COLOUR[rating];
    return colourFor(toneFor(categoryOf(item)));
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
    const tone = itemRating
      ? "rated " + itemRating
      : (category ? "tone-" + toneFor(category) : (fallback ? "rated " + fallback : "tone-neutral"));
    const label = category || itemRating || fallback || "Security incident";
    return L.divIcon({
      className: "ops-pin verified shape-circle governorate-pin " + tone,
      html: '<span class="pin-mark" title="' + label.replace(/"/g, "") + '"></span>',
      iconSize: [16, 16],
      iconAnchor: [8, 8],
    });
  }

  function icon(item, layer) {
    const rating = ratingOf(item && (item.rating || item.severity));
    const category = categoryOf(item);
    const unverified = layer === "unverified";
    const shape = unverified ? "shape-diamond" : (rating ? "shape-circle" : "shape-square");
    const tone = rating ? "rated " + rating : ("tone-" + toneFor(category));
    const fresh = isNew(item) && !reducedMotion() ? " is-new" : "";
    const label = category || "Type not filed";
    return L.divIcon({
      className: "ops-pin " + (unverified ? "unverified" : "verified") + " " + shape + " " + tone + fresh,
      html: '<span class="pin-mark" title="' + label.replace(/"/g, "") + '"></span>',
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
      html: "<br>" + verifiedLabel + "<br>Incident type: " + category + (rating ? "<br>Risk rating: " + rating : ""),
    };
  }

  function legendHtml(items, options) {
    const round = Boolean(options && options.round);
    const rows = items || [];
    const allRated = rows.length > 0 && rows.every(function (item) {
      return Boolean(ratingOf(item && (item.rating || item.severity)));
    });
    const types = [];
    const seen = {};
    let untyped = false;
    const ratingSeen = {};
    rows.forEach(function (item) {
      const rating = ratingOf(item && (item.rating || item.severity));
      if (rating && !ratingSeen[rating]) ratingSeen[rating] = true;
      if (allRated || rating) return;
      const category = categoryOf(item);
      if (!category) untyped = true;
      else if (!seen[category]) {
        seen[category] = true;
        types.push(category);
      }
    });
    prepare(rows);
    const typeShape = round ? "shape-circle" : "shape-square";
    const typeRows = types.map(function (category) {
      return '<span><i class="key-pin ' + typeShape + " tone-" + toneFor(category) + '"></i>' + category + "</span>";
    });
    if (untyped) typeRows.push('<span><i class="key-pin ' + typeShape + ' tone-neutral"></i>Type not filed</span>');
    const ratingOrder = ["LOW", "MEDIUM", "HIGH", "EXTREME"];
    const ratingRows = ratingOrder.filter(function (rating) { return ratingSeen[rating]; }).map(function (rating) {
      return '<span><i class="key-pin shape-circle rated ' + rating + '"></i>' + rating + "</span>";
    });
    const typeBlock = typeRows.length
      ? '<div><strong>Incident type</strong><div class="legend">' + typeRows.join("") + "</div></div>"
      : "";
    const ratingBlock = ratingRows.length
      ? '<div><strong>Risk rating</strong><div class="legend">' + ratingRows.join("") + "</div></div>"
      : "";
    return '<div class="map-key">' + typeBlock + ratingBlock + "</div>";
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
