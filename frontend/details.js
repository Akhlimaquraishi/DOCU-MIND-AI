"use strict";

document.addEventListener("DOMContentLoaded", async () => {
  const api = window.DocuMind.api;
  const params = new URLSearchParams(location.search);
  const message = document.getElementById("detail-summary-status");
  let documentId = params.get("id") || params.get("document_id");
  let data;

  async function loadDetails() {
    if (!documentId) {
      const documents = await api("/api/documents?page_size=1");
      if (!documents.length) throw new Error("No uploaded documents are available.");
      documentId = documents[0].id;
    }
    data = await api(`/api/documents/${encodeURIComponent(documentId)}/details`);
    document.getElementById("detail-filename").textContent = data.filename;
    document.getElementById("detail-filename").title = data.filename;
    document.getElementById("detail-chat-link").href = `../ai_document_chat/code.html?documentId=${encodeURIComponent(data.id)}`;
    document.getElementById("detail-status").textContent = data.status === "ready" ? (data.index_status === "ready" ? "Processed and indexed" : data.index_status) : data.status;
    document.getElementById("detail-size-pages").textContent = `${Number(data.page_count).toLocaleString()} pages · ${(Number(data.file_size) / 1048576).toFixed(2)} MB`;
    document.getElementById("detail-chunks").textContent = `${Number(data.indexed_chunks || 0).toLocaleString()} chunks`;
    document.getElementById("detail-upload-date").textContent = new Date(data.created_at).toLocaleString();
    document.getElementById("detail-id").textContent = data.id;
    document.getElementById("detail-file-size").textContent = `${Number(data.file_size).toLocaleString()} bytes`;
    document.getElementById("detail-ocr-status").textContent = data.ocr_status || "not_needed";
    document.getElementById("detail-index-status").textContent = data.index_error ? `failed: ${data.index_error}` : data.index_status;
    document.getElementById("detail-download").href = `/api/documents/${encodeURIComponent(data.id)}/download`;
    document.getElementById("detail-preview").textContent = (data.extracted_text || "").slice(0, 6000) || "No selectable text is available.";
    document.getElementById("detail-text-length").textContent = `${Number(data.text_length || 0).toLocaleString()} extracted characters`;
    const summary = data.short_summary?.content;
    if (summary) document.getElementById("detail-summary").textContent = typeof summary === "string" ? summary : JSON.stringify(summary, null, 2);
    const savedKeyPoints = data.insights?.key_points?.content;
    if (savedKeyPoints) renderInsight(savedKeyPoints);
    renderConversations(data.related_conversations || []);
  }

  function renderConversations(items) {
    const container = document.getElementById("detail-related-conversations");
    container.replaceChildren();
    if (!items.length) {
      container.textContent = "No conversations have used this document yet.";
      return;
    }
    items.forEach((item) => {
      const link = document.createElement("a");
      link.href = `../ai_document_chat/code.html?conversation=${encodeURIComponent(item.id)}`;
      link.className = "p-3 rounded bg-surface-container border border-outline-variant hover:border-primary";
      link.textContent = `${item.title} · ${item.message_count} messages`;
      container.append(link);
    });
  }

  function renderInsight(content) {
    const container = document.getElementById("detail-key-points");
    container.replaceChildren();
    const text = typeof content === "string" ? content : JSON.stringify(content, null, 2);
    const block = document.createElement("pre");
    block.className = "font-body text-body-sm text-on-surface-variant whitespace-pre-wrap";
    block.textContent = text;
    container.append(block);
  }

  try { await loadDetails(); }
  catch (error) {
    document.getElementById("detail-filename").textContent = "Document unavailable";
    document.getElementById("detail-preview").textContent = error.message;
    window.DocuMind.showMessage(message, error.message, true);
    return;
  }

  document.getElementById("detail-summary-button").addEventListener("click", async (event) => {
    const button = event.currentTarget;
    button.disabled = true;
    window.DocuMind.showMessage(message, "Generating a source-grounded summary with the local model...");
    try {
      const result = await api(`/api/documents/${encodeURIComponent(documentId)}/insights`, {
        method: "POST", body: JSON.stringify({ kind: "short_summary", refresh: true }),
      });
      const summary = typeof result.content === "string" ? result.content : JSON.stringify(result.content, null, 2);
      document.getElementById("detail-summary").textContent = summary;
      const blob = new Blob([summary], { type: "text/plain;charset=utf-8" });
      const anchor = document.createElement("a");
      anchor.href = URL.createObjectURL(blob);
      anchor.download = `${data.filename.replace(/\.pdf$/i, "")}-summary.txt`;
      anchor.click();
      URL.revokeObjectURL(anchor.href);
      window.DocuMind.showMessage(message, `Summary generated by ${result.model} and downloaded.`);
    } catch (error) { window.DocuMind.showMessage(message, error.message, true); }
    finally { button.disabled = false; }
  });

  document.getElementById("detail-extract-button").addEventListener("click", async (event) => {
    const button = event.currentTarget;
    const kind = document.getElementById("detail-insight-type").value;
    button.disabled = true;
    window.DocuMind.showMessage(message, `Extracting ${kind.replaceAll("_", " ")} from this document with the local model...`);
    try {
      const result = await api(`/api/documents/${encodeURIComponent(documentId)}/insights`, {
        method: "POST", body: JSON.stringify({ kind, refresh: true }),
      });
      renderInsight(result.content);
      window.DocuMind.showMessage(message, `${kind.replaceAll("_", " ")} generated by ${result.model}.`);
    } catch (error) { window.DocuMind.showMessage(message, error.message, true); }
    finally { button.disabled = false; }
  });

  document.getElementById("detail-reindex").addEventListener("click", async (event) => {
    const button = event.currentTarget;
    button.disabled = true;
    try {
      await api(`/api/documents/${encodeURIComponent(documentId)}/reindex`, { method: "POST" });
      window.DocuMind.showMessage(message, "Document queued for OCR and re-indexing.");
      await loadDetails();
    } catch (error) { window.DocuMind.showMessage(message, error.message, true); }
    finally { button.disabled = false; }
  });

  document.getElementById("detail-delete").addEventListener("click", async () => {
    if (!window.confirm(`Delete ${data.filename}? Its original PDF, chunks, embeddings, and index records will be removed.`)) return;
    try {
      await api(`/api/documents/${encodeURIComponent(documentId)}`, { method: "DELETE" });
      location.assign("../document_library/code.html");
    } catch (error) { window.DocuMind.showMessage(message, error.message, true); }
  });
});
