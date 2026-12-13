const API_BASE_URL = (document.querySelector('meta[name="api-base-url"]')?.content || "http://localhost:8000").replace(/\/$/, "");
const MAX_FILE_SIZE = 10 * 1024 * 1024;
const ALLOWED_AUDIO = /\.(wav|mp3|webm|m4a|ogg|mpeg|mp4)$/i;
const RECORDING_MIME = ["audio/webm;codecs=opus", "audio/webm", "audio/mp4", "audio/mp4;codecs=mp4a.40.2"];
const MODES = {
  process: { endpoint: "/api/process", button: "Process voice note", title: "Add a voice note", description: "Record now or choose an audio file." },
  transcribe: { endpoint: "/api/transcribe", button: "Transcribe audio", title: "Turn voice into text", description: "Record or choose a voice note to get its transcript." },
  parse: { endpoint: "/api/parse", button: "Parse stock text", title: "Parse a written note", description: "Paste a stock note to extract inventory changes." },
};

// Mode copy is translated at render time so a language switch never needs a reload.
function modeText(mode) {
  const info = MODES[mode];
  return { ...info, button: t(info.button), title: t(info.title), description: t(info.description) };
}

const fileInput = document.querySelector("#audio-file");
const dropzone = document.querySelector("#dropzone");
const audioInputs = document.querySelector("#audio-inputs");
const recordingTools = document.querySelector(".recording-tools");
const parseInput = document.querySelector("#parse-input");
const inventoryText = document.querySelector("#inventory-text");
const selectedFile = document.querySelector("#selected-file");
const fileName = document.querySelector("#file-name");
const fileSize = document.querySelector("#file-size");
const audioPreview = document.querySelector("#audio-preview");
const processButton = document.querySelector("#process-button");
const processButtonLabel = processButton.querySelector(".button-label");
const removeButton = document.querySelector("#remove-file");
const recordButton = document.querySelector("#record-button");
const recordLabel = document.querySelector("#record-label");
const recordSublabel = document.querySelector("#record-sublabel");
const recordHint = document.querySelector("#record-hint");
const uploadDivider = document.querySelector("#upload-divider");
const dashboardRecordButton = document.querySelector("#dashboard-record-button");
const dashboardRecordLabel = document.querySelector("#dashboard-record-label");
const dashboardRecordSublabel = document.querySelector("#dashboard-record-sublabel");
const dashboardRecordingStatus = document.querySelector("#dashboard-recording-status");
const dashboardRecordingTime = document.querySelector("#dashboard-recording-time");
const dashboardRecordMessage = document.querySelector("#dashboard-record-message");
const recordingStatus = document.querySelector("#recording-status");
const recordingTime = document.querySelector("#recording-time");
const cancelRecordingButton = document.querySelector("#cancel-recording");
const statusMessage = document.querySelector("#status-message");
const results = document.querySelector("#results");
const connection = document.querySelector("#connection");
const connectionLabel = document.querySelector("#connection-label");
const modeButtons = [...document.querySelectorAll(".mode-option")];
const dashboardRecent = document.querySelector("#dashboard-recent");
const dashboardEmpty = document.querySelector("#dashboard-empty");
const dashboardReview = document.querySelector("#dashboard-review");
const reviewEmpty = document.querySelector("#review-empty");
const inventoryRows = document.querySelector("#inventory-rows");
const inventoryEmpty = document.querySelector("#inventory-empty");
const inventoryTableWrap = document.querySelector("#inventory-table-wrap");
const historyRecords = document.querySelector("#history-records");
const historyEmpty = document.querySelector("#history-empty");
const historySearch = document.querySelector("#history-search");
const historyFilter = document.querySelector("#history-filter");
const storageStatus = document.querySelector("#storage-status");
const dashboardStorageNote = document.querySelector("#dashboard-storage-note");
const backupFile = document.querySelector("#backup-file");
const transcriptResult = document.querySelector("#transcript-result");
const transcriptEdit = document.querySelector("#transcript-edit");
const transcriptEditTag = document.querySelector("#transcript-edit-tag");
const stockEditTag = document.querySelector("#stock-edit-tag");
const reviewHint = document.querySelector("#review-hint");
const resultActions = document.querySelector("#result-actions");
const confirmResultButton = document.querySelector("#confirm-result");
const speakButton = document.querySelector("#speak-result");
const discardResultButton = document.querySelector("#discard-result");
const resultStatusText = document.querySelector("#result-status-text");
const parsedResultEl = document.querySelector("#parsed-result");
const providerChip = document.querySelector("#provider-chip");
const footerPartners = document.querySelector("#footer-partners");

let currentMode = "process";
let savedRecords = [];
let currentFile = null;
let previewUrl = null;
let mediaRecorder = null;
let mediaStream = null;
let recordingChunks = [];
let recordingTimer = null;
let recordingStartedAt = 0;
let discardRecording = false;
let recordingTooLarge = false;
let isProcessing = false;
// Timer behind the header pill's connection re-check.
let connectionRecheckTimer = null;
let connectionPollTimer = null;
// A processed (or opened-from-history) result that has NOT been saved yet.
// The fields below are edited in the DOM and only written to storage on Confirm.
let pendingResult = null;
// Id of the record shown read-only in the results panel, if any.
let savedResultId = null;
// The record button that started the current recording (New update view or dashboard).
// Both buttons drive the same MediaRecorder below; UI updates go to the active one.
const recordUIs = {
  update: { button: recordButton, label: recordLabel, sublabel: recordSublabel, status: recordingStatus, time: recordingTime },
  dashboard: { button: dashboardRecordButton, label: dashboardRecordLabel, sublabel: dashboardRecordSublabel, status: dashboardRecordingStatus, time: dashboardRecordingTime },
};
let activeRecorderUI = recordUIs.update;

