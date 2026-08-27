// Lenny Growth Assistant — vanilla JS frontend.
// Talks to the FastAPI backend; renders chat + a sandboxed Artifact Viewer.
//
// Security note (section 4.3 "Security expectation"): assistant-generated
// HTML is untrusted. It is rendered inside an <iframe sandbox="allow-same-origin">
// with NO `allow-scripts` — the browser will not execute any <script> the
// model produced, no matter what the HTML contains. Markdown artifacts are
// rendered as escaped plain text, never as live HTML, so they can't smuggle
// executable markup either.

const API_BASE = window.LENNY_API_BASE || "http://localhost:8000";

let currentSessionId = null;

const el = (id) => document.getElementById(id);

async function api(path, opts = {}) {
  const resp = await fetch(`${API_BASE}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...opts,
  });
  if (!resp.ok) {
    let detail = resp.statusText;
    try {
      const body = await resp.json();
      detail = body.detail || body.error || detail;
    } catch (_) {}
    const err = new Error(detail);
    err.status = resp.status;
    throw err;
  }
  if (resp.status === 204) return null;
  return resp.json();
}

function escapeHtml(str) {
  const d = document.createElement("div");
  d.innerText = str;
  return d.innerHTML;
}

async function checkHealth() {
  const badge = el("health-badge");
  const providerBadge = el("provider-badge");
  try {
    const h = await api("/health");
    badge.textContent = `Status: ${h.status} · ${h.chunks_indexed} chunks indexed`;
    badge.className = "health-badge " + (h.status === "ok" ? "ok" : "degraded");
    providerBadge.textContent = `Provider: ${h.llm_provider}${h.llm_reachable ? "" : " (unreachable)"}`;
  } catch (e) {
    badge.textContent = "Backend unreachable";
    badge.className = "health-badge degraded";
  }
}

async function loadSessions() {
  const sessions = await api("/sessions");
  const list = el("session-list");
  list.innerHTML = "";
  sessions.forEach((s) => {
    const div = document.createElement("div");
    div.className = "session-item" + (s.id === currentSessionId ? " active" : "");
    div.textContent = s.title || `Session ${s.id.slice(0, 8)}`;
    div.onclick = () => openSession(s.id);
    list.appendChild(div);
  });
}

async function openSession(sessionId) {
  currentSessionId = sessionId;
  const messages = await api(`/sessions/${sessionId}/messages`);
  const box = el("messages");
  box.innerHTML = "";
  messages.forEach(renderMessage);
  loadSessions();
}

async function newSession() {
  const s = await api("/sessions", { method: "POST", body: JSON.stringify({ title: null }) });
  el("messages").innerHTML = "";
  await openSession(s.id);
}

function renderMessage(msg) {
  const box = el("messages");
  const div = document.createElement("div");
  div.className = `msg ${msg.role}`;
  div.textContent = msg.content;

  if (msg.role === "assistant") {
    const meta = document.createElement("div");
    meta.className = "msg-meta";
    meta.textContent = `${msg.skill_used || ""} · ${msg.provider_used || ""}`;
    div.appendChild(meta);

    if (msg.sources && msg.sources.length) {
      const srcWrap = document.createElement("div");
      srcWrap.className = "sources";
      msg.sources.forEach((s) => {
        const chip = document.createElement("span");
        chip.className = "source-chip";
        chip.textContent = `${s.guest}`;
        srcWrap.appendChild(chip);
      });
      div.appendChild(srcWrap);
    }
  }
  box.appendChild(div);
  box.scrollTop = box.scrollHeight;
  return div;
}

function renderArtifactLink(artifactId, container) {
  const link = document.createElement("div");
  link.className = "artifact-link";
  link.textContent = "Open artifact →";
  link.onclick = () => loadArtifact(artifactId);
  container.appendChild(link);
}

async function loadArtifact(artifactId) {
  const art = await api(`/artifacts/${artifactId}`);
  el("artifact-empty").style.display = "none";
  el("artifact-title").textContent = art.title || "Artifact";

  if (art.kind === "html") {
    const frame = el("artifact-frame");
    frame.style.display = "block";
    el("artifact-markdown").style.display = "none";
    // sandboxed, no allow-scripts -> any <script> in the artifact is inert.
    frame.srcdoc = art.content;
  } else {
    el("artifact-frame").style.display = "none";
    const pre = el("artifact-markdown");
    pre.style.display = "block";
    pre.textContent = art.content; // rendered as escaped text, not HTML
  }
  window._currentArtifactContent = art.content;
}

async function copyArtifactContent() {
  const content = window._currentArtifactContent;
  if (!content) return;

  try {
    if (navigator.clipboard && window.isSecureContext) {
      await navigator.clipboard.writeText(content);
    } else {
      const helper = document.createElement("textarea");
      helper.value = content;
      helper.setAttribute("readonly", "");
      helper.style.position = "fixed";
      helper.style.opacity = "0";
      document.body.appendChild(helper);
      helper.select();
      document.execCommand("copy");
      helper.remove();
    }

    const button = el("artifact-copy");
    button.textContent = "Copied";
    window.setTimeout(() => { button.textContent = "Copy"; }, 1200);
  } catch (_) {
    el("artifact-copy").textContent = "Copy failed";
    window.setTimeout(() => { el("artifact-copy").textContent = "Copy"; }, 1200);
  }
}

async function sendMessage() {
  const input = el("input");
  const text = input.value.trim();
  if (!text) return;
  if (!currentSessionId) await newSession();

  renderMessage({ role: "user", content: text });
  input.value = "";

  const skill = el("skill-select").value;
  const sendBtn = el("send-btn");
  sendBtn.disabled = true;
  sendBtn.textContent = "…";

  try {
    const resp = await api("/chat", {
      method: "POST",
      body: JSON.stringify({ session_id: currentSessionId, message: text, skill }),
    });
    const div = renderMessage({
      role: "assistant",
      content: resp.content,
      skill_used: resp.skill_used,
      provider_used: resp.provider_used,
      sources: resp.sources,
    });
    if (resp.artifact_id) {
      renderArtifactLink(resp.artifact_id, div);
      loadArtifact(resp.artifact_id);
    }
  } catch (e) {
    const box = el("messages");
    const div = document.createElement("div");
    div.className = "msg error";
    div.textContent = `⚠ ${e.message}`;
    box.appendChild(div);
    box.scrollTop = box.scrollHeight;
  } finally {
    sendBtn.disabled = false;
    sendBtn.textContent = "Send";
  }
}

el("send-btn").onclick = sendMessage;
el("input").addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey) {
    e.preventDefault();
    sendMessage();
  }
});
el("new-chat-btn").onclick = newSession;
el("artifact-close").onclick = () => {
  el("artifact-frame").style.display = "none";
  el("artifact-markdown").style.display = "none";
  el("artifact-empty").style.display = "block";
  el("artifact-title").textContent = "Artifact Viewer";
};
el("artifact-copy").onclick = copyArtifactContent;
el("artifact-markdown").onclick = copyArtifactContent;

checkHealth();
loadSessions().then(() => {
  // Auto-open the most recent session, or start fresh.
  api("/sessions").then((sessions) => {
    if (sessions.length) openSession(sessions[0].id);
    else newSession();
  });
});
setInterval(checkHealth, 15000);
