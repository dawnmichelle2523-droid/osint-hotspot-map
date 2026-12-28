const RANGE_BYTES = 3 * 1024 * 1024;
const DIRECT_BYTES = 4 * 1024 * 1024;
const CHUNK_BYTES = 3 * 1024 * 1024;

const state = {
  documents: [],
  regions: [],
  docTypes: [],
};

function escapeHtml(value) {
  return String(value || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function formatBytes(value) {
  const size = Number(value) || 0;
  if (size < 1024) return size + " B";
  if (size < 1024 * 1024) return (size / 1024).toFixed(1) + " KB";
  return (size / (1024 * 1024)).toFixed(1) + " MB";
}

function loginRedirect() {
  location.href = "/portal/login?next=" + encodeURIComponent(location.pathname || "/admin/library");
}

async function api(path, options) {
  const response = await fetch(path, Object.assign({ credentials: "same-origin" }, options || {}));
  if (response.status === 401) {
    loginRedirect();
    throw new Error("Sign in is required.");
  }
  return response;
}

function fillSelect(select, items, valueKey, labelKey, blankLabel) {
  const current = select.value;
  select.innerHTML = "";
  if (blankLabel) {
    const option = document.createElement("option");
    option.value = "";
    option.textContent = blankLabel;
    select.appendChild(option);
  }
  items.forEach((item) => {
    const option = document.createElement("option");
    if (typeof item === "string") {
      option.value = item;
      option.textContent = item;
    } else {
      option.value = item[valueKey];
      option.textContent = item[labelKey];
    }
    select.appendChild(option);
  });
  if ([...select.options].some((option) => option.value === current)) {
    select.value = current;
  }
}

function queryString() {
  const params = new URLSearchParams();
  const q = document.getElementById("filter-q").value.trim();
  const region = document.getElementById("filter-region").value;
  const docType = document.getElementById("filter-type").value;
  const dateFrom = document.getElementById("filter-from").value;
  const dateTo = document.getElementById("filter-to").value;
  if (q) params.set("q", q);
  if (region) params.set("region", region);
  if (docType) params.set("doc_type", docType);
  if (dateFrom) params.set("from", dateFrom);
  if (dateTo) params.set("to", dateTo);
  const encoded = params.toString();
  return encoded ? "?" + encoded : "";
}

function renderDocuments(documents) {
  const list = document.getElementById("document-list");
  const status = document.getElementById("library-status");
  list.innerHTML = "";
  if (!documents.length) {
    status.textContent = "No documents match these filters.";
    list.innerHTML = '<p class="panel library-empty">No private documents are stored yet.</p>';
    return;
  }
  status.textContent = documents.length + (documents.length === 1 ? " document" : " documents") + ", newest first.";
  documents.forEach((item) => {
    const card = document.createElement("article");
    card.className = "library-card";
    const client = item.client ? '<span class="badge">' + escapeHtml(item.client) + "</span>" : "";
    const note = item.note ? '<p class="library-note">' + escapeHtml(item.note) + "</p>" : "";
    card.innerHTML =
      "<h2>" + escapeHtml(item.title) + "</h2>" +
      '<div class="library-meta">' +
        '<span class="badge">' + escapeHtml(item.document_date) + "</span>" +
        '<span class="badge">' + escapeHtml(item.region) + "</span>" +
        '<span class="badge">' + escapeHtml(item.doc_type_label || item.doc_type) + "</span>" +
        client +
        '<span class="badge">' + escapeHtml(item.filename) + "</span>" +
        '<span class="badge">' + escapeHtml(formatBytes(item.size_bytes)) + "</span>" +
      "</div>" +
      note +
      '<div class="library-actions">' +
        (String(item.content_type || "").includes("pdf")
          ? '<a class="btn primary" href="/admin/library/' + encodeURIComponent(item.id) + '">Open</a>'
          : '<button class="btn primary" type="button" data-download="' + escapeHtml(item.id) + '">Open</button>') +
        '<button class="btn" type="button" data-download="' + escapeHtml(item.id) + '">Download</button>' +
        (document.body.classList.contains("is-readonly")
          ? ""
          : '<button class="btn" type="button" data-hide="' + escapeHtml(item.id) + '">' +
            (item.hidden_from_operations ? "Show in operations room" : "Hide from operations room") +
            "</button>") +
      "</div>";
    list.appendChild(card);
  });
}

async function loadDocuments() {
  const status = document.getElementById("library-status");
  status.textContent = "Loading documents…";
  const response = await api("/portal/api/admin/library" + queryString());
  const payload = await response.json();
  if (!response.ok || !payload.ok) {
    status.textContent = payload.message || "The library could not be loaded.";
    return;
  }
  state.documents = payload.documents || [];
  try {
    const flags = await api("/portal/api/admin/operations/library");
    const flagPayload = await flags.json();
    const hidden = {};
    (flagPayload.documents || []).forEach(function (item) { hidden[item.id] = item.hidden; });
    state.documents.forEach(function (item) { item.hidden_from_operations = !!hidden[item.id]; });
  } catch (error) {}
  state.regions = payload.regions || [];
  state.docTypes = payload.doc_types || [];
  fillSelect(document.getElementById("filter-region"), state.regions, "", "", "All regions");
  fillSelect(document.getElementById("filter-type"), state.docTypes, "id", "label", "All types");
  fillSelect(document.getElementById("upload-region"), state.regions);
  fillSelect(document.getElementById("upload-type"), state.docTypes, "id", "label");
  renderDocuments(state.documents);
}

async function fetchDocumentBlob(item) {
  const path = "/api/v1/library/" + encodeURIComponent(item.id) + "/file";
  const sizeBytes = Number(item.size_bytes) || 0;
  const mime = item.content_type || "application/octet-stream";
  if (!sizeBytes || sizeBytes <= RANGE_BYTES) {
    const response = await api(path);
    if (!response.ok) throw new Error("The document could not be opened.");
    const buffer = await response.arrayBuffer();
    return new Blob([buffer], { type: mime });
  }
  const parts = [];
  for (let start = 0; start < sizeBytes; start += RANGE_BYTES) {
    const end = Math.min(sizeBytes - 1, start + RANGE_BYTES - 1);
    const response = await api(path, { headers: { Range: "bytes=" + start + "-" + end } });
    if (!response.ok && response.status !== 206) throw new Error("The document could not be opened.");
    parts.push(await response.arrayBuffer());
  }
  return new Blob(parts, { type: mime });
}

async function downloadDocument(documentId) {
  const item = state.documents.find((entry) => entry.id === documentId);
  if (!item) return;
  const blob = await fetchDocumentBlob(item);
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = item.filename || "document";
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 30000);
}

async function uploadDirect(form, file) {
  const body = new FormData(form);
  body.set("filename", file.name);
  const response = await api("/portal/api/admin/library", { method: "POST", body });
  const payload = await response.json();
  if (!response.ok || !payload.ok) throw new Error(payload.message || "The document could not be stored.");
  return payload;
}

async function uploadChunked(form, file) {
  const metadata = {
    title: form.title.value,
    document_date: form.document_date.value,
    region: form.region.value,
    doc_type: form.doc_type.value,
    client: form.client.value,
    note: form.note.value,
    filename: file.name,
    size_bytes: file.size,
    chunk_count: Math.ceil(file.size / CHUNK_BYTES),
  };
  const start = await api("/portal/api/admin/library/uploads", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(metadata),
  });
  const started = await start.json();
  if (!start.ok || !started.ok) throw new Error(started.message || "The upload could not be started.");
  const chunkBytes = started.chunk_bytes || CHUNK_BYTES;
  for (let index = 0; index < started.chunk_count; index += 1) {
    const chunk = file.slice(index * chunkBytes, Math.min(file.size, (index + 1) * chunkBytes));
    const sent = await api("/portal/api/admin/library/uploads/" + started.upload_id + "/chunks/" + index, {
      method: "PUT",
      headers: { "Content-Type": "application/octet-stream" },
      body: chunk,
    });
    const stored = await sent.json();
    if (!sent.ok || !stored.ok) throw new Error(stored.message || "A file chunk could not be stored.");
  }
  const complete = await api("/portal/api/admin/library/uploads/" + started.upload_id + "/complete", {
    method: "POST",
  });
  const payload = await complete.json();
  if (!complete.ok || !payload.ok) throw new Error(payload.message || "The document could not be stored.");
  return payload;
}

