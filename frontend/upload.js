"use strict";

document.addEventListener("DOMContentLoaded", () => {
  const picker = document.getElementById("pdf-file-input");
  const dropZone = document.getElementById("upload-drop-zone");
  const feedback = document.getElementById("upload-feedback");
  const queue = document.getElementById("upload-queue");
  const queueCount = document.getElementById("upload-queue-count");
  let refreshTimer;

  async function loadQueue() {
    clearTimeout(refreshTimer);
    try {
      const documents = await window.DocuMind.api("/api/documents?page_size=50");
      queue.replaceChildren();
      queueCount.textContent = `${documents.length} shown`;
      if (!documents.length) {
        queue.textContent = "No uploaded PDFs yet.";
      } else {
        documents.forEach((item) => {
          const card = document.createElement("article");
          card.className = "p-4 rounded bg-surface-container border border-outline-variant flex flex-wrap items-center justify-between gap-3";
          const description = document.createElement("div");
          description.className = "min-w-0";
          const name = document.createElement("p");
          name.className = "font-title text-title-sm text-on-surface truncate";
          name.textContent = item.filename;
          const details = document.createElement("p");
          details.className = "font-body text-body-sm text-on-surface-variant tabular-nums";
          details.textContent = `${Number(item.page_count).toLocaleString()} pages · ${Number(item.text_length).toLocaleString()} extracted characters · ${item.ocr_status || "OCR not checked"}`;
          const status = document.createElement("p");
          status.className = "font-body text-body-sm text-on-surface-variant";
          status.textContent = item.index_status === "ready" ? "Indexed" : item.index_status === "failed" ? `Index failed: ${item.index_error || "see details"}` : item.status === "needs_ocr" ? "Needs OCR" : "Processing";
          status.title = item.status_message || item.index_error || "";
          description.append(name, details, status);
          const actions = document.createElement("div");
          actions.className = "flex gap-2 shrink-0";
          const chat = document.createElement("a");
          chat.href = `../ai_document_chat/code.html?documentId=${encodeURIComponent(item.id)}`;
          chat.className = "px-3 py-1.5 rounded bg-primary-container text-on-primary-container font-label text-label-md";
          chat.textContent = "Open Chat";
          const detail = document.createElement("a");
          detail.href = `../document_details/code.html?id=${encodeURIComponent(item.id)}`;
          detail.className = "px-3 py-1.5 rounded bg-surface-container-high text-on-surface border border-outline-variant font-label text-label-md";
          detail.textContent = "Details";
          actions.append(chat, detail);
          card.append(description, actions);
          queue.append(card);
        });
      }
      if (documents.some((item) => item.index_status === "processing" || item.status === "processing")) {
        refreshTimer = setTimeout(loadQueue, 2500);
      }
    } catch (error) {
      queue.textContent = error.message;
      queue.setAttribute("role", "alert");
    }
  }

  async function uploadFiles(files) {
    if (!files.length) return;
    feedback.textContent = `Uploading ${files.length} PDF${files.length === 1 ? "" : "s"}...`;
    feedback.className = "font-body text-body-sm text-on-surface-variant";
    let succeeded = 0;
    const errors = [];
    for (const file of files) {
      if (!file.name.toLowerCase().endsWith(".pdf")) {
        errors.push(`${file.name}: select a PDF file.`);
        continue;
      }
      const form = new FormData();
      form.append("file", file);
      try {
        const response = await fetch("/api/documents", { method: "POST", body: form, credentials: "same-origin" });
        const result = await response.json();
        if (!response.ok) throw new Error(result.detail || "Upload failed.");
        succeeded += 1;
      } catch (error) { errors.push(`${file.name}: ${error.message}`); }
    }
    if (errors.length) window.DocuMind.showMessage(feedback, `${succeeded} uploaded. ${errors.join(" ")}`, true);
    else window.DocuMind.showMessage(feedback, `${succeeded} PDF${succeeded === 1 ? "" : "s"} uploaded. Background extraction and indexing have started.`);
    picker.value = "";
    await loadQueue();
  }

  picker.addEventListener("change", () => uploadFiles(Array.from(picker.files || [])));
  dropZone.addEventListener("dragover", (event) => { event.preventDefault(); dropZone.classList.add("border-primary"); });
  dropZone.addEventListener("dragleave", () => dropZone.classList.remove("border-primary"));
  dropZone.addEventListener("drop", (event) => {
    event.preventDefault();
    dropZone.classList.remove("border-primary");
    uploadFiles(Array.from(event.dataTransfer.files || []));
  });
  loadQueue();
});
