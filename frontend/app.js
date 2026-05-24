const API = (() => {
  const base = (window.__CLIPBOARD_API__ || "").trim().replace(/\/$/, "");
  return base ? `${base}/api` : "/api";
})();

const $ = (sel) => document.querySelector(sel);

const dropzone = $("#dropzone");
const fileInput = $("#file-input");
const textInput = $("#text-input");
const btnUpload = $("#btn-upload");
const result = $("#result");
const clipCode = $("#clip-code");
const clipUrl = $("#clip-url");
const resultMeta = $("#result-meta");
const shareCountdown = $("#share-countdown");
const shareTimerLabel = $("#share-timer-label");
const shareModeBadge = $("#share-mode-badge");
const fetchCode = $("#fetch-code");
const btnFetch = $("#btn-fetch");
const fetchStatus = $("#fetch-status");
const fetchPreview = $("#fetch-preview");
const fetchTimerWrap = $("#fetch-timer-wrap");
const fetchCountdown = $("#fetch-countdown");
const fetchTimerLabel = $("#fetch-timer-label");
const fetchModeBadge = $("#fetch-mode-badge");
const toast = $("#toast");

let pendingFile = null;
let sharePollTimer = null;
let shareCountdownTimer = null;
let fetchCountdownTimer = null;
let activeShareCode = null;

function showToast(msg) {
  toast.textContent = msg;
  toast.classList.remove("hidden");
  clearTimeout(showToast._t);
  showToast._t = setTimeout(() => toast.classList.add("hidden"), 2200);
}

function formatBytes(n) {
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
  return `${(n / (1024 * 1024)).toFixed(1)} MB`;
}

function formatCountdown(seconds) {
  const s = Math.max(0, Math.floor(seconds));
  const m = Math.floor(s / 60);
  const r = s % 60;
  return `${m}:${String(r).padStart(2, "0")}`;
}

function getSelectedMode() {
  const checked = document.querySelector('input[name="clip-mode"]:checked');
  return checked?.value === "single" ? "single" : "multi";
}

function stopShareTimers() {
  clearInterval(sharePollTimer);
  clearInterval(shareCountdownTimer);
  sharePollTimer = null;
  shareCountdownTimer = null;
}

function stopFetchTimer() {
  clearInterval(fetchCountdownTimer);
  fetchCountdownTimer = null;
}

function setCountdownEl(el, seconds, { expiredText = "Expired" } = {}) {
  const s = Math.max(0, Math.floor(seconds));
  el.textContent = s > 0 ? formatCountdown(s) : expiredText;
  el.classList.toggle("urgent", s > 0 && s <= 60);
  el.classList.toggle("expired", s <= 0);
}

function startCountdown(el, expiresAtUnix, onExpire) {
  function tick() {
    const remaining = expiresAtUnix - Date.now() / 1000;
    setCountdownEl(el, remaining);
    if (remaining <= 0) {
      onExpire?.();
      return false;
    }
    return true;
  }
  if (!tick()) return null;
  return setInterval(() => {
    if (!tick()) clearInterval(arguments.callee);
  }, 1000);
}

function startCountdownManaged(timerRef, el, expiresAtUnix, onExpire) {
  if (timerRef.current) clearInterval(timerRef.current);
  const tick = () => {
    const remaining = expiresAtUnix - Date.now() / 1000;
    setCountdownEl(el, remaining);
    if (remaining <= 0) {
      clearInterval(timerRef.current);
      timerRef.current = null;
      onExpire?.();
    }
  };
  tick();
  timerRef.current = setInterval(tick, 1000);
}

const shareTimerRef = { current: null };
const fetchTimerRef = { current: null };

function modeLabel(singleUse) {
  return singleUse
    ? "Single-use · deleted after first fetch"
    : "Multi-use · up to 5 minutes";
}

function applyModeBadge(el, singleUse) {
  el.textContent = modeLabel(singleUse);
  el.classList.toggle("single", singleUse);
}

function onShareExpired(consumed = false) {
  stopShareTimers();
  shareCountdown.textContent = consumed ? "Fetched" : "Expired";
  shareCountdown.classList.add("expired");
  shareCountdown.classList.remove("urgent");
  shareTimerLabel.textContent = consumed ? "Clip consumed" : "Clip expired";
  resultMeta.textContent = consumed
    ? "Someone fetched this single-use clip. It has been deleted."
    : "This clip is no longer available.";
}