document.getElementById("filter-apply").addEventListener("click", () => {
  loadDocuments().catch((error) => {
    document.getElementById("library-status").textContent = error.message;
  });
});
document.getElementById("filter-clear").addEventListener("click", () => {
  document.getElementById("filter-q").value = "";
  document.getElementById("filter-region").value = "";
  document.getElementById("filter-type").value = "";
  document.getElementById("filter-from").value = "";
  document.getElementById("filter-to").value = "";
  loadDocuments().catch((error) => {
    document.getElementById("library-status").textContent = error.message;
  });
});
document.getElementById("filter-q").addEventListener("keydown", (event) => {
  if (event.key === "Enter") {
    event.preventDefault();
    loadDocuments().catch((error) => {
      document.getElementById("library-status").textContent = error.message;
    });
  }
});
document.getElementById("document-list").addEventListener("click", (event) => {
  const hideId = event.target.getAttribute("data-hide");
  if (hideId) {
    const item = state.documents.find((entry) => entry.id === hideId);
    api("/portal/api/admin/operations/library/" + encodeURIComponent(hideId), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ hidden: !(item && item.hidden_from_operations) }),
    }).then(() => loadDocuments()).catch((error) => {
      document.getElementById("library-status").textContent = error.message;
    });
    return;
  }
  const downloadId = event.target.getAttribute("data-download");
  if (!downloadId) return;
  downloadDocument(downloadId).catch((error) => {
    document.getElementById("library-status").textContent = error.message;
  });
});
document.getElementById("library-upload-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const status = document.getElementById("upload-status");
  const file = document.getElementById("upload-file").files[0];
  if (!file) {
    status.textContent = "Choose a PDF or Word file.";
    return;
  }
  status.textContent = "Storing document…";
  try {
    const payload = file.size > DIRECT_BYTES ? await uploadChunked(form, file) : await uploadDirect(form, file);
    status.textContent = payload.replaced ? "Document replaced." : "Document stored.";
    form.reset();
    await loadDocuments();
    document.getElementById("library-main").scrollIntoView({ behavior: "smooth", block: "start" });
  } catch (error) {
    status.textContent = error.message;
  }
});

fetch("/portal/api/bootstrap", { credentials: "same-origin" })
  .then((response) => response.json())
  .then((payload) => {
    if (payload.user && payload.user.role === "viewer") document.body.classList.add("is-readonly");
  })
  .catch(() => {})
  .then(() => loadDocuments())
  .catch((error) => {
    document.getElementById("library-status").textContent = error.message;
  });
