"use strict";

document.addEventListener("DOMContentLoaded", () => {
  const cards = document.getElementById("document-cards");
  const count = document.getElementById("document-count");
  const allFilter = document.getElementById("all-documents-filter");
  const search = document.getElementById("document-search");
  const sort = document.getElementById("document-sort");
  const message = document.getElementById("library-message");
  const pagination = document.getElementById("document-pagination");
  const pageSize = 24;
  let page = 1;
  let status = "";
  let total = 0;
  let timer;
  let requestSequence = 0;

  const initialQuery = new URLSearchParams(location.search).get("search");
  if (initialQuery && search) search.value = initialQuery;

  const messageClass = "col-span-full rounded-md border border-outline-variant bg-surface-container-low p-6 text-center font-body text-body-md text-on-surface-variant";
  function showMessage(text, isError = false) {
    message.hidden = false;
    message.setAttribute("role", isError ? "alert" : "status");
    message.className = messageClass + (isError ? " text-error" : "");
    message.textContent = text;
  }

  function statusText(doc) {
    if (doc.index_status === "failed" || doc.status === "failed") return "Index failed";
    if (doc.ocr_status === "unavailable" || doc.status === "needs_ocr") return "Needs OCR";
    if (doc.index_status === "ready") return "Indexed";
    if (doc.status === "processing" || doc.index_status === "processing") return "Processing";
    if (doc.index_status === "empty") return "No extractable text";
    return "Pending";
  }

  function actionButton(label, className, handler) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = className;
    button.textContent = label;
    button.addEventListener("click", handler);
    return button;
  }

  function makeCard(doc) {
    const article = document.createElement("article");
    article.className = "h-full bg-surface-container-low border border-outline-variant rounded-md p-5 shadow-sm flex flex-col justify-between gap-4 hover:border-primary transition-colors duration-state-change";
    const detailLink = document.createElement("a");
    detailLink.href = `../document_details/code.html?id=${encodeURIComponent(doc.id)}`;
    detailLink.className = "font-title text-title-md text-on-surface truncate hover:text-primary";
    detailLink.textContent = doc.filename;
    detailLink.title = doc.filename;
    const metadata = document.createElement("p");
    metadata.className = "font-body text-body-sm text-outline tabular-nums mt-2";
    metadata.textContent = `${Number(doc.file_size).toLocaleString()} bytes · ${Number(doc.page_count).toLocaleString()} pages · ${Number(doc.text_length).toLocaleString()} text characters`;
    const date = document.createElement("p");
    date.className = "font-body text-body-sm text-on-surface-variant mt-1";
    date.textContent = `Uploaded ${new Date(doc.created_at).toLocaleString()}`;
    const badge = document.createElement("span");
    badge.className = "inline-flex items-center px-2.5 py-1 rounded-sm bg-surface-container-high text-on-surface-variant font-label text-label-sm";
    badge.setAttribute("role", "status");
    badge.textContent = statusText(doc);
    badge.title = doc.index_error || doc.status_message || (doc.ocr_status === "unavailable" ? "Install Tesseract OCR to process scanned pages." : "");
    const top = document.createElement("div");
    top.append(detailLink, metadata, date);
    const footer = document.createElement("footer");
    footer.className = "flex flex-wrap items-center justify-between gap-2 pt-3 border-t border-outline-variant";
    const actions = document.createElement("div");
    actions.className = "flex flex-wrap gap-2";
    const chat = document.createElement("a");
    chat.href = `../ai_document_chat/code.html?documentId=${encodeURIComponent(doc.id)}`;
    chat.className = "px-2.5 py-1 rounded bg-primary-container text-on-primary-container font-label text-label-sm";
    chat.textContent = "Chat";
    const download = document.createElement("a");
    download.href = `/api/documents/${encodeURIComponent(doc.id)}/download`;
    download.className = "px-2.5 py-1 rounded bg-surface-container text-on-surface font-label text-label-sm";
    download.textContent = "Download";
    const reindex = actionButton("Re-index", "px-2.5 py-1 rounded bg-surface-container text-on-surface font-label text-label-sm", async () => {
      reindex.disabled = true;
      try {
        await window.DocuMind.api(`/api/documents/${encodeURIComponent(doc.id)}/reindex`, { method: "POST" });
        showMessage(`${doc.filename} queued for re-indexing.`);
        await loadDocuments();
      } catch (error) { showMessage(error.message, true); }
      finally { reindex.disabled = false; }
    });
    const remove = actionButton("Delete", "px-2.5 py-1 rounded bg-error-container text-on-error-container font-label text-label-sm", async () => {
      if (!window.confirm(`Delete ${doc.filename}? This removes its PDF, extracted text, chunks, embeddings, and index metadata.`)) return;
      remove.disabled = true;
      try {
        await window.DocuMind.api(`/api/documents/${encodeURIComponent(doc.id)}`, { method: "DELETE" });
        showMessage(`${doc.filename} was deleted.`);
        await loadDocuments();
      } catch (error) { showMessage(error.message, true); remove.disabled = false; }
    });
    actions.append(chat, download, reindex, remove);
    footer.append(badge, actions);
    article.append(top, footer);
    return article;
  }

  function renderPagination() {
    pagination.replaceChildren();
    const pageCount = Math.max(1, Math.ceil(total / pageSize));
    if (pageCount <= 1) return;
    const label = document.createElement("span");
    label.className = "font-body text-body-sm text-on-surface-variant";
    label.textContent = `Page ${page} of ${pageCount}`;
    const previous = actionButton("Previous", "px-3 py-1.5 rounded bg-surface-container border border-outline-variant text-on-surface disabled:opacity-50", () => { page--; loadDocuments(); });
    const next = actionButton("Next", "px-3 py-1.5 rounded bg-surface-container border border-outline-variant text-on-surface disabled:opacity-50", () => { page++; loadDocuments(); });
    previous.disabled = page <= 1;
    next.disabled = page >= pageCount;
    pagination.append(previous, label, next);
  }

  async function loadDocuments() {
    const sequence = ++requestSequence;
    count.textContent = "…";
    allFilter.textContent = "All (…)";
    showMessage("Loading documents...");
    cards.querySelectorAll("[data-live-card]").forEach((item) => item.remove());
    clearTimeout(timer);
    const params = new URLSearchParams({
      query: search.value.trim(), status, sort: sort.value, page: String(page), page_size: String(pageSize),
    });
    try {
      const response = await fetch(`/api/documents?${params}`, { credentials: "same-origin" });
      const result = await response.json();
      if (!response.ok) throw new Error(result.detail || "Could not load documents.");
      if (sequence !== requestSequence) return;
      total = Number(response.headers.get("X-Total-Count") || result.length);
      count.textContent = total.toLocaleString();
      allFilter.textContent = `All (${total.toLocaleString()})`;
      result.forEach((doc) => {
        const card = makeCard(doc);
        card.dataset.liveCard = "true";
        cards.append(card);
      });
      if (!result.length) showMessage(search.value || status ? "No documents match these filters." : "No uploaded PDFs yet. Use Upload PDF to add your first document.");
      else message.hidden = true;
      renderPagination();
      if (result.some((doc) => ["processing", "pending"].includes(doc.index_status) || doc.status === "processing")) {
        timer = setTimeout(loadDocuments, 3000);
      }
    } catch (error) {
      if (sequence !== requestSequence) return;
      showMessage(error.message || "Document Library could not be loaded. Check FastAPI and retry.", true);
      const retry = actionButton("Retry", "ml-2 underline underline-offset-2", loadDocuments);
      message.append(" ", retry);
      count.textContent = "—";
      allFilter.textContent = "All (—)";
    }
  }

  let searchTimer;
  search.addEventListener("input", () => { page = 1; clearTimeout(searchTimer); searchTimer = setTimeout(loadDocuments, 250); });
  sort.addEventListener("change", () => { page = 1; loadDocuments(); });
  allFilter.addEventListener("click", () => { status = ""; page = 1; loadDocuments(); });
  document.querySelectorAll("[data-status-filter]").forEach((button) => button.addEventListener("click", () => {
    status = button.dataset.statusFilter;
    page = 1;
    loadDocuments();
  }));
  loadDocuments();
});
