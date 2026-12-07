"use strict";

(() => {
  const loginPath = "/login_and_sign_up/code.html";
  const isLoginPage = location.pathname.includes("/login_and_sign_up/");

  async function api(path, options = {}) {
    const response = await fetch(path, {
      credentials: "same-origin",
      ...options,
      headers: { ...(options.body ? { "Content-Type": "application/json" } : {}), ...(options.headers || {}) },
    });
    const contentType = response.headers.get("content-type") || "";
    const payload = contentType.includes("application/json") ? await response.json() : null;
    if (response.status === 401 && !isLoginPage) {
      location.assign(loginPath);
      throw new Error("Your session expired. Sign in again.");
    }
    if (!response.ok) throw new Error(payload?.detail || `Request failed (${response.status}).`);
    return payload;
  }

  function showMessage(element, text, error = false) {
    if (!element) return;
    element.textContent = text || "";
    element.classList.toggle("text-error", Boolean(error));
    element.classList.toggle("text-success", Boolean(text) && !error);
    element.setAttribute("role", error ? "alert" : "status");
  }

  function renderUser(user) {
    if (!user) return;
    document.querySelectorAll("[data-user-name]").forEach((element) => {
      element.textContent = user.full_name || "DocuMind user";
    });
    document.querySelectorAll("[data-user-email]").forEach((element) => {
      element.textContent = user.email || "";
    });
    document.querySelectorAll("[data-user-job]").forEach((element) => {
      element.textContent = user.job_title || user.organization || "Personal workspace";
    });
    document.querySelectorAll("[data-user-profile-line]").forEach((element) => {
      element.textContent = [user.job_title, user.email].filter(Boolean).join(" · ");
    });
    const initials = (user.full_name || "DM").trim().split(/\s+/).slice(0, 2).map((part) => part[0]).join("").toUpperCase();
    document.querySelectorAll('img[alt="Elena Vance"]').forEach((image) => {
      image.alt = user.full_name || "DocuMind user";
      const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="128" height="128"><rect width="128" height="128" rx="64" fill="#273449"/><text x="50%" y="54%" dominant-baseline="middle" text-anchor="middle" fill="#dce2f0" font-family="sans-serif" font-size="46">${initials}</text></svg>`;
      image.src = `data:image/svg+xml,${encodeURIComponent(svg)}`;
    });
    document.querySelectorAll("h2, p, span").forEach((element) => {
      const label = element.textContent.trim();
      if (label === "Elena Vance" || label === "DocuMind user") element.textContent = user.full_name || "DocuMind user";
      if (label === "Enterprise Plan" || label === "Enterprise Admin" || label === "Personal workspace") element.textContent = user.organization || "Personal workspace";
      if (label === "Acme Legal & Risk") element.textContent = user.organization || "Personal workspace";
      if (label === "Head of Legal Operations · elena.vance@acmecorp.com") element.textContent = [user.job_title, user.email].filter(Boolean).join(" · ");
      if (label === "4.8 / 25 GB") {
        element.textContent = "On this device";
        element.closest(".p-3")?.querySelector(".w-full.h-1\\.5")?.remove();
      }
    });
  }

  async function logout() {
    await api("/api/auth/logout", { method: "POST" });
    location.assign(loginPath);
  }

  function setupAuthPage() {
    const status = document.getElementById("auth-status");
    const signupStatus = document.getElementById("signup-status");
    const signin = document.getElementById("signin-form");
    const signup = document.getElementById("signup-form");
    if (!signin || !signup) return;

    signin.addEventListener("submit", async (event) => {
      event.preventDefault();
      const button = signin.querySelector('[type="submit"]');
      button.disabled = true;
      showMessage(status, "Signing in...");
      try {
        await api("/api/auth/login", {
          method: "POST",
          body: JSON.stringify({
            email: signin.querySelector('[name="email"]').value,
            password: signin.querySelector('[name="password"]').value,
            remember_me: signin.querySelector('[name="remember_me"]').checked,
          }),
        });
        location.assign("../main_dashboard/code.html");
      } catch (error) {
        showMessage(status, error.message, true);
        button.disabled = false;
      }
    });

    signup.addEventListener("submit", async (event) => {
      event.preventDefault();
      const button = signup.querySelector('[type="submit"]');
      button.disabled = true;
      showMessage(signupStatus, "Creating your account...");
      try {
        await api("/api/auth/register", {
          method: "POST",
          body: JSON.stringify({
            full_name: signup.querySelector('[name="full_name"]').value,
            email: signup.querySelector('[name="email"]').value,
            organization: signup.querySelector('[name="organization"]').value,
            password: signup.querySelector('[name="password"]').value,
          }),
        });
        location.assign("../main_dashboard/code.html");
      } catch (error) {
        showMessage(signupStatus, error.message, true);
        button.disabled = false;
      }
    });
  }

  async function loadProfilePage() {
    const form = document.getElementById("profile-form");
    if (!form) return;
    const status = document.getElementById("profile-status");
    try {
      const result = await api("/api/auth/me");
      const user = result.user;
      renderUser(user);
      form.elements.full_name.value = user.full_name || "";
      form.elements.job_title.value = user.job_title || "";
      form.elements.email.value = user.email || "";
      const prefs = user.preferences || {};
      const citations = document.getElementById("preference-strict-citations");
      const scroll = document.getElementById("preference-auto-scroll");
      if (citations) citations.checked = prefs.strict_citations !== false;
      if (scroll) scroll.checked = prefs.auto_scroll !== false;
      const preferenceStatus = document.getElementById("preferences-status");
      const savePreferences = async () => {
        try {
          await api("/api/auth/preferences", {
            method: "PUT",
            body: JSON.stringify({
              strict_citations: Boolean(citations?.checked),
              auto_scroll: Boolean(scroll?.checked),
              theme: prefs.theme || "dark",
              language: prefs.language || "en",
            }),
          });
          showMessage(preferenceStatus, "Preferences saved.");
        } catch (error) { showMessage(preferenceStatus, error.message, true); }
      };
      citations?.addEventListener("change", savePreferences);
      scroll?.addEventListener("change", savePreferences);
    } catch (error) { showMessage(status, error.message, true); }

    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      const button = form.querySelector('[type="submit"]');
      button.disabled = true;
      try {
        const result = await api("/api/auth/profile", {
          method: "PUT",
          body: JSON.stringify({
            full_name: form.elements.full_name.value,
            job_title: form.elements.job_title.value,
            email: form.elements.email.value,
          }),
        });
        renderUser(result.user);
        showMessage(status, "Profile changes saved.");
      } catch (error) { showMessage(status, error.message, true); }
      finally { button.disabled = false; }
    });

    const passwordForm = document.getElementById("password-form");
    passwordForm?.addEventListener("submit", async (event) => {
      event.preventDefault();
      const passStatus = document.getElementById("password-status");
      try {
        await api("/api/auth/password", {
          method: "PUT",
          body: JSON.stringify({
            current_password: passwordForm.elements.current_password.value,
            new_password: passwordForm.elements.new_password.value,
          }),
        });
        passwordForm.reset();
        showMessage(passStatus, "Password changed.");
      } catch (error) { showMessage(passStatus, error.message, true); }
    });

    const ollamaStatus = document.getElementById("settings-ollama-status");
    api("/api/ollama/status").then((result) => {
      showMessage(ollamaStatus,
        result.connected && result.model_available && result.embedding_model_available
          ? `Connected · ${result.model} · embeddings ${result.embedding_model}`
          : result.message || `Embedding model ${result.embedding_model} is unavailable`,
        !(result.connected && result.model_available && result.embedding_model_available));
    }).catch((error) => showMessage(ollamaStatus, error.message, true));
  }

  async function requireSignedInPage() {
    if (isLoginPage) return;
    try {
      const result = await api("/api/auth/me");
      renderUser(result.user);
    } catch (error) {
      if (!location.pathname.includes("login_and_sign_up")) return;
    }
  }

  document.addEventListener("DOMContentLoaded", () => {
    setupAuthPage();
    document.querySelectorAll("[data-logout]").forEach((button) => button.addEventListener("click", (event) => {
      event.preventDefault();
      logout().catch((error) => console.error("Sign out failed:", error));
    }));
    document.querySelectorAll('button[aria-label="Notifications"]').forEach((button) => button.remove());
    document.querySelectorAll("button").forEach((button) => {
      if (button.textContent.trim().startsWith("Quick search")) {
        button.addEventListener("click", () => {
          const search = document.querySelector("#document-search");
          if (search) search.focus();
          else {
            const query = window.prompt("Search your PDF library by filename:");
            if (query?.trim()) location.assign(`../document_library/code.html?search=${encodeURIComponent(query.trim())}`);
          }
        });
      }
    });
    if (!isLoginPage) {
      requireSignedInPage();
      loadProfilePage();
    } else {
      api("/api/auth/me").then(() => location.assign("../main_dashboard/code.html")).catch(() => {});
    }
  });

  window.DocuMind = { api, showMessage, renderUser };
})();