function pollShareClip(code, expiresAt, singleUse) {
  stopShareTimers();
  activeShareCode = code;

  shareTimerRef.current && clearInterval(shareTimerRef.current);
  const tickShare = () => {
    const remaining = expiresAt - Date.now() / 1000;
    setCountdownEl(shareCountdown, remaining);
    if (remaining <= 0) onShareExpired(false);
  };
  tickShare();
  shareCountdownTimer = setInterval(tickShare, 1000);

  if (!singleUse) return;

  sharePollTimer = setInterval(async () => {
    try {
      const res = await fetch(`${API}/clips/${code}/meta`);
      if (!res.ok) onShareExpired(true);
    } catch {
      /* ignore network blips */
    }
  }, 2000);
}

// Tabs
document.querySelectorAll(".tab").forEach((tab) => {
  tab.addEventListener("click", () => {
    document.querySelectorAll(".tab").forEach((t) => {
      t.classList.toggle("active", t === tab);
      t.setAttribute("aria-selected", t === tab ? "true" : "false");
    });
    const id = tab.dataset.tab;
    document.querySelectorAll(".panel").forEach((p) => {
      const isShare = id === "share";
      const match =
        (isShare && p.id === "panel-share") || (!isShare && p.id === "panel-fetch");
      p.classList.toggle("active", match);
      p.hidden = !match;
    });
  });
});

// Dropzone
["dragenter", "dragover"].forEach((ev) => {
  dropzone.addEventListener(ev, (e) => {
    e.preventDefault();
    dropzone.classList.add("dragover");
  });
});

["dragleave", "drop"].forEach((ev) => {
  dropzone.addEventListener(ev, (e) => {
    e.preventDefault();
    dropzone.classList.remove("dragover");
  });
});

dropzone.addEventListener("drop", (e) => {
  const file = e.dataTransfer?.files?.[0];
  if (file) setPendingFile(file);
});

fileInput.addEventListener("change", () => {
  const file = fileInput.files?.[0];
  if (file) setPendingFile(file);
});

function setPendingFile(file) {
  pendingFile = file;
  showToast(`Ready: ${file.name} (${formatBytes(file.size)})`);
}

document.addEventListener("paste", async (e) => {
  const items = e.clipboardData?.items;
  if (!items) return;

  for (const item of items) {
    if (item.kind === "file") {
      e.preventDefault();
      const file = item.getAsFile();
      if (file) {
        setPendingFile(file);
        document.querySelector('.tab[data-tab="share"]').click();
      }
      return;
    }
  }
});

async function createClip() {
  btnUpload.disabled = true;
  result.classList.add("hidden");
  stopShareTimers();
  shareCountdown.classList.remove("expired", "urgent");

  try {
    const form = new FormData();
    const text = textInput.value.trim();
    const mode = getSelectedMode();
    form.append("mode", mode);

    if (pendingFile) {
      form.append("file", pendingFile, pendingFile.name);
    } else if (text) {
      form.append("text", text);
    } else {
      showToast("Add a file or some text first");
      return;
    }

    const res = await fetch(`${API}/clips`, { method: "POST", body: form });
    const data = await res.json().catch(() => ({}));

    if (!res.ok) {
      throw new Error(data.detail || res.statusText || "Upload failed");
    }

    const fullUrl = new URL(data.retrieve_url, window.location.origin).href;
    clipCode.textContent = data.code;
    clipUrl.value = fullUrl;
    resultMeta.textContent = `${data.mime_type} · ${formatBytes(data.size)}`;

    shareTimerLabel.textContent = data.single_use
      ? "Waiting for first fetch"
      : "Time remaining";
    applyModeBadge(shareModeBadge, data.single_use);
    shareCountdown.classList.remove("expired");
    result.classList.remove("hidden");

    pollShareClip(data.code, data.expires_at, data.single_use);

    pendingFile = null;
    fileInput.value = "";
    textInput.value = "";
    showToast("Clip created");
  } catch (err) {
    showToast(err.message || "Failed to create clip");
  } finally {
    btnUpload.disabled = false;
  }
}

btnUpload.addEventListener("click", createClip);

$("#btn-copy-code").addEventListener("click", async () => {
  await navigator.clipboard.writeText(clipCode.textContent);
  showToast("Code copied");
});

$("#btn-copy-url").addEventListener("click", async () => {
  await navigator.clipboard.writeText(clipUrl.value);
  showToast("Link copied");
});

fetchCode.addEventListener("input", () => {
  fetchCode.value = fetchCode.value.toUpperCase().replace(/[^A-Z0-9]/g, "");
});