function formatBytes(bytes) {
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function formatTime(seconds) {
  const minutes = Math.floor(seconds / 60).toString().padStart(2, "0");
  const remainder = (seconds % 60).toString().padStart(2, "0");
  return `${minutes}:${remainder}`;
}

function setStatus(message = "", kind = "") {
  // One translation point: every status string passes through t().
  const text = message ? t(message) : "";
  statusMessage.textContent = text;
  statusMessage.className = `status-message ${kind}`.trim();
  // Mirror on the dashboard so microphone errors are visible where the
  // dashboard record button was tapped (the main status lives in New update).
  if (dashboardRecordMessage) {
    dashboardRecordMessage.textContent = text;
    dashboardRecordMessage.className = `dashboard-record-message ${kind}`.trim();
  }
}

function confirmT(message) {
  return window.confirm(t(message));
}

const RECORD_IDLE_SUBLABEL = "Tap to start — tap again to stop";

function setRecordLabel(mainLabel, sublabel = RECORD_IDLE_SUBLABEL) {
  const ui = activeRecorderUI || recordUIs.update;
  if (ui.label) ui.label.textContent = t(mainLabel);
  if (ui.sublabel) ui.sublabel.textContent = t(sublabel);
}

function updateProcessButton() {
  if (isProcessing) {
    processButton.disabled = true;
    return;
  }
  processButton.disabled = currentMode === "parse"
    ? inventoryText.value.trim().length === 0
    : currentFile === null;
}

function clearFile() {
  currentFile = null;
  fileInput.value = "";
  if (previewUrl) URL.revokeObjectURL(previewUrl);
  previewUrl = null;
  audioPreview.pause();
  audioPreview.removeAttribute("src");
  audioPreview.load();
  selectedFile.hidden = true;
  dropzone.hidden = false;
  recordingTools.hidden = false;
  if (uploadDivider) uploadDivider.hidden = false;
  updateProcessButton();
}

function selectFile(file) {
  if (!file) return;
  if (!ALLOWED_AUDIO.test(file.name)) {
    clearFile();
    setStatus("Choose a WAV, MP3, or WEBM audio file.", "error");
    return;
  }
  if (file.size > MAX_FILE_SIZE) {
    clearFile();
    setStatus("That file is over the 10 MB limit.", "error");
    return;
  }
  if (file.size === 0) {
    clearFile();
    setStatus("That audio file is empty. Choose another recording.", "error");
    return;
  }

  if (previewUrl) URL.revokeObjectURL(previewUrl);
  currentFile = file;
  previewUrl = URL.createObjectURL(file);
  fileName.textContent = file.name;
  fileSize.textContent = formatBytes(file.size);
  audioPreview.src = previewUrl;
  selectedFile.hidden = false;
  dropzone.hidden = true;
  recordingTools.hidden = true;
  if (uploadDivider) uploadDivider.hidden = true;
  results.hidden = true;
  updateProcessButton();
  setStatus("Listen to the recording, then continue.");
}

// Everything that is pure presentation. Split out so a language switch can
// re-render the mode chrome without clearing the file, the text, or results.
function applyModeUI(mode) {
  modeButtons.forEach((button) => {
    const selected = button.dataset.mode === mode;
    button.classList.toggle("active", selected);
    button.setAttribute("aria-pressed", String(selected));
  });

  const modeInfo = modeText(mode);
  document.querySelector("#input-title").textContent = modeInfo.title;
  document.querySelector("#input-description").textContent = modeInfo.description;
  audioInputs.hidden = mode === "parse";
  parseInput.hidden = mode !== "parse";
  if (recordHint) {
    recordHint.textContent = mode === "transcribe"
      ? t("Speak clearly, then tap Stop recording.")
      : t("e.g. “5 kilos of rice arrived, 2 biscuit packets sold.”");
  }
  processButtonLabel.textContent = modeInfo.button;
  updateProcessButton();
}

function setMode(mode) {
  if (!MODES[mode] || isProcessing) return;
  if (pendingResult) {
    if (!confirmDiscardUnsaved()) return;
    forgetPendingResult();
  }
  savedResultId = null;
  if (mediaRecorder?.state === "recording") stopRecording(true);
  currentMode = mode;
  clearFile();
  results.hidden = true;
  inventoryText.value = "";
  setStatus();
  applyModeUI(mode);
}

function getRecordItems(record, key) {
  const items = record.parsed?.[key];
  return Array.isArray(items) ? items : [];
}

function formatRecordDate(value) {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "Date unavailable";
  return date.toLocaleString(currentLang().locale, { dateStyle: "medium", timeStyle: "short" });
}

function recordCard(record, showDetails = false) {
  const modeLabels = { process: t("Voice → stock"), transcribe: t("Voice → text"), parse: t("Text → stock") };
  const stockIn = getRecordItems(record, "stock_in");
  const sold = getRecordItems(record, "sold");
  const unknown = getRecordItems(record, "unknown");
  const summaryTags = [
    stockIn.length ? `<span class="record-tag added">${t("Stock in")} · ${stockIn.length}</span>` : "",
    sold.length ? `<span class="record-tag sold">${t("Sold")} · ${sold.length}</span>` : "",
    unknown.length ? `<span class="record-tag unknown">${t("Review")} · ${unknown.length}</span>` : "",
  ].filter(Boolean).join("");
  const excerpt = record.transcript || t("No transcript was returned for this run.");
  const displayData = record;
  const safeMode = ["process", "transcribe", "parse"].includes(record.mode) ? record.mode : "process";
  return `<article class="record-card">
    <div class="record-top"><span class="record-type ${safeMode}">${modeLabels[safeMode]}</span><time class="record-date" datetime="${escapeHtml(record.createdAt)}">${escapeHtml(formatRecordDate(record.createdAt))}</time></div>
    <p class="record-transcript">${escapeHtml(excerpt)}</p>
    ${record.sourceName ? `<span class="record-filename">${t("Source:")} ${escapeHtml(record.sourceName)}</span>` : ""}
    ${summaryTags ? `<div class="record-tags">${summaryTags}</div>` : ""}
    ${showDetails ? `<div class="record-actions"><button class="record-edit" type="button" data-edit-record="${escapeHtml(record.id)}">${t("Edit / fix")}</button><button class="record-delete" type="button" data-delete-record="${escapeHtml(record.id)}">${t("Delete")}</button></div><details class="record-details"><summary>${t("View saved data")}</summary><pre>${escapeHtml(JSON.stringify(displayData, null, 2))}</pre></details>` : ""}
  </article>`;
}

function normalizeItem(item) {
  return item && typeof item === "object" ? item : { item: String(item ?? t("Unknown item")) };
}

function formatQuantity(item) {
  const row = normalizeItem(item);
  if (row.qty == null && !row.unit) return t("Quantity not provided");
  return `${row.qty ?? ""} ${row.unit ?? ""}`.trim();
}

function renderReviewItems(sorted) {
  const rows = sorted.flatMap((record) => getRecordItems(record, "unknown").map((item) => ({ record, item: normalizeItem(item) })));
  document.querySelector("#review-count").textContent = String(rows.length);
  dashboardReview.innerHTML = rows.slice(0, 4).map(({ record, item }) => `<div class="review-item"><strong class="review-item-name">${escapeHtml(item.item || t("Unclear item"))}</strong><span class="review-item-note">${t("Needs review")}</span><span class="record-date">${escapeHtml(formatRecordDate(record.createdAt))}</span><button class="text-action review-fix" type="button" data-edit-record="${escapeHtml(record.id)}" aria-label="${t("Fix")} ${escapeHtml(item.item || t("this item"))}">${t("Fix")} →</button></div>`).join("");
  reviewEmpty.hidden = rows.length > 0;
}

function renderInventory() {
  const rows = savedRecords.flatMap((record) => [
    ...getRecordItems(record, "stock_in").map((item) => ({ record, item, kind: "in", label: t("Stock added") })),
    ...getRecordItems(record, "sold").map((item) => ({ record, item, kind: "out", label: t("Sold") })),
    ...getRecordItems(record, "unknown").map((item) => ({ record, item, kind: "unknown", label: t("Needs review") })),
  ]).sort((a, b) => new Date(b.record.createdAt) - new Date(a.record.createdAt));
  const added = rows.filter((row) => row.kind === "in").length;
  const sold = rows.filter((row) => row.kind === "out").length;
  const unknown = rows.filter((row) => row.kind === "unknown").length;
  document.querySelector("#inventory-summary").innerHTML = `<span>${added} ${t("stock-in entries")}</span><span>${sold} ${t("sold entries")}</span><span>${unknown} ${t("need review")}</span>`;
  inventoryRows.innerHTML = rows.map(({ record, item, kind, label }) => {
    const row = normalizeItem(item);
    const change = kind === "unknown" && row.qty == null && !row.unit ? t("Check item") : formatQuantity(row);
    return `<tr><td class="inventory-item-name">${escapeHtml(row.item || t("Unknown item"))}</td><td class="inventory-change ${kind}">${escapeHtml(change)}</td><td>${label}</td><td class="inventory-date">${escapeHtml(formatRecordDate(record.createdAt))}</td></tr>`;
  }).join("");
  inventoryEmpty.hidden = rows.length > 0;
  inventoryTableWrap.hidden = rows.length === 0;
}

const DAY_MS = 24 * 60 * 60 * 1000;

function startOfToday() {
  const day = new Date();
  day.setHours(0, 0, 0, 0);
  return day;
}

function daysAgoDate(days) {
  return new Date(Date.now() - days * DAY_MS);
}

// Aggregate movements by item name inside a time window. Quantities are never
// summed across rows because "5 kg" and "5 packet" do not add up; the unit is
// carried along for display only.
function movementByItem(records, since) {
  const map = new Map();
  records.forEach((record) => {
    if (since && new Date(record.createdAt) < since) return;
    [["stock_in", "in"], ["sold", "out"]].forEach(([key, direction]) => {
      getRecordItems(record, key).forEach((item) => {
        const row = normalizeItem(item);
        const raw = String(row.item || "").trim();
        if (!raw) return;
        const name = raw.toLowerCase();
        const bucket = map.get(name) || { label: raw, in: 0, out: 0, unit: "" };
        bucket[direction] += 1;
        if (!bucket.unit && row.unit) bucket.unit = String(row.unit);
        map.set(name, bucket);
      });
    });
  });
  return [...map.values()];
}

function oldestPendingAge(records) {
  let oldest = null;
  records.forEach((record) => {
    if (!getRecordItems(record, "unknown").length) return;
    const at = new Date(record.createdAt);
    if (Number.isNaN(at.getTime())) return;
    if (!oldest || at < oldest) oldest = at;
  });
  if (!oldest) return "";
  const days = Math.floor((Date.now() - oldest.getTime()) / DAY_MS);
  if (days <= 0) return t("oldest: today");
  return `${t("oldest:")} ${days} ${t(days === 1 ? "day" : "days")}`;
}

function relativeTime(value) {
  const at = new Date(value);
  if (Number.isNaN(at.getTime())) return "";
  const minutes = Math.round((Date.now() - at.getTime()) / 60000);
  if (minutes < 1) return t("just now");
  if (minutes < 60) return `${minutes} ${t("min ago")}`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `${hours} ${t(hours === 1 ? "hour ago" : "hours ago")}`;
  return formatRecordDate(value);
}

// The strip answers three questions a shopkeeper has at open: did my notes go
// in today, is this week busier than last, and what still needs a look.
function renderSummary(sorted) {
  const today = sorted.filter((record) => new Date(record.createdAt) >= startOfToday());
  const week = sorted.filter((record) => new Date(record.createdAt) >= daysAgoDate(7));
  const prevWeek = sorted.filter((record) => {
    const at = new Date(record.createdAt);
    return at >= daysAgoDate(14) && at < daysAgoDate(7);
  });

  const todayIn = today.reduce((total, record) => total + getRecordItems(record, "stock_in").length, 0);
  const todayOut = today.reduce((total, record) => total + getRecordItems(record, "sold").length, 0);

  document.querySelector("#stat-today").textContent = String(today.length);
  document.querySelector("#stat-today-detail").textContent = today.length
    ? `+${todayIn} ${t("in")} · −${todayOut} ${t("out")}`
    : t("No updates today");
  document.querySelector("#stat-today-note").textContent =
    sorted.length ? `${t("last:")} ${relativeTime(sorted[0].createdAt)}` : "";

  const delta = week.length - prevWeek.length;
  document.querySelector("#stat-week").textContent = String(week.length);
  document.querySelector("#stat-week-detail").textContent = prevWeek.length
    ? `${delta >= 0 ? "↑" : "↓"} ${Math.abs(delta)} ${t("vs last week")}`
    : t("No week to compare");

  const movers = movementByItem(week, daysAgoDate(7))
    .sort((a, b) => (b.in + b.out) - (a.in + a.out));
  const top = movers[0];
  document.querySelector("#stat-top").textContent = top ? top.label : "—";
  document.querySelector("#stat-top-detail").textContent = top
    ? `↑${top.in} ↓${top.out}${top.unit ? ` · ${top.unit}` : ""}`
    : t("Nothing moved this week");

  const unknownCount = sorted.reduce((total, record) => total + getRecordItems(record, "unknown").length, 0);
  document.querySelector("#stat-review").textContent = String(unknownCount);
  document.querySelector("#stat-review-detail").textContent = unknownCount
    ? oldestPendingAge(sorted)
    : t("All clear");
  const attentionCard = document.querySelector(".summary-card.attention");
  if (attentionCard) attentionCard.classList.toggle("is-clear", unknownCount === 0);
}

function renderDashboard() {
  const sorted = [...savedRecords].sort((a, b) => new Date(b.createdAt) - new Date(a.createdAt));
  renderSummary(sorted);
  dashboardRecent.innerHTML = sorted.slice(0, 5).map((record) => recordCard(record)).join("");
  dashboardEmpty.hidden = sorted.length > 0;
  dashboardRecent.hidden = sorted.length === 0;
  renderReviewItems(sorted);
  renderInventory();
  renderHistory();
}

function renderHistory() {
  if (!historyRecords) return;
  const filter = historyFilter.value;
  const query = historySearch.value.trim().toLocaleLowerCase();
  const sorted = [...savedRecords]
    .filter((record) => filter === "all" || record.mode === filter)
    .filter((record) => !query || `${record.transcript || ""} ${record.sourceName || ""} ${JSON.stringify(record.parsed || {})}`.toLocaleLowerCase().includes(query))
    .sort((a, b) => new Date(b.createdAt) - new Date(a.createdAt));
  historyRecords.innerHTML = sorted.map((record) => recordCard(record, true)).join("");
  historyEmpty.hidden = sorted.length > 0;
  historyRecords.hidden = sorted.length === 0;
  document.querySelector("#history-count").textContent = `${sorted.length} ${t(sorted.length === 1 ? "record" : "records")}`;
}

function showView(name, options = {}) {
  const targets = { dashboard: "dashboard-view", inventory: "inventory-view", update: "update-view", history: "history-view" };
  if (!targets[name]) return;
  if (pendingResult && name !== "update" && !options.skipPendingGuard) {
    if (!confirmDiscardUnsaved()) return;
    forgetPendingResult();
  }
  Object.entries(targets).forEach(([key, id]) => {
    document.querySelector(`#${id}`).hidden = key !== name;
  });
  document.querySelectorAll(".main-nav-link").forEach((button) => {
    const active = button.dataset.viewTarget === name;
    button.classList.toggle("active", active);
    if (active) button.setAttribute("aria-current", "page");
    else button.removeAttribute("aria-current");
  });
  const pageLabels = { dashboard: "Overview", inventory: "Inventory", update: "New update", history: "Activity" };
  document.querySelector("#breadcrumb-page").textContent = t(pageLabels[name]);
  if (name === "history") renderHistory();
  if (name === "inventory") renderInventory();
  if (name === "update") document.querySelector("#page-title").focus({ preventScroll: true });
  window.scrollTo({ top: 0, behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
}

function createRecordId() {
  return window.crypto?.randomUUID?.() || `km-${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

async function loadSavedRecords() {
  try {
    savedRecords = await window.KiranaStore.list();
    renderDashboard();
  } catch (error) {
    storageStatus.textContent = `Local saved records are unavailable: ${error.message}`;
    storageStatus.classList.add("error");
    dashboardStorageNote.textContent = `Local storage is unavailable: ${error.message}`;
    document.querySelector(".sidebar-storage").textContent = t("Local storage unavailable");
    dashboardEmpty.hidden = false;
    dashboardRecent.hidden = true;
  }
}

function setTodayDate() {
  const date = new Intl.DateTimeFormat(currentLang().locale, { day: "numeric", month: "long" }).format(new Date());
  document.querySelector("#today-date").textContent = `${t("Today")}, ${date}`;
}

const THEME_STORAGE_KEY = "kirana-theme";
const themeToggle = document.querySelector("#theme-toggle");
const themeToggleLabel = themeToggle?.querySelector(".theme-toggle-label");

function isDarkTheme() {
  return document.documentElement.getAttribute("data-theme") === "dark";
}

// Label shows the theme the button will switch to.
function syncThemeToggle() {
  if (!themeToggle) return;
  const dark = isDarkTheme();
  if (themeToggleLabel) themeToggleLabel.textContent = t(dark ? "Light" : "Dark");
  themeToggle.setAttribute("aria-pressed", String(dark));
  themeToggle.setAttribute("aria-label", t(dark ? "Switch to light theme" : "Switch to dark theme"));
}

function applyTheme(theme) {
  document.documentElement.setAttribute("data-theme", theme);
  syncThemeToggle();
  try {
    localStorage.setItem(THEME_STORAGE_KEY, theme);
  } catch (error) {
    // Storage blocked: the choice still holds for this session.
  }
}

themeToggle?.addEventListener("click", () => {
  applyTheme(isDarkTheme() ? "light" : "dark");
});

// ---- shop profile --------------------------------------------------------
// Local identity only: a name for the dashboard, an optional mobile and
// backup email. No account, no OTP, nothing leaves this browser.
const SHOP_STORAGE_KEY = "kirana-shop";
const MOBILE_PATTERN = /^[6-9]\d{9}$/;
const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/;

const shopDialog = document.querySelector("#shop-setup");
const shopForm = document.querySelector("#shop-form");
const shopNameInput = document.querySelector("#shop-name");
const shopMobileInput = document.querySelector("#shop-mobile");
const shopEmailInput = document.querySelector("#shop-email");
const shopSaveButton = document.querySelector("#shop-save");
const storeSwitcher = document.querySelector("#store-switcher");
const storeMenu = document.querySelector("#store-menu");

let shopProfile = null;
let shopFormMode = "create";

function readShopProfile() {
  try {
    const raw = localStorage.getItem(SHOP_STORAGE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw);
    if (!parsed || typeof parsed.name !== "string" || !parsed.name.trim()) return null;
    return {
      name: parsed.name.trim().slice(0, 60),
      mobile: cleanMobile(parsed.mobile),
      email: String(parsed.email || "").trim(),
      createdAt: parsed.createdAt || new Date().toISOString(),
    };
  } catch (error) {
    return null;
  }
}

function persistShopProfile(profile) {
  try {
    localStorage.setItem(SHOP_STORAGE_KEY, JSON.stringify(profile));
    return true;
  } catch (error) {
    setStatus("Could not save shop details in this browser.", "error");
    return false;
  }
}

// "+91 98765 43210" typed by hand still ends up as ten digits.
function cleanMobile(value) {
  const digits = String(value || "").replace(/\D/g, "");
  if (digits.length === 12 && digits.startsWith("91")) return digits.slice(2);
  return digits;
}

function prettyMobile(digits) {
  return digits.length === 10 ? `+91 ${digits.slice(0, 5)} ${digits.slice(5)}` : "";
}

function renderShop() {
  const name = shopProfile?.name?.trim() || "";
  const avatar = document.querySelector("#store-avatar");
  const nameEl = document.querySelector("#store-name");
  const detailEl = document.querySelector("#store-detail");
  if (avatar) avatar.textContent = name ? name.charAt(0).toUpperCase() : "K";
  if (nameEl) nameEl.textContent = name || t("Your store");
  if (detailEl) {
    detailEl.textContent = shopProfile?.mobile
      ? prettyMobile(shopProfile.mobile)
      : t("Saved in this browser.");
  }
  document.title = name
    ? `${name} — KiranaMind`
    : "KiranaMind — Stock updates, just say them";
}

function clearShopErrors() {
  ["shop-name", "shop-mobile", "shop-email"].forEach((id) => {
    const field = document.querySelector(`#${id}-error`);
    if (field) field.hidden = true;
    const input = document.querySelector(`#${id}`);
    if (input) input.removeAttribute("aria-invalid");
  });
}

function showShopError(id) {
  const field = document.querySelector(`#${id}-error`);
  const input = document.querySelector(`#${id}`);
  if (field) field.hidden = false;
  if (input) input.setAttribute("aria-invalid", "true");
}

function syncShopButtonLabel() {
  if (shopSaveButton) {
    shopSaveButton.textContent = t(shopFormMode === "edit" ? "Save shop" : "Start selling");
  }
}

function openShopSetup(mode = "create") {
  if (!shopDialog) return;
  shopFormMode = mode;
  clearShopErrors();
  if (shopNameInput) shopNameInput.value = shopProfile?.name || "";
  if (shopMobileInput) {
    shopMobileInput.value = shopProfile?.mobile
      ? `${shopProfile.mobile.slice(0, 5)} ${shopProfile.mobile.slice(5)}`
      : "";
  }
  if (shopEmailInput) shopEmailInput.value = shopProfile?.email || "";
  syncShopButtonLabel();
  if (typeof shopDialog.showModal === "function") shopDialog.showModal();
  else shopDialog.setAttribute("open", "");
  window.setTimeout(() => shopNameInput?.focus(), 60);
}

function closeShopSetup() {
  if (!shopDialog) return;
  if (typeof shopDialog.close === "function") shopDialog.close();
  else shopDialog.removeAttribute("open");
}

function saveShopFromForm() {
  clearShopErrors();
  const name = shopNameInput.value.trim();
  const mobile = cleanMobile(shopMobileInput.value);
  const email = shopEmailInput.value.trim();
  let firstInvalid = null;
  if (name.length < 2) {
    showShopError("shop-name");
    firstInvalid = shopNameInput;
  }
  if (mobile && !MOBILE_PATTERN.test(mobile)) {
    showShopError("shop-mobile");
    if (!firstInvalid) firstInvalid = shopMobileInput;
  }
  if (email && !EMAIL_PATTERN.test(email)) {
    showShopError("shop-email");
    if (!firstInvalid) firstInvalid = shopEmailInput;
  }
  if (firstInvalid) {
    firstInvalid.focus();
    return;
  }

  const next = {
    name,
    mobile,
    email,
    createdAt: shopProfile?.createdAt || new Date().toISOString(),
    updatedAt: new Date().toISOString(),
  };
  if (!persistShopProfile(next)) return;
  shopProfile = next;
  renderShop();
  closeShopSetup();
  setStatus(shopFormMode === "edit"
    ? "Shop details updated."
    : "Shop saved. Say your first stock note.", "success");
}

function toggleStoreMenu(open) {
  if (!storeMenu || !storeSwitcher) return;
  const next = typeof open === "boolean" ? open : storeMenu.hidden;
  storeMenu.hidden = !next;
  storeSwitcher.setAttribute("aria-expanded", String(next));
}

shopForm?.addEventListener("submit", (event) => {
  event.preventDefault();
  saveShopFromForm();
});
document.querySelector("#shop-skip")?.addEventListener("click", () => closeShopSetup());
storeSwitcher?.addEventListener("click", (event) => {
  event.stopPropagation();
  toggleStoreMenu();
});
document.querySelector("#store-edit")?.addEventListener("click", () => {
  toggleStoreMenu(false);
  openShopSetup("edit");
});
document.querySelector("#store-export")?.addEventListener("click", () => {
  toggleStoreMenu(false);
  exportBackup();
});
document.addEventListener("click", (event) => {
  if (!event.target.closest?.(".store-block")) toggleStoreMenu(false);
});
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape") toggleStoreMenu(false);
});

