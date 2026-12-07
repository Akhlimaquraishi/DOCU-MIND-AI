"use strict";

document.addEventListener("DOMContentLoaded", async () => {
  const api = window.DocuMind.api;
  const cards = [...document.querySelectorAll('main[aria-label="Document statistics"] article')];
  const uploadRows = document.getElementById("dashboard-recent-uploads");
  const uploadMessage = document.getElementById("dashboard-documents-message");
  const conversations = document.getElementById("dashboard-recent-conversations");

  try {
    const dashboard = await api("/api/dashboard/stats");
    const stats = dashboard.statistics;
    const values = [stats.total_documents, stats.processed_documents, stats.total_conversations, stats.total_pages];
    const captions = [`${stats.failed_documents} documents need attention`, "Successfully indexed documents", "Saved conversations", "Across uploaded PDFs"];
    cards.forEach((card, index) => {
      const value = card.querySelectorAll("p")[0];
      const caption = card.querySelectorAll("p")[1];
      if (value) value.textContent = Number(values[index] || 0).toLocaleString();
      if (caption) caption.textContent = captions[index];
    });
    const total = Number(stats.total_documents || 0);
    const indexed = Math.min(total, Number(stats.processed_documents || 0));
    const needsAttention = Math.min(Math.max(0, total - indexed), Number(stats.failed_documents || 0) + Number(stats.needs_ocr_documents || 0));
    const processing = Math.max(0, total - indexed - needsAttention);
    const parts = [
      ["indexed", indexed], ["processing", processing], ["needs-attention", needsAttention],
    ];
    parts.forEach(([name, amount]) => {
      const bar = document.getElementById(`chart-${name}`);
      const count = document.getElementById(`chart-${name}-count`) || document.getElementById("chart-attention-count");
      if (bar) bar.style.width = `${total ? (amount / total) * 100 : 0}%`;
      if (count) count.textContent = Number(amount).toLocaleString();
    });

    uploadRows.replaceChildren();
    if (!dashboard.recent_uploads.length) {
      uploadMessage.hidden = false;
      uploadMessage.textContent = "No uploaded documents yet. Use Upload PDF to add one.";
    } else {
      uploadMessage.remove();
      dashboard.recent_uploads.forEach((item) => {
        const row = document.createElement("tr");
        row.className = "hover:bg-surface-container transition-colors duration-state-change";
        const nameCell = document.createElement("td");
        nameCell.className = "py-3.5 px-6";
        const wrap = document.createElement("div");
        wrap.className = "flex items-center gap-3";
        const icon = document.createElement("span");
        icon.className = "material-symbols-outlined text-primary text-[20px]";
        icon.setAttribute("aria-hidden", "true");
        icon.textContent = "picture_as_pdf";
        const details = document.createElement("div");
        const title = document.createElement("p");
        title.className = "font-title text-title-sm text-on-surface";
        title.textContent = item.filename;
        const meta = document.createElement("p");
        meta.className = "font-body text-body-sm text-outline tabular-nums";
        meta.textContent = `${Number(item.page_count).toLocaleString()} pages · ${(Number(item.file_size) / 1048576).toFixed(2)} MB`;
        details.append(title, meta);
        wrap.append(icon, details);
        nameCell.append(wrap);
        const type = document.createElement("td");
        type.className = "py-3.5 px-4 font-body text-body-sm text-on-surface-variant";
        type.textContent = "PDF";
        const state = document.createElement("td");
        state.className = "py-3.5 px-4 font-body text-body-sm text-on-surface-variant";
        state.textContent = item.index_status === "ready" ? "Indexed" : item.index_status === "failed" ? "Index failed" : item.status || "Processing";
        state.title = item.index_error || item.status_message || "";
        const date = document.createElement("td");
        date.className = "py-3.5 px-4 font-body text-body-sm text-on-surface-variant tabular-nums";
        date.textContent = new Date(item.created_at).toLocaleString();
        const action = document.createElement("td");
        action.className = "py-3.5 px-6 text-right";
        const link = document.createElement("a");
        link.href = `../document_details/code.html?id=${encodeURIComponent(item.id)}`;
        link.className = "font-label text-label-md text-primary hover:underline";
        link.textContent = "View Details";
        action.append(link);
        row.append(nameCell, type, state, date, action);
        uploadRows.append(row);
      });
    }

    conversations.replaceChildren();
    const conversationItems = dashboard.recent_conversations || [];
    if (!conversationItems.length) {
      const empty = document.createElement("p");
      empty.className = "font-body text-body-sm text-on-surface-variant";
      empty.textContent = "No saved conversations yet.";
      conversations.append(empty);
    } else {
      conversationItems.slice(0, 5).forEach((item) => {
        const row = document.createElement("a");
        row.href = `../ai_document_chat/code.html?conversation=${encodeURIComponent(item.id)}`;
        row.className = "p-4 rounded bg-surface-container border border-outline-variant flex flex-col gap-1.5";
        const title = document.createElement("span");
        title.className = "font-title text-title-sm text-on-surface";
        title.textContent = item.filename || item.event.replaceAll("_", " ");
        const info = document.createElement("p");
        info.className = "font-body text-body-sm text-on-surface-variant";
        info.textContent = `Updated ${new Date(item.updated_at).toLocaleString()}`;
        row.append(title, info);
        conversations.append(row);
      });
    }
    const activityHeading = document.createElement("h3");
    activityHeading.className = "font-title text-title-sm text-on-surface mt-3";
    activityHeading.textContent = "Recent Activity";
    conversations.append(activityHeading);
    (dashboard.activity || []).slice(0, 5).forEach((item) => {
      const row = document.createElement("p");
      row.className = "font-body text-body-sm text-on-surface-variant";
      row.textContent = `${item.filename ? `${item.filename}: ` : ""}${item.details || item.event.replaceAll("_", " ")} · ${new Date(item.created_at).toLocaleString()}`;
      conversations.append(row);
    });
  } catch (error) {
    if (uploadMessage) { uploadMessage.hidden = false; uploadMessage.textContent = error.message; }
    if (conversations) conversations.textContent = "Dashboard activity could not be loaded.";
  }
});
