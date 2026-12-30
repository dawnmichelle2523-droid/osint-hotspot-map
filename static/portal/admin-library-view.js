import * as pdfjsLib from "/static/portal/pdfjs/pdf.min.mjs";

pdfjsLib.GlobalWorkerOptions.workerSrc = "/static/portal/pdfjs/pdf.worker.min.mjs";

const RANGE_BYTES = 3 * 1024 * 1024;

function loginRedirect() {
  location.href = "/portal/login?next=" + encodeURIComponent(location.pathname || "/admin/library");
}

function documentIdFromPath() {
  const parts = location.pathname.split("/").filter(Boolean);
  return parts[parts.length - 1] || "";
}

async function api(path, options) {
  const response = await fetch(path, Object.assign({ credentials: "same-origin" }, options || {}));
  if (response.status === 401) {
    loginRedirect();
    throw new Error("Sign in is required.");
  }
  return response;
}

async function fetchDocumentBytes(documentId, sizeBytes) {
  const path = "/api/v1/library/" + encodeURIComponent(documentId) + "/file";
  if (!sizeBytes || sizeBytes <= RANGE_BYTES) {
    const response = await api(path);
    if (!response.ok) throw new Error("The document could not be opened.");
    return new Uint8Array(await response.arrayBuffer());
  }
  const parts = [];
  let total = 0;
  for (let start = 0; start < sizeBytes; start += RANGE_BYTES) {
    const end = Math.min(sizeBytes - 1, start + RANGE_BYTES - 1);
    const response = await api(path, { headers: { Range: "bytes=" + start + "-" + end } });
    if (!response.ok && response.status !== 206) throw new Error("The document could not be opened.");
    const chunk = new Uint8Array(await response.arrayBuffer());
    parts.push(chunk);
    total += chunk.length;
  }
  const bytes = new Uint8Array(total);
  let offset = 0;
  parts.forEach((part) => {
    bytes.set(part, offset);
    offset += part.length;
  });
  return bytes;
}

async function renderPdf(bytes) {
  const pages = document.getElementById("viewer-pages");
  const status = document.getElementById("viewer-status");
  const loadingTask = pdfjsLib.getDocument({ data: bytes });
  const pdf = await loadingTask.promise;
  pages.innerHTML = "";
  for (let pageNumber = 1; pageNumber <= pdf.numPages; pageNumber += 1) {
    const page = await pdf.getPage(pageNumber);
    const viewport = page.getViewport({ scale: 1.25 });
    const canvas = document.createElement("canvas");
    canvas.className = "library-viewer-page";
    canvas.width = viewport.width;
    canvas.height = viewport.height;
    canvas.setAttribute("aria-label", "Page " + pageNumber);
    pages.appendChild(canvas);
    await page.render({ canvasContext: canvas.getContext("2d"), viewport }).promise;
  }
  status.textContent = pdf.numPages + (pdf.numPages === 1 ? " page" : " pages");
}

function applyViewerBackLink() {
  const from = new URLSearchParams(location.search).get("from") || "";
  const back = document.getElementById("viewer-back");
  if (!back || !/^(dez|syria\/[a-z0-9-]+)$/.test(from)) return;
  back.href = "/admin/ops#" + from;
  back.textContent = "Back to governorate";
}

async function openViewer() {
  applyViewerBackLink();
  const documentId = documentIdFromPath();
  const status = document.getElementById("viewer-status");
  const response = await api("/portal/api/admin/library/" + encodeURIComponent(documentId));
  const payload = await response.json();
  if (!response.ok || !payload.ok || !payload.document) {
    status.textContent = payload.message || "The document could not be opened.";
    return;
  }
  const item = payload.document;
  document.getElementById("viewer-title").textContent = item.title || "Document";
  document.getElementById("viewer-meta").textContent = [item.document_date, item.region, item.doc_type_label || item.doc_type]
    .filter(Boolean)
    .join(" · ");
  const download = document.getElementById("viewer-download");
  download.href = "/api/v1/library/" + encodeURIComponent(item.id) + "/file?download=1";
  download.setAttribute("download", item.filename || "document");
  if (!String(item.content_type || "").includes("pdf")) {
    status.textContent = "This file is not a PDF. Use Download to save it.";
    return;
  }
  status.textContent = "Opening document…";
  const bytes = await fetchDocumentBytes(item.id, Number(item.size_bytes) || 0);
  await renderPdf(bytes);
}

openViewer().catch((error) => {
  document.getElementById("viewer-status").textContent = error.message;
});