function initShop() {
  shopProfile = readShopProfile();
  renderShop();
  if (!shopProfile) {
    window.setTimeout(() => openShopSetup("create"), 500);
  }
}

function exportBackup() {
  if (!savedRecords.length) {
    storageStatus.textContent = t("There are no saved records to export yet.");
    storageStatus.classList.remove("error");
    return;
  }
  const backup = {
    format: "kiranamind-backup-v1",
    exportedAt: new Date().toISOString(),
    records: savedRecords,
  };
  const blob = new Blob([JSON.stringify(backup, null, 2)], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `kiranamind-backup-${new Date().toISOString().slice(0, 10)}.json`;
  document.body.append(link);
  link.click();
  link.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  storageStatus.textContent = `Exported ${savedRecords.length} saved ${savedRecords.length === 1 ? "record" : "records"}.`;
  storageStatus.classList.remove("error");
}

async function importBackup(file) {
  if (!file) return;
  if (file.size > 10 * 1024 * 1024) {
    storageStatus.textContent = t("Backup files must be 10 MB or smaller.");
    storageStatus.classList.add("error");
    return;
  }
  try {
    const payload = JSON.parse(await file.text());
    if (payload.format !== "kiranamind-backup-v1" || !Array.isArray(payload.records)) {
      throw new Error("This is not a KiranaMind backup file.");
    }
    const validRecords = payload.records.filter((record) =>
      record && typeof record.id === "string" &&
      ["process", "transcribe", "parse"].includes(record.mode) &&
      !Number.isNaN(new Date(record.createdAt).getTime())
    ).map((record) => ({
      ...record,
      transcript: String(record.transcript || ""),
      parsed: record.parsed && typeof record.parsed === "object" ? record.parsed : {},
      sourceName: String(record.sourceName || ""),
    }));
    if (!validRecords.length) throw new Error("No valid saved records were found in that backup.");
    await window.KiranaStore.importMany(validRecords);
    savedRecords = await window.KiranaStore.list();
    renderDashboard();
    storageStatus.textContent = `Imported or updated ${validRecords.length} records.`;
    storageStatus.classList.remove("error");
  } catch (error) {
    storageStatus.textContent = error instanceof SyntaxError ? "The selected file is not valid JSON." : error.message;
    storageStatus.classList.add("error");
  } finally {
    backupFile.value = "";
  }
}

function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, (char) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;",
  })[char]);
}

