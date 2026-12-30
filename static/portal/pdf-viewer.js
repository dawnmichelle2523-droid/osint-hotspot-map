const MAX_PIXELS = 12000000;
const MAX_EDGE = 4096;
const ZOOM_STEP = 0.25;
const ZOOM_MIN = 0.5;
const ZOOM_MAX = 3;

function pixelRatio() {
  return Math.min(Math.max(window.devicePixelRatio || 1, 1), 3);
}

function outputScale(cssWidth, cssHeight) {
  let scale = pixelRatio();
  while (scale > 1 && (cssWidth * scale > MAX_EDGE || cssHeight * scale > MAX_EDGE || cssWidth * scale * cssHeight * scale > MAX_PIXELS)) {
    scale -= 0.25;
  }
  return Math.max(1, scale);
}

function fitWidth(container) {
  const width = container.clientWidth || container.parentElement.clientWidth || 320;
  return Math.max(240, Math.min(width, 920));
}

export async function renderPdfPages(pdfjsLib, bytes) {
  const container = document.getElementById("viewer-pages");
  const status = document.getElementById("viewer-status");
  const pdf = await pdfjsLib.getDocument({ data: bytes }).promise;
  container.innerHTML = "";
  container.classList.add("pdf-viewer-pages");

  let toolbar = document.getElementById("viewer-zoom");
  if (!toolbar) {
    toolbar = document.createElement("div");
    toolbar.id = "viewer-zoom";
    toolbar.className = "pdf-zoom";
    toolbar.innerHTML = '<button type="button" class="btn" data-zoom="out">Zoom out</button>' +
      '<button type="button" class="btn" data-zoom="fit">Fit width</button>' +
      '<button type="button" class="btn" data-zoom="in">Zoom in</button>';
    container.parentElement.insertBefore(toolbar, container);
  }

  const first = await pdf.getPage(1);
  const base = first.getViewport({ scale: 1 });
  const state = {
    pdf: pdf,
    zoom: 1,
    slots: [],
    rendering: {},
    width: fitWidth(container),
    ratio: base.height / base.width,
  };

  for (let pageNumber = 1; pageNumber <= pdf.numPages; pageNumber += 1) {
    const slot = document.createElement("div");
    slot.className = "pdf-page-slot";
    slot.dataset.page = String(pageNumber);
    slot.style.width = state.width + "px";
    slot.style.height = Math.round(state.width * state.ratio) + "px";
    container.appendChild(slot);
    state.slots.push(slot);
  }

  function pageCssWidth() {
    return Math.round(state.width * state.zoom);
  }

  function releaseSlot(slot) {
    const canvas = slot.querySelector("canvas");
    if (!canvas) return;
    canvas.width = 0;
    canvas.height = 0;
    canvas.remove();
    slot.dataset.rendered = "";
  }

  async function renderSlot(slot) {
    const pageNumber = Number(slot.dataset.page);
    const cssWidth = pageCssWidth();
    const cssHeight = Math.round(cssWidth * state.ratio);
    slot.style.width = cssWidth + "px";
    slot.style.height = cssHeight + "px";
    const key = cssWidth + "x" + pixelRatio();
    if (slot.dataset.rendered === key && slot.querySelector("canvas")) return;
    if (state.rendering[pageNumber]) return state.rendering[pageNumber];
    state.rendering[pageNumber] = (async function () {
      const page = pageNumber === 1 ? first : await pdf.getPage(pageNumber);
      const unscaled = page.getViewport({ scale: 1 });
      const cssScale = cssWidth / unscaled.width;
      const cssViewport = page.getViewport({ scale: cssScale });
      slot.style.height = Math.round(cssViewport.height) + "px";
      const scale = outputScale(cssViewport.width, cssViewport.height);
      const viewport = page.getViewport({ scale: cssScale * scale });
      const canvas = document.createElement("canvas");
      canvas.className = "pdf-page-canvas";
      canvas.width = Math.floor(viewport.width);
      canvas.height = Math.floor(viewport.height);
      canvas.style.width = Math.round(cssViewport.width) + "px";
      canvas.style.height = Math.round(cssViewport.height) + "px";
      canvas.setAttribute("aria-label", "Page " + pageNumber);
      const context = canvas.getContext("2d", { alpha: false });
      await page.render({ canvasContext: context, viewport: viewport }).promise;
      if (slot.dataset.want !== "1") {
        canvas.width = 0;
        canvas.height = 0;
        return;
      }
      releaseSlot(slot);
      slot.appendChild(canvas);
      slot.dataset.rendered = key;
    })().finally(function () {
      delete state.rendering[pageNumber];
    });
    return state.rendering[pageNumber];
  }

  function visibleSlots() {
    const margin = window.innerHeight * 1.5;
    return state.slots.filter(function (slot) {
      const box = slot.getBoundingClientRect();
      return box.bottom > -margin && box.top < window.innerHeight + margin;
    });
  }

  async function syncVisible() {
    const keep = new Set(visibleSlots());
    state.slots.forEach(function (slot) {
      if (keep.has(slot)) slot.dataset.want = "1";
      else {
        slot.dataset.want = "";
        releaseSlot(slot);
      }
    });
    const ordered = Array.from(keep).sort(function (a, b) {
      return Number(a.dataset.page) - Number(b.dataset.page);
    });
    for (let i = 0; i < ordered.length; i += 1) await renderSlot(ordered[i]);
  }

  function setZoom(next) {
    state.zoom = Math.min(ZOOM_MAX, Math.max(ZOOM_MIN, Math.round(next * 100) / 100));
    state.slots.forEach(function (slot) {
      slot.dataset.rendered = "";
      releaseSlot(slot);
    });
    syncVisible();
  }

  toolbar.onclick = function (event) {
    const button = event.target.closest("[data-zoom]");
    if (!button) return;
    if (button.dataset.zoom === "in") setZoom(state.zoom + ZOOM_STEP);
    else if (button.dataset.zoom === "out") setZoom(state.zoom - ZOOM_STEP);
    else setZoom(1);
  };

  let resizeTimer = 0;
  function onViewportChange() {
    clearTimeout(resizeTimer);
    resizeTimer = setTimeout(function () {
      state.width = fitWidth(container);
      state.slots.forEach(function (slot) { slot.dataset.rendered = ""; });
      syncVisible();
    }, 120);
  }
  window.addEventListener("resize", onViewportChange);
  window.addEventListener("orientationchange", onViewportChange);

  let pinch = null;
  container.addEventListener("touchstart", function (event) {
    if (event.touches.length !== 2) return;
    const dx = event.touches[0].clientX - event.touches[1].clientX;
    const dy = event.touches[0].clientY - event.touches[1].clientY;
    pinch = { distance: Math.hypot(dx, dy), zoom: state.zoom };
  }, { passive: true });
  container.addEventListener("touchmove", function (event) {
    if (!pinch || event.touches.length !== 2) return;
    event.preventDefault();
    const dx = event.touches[0].clientX - event.touches[1].clientX;
    const dy = event.touches[0].clientY - event.touches[1].clientY;
    const next = pinch.zoom * (Math.hypot(dx, dy) / (pinch.distance || 1));
    container.style.transform = "scale(" + (next / state.zoom) + ")";
    container.style.transformOrigin = "top center";
  }, { passive: false });
  container.addEventListener("touchend", function () {
    if (!pinch) return;
    const match = /scale\(([0-9.]+)\)/.exec(container.style.transform || "");
    const factor = match ? Number(match[1]) : 1;
    container.style.transform = "";
    const start = pinch.zoom;
    pinch = null;
    if (Math.abs(factor - 1) > 0.02) setZoom(start * factor);
  });

  const observer = new IntersectionObserver(function () { syncVisible(); }, { rootMargin: "600px 0px" });
  state.slots.forEach(function (slot) { observer.observe(slot); });

  state.slots[0].dataset.want = "1";
  await renderSlot(state.slots[0]);
  status.textContent = pdf.numPages + (pdf.numPages === 1 ? " page" : " pages");
  syncVisible();
}