function showFetchTimer(meta) {
  fetchTimerWrap.classList.remove("hidden");
  applyModeBadge(fetchModeBadge, meta.single_use);
  fetchTimerLabel.textContent = meta.single_use
    ? "Expires at first fetch or when timer ends"
    : "Time remaining";

  stopFetchTimer();
  startCountdownManaged(fetchTimerRef, fetchCountdown, meta.expires_at, () => {
    fetchTimerLabel.textContent = "Clip expired";
    fetchStatus.textContent = "This clip has expired.";
    fetchStatus.classList.add("error");
  });
}

function onFetchConsumed(meta) {
  stopFetchTimer();
  fetchCountdown.textContent = "Consumed";
  fetchCountdown.classList.add("expired");
  fetchCountdown.classList.remove("urgent");
  fetchTimerLabel.textContent = meta.single_use ? "Single-use clip deleted" : "Clip expired";
  if (meta.single_use) {
    fetchStatus.textContent = "Fetched once — clip has been deleted.";
  }
}

async function fetchClip() {
  const code = fetchCode.value.trim();
  if (code.length !== 8) {
    fetchStatus.textContent = "Enter the 8-character code";
    fetchStatus.classList.add("error");
    fetchTimerWrap.classList.add("hidden");
    return;
  }

  btnFetch.disabled = true;
  fetchStatus.textContent = "Loading…";
  fetchStatus.classList.remove("error");
  fetchPreview.classList.add("hidden");
  fetchPreview.innerHTML = "";
  fetchTimerWrap.classList.add("hidden");
  stopFetchTimer();
  fetchCountdown.classList.remove("expired", "urgent");

  try {
    const metaRes = await fetch(`${API}/clips/${code}/meta`);
    if (!metaRes.ok) {
      throw new Error("Clip not found or expired");
    }
    const meta = await metaRes.json();
    showFetchTimer(meta);
    fetchStatus.textContent = `${formatBytes(meta.size)} · ${meta.mode} mode`;

    const blobRes = await fetch(`${API}/clips/${code}`);
    if (!blobRes.ok) throw new Error("Could not download clip");

    if (meta.single_use) {
      onFetchConsumed(meta);
      if (activeShareCode === code) onShareExpired(true);
    }

    const blob = await blobRes.blob();
    const url = URL.createObjectURL(blob);
    fetchPreview.classList.remove("hidden");

    const actions = document.createElement("div");
    actions.className = "preview-actions";

    const download = document.createElement("a");
    download.href = url;
    download.className = "btn ghost";
    download.textContent = "Download";
    download.download = meta.filename || `clip-${code}`;
    actions.appendChild(download);

    const open = document.createElement("a");
    open.href = url;
    open.target = "_blank";
    open.rel = "noopener";
    open.className = "btn ghost";
    open.textContent = "Open in new tab";
    actions.appendChild(open);

    if (meta.is_text || meta.mime_type.startsWith("text/")) {
      const text = await blob.text();
      const pre = document.createElement("pre");
      pre.textContent = text;
      fetchPreview.appendChild(pre);
      const copyBtn = document.createElement("button");
      copyBtn.type = "button";
      copyBtn.className = "btn ghost";
      copyBtn.textContent = "Copy text";
      copyBtn.addEventListener("click", async () => {
        await navigator.clipboard.writeText(text);
        showToast("Copied");
      });
      actions.appendChild(copyBtn);
    } else if (meta.mime_type.startsWith("image/")) {
      const img = document.createElement("img");
      img.src = url;
      img.alt = meta.filename || "Shared image";
      fetchPreview.appendChild(img);
    } else {
      const p = document.createElement("p");
      p.textContent = meta.filename || "Binary file";
      p.style.color = "var(--muted)";
      fetchPreview.appendChild(p);
    }

    fetchPreview.appendChild(actions);
  } catch (err) {
    fetchStatus.textContent = err.message;
    fetchStatus.classList.add("error");
    fetchTimerWrap.classList.add("hidden");
    stopFetchTimer();
  } finally {
    btnFetch.disabled = false;
  }
}

btnFetch.addEventListener("click", fetchClip);
fetchCode.addEventListener("keydown", (e) => {
  if (e.key === "Enter") fetchClip();
});

const params = new URLSearchParams(window.location.search);
const deepCode = params.get("code");
if (deepCode) {
  document.querySelector('.tab[data-tab="fetch"]').click();
  fetchCode.value = deepCode.toUpperCase().replace(/[^A-Z0-9]/g, "").slice(0, 8);
  if (fetchCode.value.length === 8) fetchClip();
}