const PARSED_GROUPS = [
  ["stock_in", "Stock added", "in"],
  ["sold", "Items sold", "out"],
  ["unknown", "Needs review", "unknown"],
];

function renderParsed(parsed = {}) {
  const markup = PARSED_GROUPS.map(([key, label, tone]) => {
    const items = Array.isArray(parsed[key]) ? parsed[key] : [];
    if (!items.length) return "";
    const lines = items.map((item) => {
      const row = item && typeof item === "object" ? item : {};
      const quantity = row.qty == null ? "" : `${row.qty} ${row.unit ?? ""}`.trim();
      const itemName = typeof item === "string" ? item : row.item || "Unknown item";
      const displayQuantity = quantity || (key === "unknown" ? "Needs review" : "");
      return `<div class="parsed-line"><strong>${escapeHtml(itemName)}</strong><span>${escapeHtml(displayQuantity)}</span></div>`;
    }).join("");
    return `<div class="parsed-group"><span class="parsed-label ${tone}">${t(label)}</span>${lines}</div>`;
  }).join("");
  return markup || '<span class="empty-result">No stock changes found in this note.</span>';
}

function parsedItemRowHtml(item, groupKey) {
  const row = item && typeof item === "object" ? item : {};
  const name = typeof item === "string" ? item : String(row.item || "");
  const qty = row.qty == null ? "" : String(row.qty);
  const unit = row.unit ? String(row.unit) : "";
  const label = name || t("new item");
  const options = PARSED_GROUPS.map(([key, optionLabel]) =>
    `<option value="${key}"${key === groupKey ? " selected" : ""}>${t(optionLabel)}</option>`).join("");
  return `<div class="parsed-line editable">
    <input class="parsed-item-name" type="text" value="${escapeHtml(name)}" placeholder="${t("Item name")}" aria-label="${t("Item name")}" autocomplete="off">
    <input class="parsed-item-qty" type="text" inputmode="decimal" value="${escapeHtml(qty)}" placeholder="${t("Qty")}" aria-label="${t("Quantity for")} ${escapeHtml(label)}" autocomplete="off">
    <input class="parsed-item-unit" type="text" value="${escapeHtml(unit)}" placeholder="${t("Unit")}" aria-label="${t("Unit for")} ${escapeHtml(label)}" autocomplete="off">
    <select class="parsed-item-kind" aria-label="${t("Type for")} ${escapeHtml(label)}">${options}</select>
    <button class="parsed-remove" type="button" aria-label="${t("Delete this item")}" title="${t("Delete this item")}">✕</button>
  </div>`;
}

