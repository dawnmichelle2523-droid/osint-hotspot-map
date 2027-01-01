(function () {
  const RATINGS = ["LOW", "MEDIUM", "HIGH", "EXTREME"];
  const COLOUR = { LOW: "#00B050", MEDIUM: "#FFC000", HIGH: "#FF0000", EXTREME: "#000000" };
  const FLAGS = {
    syria: "sy", dez: "sy", iraq: "iq", sudan: "sd", mali: "ml", saudi: "sa", cuba: "cu",
    lebanon: "lb", uganda: "ug", kenya: "ke", ethiopia: "et", cameroon: "cm", cotedivoire: "ci",
    senegal: "sn", madagascar: "mg", egypt: "eg", nigeria: "ng", benin: "bj", rwanda: "rw",
  };

  function esc(value) {
    return String(value || "").replace(/[&<>"']/g, function (ch) {
      return ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[ch];
    });
  }

  function movementLevel(text) {
    const value = String(text || "").toLowerCase();
    if (!value.trim()) return "";
    if (value.indexOf("essential") >= 0) return "Essential movement only";
    if (value.indexOf("normal movement") >= 0) return "Normal movement";
    if (value.indexOf("controlled") >= 0 || value.indexOf("go with controls") >= 0) return "Controlled movement";
    return "";
  }

  function bars(rating) {
    const index = RATINGS.indexOf(rating);
    return '<span class="brief-bars' + (rating === "EXTREME" ? " extreme" : "") + '" aria-hidden="true">' +
      RATINGS.map(function (_level, position) {
        const on = index >= 0 && position <= index;
        return '<i class="' + (on ? "on" : "") + '" style="--bar:' + (on ? COLOUR[rating] : "transparent") + '"></i>';
      }).join("") + "</span>";
  }

  function flagImg(areaId) {
    const code = FLAGS[areaId];
    if (!code) return "";
    return '<img class="country-flag-inline" src="/static/portal/flags/' + code + '.webp" alt="">';
  }

  function triggerState(status) {
    const value = String(status || "").toLowerCase();
    if (/met|seen|active|triggered/.test(value) && !/not/.test(value)) return "met";
    if (/watch/.test(value)) return "watch";
    return "not seen";
  }

  function changedLine(data) {
    const history = (data && data.rating_history) || [];
    const moved = history.filter(function (item) { return item && item.previous && item.rating && item.previous !== item.rating; });
    if (!moved.length) return "All ratings steady";
    return moved.slice(0, 3).map(function (item) {
      const up = RATINGS.indexOf(item.rating) > RATINGS.indexOf(item.previous);
      return '<span class="change-line"><span class="change-arrow ' + (up ? "up" : "down") + '">' + (up ? "↑" : "↓") + "</span>" +
        esc(item.previous) + " to " + esc(item.rating) + "</span>";
    }).join("");
  }

  function bottomLine(data) {
    const judgements = (data && data.judgements) || [];
    if (judgements.length) return judgements[0];
    return (data && (data.emerald_view || data.rating_note || data.outlook)) || "";
  }

  function ensureNodes() {
    const screen = document.getElementById("country-screen") || document.getElementById("ops-country-grid") || document.querySelector(".ops-shell");
    if (!screen) return null;
    let cover = document.getElementById("brief-cover");
    if (!cover) {
      cover = document.createElement("section");
      cover.id = "brief-cover";
      cover.className = "brief-cover";
      cover.setAttribute("aria-label", "Country cover");
      const mast = document.getElementById("country-masthead") || document.getElementById("ops-country-masthead");
      if (mast && mast.parentNode) mast.parentNode.insertBefore(cover, mast.nextSibling);
      else screen.insertBefore(cover, screen.firstChild);
    }
    let decide = document.getElementById("decide-now");
    if (!decide) {
      decide = document.createElement("section");
      decide.id = "decide-now";
      decide.className = "decide-now";
      decide.setAttribute("aria-label", "Decide now");
      cover.parentNode.insertBefore(decide, cover.nextSibling);
    }
    return { cover: cover, decide: decide };
  }

  function markMaps() {
    document.querySelectorAll(".mapframe, .governorate-map").forEach(function (frame) {
      if (frame.querySelector(".map-north")) return;
      const north = document.createElement("span");
      north.className = "map-north";
      north.textContent = "N";
      north.setAttribute("aria-hidden", "true");
      frame.appendChild(north);
    });
  }

  function render(options) {
    const opts = options || {};
    const areaId = opts.areaId || "";
    const home = !areaId || areaId === "all";
    const standalone = document.body && /(?:syria|iraq|ksa|middle-east|sudan|kenya)-site/.test(document.body.className);
    document.body.classList.toggle("country-brief", !home || standalone);
    const nodes = ensureNodes();
    if (!nodes) return;
    nodes.cover.hidden = home && !standalone;
    nodes.decide.hidden = home && !standalone;
    if (home && !standalone) return;
    const data = opts.data || {};
    const rating = String(opts.rating || data.rating || "").toUpperCase();
    const name = opts.name || data.name || "Country";
    const movement = String(data.movement || "").trim();
    const level = movementLevel(movement);
    const headlines = (data.headlines || []).slice(0, 3);
    const flag = FLAGS[areaId] ? '<img src="/static/portal/flags/' + FLAGS[areaId] + '.webp" alt="">' : "";
    const heldMap = document.getElementById("section-map") || document.getElementById("ops-map-card") || (document.getElementById("ops-map") && document.getElementById("ops-map").closest(".mapcard, .card"));
    nodes.cover.innerHTML =
      '<div class="brief-cover-copy">' +
        '<div class="brief-cover-id">' + flag + "<div><h2>" + esc(name) + "</h2></div></div>" +
        '<div class="brief-rating-row">' + bars(rating) +
          (rating ? '<span class="brief-rating-pill ' + esc(rating) + '">' + esc(rating) + "</span>" : '<span class="brief-steady">' + (areaId === "me" ? "No regional rating" : "Not rated") + "</span>") +
        "</div>" +
        '<p class="brief-steady">' + changedLine(data) + "</p>" +
        (level ? '<span class="movement-pill">' + esc(level) + "</span>" : "") +
        '<ol class="brief-headlines">' + headlines.map(function (item, index) {
          return "<li><span class=\"letter-pin\">" + String.fromCharCode(65 + index) + "</span><div><strong>" + esc(item.title || item) + "</strong></div></li>";
        }).join("") + "</ol>" +
      "</div>" +
      '<div class="brief-cover-map" id="brief-cover-map"></div>';
    const mapCard = heldMap;
    const mapSlot = document.getElementById("brief-cover-map");
    if (mapCard && mapSlot && mapCard.parentNode !== mapSlot) mapSlot.appendChild(mapCard);
    window.setTimeout(function () { window.dispatchEvent(new Event("resize")); }, 60);
    const triggers = data.triggers || [];
    nodes.decide.innerHTML =
      '<article class="card decide-bottom"><div class="kicker">Bottom line</div><p>' + esc(bottomLine(data) || "No bottom line has been filed for this country.") + "</p></article>" +
      '<article class="card decide-changed"><div class="kicker">What changed since yesterday</div><p>' + changedLine(data) + "</p></article>" +
      (movement
        ? '<article class="card decide-move"><div class="kicker">Movement advice</div>' +
          (level ? '<p><span class="movement-pill">' + esc(level) + "</span></p>" : "") +
          "<p>" + esc(movement) + "</p></article>"
        : "") +
      (triggers.length
        ? '<div class="card trigger-strip"><div class="kicker">Trigger strip</div>' + triggers.map(function (item) {
            return '<span class="trigger-chip">' + esc(item.trigger || item.place) + " <b>" + esc(triggerState(item.status)) + "</b></span>";
          }).join("") + "</div>"
        : "");
    markMaps();
  }

  window.EmeraldCountryBrief = { render: render, movementLevel: movementLevel };
})();
