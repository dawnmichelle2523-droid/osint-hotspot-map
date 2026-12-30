(function (global) {
  const state = { signature: "", paused: false, offset: 0, frame: 0, last: 0, half: 0 };

  function reducedMotion() {
    return global.matchMedia && global.matchMedia("(prefers-reduced-motion: reduce)").matches;
  }

  function escapeHtml(value) {
    return String(value || "").replace(/[&<>"']/g, function (char) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[char];
    });
  }

  function shortDate(value) {
    if (value == null || typeof value === "object") return "";
    const text = String(value).trim();
    if (!text || text === "[object Object]") return "";
    const iso = /^(\d{4})-(\d{2})-(\d{2})/.exec(text);
    const months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
    if (iso) {
      const month = months[Number(iso[2]) - 1];
      return month ? String(Number(iso[3])) + " " + month : "";
    }
    const named = /\b(\d{1,2})\s+(Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\b/i.exec(text);
    if (!named) return "";
    const key = named[2].slice(0, 3).toLowerCase();
    const index = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"].indexOf(key);
    return index >= 0 ? String(Number(named[1])) + " " + months[index] : "";
  }

  function itemHtml(item, index) {
    const rating = String(item.rating || "").toUpperCase();
    const dot = /^(LOW|MEDIUM|HIGH|EXTREME)$/.test(rating)
      ? '<i class="band-dot ' + rating + '" aria-hidden="true"></i>'
      : "";
    const tag = item.tag === "Live" ? "Live" : "Desk";
    const dateText = shortDate(item.date);
    const date = dateText ? '<span class="band-date">' + escapeHtml(dateText) + "</span>" : "";
    return '<button type="button" class="band-item" data-band-index="' + index + '">' +
      '<span class="band-tag">' + tag + "</span>" +
      (item.country ? '<span class="band-country">' + escapeHtml(item.country) + "</span>" : "") +
      dot +
      '<span class="band-title">' + escapeHtml(item.title) + "</span>" +
      date +
      '<span class="band-sep" aria-hidden="true"></span>' +
      "</button>";
  }

  function stop() {
    if (state.frame) cancelAnimationFrame(state.frame);
    state.frame = 0;
    state.last = 0;
  }

  function tick(now) {
    const track = state.track;
    if (!track || state.paused || reducedMotion()) {
      state.frame = 0;
      return;
    }
    if (!state.last) state.last = now;
    const delta = Math.min(48, now - state.last);
    state.last = now;
    state.offset += (70 * delta) / 1000;
    if (state.half > 0 && state.offset >= state.half) state.offset -= state.half;
    track.style.transform = "translateX(" + (-state.offset) + "px)";
    state.frame = requestAnimationFrame(tick);
  }

  function start() {
    if (reducedMotion() || state.paused || state.frame) return;
    state.last = 0;
    state.frame = requestAnimationFrame(tick);
  }

  function bind(root) {
    if (root.dataset.bandBound) return;
    root.dataset.bandBound = "1";
    const pause = function () { root.classList.add("is-paused"); state.paused = true; };
    const resume = function () {
      if (root.classList.contains("is-held")) return;
      root.classList.remove("is-paused");
      state.paused = false;
      start();
    };
    root.addEventListener("mouseenter", pause);
    root.addEventListener("mouseleave", resume);
    root.addEventListener("focusin", pause);
    root.addEventListener("focusout", function (event) {
      if (!root.contains(event.relatedTarget)) resume();
    });
    root.addEventListener("touchstart", pause, { passive: true });
    root.addEventListener("touchend", resume);
    const button = root.querySelector("[data-band-toggle]");
    if (button) {
      button.addEventListener("click", function () {
        const held = root.classList.toggle("is-held");
        button.setAttribute("aria-pressed", held ? "true" : "false");
        button.textContent = held ? "Play" : "Pause";
        if (held) pause();
        else {
          root.classList.remove("is-paused");
          state.paused = false;
          start();
        }
      });
    }
  }

  function render(root, items, onOpen) {
    if (!root) return;
    const rows = (items || []).filter(function (item) { return item && item.title; });
    root.hidden = !rows.length;
    root.classList.toggle("hidden", !rows.length);
    if (!rows.length) {
      stop();
      state.signature = "";
      return;
    }
    bind(root);
    const signature = rows.map(function (item) {
      return [item.tag, item.country, item.title, item.date, item.source_url].join("|");
    }).join("||");
    const track = root.querySelector("[data-band-track]");
    state.track = track;
    state.items = rows;
    state.onOpen = onOpen;
    if (signature === state.signature && track.childNodes.length) {
      if (!root.classList.contains("is-held")) start();
      return;
    }
    state.signature = signature;
    const html = rows.map(itemHtml).join("");
    const still = reducedMotion();
    root.classList.toggle("is-static", still);
    track.innerHTML = still ? html : html + html;
    track.style.transform = "translateX(0)";
    state.offset = 0;
    track.querySelectorAll("[data-band-index]").forEach(function (button) {
      button.addEventListener("click", function () {
        const item = rows[Number(button.dataset.bandIndex)];
        if (item && onOpen) onOpen(item);
      });
    });
    state.half = still ? 0 : track.scrollWidth / 2;
    if (!root.classList.contains("is-held")) {
      state.paused = false;
      start();
    }
  }

  global.EmeraldHeadlineBand = { render: render, shortDate: shortDate };
})(window);