function renderParsedEditable(parsed = {}) {
  return PARSED_GROUPS.map(([key, label, tone]) => {
    const items = Array.isArray(parsed[key]) ? parsed[key] : [];
    const rows = items.map((item) => parsedItemRowHtml(item, key)).join("");
    return `<section class="parsed-group" data-group="${key}">
      <span class="parsed-label ${tone}">${t(label)}</span>
      <div class="parsed-items">${rows}</div>
      <button class="add-item-button" type="button" data-add-group="${key}">${t("+ Add item to")} ${t(label)}</button>
    </section>`;
  }).join("");
}

function collectEditedParsed() {
  const parsed = { stock_in: [], sold: [], unknown: [] };
  let invalidField = null;
  parsedResultEl.querySelectorAll(".parsed-group[data-group]").forEach((groupEl) => {
    const key = groupEl.dataset.group;
    groupEl.querySelectorAll(".parsed-line.editable").forEach((rowEl) => {
      const nameInput = rowEl.querySelector(".parsed-item-name");
      const qtyInput = rowEl.querySelector(".parsed-item-qty");
      const unitInput = rowEl.querySelector(".parsed-item-unit");
      const name = nameInput.value.trim();
      const qtyRaw = qtyInput.value.trim();
      const unit = unitInput.value.trim();
      if (!name && !qtyRaw && !unit) return;
      if (!name) {
        if (!invalidField) invalidField = nameInput;
        return;
      }
      let qty = null;
      if (qtyRaw !== "") {
        qty = Number(qtyRaw);
        if (!Number.isFinite(qty) || qty < 0) {
          if (!invalidField) invalidField = qtyInput;
          return;
        }
      }
      const entry = { item: name };
      if (qty !== null) entry.qty = qty;
      if (unit) entry.unit = unit;
      parsed[key].push(entry);
    });
  });
  return { parsed, invalidField };
}

function scrollResultsIntoView() {
  const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  results.scrollIntoView({ behavior: reducedMotion ? "auto" : "smooth", block: "start" });
}

const ASR_LABELS = { gnani: "Gnani Vachana", groq: "Whisper (Groq)" };
const PARSER_LABELS = { gnani: "Gnani Evon", gemini: "Gemini" };
const TTS_LABELS = { gnani: "Gnani Timbre" };

// Which partner answered this request. The backend names it in `asr` / `parser`
// / the X-TTS-Provider header, so the chip is evidence, not decoration.
function renderProviderChip(response) {
  const asr = ASR_LABELS[response?.asr] || "";
  const parser = PARSER_LABELS[response?.parser] || "";
  const tts = TTS_LABELS[response?.tts] || "";
  if (!asr && !parser && !tts) {
    providerChip.hidden = true;
    providerChip.textContent = "";
    return;
  }
  providerChip.textContent = [
    asr ? `Speech · ${asr}` : "",
    parser ? `Parse · ${parser}` : "",
    tts ? `Voice · ${tts}` : "",
  ].filter(Boolean).join("   ·   ");
  providerChip.hidden = false;
}

// The footer states what this backend actually has wired, straight from health.
function renderFooterPartners(providers) {
  const asr = (providers?.asr || []).map((name) => ASR_LABELS[name]).filter(Boolean);
  const parser = (providers?.parser || []).map((name) => PARSER_LABELS[name]).filter(Boolean);
  const tts = (providers?.tts || []).map((name) => TTS_LABELS[name]).filter(Boolean);
  if (!asr.length && !parser.length && !tts.length) return;
  footerPartners.textContent = [
    `Speech-to-text: ${asr.join(" → ") || "—"}`,
    `Parsing: ${parser.join(" → ") || "—"}`,
    tts.length ? `Voice: ${tts.join(" → ")}` : "",
  ].filter(Boolean).join(" · ");
}

function showResult({ mode, transcript = "", parsed = {}, endpointLabel = "", editable = false, response = null }) {
  renderProviderChip(response);
  document.querySelector("#transcript-panel").hidden = mode === "parse";
  document.querySelector("#stock-panel").hidden = mode === "transcribe";
  transcriptResult.textContent = transcript || "No transcript was returned.";
  transcriptEdit.value = transcript || "";
  transcriptResult.hidden = editable;
  transcriptEdit.hidden = !editable;
  transcriptEditTag.hidden = !editable;
  stockEditTag.hidden = !editable;
  reviewHint.hidden = !editable;
  resultActions.hidden = !editable;
  resultStatusText.textContent = editable ? t("Not saved yet") : t("Saved");
  document.querySelector("#endpoint-label").textContent = endpointLabel;
  document.querySelector("#results-title").textContent = mode === "transcribe"
    ? t(editable ? "Check your transcript" : "Transcript ready")
    : mode === "parse"
      ? t(editable ? "Check the stock changes" : "Stock changes ready")
      : t(editable ? "Review your update" : "Update saved");
  document.querySelector("#result-eyebrow").textContent = t(mode === "transcribe" ? "TRANSCRIPTION RESULT" : "INVENTORY RESULT");
  parsedResultEl.innerHTML = editable ? renderParsedEditable(parsed) : renderParsed(parsed);
  document.querySelector("#json-result").textContent = JSON.stringify({ mode, transcript, parsed }, null, 2);
  results.hidden = false;
}

