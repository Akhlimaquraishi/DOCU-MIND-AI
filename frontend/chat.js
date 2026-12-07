"use strict";

document.addEventListener("DOMContentLoaded", () => {
  const api = window.DocuMind.api;
  const $ = (selector) => document.querySelector(selector);
  const documents = $("#document-select"), conversations = $("#conversation-select");
  const messages = $("#chat-messages"), preview = $("#pdf-preview"), input = $("#chat-input");
  const status = $("#chat-status"), send = $("#chat-send");
  let selectedIds = [], conversationId = null, modelReady = false, busy = false, activeDocument = null;

  function selectedValues() { return [...documents.selectedOptions].map((option) => option.value).filter(Boolean); }
  function setStatus(text, error = false) {
    status.textContent = text || "";
    status.className = `font-body text-body-sm ${error ? "text-error" : "text-on-surface-variant"}`;
  }
  function updateComposer() {
    const enabled = selectedValues().length > 0 && modelReady && !busy;
    input.disabled = !enabled; send.disabled = !enabled;
  }
  function emptyMessage(text) { messages.replaceChildren(); const p = document.createElement("p"); p.className = "font-body text-body-md text-on-surface-variant"; p.textContent = text; messages.append(p); }
  function renderMessage(item) {
    const block = document.createElement("article");
    block.className = item.role === "user"
      ? "self-end max-w-[85%] px-4 py-3 rounded-md bg-primary-container text-on-primary-container font-body text-body-md whitespace-pre-wrap"
      : "flex flex-col gap-2 text-on-surface";
    const body = document.createElement(item.role === "user" ? "p" : "div");
    body.className = "font-body text-body-md whitespace-pre-wrap"; body.textContent = item.content; block.append(body);
    if (item.role === "assistant") {
      const copy = document.createElement("button"); copy.type = "button";
      copy.className = "self-start px-2 py-1 rounded bg-surface-container border border-outline-variant text-label-sm text-on-surface-variant";
      copy.textContent = "Copy response";
      copy.addEventListener("click", async () => {
        try { await navigator.clipboard.writeText(item.content); copy.textContent = "Copied"; }
        catch { copy.textContent = "Copy unavailable"; }
      });
      block.append(copy);
    }
    (item.citations || []).forEach((citation) => {
      const badge = document.createElement("button"); badge.type = "button";
      badge.className = "mr-2 mt-2 px-2 py-1 rounded bg-surface-container text-primary font-label text-label-sm";
      const citationPage = Number(citation.page_number || citation.page);
      badge.textContent = `${citation.filename ? `${citation.filename} · ` : ""}Page ${citationPage}`;
      badge.addEventListener("click", async () => {
        if (citation.document_id && !selectedValues().includes(citation.document_id)) {
          [...documents.options].forEach((option) => { option.selected = option.value === citation.document_id; });
          await loadPreview(citation.document_id);
        }
        preview.querySelector(`[data-page-number="${citationPage}"]`)?.scrollIntoView({ behavior: "smooth", block: "start" });
      });
      block.append(badge);
    });
    messages.append(block); messages.scrollTop = messages.scrollHeight;
  }
  async function loadPreview(id) {
    if (!id) return;
    try {
      const data = await api(`/api/documents/${encodeURIComponent(id)}/preview`);
      activeDocument = data;
      const title = $("#selected-document-title"); if (title) title.textContent = data.filename;
      preview.replaceChildren();
      (data.pages || []).forEach((page) => {
        const article = document.createElement("article"); article.dataset.pageNumber = page.page_number;
        article.className = "bg-surface-container-low border border-outline-variant rounded-md p-8 shadow-sm flex flex-col gap-5";
        const label = document.createElement("span"); label.className = "font-mono text-mono-sm text-on-surface-variant"; label.textContent = `Page ${page.page_number}`;
        const text = document.createElement("p"); text.className = "font-body text-body-md text-on-surface whitespace-pre-wrap"; text.textContent = page.text || "";
        article.append(label, text); preview.append(article);
      });
      if (!(data.pages || []).length) preview.textContent = "No extracted page text is available.";
    } catch (error) { preview.textContent = error.message; setStatus(error.message, true); }
  }
  async function loadConversation(id) {
    if (!id) { conversationId = null; emptyMessage("Ask a question about the selected documents to begin."); return; }
    try {
      const data = await api(`/api/conversations/${encodeURIComponent(id)}`);
      conversationId = data.id; selectedIds = data.document_ids || [];
      [...documents.options].forEach((option) => { option.selected = selectedIds.includes(option.value); });
      messages.replaceChildren(); (data.messages || []).forEach(renderMessage);
      if (!data.messages?.length) emptyMessage("This conversation has no messages yet.");
      if (selectedIds[0]) await loadPreview(selectedIds[0]);
      updateComposer();
    } catch (error) { setStatus(error.message, true); }
  }
  async function refreshConversations(selectId = null) {
    const list = await api("/api/conversations"); conversations.replaceChildren(new Option("New conversation", ""));
    list.forEach((item) => conversations.add(new Option(item.title, item.id)));
    if (selectId) conversations.value = selectId;
  }
  async function loadDocuments() {
    documents.disabled = true;
    try {
      const list = await api("/api/documents"); documents.replaceChildren();
      list.forEach((item) => documents.add(new Option(item.filename, item.id)));
      documents.disabled = false;
      const params = new URLSearchParams(location.search);
      const conversation = params.get("conversation");
      const requested = params.get("documentId") || params.get("id");
      if (requested && list.some((item) => item.id === requested)) {
        [...documents.options].forEach((option) => { option.selected = option.value === requested; });
      } else if (list.length) documents.options[0].selected = true;
      selectedIds = selectedValues();
      if (selectedIds[0]) await loadPreview(selectedIds[0]);
      await refreshConversations();
      if (conversation) { conversations.value = conversation; await loadConversation(conversation); }
      else emptyMessage(list.length ? "Ask a question about the selected documents to begin." : "Upload a PDF before starting a chat.");
    } catch (error) { documents.replaceChildren(new Option("Documents unavailable", "")); setStatus(error.message, true); }
    updateComposer();
  }
  async function checkModel() {
    try {
      const data = await api("/api/ollama/status");
      modelReady = Boolean(data.connected && data.model_available && data.embedding_model_available);
      const badge = $("#ollama-status"); if (badge) badge.lastElementChild.textContent = modelReady ? `${data.model} + embeddings ready` : data.message || "Ollama unavailable";
      if (!modelReady) setStatus(data.message || `Ensure Ollama and ${data.embedding_model} are available.`, true);
    } catch (error) { modelReady = false; setStatus(error.message, true); }
    updateComposer();
  }
  async function sendMessage(event) {
    event?.preventDefault(); const question = input.value.trim(), ids = selectedValues();
    if (!question || !ids.length || !modelReady || busy) return;
    input.value = ""; busy = true; renderMessage({ role: "user", content: question });
    const loading = document.createElement("p"); loading.className = "font-body text-body-sm text-on-surface-variant"; loading.textContent = "Finding relevant passages and asking the local model…"; messages.append(loading); updateComposer();
    try {
      const result = await api("/api/chat/ask", { method: "POST", body: JSON.stringify({ document_ids: ids, question, conversation_id: conversationId }) });
      conversationId = result.conversation_id; loading.remove(); renderMessage({ role: "assistant", content: result.answer, citations: result.citations || [] });
      setStatus(`Answered with ${result.model} using ${result.retrieved_chunk_count} retrieved passage(s).`);
      await refreshConversations(conversationId);
      if (conversations.selectedOptions[0]) conversations.selectedOptions[0].textContent = (await api(`/api/conversations/${encodeURIComponent(conversationId)}`)).title;
    } catch (error) { loading.remove(); renderMessage({ role: "assistant", content: error.message }); setStatus(error.message, true); }
    finally { busy = false; updateComposer(); }
  }

  documents.addEventListener("change", async () => {
    selectedIds = selectedValues();
    if (conversationId) await api(`/api/conversations/${encodeURIComponent(conversationId)}/documents`, { method: "PUT", body: JSON.stringify({ document_ids: selectedIds }) }).catch((error) => setStatus(error.message, true));
    if (selectedIds[0]) await loadPreview(selectedIds[0]);
    updateComposer();
  });
  conversations.addEventListener("change", () => loadConversation(conversations.value));
  $("#chat-form").addEventListener("submit", sendMessage);
  $("#new-chat-button").addEventListener("click", async () => {
    conversationId = null; conversations.value = ""; emptyMessage("Ask a question about the selected documents to begin."); setStatus(""); updateComposer(); input.focus();
  });
  $("#rename-chat-button").addEventListener("click", async () => {
    if (!conversationId) return setStatus("Select a saved conversation first.", true);
    const title = window.prompt("Conversation name:"); if (!title?.trim()) return;
    try { await api(`/api/conversations/${encodeURIComponent(conversationId)}`, { method: "PATCH", body: JSON.stringify({ title: title.trim() }) }); await refreshConversations(conversationId); }
    catch (error) { setStatus(error.message, true); }
  });
  $("#clear-chat-button").addEventListener("click", async () => {
    if (!conversationId) return emptyMessage("This new conversation has no saved messages.");
    if (!confirm("Clear all messages in this conversation?")) return;
    try { await api(`/api/conversations/${encodeURIComponent(conversationId)}/messages`, { method: "DELETE" }); emptyMessage("Conversation cleared."); }
    catch (error) { setStatus(error.message, true); }
  });
  $("#delete-chat-button").addEventListener("click", async () => {
    if (!conversationId) return setStatus("Select a saved conversation first.", true);
    if (!confirm("Delete this conversation and its saved messages?")) return;
    try { await api(`/api/conversations/${encodeURIComponent(conversationId)}`, { method: "DELETE" }); conversationId = null; await refreshConversations(); emptyMessage("Conversation deleted."); }
    catch (error) { setStatus(error.message, true); }
  });
  window.fillPrompt = (text) => { if (modelReady && selectedValues().length) { input.value = text; input.focus(); } };
  checkModel(); loadDocuments();
});
