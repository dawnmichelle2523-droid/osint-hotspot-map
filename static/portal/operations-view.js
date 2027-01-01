import * as pdfjsLib from "/static/portal/pdfjs/pdf.min.mjs";
import { renderPdfPages } from "/static/portal/pdf-viewer.js";

pdfjsLib.GlobalWorkerOptions.workerSrc = "/static/portal/pdfjs/pdf.worker.min.mjs";

const RANGE_BYTES = 3 * 1024 * 1024;

function documentIdFromPath() {
  const parts = location.pathname.split("/").filter(Boolean);
  return parts[parts.length - 1] || "";
}

function standaloneApiRoot() {
  if (location.pathname.indexOf("/middle-east") === 0) return "/middle-east/api/library/";
  if (location.pathname.indexOf("/syria") === 0) return "/syria/api/library/";
  if (location.pathname.indexOf("/ksa") === 0) return "/ksa/api/library/";
  return "/portal/api/operations/library/";
}

function standaloneHomePath() {
  if (location.pathname.indexOf("/middle-east") === 0) return "/middle-east";
  if (location.pathname.indexOf("/syria") === 0) return "/syria";
  if (location.pathname.indexOf("/ksa") === 0) return "/ksa";
  return "/operations";
}

async function api(path, options) {
  const response = await fetch(path, Object.assign({ credentials: "same-origin" }, options || {}));
  if (response.status === 401) {
    location.href = "/portal/login?next=" + encodeURIComponent(location.pathname || standaloneHomePath());
    throw new Error("Sign in is required.");
  }
  return response;
}

async function fetchDocumentBytes(documentId, sizeBytes) {
  const path = standaloneApiRoot() + encodeURIComponent(documentId) + "/file";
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
  parts.forEach(function (part) {
    bytes.set(part, offset);
    offset += part.length;
  });
  return bytes;
}

async function renderPdf(bytes) {
  await renderPdfPages(pdfjsLib, bytes);
}

function applyViewerBackLink() {
  const from = new URLSearchParams(location.search).get("from") || "";
  const back = document.getElementById("viewer-back");
  if (!back || !/^(dez|syria\/[a-z0-9-]+|ksa\/[a-z0-9-]+)$/.test(from)) return;
  if (location.pathname.indexOf("/syria") === 0) {
    back.href = from.indexOf("syria/") === 0 ? "/syria/" + from.split("/")[1] : "/syria";
    return;
  }
  if (location.pathname.indexOf("/middle-east") === 0) {
    back.href = "/middle-east";
    return;
  }
  if (location.pathname.indexOf("/ksa") === 0) {
    back.href = from.indexOf("ksa/") === 0 ? "/ksa/" + from.split("/")[1] : "/ksa";
    return;
  }
  back.href = "/operations#" + from;
}

async function boot() {
  applyViewerBackLink();
  const documentId = documentIdFromPath();
  const status = document.getElementById("viewer-status");
  try {
    const detail = await api(standaloneApiRoot() + encodeURIComponent(documentId));
    const payload = await detail.json();
    const item = payload.document;
    if (!detail.ok || !item) throw new Error("That report is not available in the operations room.");
    document.getElementById("viewer-title").textContent = item.title;
    document.getElementById("viewer-kicker").textContent = [item.region, item.doc_type_label || item.doc_type, item.document_date].filter(Boolean).join(" · ");
    document.getElementById("viewer-meta").textContent = item.client ? "Prepared for " + item.client : "General issue";
    document.getElementById("viewer-download").href = item.download_path;
    if (!String(item.content_type || "").includes("pdf")) {
      status.textContent = "This file can be downloaded. In-app viewing is available for PDF reports.";
      return;
    }
    const bytes = await fetchDocumentBytes(documentId, Number(item.size_bytes) || 0);
    await renderPdf(bytes);
  } catch (error) {
    status.textContent = error.message || "The document could not be opened.";
  }
}

boot();