function confirmDiscardUnsaved() {
  if (!pendingResult) return true;
  return window.confirm(t("You have changes that are not saved yet. Discard them?"));
}

function forgetPendingResult() {
  if (!pendingResult) return;
  const savedIdBeingEdited = pendingResult.isEditingSaved ? pendingResult.id : null;
  pendingResult = null;
  if (savedIdBeingEdited) {
    const record = savedRecords.find((entry) => entry.id === savedIdBeingEdited);
    if (record) {
      savedResultId = record.id;
      showResult({ mode: record.mode, transcript: record.transcript || "", parsed: record.parsed || {}, endpointLabel: t("Saved update"), editable: false, response: record.response || null });
      return;
    }
  }
  savedResultId = null;
  results.hidden = true;
}

function openRecordEditor(record) {
  if (!record) return;
  if (pendingResult?.id === record.id) {
    showView("update", { skipPendingGuard: true });
    scrollResultsIntoView();
    return;
  }
  if (pendingResult) {
    if (!confirmDiscardUnsaved()) return;
    forgetPendingResult();
  }
  setMode(["process", "transcribe", "parse"].includes(record.mode) ? record.mode : "process");
  pendingResult = {
    id: record.id,
    createdAt: record.createdAt,
    mode: record.mode,
    sourceName: record.sourceName || "",
    transcript: record.transcript || "",
    response: record.response || null,
    isEditingSaved: true,
  };
  savedResultId = null;
  showView("update", { skipPendingGuard: true });
  showResult({
    mode: record.mode,
    transcript: record.transcript || "",
    parsed: record.parsed || {},
    endpointLabel: t("Editing a saved update"),
    editable: true,
    response: record.response || null,
  });
  setStatus("Editing a saved update. Tap Confirm & save update, or Discard changes.", "warning");
  scrollResultsIntoView();
}

async function confirmPendingResult() {
  if (!pendingResult || isProcessing) return;
  const { parsed, invalidField } = collectEditedParsed();
  if (invalidField) {
    invalidField.setAttribute("aria-invalid", "true");
    invalidField.focus();
    setStatus(invalidField.classList.contains("parsed-item-name")
      ? "Every item needs a name. Add one, or delete that row."
      : "Quantity must be a number (0 or more). Fix it, or clear the quantity.", "error");
    return;
  }
  parsedResultEl.querySelectorAll("[aria-invalid='true']").forEach((field) => field.removeAttribute("aria-invalid"));

  const source = pendingResult;
  const transcript = source.mode === "parse" ? source.transcript : transcriptEdit.value.trim();
  const record = {
    id: source.id || createRecordId(),
    createdAt: source.createdAt || new Date().toISOString(),
    mode: source.mode,
    sourceName: source.sourceName || "Recorded voice note",
    transcript,
    parsed,
    response: source.response || {},
    ...(source.isEditingSaved ? { editedAt: new Date().toISOString() } : {}),
  };

  isProcessing = true;
  confirmResultButton.disabled = true;
  discardResultButton.disabled = true;
  try {
    await window.KiranaStore.save(record);
    savedRecords = await window.KiranaStore.list();
    renderDashboard();
    pendingResult = null;
    savedResultId = record.id;
    showResult({ mode: record.mode, transcript: record.transcript, parsed: record.parsed, endpointLabel: t("Saved update"), editable: false, response: record.response || null });
    setStatus("Saved in this browser.", "success");
    scrollResultsIntoView();
  } catch (storageError) {
    setStatus(`Could not save: ${storageError.message} Your edits are still here — try again.`, "error");
  } finally {
    isProcessing = false;
    confirmResultButton.disabled = false;
    discardResultButton.disabled = false;
  }
}

async function deleteSavedRecord(id) {
  if (!id) return;
  if (!confirmT("Delete this saved update? This cannot be undone.")) return;
  try {
    await window.KiranaStore.remove(id);
    savedRecords = await window.KiranaStore.list();
    if (pendingResult?.id === id) {
      pendingResult = null;
      results.hidden = true;
    }
    if (savedResultId === id) {
      savedResultId = null;
      results.hidden = true;
    }
    renderDashboard();
    storageStatus.textContent = t("Deleted that saved update.");
    storageStatus.classList.remove("error");
    setStatus("Deleted that saved update.");
  } catch (error) {
    storageStatus.textContent = `Could not delete that record: ${error.message}`;
    storageStatus.classList.add("error");
    setStatus(`Could not delete that record: ${error.message}`, "error");
  }
}

function setProcessing(value) {
  isProcessing = value;
  modeButtons.forEach((button) => { button.disabled = value; });
  removeButton.disabled = value;
  recordButton.disabled = value;
  if (dashboardRecordButton) dashboardRecordButton.disabled = value;
  inventoryText.disabled = value;
  fileInput.disabled = value;
  processButton.classList.toggle("loading", value);
  processButtonLabel.textContent = value ? t("Processing…") : modeText(currentMode).button;
  updateProcessButton();
}

function stopMediaTracks() {
  mediaStream?.getTracks().forEach((track) => track.stop());
  mediaStream = null;
}

const MIC_PERMISSION_TIMEOUT_MS = 10000;
let micRequestPending = false;

// The browser's mic prompt can stay open (or be swallowed) forever, which left
// the record button with nothing to show. Race the request so every tap ends in
// one of three visible states: recording, blocked, or timed out.
function requestMicrophone(timeoutMs) {
  return new Promise((resolve, reject) => {
    let settled = false;
    const timer = window.setTimeout(() => {
      settled = true;
      const error = new Error("Microphone permission was not answered.");
      error.name = "MicPromptTimeout";
      reject(error);
    }, timeoutMs);
    navigator.mediaDevices.getUserMedia({ audio: true }).then(
      (stream) => {
        window.clearTimeout(timer);
        if (settled) {
          stream.getTracks().forEach((track) => track.stop());
          return;
        }
        resolve(stream);
      },
      (error) => {
        window.clearTimeout(timer);
        if (!settled) reject(error);
      }
    );
  });
}

async function startRecording(ui = recordUIs.update) {
  activeRecorderUI = ui;
  if (micRequestPending) return;
  if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) {
    setStatus("Audio recording is not available in this browser. Choose a file instead.", "error");
    return;
  }
  const mimeType = RECORDING_MIME.find((candidate) => MediaRecorder.isTypeSupported(candidate));
  if (!mimeType) {
    setStatus("This browser cannot record audio. Choose an audio file instead.", "error");
    return;
  }

  micRequestPending = true;
  ui.button.disabled = true;
  setRecordLabel("Starting…", "Allow microphone access to record");
  try {
    clearFile();
    setStatus("Starting the microphone…");
    mediaStream = await requestMicrophone(MIC_PERMISSION_TIMEOUT_MS);
    recordingChunks = [];
    discardRecording = false;
    recordingTooLarge = false;
    mediaRecorder = new MediaRecorder(mediaStream, { mimeType });
    mediaRecorder.addEventListener("dataavailable", (event) => {
      if (!event.data.size) return;
      recordingChunks.push(event.data);
      const totalBytes = recordingChunks.reduce((total, part) => total + part.size, 0);
      if (totalBytes > MAX_FILE_SIZE && mediaRecorder.state === "recording") {
        recordingTooLarge = true;
        mediaRecorder.stop();
      }
    });
    mediaRecorder.addEventListener("stop", finishRecording, { once: true });
    mediaRecorder.start(1000);
    recordingStartedAt = Date.now();
    ui.status.hidden = false;
    ui.button.classList.add("recording");
    ui.button.setAttribute("aria-pressed", "true");
    setRecordLabel("Stop recording", "Tap again to stop");
    ui.time.textContent = "00:00";
    recordingTimer = window.setInterval(() => {
      ui.time.textContent = formatTime(Math.floor((Date.now() - recordingStartedAt) / 1000));
    }, 250);
  } catch (error) {
    stopMediaTracks();
    ui.button.disabled = false;
    ui.button.classList.remove("recording");
    ui.button.setAttribute("aria-pressed", "false");
    setRecordLabel("Record a voice note");
    setStatus(
      error.name === "NotAllowedError"
        ? "Microphone access was blocked. Allow access or choose an audio file."
        : error.name === "MicPromptTimeout"
          ? "Microphone permission is still pending. Allow mic access, then tap again."
          : "Could not start the microphone. Choose an audio file instead.",
      "error"
    );
  } finally {
    micRequestPending = false;
    ui.button.disabled = false;
  }
}

