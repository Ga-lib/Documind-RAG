const API_BASE = "";

const statusDot = document.getElementById("statusDot");
const statusText = document.getElementById("statusText");
const uploadBox = document.getElementById("uploadBox");
const fileInput = document.getElementById("fileInput");
const uploadStatus = document.getElementById("uploadStatus");
const docList = document.getElementById("docList");
const docFilter = document.getElementById("docFilter");
const messages = document.getElementById("messages");
const askForm = document.getElementById("askForm");
const questionInput = document.getElementById("questionInput");
const askButton = document.getElementById("askButton");

const SESSION_KEY = "documind_session";
const authStatus = document.getElementById("authStatus");
const authForm = document.getElementById("authForm");
const authEmail = document.getElementById("authEmail");
const authPassword = document.getElementById("authPassword");
const authSubmit = document.getElementById("authSubmit");
const authToggle = document.getElementById("authToggle");
const authSignout = document.getElementById("authSignout");
const SIGNED_OUT_TEXT = "Sign in or create an account to access private documents.";
let currentSession = null;
let authMode = "login";

function setSession(session) {
  currentSession = session;
  try {
    if (session) localStorage.setItem(SESSION_KEY, JSON.stringify(session));
    else localStorage.removeItem(SESSION_KEY);
  } catch {
    // Storage can be blocked. The session then lasts until the page closes.
  }
  authForm.hidden = Boolean(session);
  authSignout.hidden = !session;
  authStatus.textContent = session ? "Signed in: " + session.user.email : SIGNED_OUT_TEXT;
  if (!session) {
    docList.innerHTML = '<li class="text-sm italic text-slate-500">Sign in to see your documents.</li>';
    docFilter.innerHTML = '<option value="">All documents</option>';
  }
}

function setAuthMode(mode) {
  authMode = mode;
  const signup = mode === "signup";
  authSubmit.textContent = signup ? "Create account" : "Sign in";
  authToggle.textContent = signup ? "I already have an account" : "Create account";
  authPassword.autocomplete = signup ? "new-password" : "current-password";
  authStatus.textContent = signup ? "Create an account with your email and a password." : SIGNED_OUT_TEXT;
}

function initAuth() {
  let saved = null;
  try {
    saved = JSON.parse(localStorage.getItem(SESSION_KEY));
  } catch {
    // Blocked or damaged storage means signed out.
  }
  setSession(saved && saved.access_token && saved.user ? saved : null);
  if (currentSession) loadDocuments();
}

authToggle.addEventListener("click", () => setAuthMode(authMode === "login" ? "signup" : "login"));

authForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  authSubmit.disabled = true;
  authStatus.textContent = "Connecting...";
  try {
    const res = await fetch(`${API_BASE}/auth/${authMode}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email: authEmail.value, password: authPassword.value }),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      throw new Error(typeof data.detail === "string" ? data.detail : "Check your email and password, then try again.");
    }
    authPassword.value = "";
    setSession(data);
    await loadDocuments();
  } catch (err) {
    authStatus.textContent = err instanceof TypeError ? "Could not reach the server. Please try again in a minute." : err.message;
  } finally {
    authSubmit.disabled = false;
  }
});

authSignout.addEventListener("click", async () => {
  await apiFetch(`${API_BASE}/auth/logout`, { method: "POST" }).catch(() => {});
  setSession(null);
});

async function apiFetch(url, options = {}) {
  const headers = new Headers(options.headers || {});
  if (currentSession) headers.set("Authorization", "Bearer " + currentSession.access_token);
  const res = await fetch(url, { ...options, headers });
  if (res.status === 401 && currentSession) {
    setSession(null);
    authStatus.textContent = "Your session expired. Please sign in again.";
  }
  return res;
}

async function checkHealth() {
  try {
    const res = await apiFetch(`${API_BASE}/health`);
    if (!res.ok) throw new Error("not ok");
    statusDot.className = "w-2 h-2 rounded-full bg-neon pulse-dot";
    statusText.textContent = "Online";
  } catch {
    statusDot.className = "w-2 h-2 rounded-full bg-red-500";
    statusText.textContent = "Offline";
  }
}

async function loadDocuments() {
  try {
    const res = await apiFetch(`${API_BASE}/documents`);
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.detail || "Could not load documents (HTTP " + res.status + ").");

    docList.innerHTML = "";
    docFilter.innerHTML = '<option value="">All documents</option>';

    if (!data.documents || data.documents.length === 0) {
      docList.innerHTML = '<li class="text-sm italic text-slate-500">No documents yet</li>';
      return;
    }

    data.documents.forEach((doc, i) => {
      const li = document.createElement("li");
      li.className = "group flex items-center justify-between bg-elevated border border-edge rounded-lg px-3 py-2.5 text-sm anim-slideIn";
      li.style.animationDelay = `${i * 0.05}s`;
      const name = document.createElement("span");
      name.className = "min-w-0 truncate";
      name.textContent = doc.filename;
      name.title = doc.filename;
      const remove = document.createElement("button");
      remove.type = "button";
      remove.className = "doc-delete opacity-0 group-hover:opacity-100 transition-opacity duration-150 text-gray-500 hover:text-red-400 text-base px-1";
      remove.textContent = "×";
      remove.setAttribute("aria-label", `Delete ${doc.filename}`);
      remove.addEventListener("click", () => deleteDocument(doc.id));
      li.append(name, remove);
      docList.appendChild(li);

      const option = document.createElement("option");
      option.value = doc.id;
      option.textContent = doc.filename.replace(/\.pdf$/i, "");
      docFilter.appendChild(option);
    });

  } catch (err) {
    console.error("Failed to load documents:", err);
    docList.innerHTML = "";
    const li = document.createElement("li");
    li.className = "text-sm text-red-600";
    li.textContent = err.message || "Could not load documents. Refresh to retry.";
    docList.appendChild(li);
  }
}

async function deleteDocument(documentId) {
  try {
    const res = await apiFetch(`${API_BASE}/documents/${encodeURIComponent(documentId)}`, {
      method: "DELETE",
    });
    if (!res.ok) throw new Error("Delete failed");
    await loadDocuments();
  } catch (err) {
    console.error("Failed to delete document:", err);
  }
}

async function uploadFile(file) {
  if (!currentSession || !currentSession.access_token) {
    uploadStatus.textContent = "Sign in before uploading a document.";
    uploadStatus.className = "mt-2 text-xs min-h-[16px] text-red-600";
    return;
  }

  if (!file.name.toLowerCase().endsWith(".pdf")) {
    uploadStatus.textContent = "Only PDF files are supported.";
    uploadStatus.className = "mt-2 text-xs min-h-[16px] text-red-400";
    return;
  }

  uploadStatus.textContent = `Uploading ${file.name}...`;
  uploadStatus.className = "mt-2 text-xs min-h-[16px] text-gray-400";

  const formData = new FormData();
  formData.append("file", file);

  try {
    const res = await apiFetch(`${API_BASE}/upload`, { method: "POST", body: formData });
    const data = await res.json().catch(() => ({}));

    if (!res.ok) {
      uploadStatus.textContent = data.detail || "Upload failed (HTTP " + res.status + ").";
      uploadStatus.className = "mt-2 text-xs min-h-[16px] text-red-400";
      return;
    }

    uploadStatus.textContent = `Indexed ${data.chunks_created} chunks.`;
    uploadStatus.className = "mt-2 text-xs min-h-[16px] text-neon";
    await loadDocuments();
  } catch (err) {
    uploadStatus.textContent = "Upload failed. Is the server running?";
    uploadStatus.className = "mt-2 text-xs min-h-[16px] text-red-400";
  }
}

uploadBox.addEventListener("click", () => fileInput.click());
fileInput.addEventListener("change", () => {
  if (fileInput.files.length > 0) {
    uploadFile(fileInput.files[0]);
    fileInput.value = "";
  }
});
uploadBox.addEventListener("dragover", (e) => {
  e.preventDefault();
  uploadBox.classList.add("border-blue-500", "bg-blue-500/5", "scale-[1.02]");
});
uploadBox.addEventListener("dragleave", () => {
  uploadBox.classList.remove("border-blue-500", "bg-blue-500/5", "scale-[1.02]");
});
uploadBox.addEventListener("drop", (e) => {
  e.preventDefault();
  uploadBox.classList.remove("border-blue-500", "bg-blue-500/5", "scale-[1.02]");
  if (e.dataTransfer.files.length > 0) uploadFile(e.dataTransfer.files[0]);
});

function clearEmptyState() {
  const empty = messages.querySelector(".empty-state-msg");
  if (empty) empty.remove();
}

function addQuestionBubble(question) {
  clearEmptyState();
  const wrap = document.createElement("div");
  wrap.className = "flex justify-end anim-fadeUp";
  wrap.innerHTML = `
    <div class="max-w-[75%] text-white text-[15px] leading-relaxed px-4 py-3 rounded-2xl rounded-br-md"
         style="background: linear-gradient(135deg, #0052D4, #4364F7);">
      ${escapeHtml(question)}
    </div>
  `;
  messages.appendChild(wrap);
  messages.scrollTop = messages.scrollHeight;
}

function addLoadingBubble() {
  const div = document.createElement("div");
  div.id = "loadingBubble";
  div.className = "max-w-3xl w-full mx-auto flex items-center gap-1 text-gray-400 text-sm anim-fadeUp";
  div.innerHTML = `Generating<span class="blink-cursor ml-1">▍</span>`;
  messages.appendChild(div);
  messages.scrollTop = messages.scrollHeight;
}

function removeLoadingBubble() {
  const el = document.getElementById("loadingBubble");
  if (el) el.remove();
}

function escapeHtml(str) {
  const d = document.createElement("div");
  d.textContent = str;
  return d.innerHTML;
}

function addAnswerBubble(answer, sources) {
  const wrap = document.createElement("div");
  wrap.className = "max-w-3xl w-full mx-auto anim-fadeUp";

  const uid = `acc-${Date.now()}`;

  let accordionRows = "";
  let pillTabs = "";

  if (sources && sources.length > 0) {
    accordionRows = sources
      .map((s, i) => {
        const rowId = `${uid}-row-${i}`;
        return `
          <div class="border-b border-edge last:border-b-0">
            <button
              type="button"
              class="acc-toggle w-full flex items-center justify-between text-left px-3 py-2 text-xs text-gray-400 hover:text-slate-700 transition-colors duration-150"
              data-target="${rowId}"
            >
              <span><b class="text-slate-800">Source ${s.source_number}</b> — ${escapeHtml(s.filename)} (chunk ${s.chunk_index})</span>
              <span class="chevron text-slate-400">&#8250;</span>
            </button>
            <div id="${rowId}" class="accordion-body px-3">
              <p class="text-xs text-slate-600 pb-3 leading-relaxed">${escapeHtml(s.text_snippet)}</p>
            </div>
          </div>
        `;
      })
      .join("");

    pillTabs = sources
      .map(
        (s) =>
          `<span class="text-[11px] bg-elevated2 text-slate-600 border border-edge rounded-full px-3 py-1">chunk ${s.chunk_index}</span>`
      )
      .join("");
  }

  wrap.innerHTML = `
    ${
      sources && sources.length > 0
        ? `<div class="bg-elevated border border-edge rounded-xl mb-3 overflow-hidden">
             <div class="px-3 py-2 text-[11px] uppercase tracking-wider text-slate-500 border-b border-edge">References (${sources.length})</div>
             ${accordionRows}
           </div>`
        : ""
    }
    <div class="bg-elevated border border-edge rounded-xl px-5 py-4 text-[15px] leading-relaxed text-slate-800">
      ${escapeHtml(answer)}
      ${
        pillTabs
          ? `<div class="flex flex-wrap gap-2 mt-4 pt-4 border-t border-edge">${pillTabs}</div>`
          : ""
      }
    </div>
  `;

  messages.appendChild(wrap);

  wrap.querySelectorAll(".acc-toggle").forEach((btn) => {
    btn.addEventListener("click", () => {
      const body = document.getElementById(btn.dataset.target);
      const chevron = btn.querySelector(".chevron");
      body.classList.toggle("open");
      chevron.classList.toggle("open");
    });
  });

  messages.scrollTop = messages.scrollHeight;
}

askForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  if (!currentSession || !currentSession.access_token) {
    addAnswerBubble("Please sign in before asking questions about your documents.", []);
    return;
  }
  const question = questionInput.value.trim();
  if (!question) return;

  addQuestionBubble(question);
  questionInput.value = "";
  askButton.disabled = true;
  addLoadingBubble();

  try {
    const res = await apiFetch(`${API_BASE}/ask`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        question,
        source_document_id: docFilter.value || null,
      }),
    });
    const data = await res.json().catch(() => ({}));

    removeLoadingBubble();

    if (!res.ok) {
      addAnswerBubble(data.detail || "Request failed (HTTP " + res.status + ").", []);
    } else {
      addAnswerBubble(data.answer, data.sources);
    }
  } catch (err) {
    removeLoadingBubble();
    addAnswerBubble("Could not reach the server. Is it running?", []);
  } finally {
    askButton.disabled = false;
  }
});

checkHealth();
initAuth();
setInterval(checkHealth, 15000);