function finishRecording() {
  const ui = activeRecorderUI || recordUIs.update;
  const recordedFromDashboard = ui === recordUIs.dashboard;
  window.clearInterval(recordingTimer);
  recordingTimer = null;
  stopMediaTracks();
  ui.status.hidden = true;
  ui.button.disabled = false;
  ui.button.classList.remove("recording");
  ui.button.setAttribute("aria-pressed", "false");
  setRecordLabel("Record a voice note");

  if (recordingTooLarge) {
    setStatus("Recording reached the 10 MB limit. Try a shorter note.", "error");
    recordingChunks = [];
    return;
  }
  if (discardRecording) {
    recordingChunks = [];
    setStatus("Recording discarded.");
    return;
  }
  if (!recordingChunks.length) {
    setStatus("No audio was captured. Try again or choose a file.", "error");
    return;
  }

  // Safari records audio/mp4, Chrome audio/webm: keep the extension honest so
  // the backend's extension gate and Whisper both get what they expect.
  const recMime = mediaRecorder.mimeType || "audio/webm";
  const recExt = recMime.includes("mp4") ? "m4a" : "webm";
  const blob = new Blob(recordingChunks, { type: recMime });
  const recordedFile = new File([blob], `kirana-note-${Date.now()}.${recExt}`, { type: recMime });
  recordingChunks = [];
  selectFile(recordedFile);
  setStatus("Recording ready. Tap Process voice note.", "success");
  if (recordedFromDashboard) {
    // Recording started on the dashboard: take the shopkeeper straight to
    // the preview with Process ready — no hunting for the right screen.
    showView("update", { skipPendingGuard: true });
    selectedFile.scrollIntoView({ block: "center" });
    processButton.focus({ preventScroll: true });
  }
}

function stopRecording(discard = false) {
  if (!mediaRecorder || mediaRecorder.state !== "recording") return;
  discardRecording = discard;
  (activeRecorderUI?.button || recordButton).disabled = true;
  setRecordLabel(discard ? "Discarding…" : "Saving recording…", "Please wait…");
  mediaRecorder.stop();
  if (discard) setStatus("Discarding recording…");
}

// Backends in the wild expose either /api/health or /api/ as the health probe.
async function fetchHealth() {
  for (const path of ["/api/health", "/api/"]) {
    try {
      const response = await fetch(`${API_BASE_URL}${path}`);
      if (response.ok) return await response.json();
    } catch {
      // try the next probe
    }
  }
  return null;
}

// "online" | "offline" | "unconfigured" — drives the header pill.
function paintConnection(state) {
  connection.classList.remove("online", "offline");
  if (state === "online") {
    connection.classList.add("online");
    connectionLabel.textContent = t("Backend ready");
  } else if (state === "offline") {
    connection.classList.add("offline");
    connectionLabel.textContent = t("Backend unavailable");
  } else if (state === "unconfigured") {
    connection.classList.add("offline");
    connectionLabel.textContent = t("Backend needs API keys");
  } else {
    connectionLabel.textContent = t("Local preview");
  }
}

async function checkConnection() {
  if (window.location.protocol === "file:") {
    paintConnection("local");
    return null;
  }
  try {
    const health = await fetchHealth();
    if (!health) throw new Error("Backend is not ready");
    renderFooterPartners(health.providers);
    // No speech-out provider means no Listen button. The button is evidence,
    // so it only exists when the backend can actually speak.
    if (speakButton) speakButton.hidden = !(health.providers?.tts || []).length;
    // Older backends answered {keys:{groq,gemini}}; current ones answer {ready}.
    const keysReady = typeof health.ready === "boolean"
      ? health.ready
      : Boolean(health.keys?.groq && health.keys?.gemini);
    paintConnection(keysReady ? "online" : "unconfigured");
    return keysReady;
  } catch {
    paintConnection("offline");
    return false;
  }
}

// A request that dies on the network is the fastest signal the pill can get.
function recheckConnectionSoon() {
  window.clearTimeout(connectionRecheckTimer);
  connectionRecheckTimer = window.setTimeout(checkConnection, 800);
}

async function submitCurrentMode() {
  if (isProcessing) return;
  if (currentMode !== "parse" && !currentFile) return;
  if (currentMode === "parse" && !inventoryText.value.trim()) return;
  if (pendingResult) {
    if (!confirmT("Processing again will discard your unsaved edits in the result below. Continue?")) return;
    forgetPendingResult();
  }
  savedResultId = null;

  const mode = currentMode;
  const submittedText = mode === "parse" ? inventoryText.value.trim() : "";
  const submittedFile = currentFile;
  const formData = new FormData();
  if (mode === "parse") formData.append("text", submittedText);
  else formData.append("file", submittedFile);
  // The backend transcribes with this language and answers in it.
  formData.append("lang", currentLang().whisper);

  setProcessing(true);
  results.hidden = true;
  setStatus("Processing your note…");
  const controller = new AbortController();
  const requestTimeout = window.setTimeout(() => controller.abort(), 120000);

  try {
    const response = await fetch(`${API_BASE_URL}${MODES[mode].endpoint}`, {
      method: "POST",
      body: formData,
      signal: controller.signal,
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      const detail = Array.isArray(data.detail)
        ? data.detail.map((entry) => entry.msg).filter(Boolean).join("; ")
        : data.detail || data.error;
      throw new Error(detail || `Request failed (${response.status})`);
    }

    const responseParsed = mode === "parse" ? (data.parsed || data.inventory || data) : (data.parsed || {});
    const parsed = responseParsed && typeof responseParsed === "object" ? responseParsed : {};
    const transcript = mode === "parse" ? submittedText : String(data.transcript || data.text || "");
    // Nothing is saved yet. The user reviews/edits below and confirms.
    pendingResult = {
      id: null,
      createdAt: null,
      mode,
      sourceName: mode === "parse" ? "Text entry" : submittedFile?.name || "Recorded voice note",
      transcript,
      response: data,
      isEditingSaved: false,
    };
    showResult({ mode, transcript, parsed, endpointLabel: t("Completed"), editable: true, response: data });
    setStatus("Fix anything that looks wrong, then tap Confirm & save update.", "warning");
    scrollResultsIntoView();
    if (connection.classList.contains("offline")) recheckConnectionSoon();
  } catch (error) {
    const message = error.name === "AbortError"
      ? "Processing took too long. Try a shorter recording or check the backend."
      : error instanceof TypeError
        ? `Could not reach the backend at ${API_BASE_URL}. Check that it is running and allows this page through CORS.`
        : error.message;
    setStatus(`Error: ${message}`, "error");
    if (error instanceof TypeError) recheckConnectionSoon();
  } finally {
    window.clearTimeout(requestTimeout);
    setProcessing(false);
  }
}

function discardPendingIfConfirmed() {
  if (!pendingResult) return true;
  if (!confirmDiscardUnsaved()) return false;
  forgetPendingResult();
  savedResultId = null;
  return true;
}

// ------------------------------------------------------------ spoken read-back

let readbackAudio = null;
let readbackUrl = null;

// One sentence a shopkeeper can check with his ears while his hands are full.
// Quantities first, item names as he said them.
function readbackSentence(parsed) {
  const measure = (entry) => {
    const qty = Number(entry.qty);
    const unit = entry.unit ? ` ${entry.unit}` : "";
    return Number.isFinite(qty) && qty > 0 ? `${qty}${unit}` : "";
  };
  const parts = [];
  (parsed.stock_in || []).forEach((entry) => {
    if (entry.item) parts.push(`${measure(entry)} ${entry.item} came in`.trim());
  });
  (parsed.sold || []).forEach((entry) => {
    if (entry.item) parts.push(`${measure(entry)} ${entry.item} sold`.trim());
  });
  const review = (parsed.unknown || []).length;
  const spoken = parts.join(", ");
  if (review) {
    return `${spoken ? `${spoken}. ` : ""}${review} item needs review before saving.`;
  }
  return spoken ? `${spoken}.` : "";
}

// Text -> Gnani Timbre -> the speaker. Nothing is saved by listening.
async function speakPendingResult() {
  const { parsed, invalidField } = collectEditedParsed();
  if (invalidField) {
    invalidField.focus();
    setStatus("Fix the highlighted row before the read-back.", "warning");
    return;
  }
  const sentence = readbackSentence(parsed);
  if (!sentence) {
    setStatus("There is nothing to read back yet.", "warning");
    return;
  }

  speakButton.disabled = true;
  setStatus("Reading the update back…");
  const formData = new FormData();
  formData.append("text", sentence);
  formData.append("lang", currentLang().code);

  try {
    const response = await fetch(`${API_BASE_URL}/api/speak`, { method: "POST", body: formData });
    if (!response.ok) {
      const data = await response.json().catch(() => ({}));
      throw new Error(data.detail || `Speech failed (${response.status})`);
    }
    const blob = await response.blob();
    const provider = response.headers.get("X-TTS-Provider");
    if (readbackUrl) URL.revokeObjectURL(readbackUrl);
    readbackUrl = URL.createObjectURL(blob);
    readbackAudio = readbackAudio || new Audio();
    readbackAudio.src = readbackUrl;
    await readbackAudio.play().catch(() => null);
    // The voice is part of the provenance line, next to speech and parse.
    if (provider && pendingResult) {
      pendingResult.response = { ...(pendingResult.response || {}), tts: provider };
      renderProviderChip(pendingResult.response);
    }
    setStatus("Read back aloud. Nothing is saved yet.", "success");
  } catch (error) {
    setStatus(`Error: ${error.message}`, "error");
    if (error instanceof TypeError) recheckConnectionSoon();
  } finally {
    speakButton.disabled = false;
  }
}

fileInput.addEventListener("change", (event) => {
  if (!discardPendingIfConfirmed()) {
    event.target.value = "";
    return;
  }
  selectFile(event.target.files[0]);
});
removeButton.addEventListener("click", () => {
  if (!discardPendingIfConfirmed()) return;
  clearFile();
  setStatus();
});
recordButton.addEventListener("click", () => {
  if (mediaRecorder?.state === "recording") {
    stopRecording();
    return;
  }
  if (!discardPendingIfConfirmed()) return;
  startRecording();
});
cancelRecordingButton.addEventListener("click", () => stopRecording(true));
dashboardRecordButton?.addEventListener("click", () => {
  if (mediaRecorder?.state === "recording") {
    stopRecording();
    return;
  }
  if (!discardPendingIfConfirmed()) return;
  startRecording(recordUIs.dashboard);
});
document.querySelector("#dashboard-cancel-recording")?.addEventListener("click", () => stopRecording(true));
inventoryText.addEventListener("input", updateProcessButton);
modeButtons.forEach((button) => button.addEventListener("click", () => setMode(button.dataset.mode)));
confirmResultButton.addEventListener("click", confirmPendingResult);
// Optional chaining: an older cached index.html without the button must not
// take the rest of the listeners down with it.
speakButton?.addEventListener("click", speakPendingResult);
discardResultButton.addEventListener("click", () => {
  if (!pendingResult) return;
  const wasEditingSaved = pendingResult.isEditingSaved;
  if (!confirmDiscardUnsaved()) return;
  forgetPendingResult();
  setStatus(wasEditingSaved
    ? "Changes discarded. The saved update is unchanged."
    : "Result discarded. Nothing was saved.", "warning");
});
parsedResultEl.addEventListener("click", (event) => {
  const removeButtonEl = event.target.closest(".parsed-remove");
  if (removeButtonEl) {
    const rowEl = removeButtonEl.closest(".parsed-line");
    const groupEl = rowEl?.closest(".parsed-group");
    rowEl?.remove();
    groupEl?.querySelector(".add-item-button")?.focus();
    return;
  }
  const addButton = event.target.closest("[data-add-group]");
  if (addButton) {
    const itemsEl = addButton.closest(".parsed-group")?.querySelector(".parsed-items");
    if (!itemsEl) return;
    itemsEl.insertAdjacentHTML("beforeend", parsedItemRowHtml({}, addButton.dataset.addGroup));
    itemsEl.lastElementChild?.querySelector(".parsed-item-name")?.focus();
  }
});
parsedResultEl.addEventListener("change", (event) => {
  const select = event.target.closest(".parsed-item-kind");
  if (!select) return;
  const rowEl = select.closest(".parsed-line");
  const targetItems = parsedResultEl.querySelector(`.parsed-group[data-group="${select.value}"] .parsed-items`);
  if (!rowEl || !targetItems || rowEl.parentElement === targetItems) return;
  targetItems.append(rowEl);
  select.focus();
});
parsedResultEl.addEventListener("input", (event) => {
  if (event.target.classList?.contains("parsed-item-name") || event.target.classList?.contains("parsed-item-qty")) {
    event.target.removeAttribute("aria-invalid");
  }
});
document.addEventListener("click", (event) => {
  const editButton = event.target.closest("[data-edit-record]");
  if (editButton) {
    const record = savedRecords.find((entry) => entry.id === editButton.dataset.editRecord);
    if (record) openRecordEditor(record);
    return;
  }
  const deleteButton = event.target.closest("[data-delete-record]");
  if (deleteButton) {
    deleteSavedRecord(deleteButton.dataset.deleteRecord);
    return;
  }
  const target = event.target.closest("[data-view-target]");
  if (target) showView(target.dataset.viewTarget);
});
historySearch.addEventListener("input", renderHistory);
historyFilter.addEventListener("change", renderHistory);
document.querySelector("#export-backup").addEventListener("click", exportBackup);
document.querySelector("#import-backup").addEventListener("click", () => backupFile.click());
backupFile.addEventListener("change", (event) => importBackup(event.target.files[0]));

for (const eventName of ["dragenter", "dragover"]) {
  dropzone.addEventListener(eventName, (event) => {
    event.preventDefault();
    dropzone.classList.add("dragging");
  });
}
for (const eventName of ["dragleave", "drop"]) {
  dropzone.addEventListener(eventName, (event) => {
    event.preventDefault();
    dropzone.classList.remove("dragging");
  });
}
dropzone.addEventListener("drop", (event) => {
  if (!discardPendingIfConfirmed()) return;
  selectFile(event.dataTransfer.files[0]);
});
processButton.addEventListener("click", submitCurrentMode);

document.querySelector("#process-another").addEventListener("click", () => {
  if (!discardPendingIfConfirmed()) return;
  savedResultId = null;
  results.hidden = true;
  clearFile();
  inventoryText.value = "";
  setStatus();
  (currentMode === "parse" ? inventoryText : recordButton).focus();
});

window.addEventListener("beforeunload", (event) => {
  if (pendingResult) {
    event.preventDefault();
    event.returnValue = "";
  }
  stopMediaTracks();
  if (previewUrl) URL.revokeObjectURL(previewUrl);
});

checkConnection();
// Keep the header pill honest: poll while the tab is visible, pause when hidden.
connectionPollTimer = window.setInterval(() => {
  if (document.visibilityState === "visible") checkConnection();
}, 30000);
document.addEventListener("visibilitychange", () => {
  if (document.visibilityState === "visible") checkConnection();
});
document.addEventListener("online", checkConnection);
document.addEventListener("offline", () => paintConnection("offline"));
loadSavedRecords();
setTodayDate();
syncThemeToggle();
initShop();

// A language switch only re-renders what JS owns; the static DOM was already
// walked by i18n.js. Open results keep their rendered text until reprocessed.
document.addEventListener("kirana:language", () => {
  renderDashboard();
  renderHistory();
  renderInventory();
  applyModeUI(currentMode);
  setTodayDate();
  syncThemeToggle();
  renderShop();
  syncShopButtonLabel();
});
