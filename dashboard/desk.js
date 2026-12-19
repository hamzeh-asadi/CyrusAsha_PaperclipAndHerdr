"use strict";
const $ = (id) => document.getElementById(id);
const { t, text, copy } = DeskLocale;
let members = [],
  issues = [],
  liveTargets = [],
  sessions = [],
  targetScope = null,
  company = null,
  local = false,
  online = null;
let pendingPlan = null,
  loading = false,
  teamBusy = false,
  saving = false,
  scanning = false;
let targetListState = "initial",
  outputVersion = 0;
// One guarded action per key at a time; the same set disables its buttons.
const inFlight = new Set();
// Mirror team_desk.eligible so the browser never offers an unassignable member.
const eligible = (a) => ["active", "idle", "running"].includes(a.status) && a.assignable !== false;
// Native Hermes adapters have no Herdr pane to read.
const isHermes = (a) => ["hermes_local", "hermes_gateway"].includes(a.adapterType);
const memberFor = (id) => members.find((a) => a.id === id);
const ref = (i) => i.identifier || i.id;
const unreadableTitle = (title) => /\uFFFD|(?:^|\s)\?{3,}(?=\s|$)/u.test(title);
const stateName = (value) =>
  DeskLocale.has("state." + value) ? t("state." + value) : value || t("state.unknown");
const shortMode = (a) =>
  a.connection?.mode === "manual"
    ? t("team.shortManual")
    : a.connection?.mode === "agent"
      ? ["Herdr", a.connection.session, a.connection.target].filter(Boolean).join(" · ")
      : a.connection?.mode === "managed"
        ? t("team.managed") + ": " + a.connection.target
        : a.adapterType || "Paperclip";

// New desk state (projects, runs, settings, discovery, demo, appearance).
let projects = [],
  paperclipProjects = [],
  runs = [],
  runsAvailable = true;
let settingsSnapshot = null,
  settingsDirty = false,
  settingsPopulated = false,
  lastSettingsError = null;
let diagnostics = null;
let dashboardRuntime = null;
let dashboardRestartPending = false;
let dashboardRestartUnknown = false;
let testResults = { paperclip: null, herdr: null, openclaw: null };
let discovering = false,
  discovery = null,
  discoveryChoice = null,
  discoveryScanId = null,
  registering = false;
let demoMode = false,
  demoData = null;
let lastHealthAt = null;
let appModeChoice = "system",
  appPalette = "cyrus-gold",
  reduceMotion = false;
const CAN_PAGES = ["overview", "projects", "agents", "tasks", "settings", "guide"];
// Page-dependent fetching, stale-data handling and planner context.
let currentTab = "overview";
let autoTimer = null;
const lastValidByDataset = new Map();
const staleDatasets = new Set();
let onlineStreak = 0;
let rosterProblem = null;
let refreshEpoch = 0;
let refreshQueued = false;
let activePlanProject = "";
let recentPaths = [];
let lastHerdrHeaderAttempt = 0;
let discoveryState = null,
  discoveryError = null,
  discoveryBusy = false;

function markFresh(name) {
  staleDatasets.delete(name);
  lastValidByDataset.set(name, new Date().toISOString());
}
function markStale(name) {
  staleDatasets.add(name);
}

// Create a text-only element; user content is never parsed as markup.
function el(tag, cls, value) {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (value != null) n.textContent = text(value);
  return n;
}
// Create a button wired to one handler.
function btn(label, fn, cls = "ghost") {
  const b = el("button", cls, label);
  b.type = "button";
  b.addEventListener("click", fn);
  return b;
}
// Outbound link to the real Paperclip board, opened in a new tab.
function boardLink(label, path) {
  const a = el("a", "link", t(label) + " ↗");
  a.href = company.boardUrl + "/" + path;
  a.target = "_blank";
  a.rel = "noopener noreferrer";
  return a;
}
const bindings = new Map();
function paint(id, binding) {
  const n = $(id),
    value = text(binding.value);
  if (n instanceof HTMLTextAreaElement) {
    if (n.value !== value) n.value = value;
  } else n.textContent = value;
  if (binding.follow) n.append(" ", btn(t("msg.viewWork"), () => go("tasks"), "link"));
}
function bind(id, value, follow = false) {
  const binding = { value, follow };
  bindings.set(id, binding);
  paint(id, binding);
}
function message(id, value, error = false, follow = false) {
  $(id).className = `message${error ? " warn" : ""}`;
  $(id).hidden = !text(value);
  bind(id, value, follow);
}
function status(value) {
  return el("span", "status " + (DeskLocale.has("state." + value) ? value : ""), stateName(value));
}
function person(a) {
  const row = el("div", "person"),
    info = el("div");
  const av = el(
    "span",
    "avatar",
    Array.from(a.name || "?")
      .slice(0, 2)
      .join(""),
  );
  av.setAttribute("aria-hidden", "true");
  const name = el("b", "", a.name);
  name.dir = "auto";
  info.append(name, el("small", "", shortMode(a)));
  row.append(av, info);
  return row;
}
function options(select, choices, placeholder) {
  const signature = JSON.stringify([placeholder, choices]);
  if (select.dataset.options === signature) return;
  const before = select.value;
  select.replaceChildren(new Option(placeholder, ""));
  choices.forEach(([id, label]) => select.add(new Option(label, id)));
  select.value = choices.some(([id]) => id === before) ? before : "";
  select.dataset.options = signature;
}
function fillSelect(select, choices, value) {
  select.replaceChildren(...choices.map(([id, label]) => new Option(label, id)));
  select.value = choices.some(([id]) => id === value) ? value : choices[0]?.[0] || "";
}
const errorCopy = (e) => e.detail ?? e.message;
const fmtTime = (iso) => {
  if (!iso) return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return String(iso);
  try {
    return new Intl.DateTimeFormat(document.documentElement.lang === "fa" ? "fa-IR" : "en-US", {
      dateStyle: "medium",
      timeStyle: "short",
    }).format(d);
  } catch {
    return d.toLocaleString();
  }
};
const fmtNumber = (value, opts) => {
  try {
    return new Intl.NumberFormat(document.documentElement.lang === "fa" ? "fa-IR" : "en-US", opts).format(value);
  } catch {
    return String(value);
  }
};
// Call one desk endpoint with a bounded timeout. A timed-out mutation reports an unknown outcome.
// Identical concurrent GETs share one request so page refresh and manual actions never double-fetch.
const inFlightGets = new Map();
async function api(path, data, opts = {}) {
  if (data === undefined) {
    const existing = inFlightGets.get(path);
    if (existing) return existing;
    const pending = request(path, data, opts).finally(() => inFlightGets.delete(path));
    inFlightGets.set(path, pending);
    return pending;
  }
  return request(path, data, opts);
}
async function request(path, data, opts = {}) {
  let res, value;
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), opts.timeout ?? 25000);
  try {
    res = await fetch(path, {
      method: data === undefined ? "GET" : "POST",
      cache: "no-store",
      signal: controller.signal,
      headers: {
        "Accept-Language": document.documentElement.lang,
        ...(data === undefined ? {} : { "Content-Type": "application/json" }),
      },
      body: data === undefined ? undefined : JSON.stringify(data),
    });
    value = await res.json();
  } catch (e) {
    const detail = controller.signal.aborted
      ? copy(data === undefined ? "msg.readTimeout" : "msg.timeoutUnknown")
      : copy("msg.network");
    throw Object.assign(new Error(), { detail });
  } finally {
    clearTimeout(timeout);
  }
  if (!res.ok) throw Object.assign(new Error(value?.error || `HTTP ${res.status}`), { detail: value?.i18n });
  if (value === null || typeof value !== "object" || Array.isArray(value)) {
    throw Object.assign(new Error(), { detail: copy("msg.invalidResponse") });
  }
  return value;
}
const canWrite = () => local && !demoMode && !!company &&
  online !== false && !staleDatasets.has("agents");

// --- Navigation and appearance ------------------------------------------------
function go(tab) {
  if (!CAN_PAGES.includes(tab)) tab = "overview";
  const changed = currentTab !== tab;
  currentTab = tab;
  document.querySelectorAll("[data-page]").forEach((n) => (n.hidden = n.dataset.page !== tab));
  document.querySelectorAll("[data-tab]").forEach((n) => {
    n.classList.toggle("selected", n.dataset.tab === tab);
    if (n.dataset.tab === tab) n.setAttribute("aria-current", "page");
    else n.removeAttribute("aria-current");
  });
  if (tab === "agents" && $("mode").value === "agent" && targetListState === "initial" && local) scan();
  if (tab === "settings") {
    renderSettings();
    if (changed) checkDashboardRestart();
  }
  if (tab === "projects") renderProjects();
  if (tab === "overview") renderOverview();
  if (changed && tab === "guide") $("workGuideTitle").focus();
  if (changed && tab !== "guide" && !demoMode) refresh(false, true);
}
function goSettingsTests() {
  go("settings");
  requestAnimationFrame(() => {
    const box = $("connTests");
    if (box) {
      box.scrollIntoView({ block: "start" });
      const header = document.querySelector("header.top");
      const top = header ? header.getBoundingClientRect().bottom : 0;
      const rect = box.getBoundingClientRect();
      if (rect.top < top + 8) window.scrollBy(0, rect.top - top - 16);
    }
    $("testPaperclip")?.focus({ preventScroll: true });
  });
}
const paletteWhitelist = [
  "indigo", "teal", "amber", "rose", "emerald", "slate",
  "cyrus-gold", "sapphire", "amethyst", "copper", "forest", "aurora",
];
const darkQuery = window.matchMedia ? window.matchMedia("(prefers-color-scheme: dark)") : null;
function applyAppearance(remember = true) {
  const mode = ["system", "light", "dark"].includes(appModeChoice) ? appModeChoice : "system";
  const palette = paletteWhitelist.includes(appPalette) ? appPalette : "cyrus-gold";
  const dark = mode === "dark" || (mode === "system" && darkQuery?.matches);
  const root = document.documentElement;
  root.dataset.mode = dark ? "dark" : "light";
  root.dataset.theme = palette;
  root.dataset.modeChoice = mode;
  root.dataset.motion = reduceMotion ? "off" : "on";
  document.querySelectorAll("[data-mode-choice]").forEach((b) =>
    b.setAttribute("aria-pressed", String(b.dataset.modeChoice === mode)),
  );
  document.querySelectorAll("[data-palette]").forEach((b) =>
    b.setAttribute("aria-pressed", String(b.dataset.palette === palette)),
  );
  $("reducedMotionToggle").setAttribute("aria-pressed", String(reduceMotion));
  if (remember) {
    try {
      localStorage.setItem("cyrusasha.desk.mode", mode);
      localStorage.setItem("cyrusasha.desk.palette", palette);
      localStorage.setItem("cyrusasha.desk.motion", reduceMotion ? "off" : "on");
    } catch {
      /* storage is optional */
    }
  }
}
function loadAppearance() {
  try {
    appModeChoice = localStorage.getItem("cyrusasha.desk.mode") || "system";
    appPalette = localStorage.getItem("cyrusasha.desk.palette") || "cyrus-gold";
    reduceMotion = localStorage.getItem("cyrusasha.desk.motion") === "off";
  } catch {
    /* defaults */
  }
  if (!["system", "light", "dark"].includes(appModeChoice)) appModeChoice = "system";
  if (!paletteWhitelist.includes(appPalette)) appPalette = "cyrus-gold";
  applyAppearance(false);
}
function fitAppearancePanel() {
  const panel = $("appearancePanel");
  if (panel.hidden) return;
  const viewport = window.visualViewport;
  const bottom = viewport ? viewport.offsetTop + viewport.height : window.innerHeight;
  const available = Math.max(0, Math.floor(bottom - panel.getBoundingClientRect().top - 10));
  panel.style.maxHeight = available + "px";
}
function toggleAppearance(open) {
  const panel = $("appearancePanel");
  const show = open ?? panel.hidden;
  panel.hidden = !show;
  $("appearanceBtn").setAttribute("aria-expanded", String(show));
  if (show) {
    panel.scrollTop = 0;
    fitAppearancePanel();
  }
}
function wireAppearance() {
  loadAppearance();
  document.querySelectorAll("[data-mode-choice]").forEach(
    (b) =>
      (b.onclick = () => {
        appModeChoice = b.dataset.modeChoice;
        applyAppearance();
      }),
  );
  document.querySelectorAll("[data-palette]").forEach(
    (b) =>
      (b.onclick = () => {
        appPalette = b.dataset.palette;
        applyAppearance();
      }),
  );
  $("reducedMotionToggle").onclick = () => {
    reduceMotion = !reduceMotion;
    applyAppearance();
  };
  $("appearanceBtn").onclick = () => toggleAppearance();
  $("openAppearance").onclick = () => {
    toggleAppearance(true);
    $("appearanceBtn").focus();
  };
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !$("appearancePanel").hidden) {
      e.preventDefault();
      toggleAppearance(false);
      $("appearanceBtn").focus();
    }
  });
  function closeAppearanceOutside(e) {
    if ($("appearancePanel").hidden) return;
    if (e.target.closest("#appearancePanel, #appearanceBtn")) return;
    toggleAppearance(false);
  }
  document.addEventListener("click", closeAppearanceOutside);
  document.addEventListener("focusin", closeAppearanceOutside);
  window.addEventListener("resize", fitAppearancePanel);
  window.visualViewport?.addEventListener("resize", fitAppearancePanel);
  if (typeof ResizeObserver !== "undefined") {
    new ResizeObserver(fitAppearancePanel).observe($("appearanceBtn").closest(".top-inner"));
  }
  darkQuery?.addEventListener?.("change", () => {
    if (appModeChoice === "system") applyAppearance(false);
  });
  if (window.matchMedia?.("(prefers-reduced-motion: reduce)").addEventListener) {
    // OS preference is honoured in CSS; keep the explicit toggle independent.
  }
}

// --- Data refresh -------------------------------------------------------------
// Each page fetches only the data it shows; failures keep the last valid data
// and mark it stale instead of clearing tables. Polling slows down when offline.
const PAGE_ENDPOINTS = {
  overview: ["health", "agents", "tickets", "projects", "runs", "discovery"],
  projects: ["projects", "tickets", "agents", "runs", "settings"],
  agents: ["agents", "settings", "discovery"],
  tasks: ["tickets", "agents", "runs"],
  settings: ["settings"],
  guide: [],
};
function endpointRequest(name) {
  if (name === "health") return api("/health", undefined, { timeout: 8000 });
  if (name === "agents") return api("/api/agents");
  if (name === "tickets") return api("/api/tickets");
  if (name === "projects") return api("/api/projects");
  if (name === "runs") return api("/api/runs");
  if (name === "discovery") return api("/api/herdr/discovery", undefined, { timeout: 15000 });
  return api("/api/settings");
}
function scheduleAutoRefresh() {
  clearTimeout(autoTimer);
  if (demoMode || document.hidden) return;
  const offline = online === false || staleDatasets.size > 0;
  const delay = offline
    ? Math.min(60000, 15000 * 2 ** Math.min(onlineStreak, 2))
    : currentTab === "settings"
      ? 30000
      : 10000;
  autoTimer = setTimeout(() => {
    if (!document.hidden && !demoMode) refresh();
  }, delay);
}
async function refresh(userRequested = false, replace = false) {
  if (demoMode) {
    applyDemo();
    render();
    return;
  }
  if (loading && !replace) {
    refreshQueued = true;
    return;
  }
  clearTimeout(autoTimer);
  const epoch = ++refreshEpoch;
  refreshQueued = false;
  loading = true;
  $("refresh").disabled = true;
  const errors = [];
  const endpoints = (PAGE_ENDPOINTS[currentTab] || PAGE_ENDPOINTS.overview).filter((n) => n !== "discovery");
  if (!endpoints.includes("health")) endpoints.push("health");
  const hasLocalProbe = local || currentTab === "overview" || currentTab === "agents";
  // Header status shares the live discovery cache and never adds rapid polling.
  // Manual refresh is immediate; normal page/interval refreshes are rate-limited.
  if (hasLocalProbe && (userRequested || Date.now() - lastHerdrHeaderAttempt >= 45000))
    endpoints.push("discovery");
  try {
    const names = endpoints.filter((n) => !(n === "discovery" && discoveryBusy));
    if (names.includes("discovery")) lastHerdrHeaderAttempt = Date.now();
    const results = await Promise.allSettled(names.map(async (name) => {
      const value = await endpointRequest(name);
      const list = { agents: "agents", tickets: "tickets", projects: "projects", runs: "runs" }[name];
      if ((list && (!Array.isArray(value[list]) || value[list].some((row) => !row || typeof row !== "object" || Array.isArray(row)))) ||
          (name === "health" && typeof value.paperclip !== "boolean") ||
          (name === "settings" && (!value.groups || typeof value.groups !== "object"))) {
        throw Object.assign(new Error(), { detail: copy("msg.invalidResponse") });
      }
      return value;
    }));
    // A late response must not repaint another tab or replace demo data.
    if (epoch !== refreshEpoch || demoMode) return;
    const byName = Object.fromEntries(names.map((name, i) => [name, results[i]]));
    const health = byName.health;
    online = health.status === "fulfilled" && health.value.paperclip;
    lastHealthAt = new Date().toISOString();
    if (online) markFresh("health");
    else {
      markStale("health");
      errors.push(health.status === "rejected" ? errorCopy(health.reason) : copy("msg.offline"));
    }
    if (byName.agents) {
      if (byName.agents.status === "fulfilled") {
        rosterProblem = null;
        members = byName.agents.value.agents;
        company = byName.agents.value.company;
        local = byName.agents.value.localControl;
        markFresh("agents");
      } else {
        // Keep the last valid roster/company; local settings stay reachable.
        markStale("agents");
        rosterProblem = errorCopy(byName.agents.reason);
        errors.push(rosterProblem);
      }
    }
    if (byName.settings) {
      if (byName.settings.status === "fulfilled") {
        settingsSnapshot = byName.settings.value;
        lastSettingsError = null;
        const wasLocal = local;
        local = true;
        if (!wasLocal && currentTab === "settings") checkDashboardRestart();
        markFresh("settings");
        if (!settingsDirty) populateSettings(settingsSnapshot);
        renderRecentPaths();
      } else {
        lastSettingsError = errorCopy(byName.settings.reason);
        markStale("settings");
        errors.push(lastSettingsError);
      }
    }
    if (byName.tickets) {
      if (byName.tickets.status === "fulfilled") {
        issues = byName.tickets.value.tickets;
        markFresh("tickets");
      } else {
        markStale("tickets");
        errors.push(errorCopy(byName.tickets.reason));
      }
    }
    if (byName.projects) {
      if (byName.projects.status === "fulfilled") {
        projects = byName.projects.value.projects || [];
        paperclipProjects = byName.projects.value.paperclipProjects || [];
        markFresh("projects");
      } else {
        markStale("projects");
        errors.push(errorCopy(byName.projects.reason));
      }
    }
    if (byName.runs) {
      if (byName.runs.status === "fulfilled") {
        const value = byName.runs.value;
        if (value.available === true) {
          runs = value.runs || [];
          runsAvailable = true;
          markFresh("runs");
        } else {
          // Keep the last valid run list; show stale and the honest unavailable label.
          runsAvailable = false;
          markStale("runs");
        }
      } else {
        runsAvailable = false;
        markStale("runs");
        errors.push(errorCopy(byName.runs.reason));
      }
    }
    if (byName.discovery) {
      if (byName.discovery.status === "fulfilled") {
        discoveryState = byName.discovery.value;
        discoveryError = null;
        markFresh("discovery");
      } else {
        // Herdr is optional: keep the last snapshot and explain the failure inline, not as a page error.
        discoveryError = errorCopy(byName.discovery.reason);
      }
    }
    if (company && !local && byName.settings) errors.push(copy("msg.readOnly"));
    if (staleDatasets.size) onlineStreak += 1;
    else onlineStreak = 0;
  } catch (e) {
    online = false;
    markStale("health");
    onlineStreak += 1;
    errors.push(errorCopy(e));
    if (!lastHealthAt) lastHealthAt = new Date().toISOString();
  } finally {
    if (epoch === refreshEpoch) {
      loading = false;
      $("refresh").disabled = false;
    }
  }
  const unique = errors.filter((e, i) => errors.findIndex((other) => text(e) === text(other)) === i);
  message("notice", unique.flatMap((e, i) => (i ? ["\n", e] : [e])), true);
  try {
    render();
  } finally {
    if (refreshQueued) refresh();
    else scheduleAutoRefresh();
  }
}

// --- Run helpers --------------------------------------------------------------
function runStatusLabel(r) {
  if (!r || r.uncertain) return t("run.statusUnknown");
  const map = {
    succeeded: "run.statusSucceeded",
    completed: "run.statusSucceeded",
    done: "run.statusSucceeded",
    failed: "run.statusFailed",
    error: "run.statusFailed",
    cancelled: "run.statusCancelled",
    canceled: "run.statusCancelled",
    running: "run.statusRunning",
    in_progress: "run.statusRunning",
    queued: "run.statusQueued",
    pending: "run.statusQueued",
  };
  const key = map[String(r.status || "").toLowerCase()];
  return key ? t(key) : t("run.statusUnknown");
}
function runCostText(r) {
  if (!r || !r.costKnown || typeof r.costUsd !== "number") return t("run.costUnknown");
  return "$" + fmtNumber(r.costUsd, { minimumFractionDigits: 2, maximumFractionDigits: 4 });
}
function runUsageText(r) {
  if (!r || !r.usageKnown) return t("run.usageUnknown");
  return t("run.usageLine", {
    input: r.inputTokens ?? "—",
    output: r.outputTokens ?? "—",
  });
}
function latestRunForIssue(issueId) {
  return (
    runs
      .filter((r) => r.issueId === issueId)
      .sort((a, b) => String(b.startedAt || b.createdAt || "").localeCompare(String(a.startedAt || a.createdAt || "")))[0] || null
  );
}
function projectIssues(projectId) {
  return projectId ? issues.filter((i) => i.projectId === projectId) : [];
}
function projectLastRun(projectId) {
  const ids = new Set(projectIssues(projectId).map((i) => i.id));
  return (
    runs
      .filter((r) => ids.has(r.issueId))
      .sort((a, b) => String(b.startedAt || b.createdAt || "").localeCompare(String(a.startedAt || a.createdAt || "")))[0] || null
  );
}
function projectNameFor(projectId) {
  const p = projects.find((row) => row.paperclipProjectId === projectId);
  return p?.paperclipProjectName || p?.name || projectId || "—";
}

// --- Overview ----------------------------------------------------------------
function testResultView(service) {
  const r = testResults[service];
  if (!r) return null;
  const line = [text(r.detail), fmtTime(r.checkedAt)].filter(Boolean).join(" · ");
  const span = el("span", "test-result " + (r.ok ? "ok" : "fail"), line);
  span.dir = "auto";
  return span;
}
function testButton(service, label = "conn.test") {
  const key = "test:" + service;
  const b = btn(t(label), () => testConnection(service));
  b.disabled = demoMode || !local || inFlight.has(key);
  return b;
}
function renderConnections() {
  const grid = $("connectionGrid");
  if (!grid) return;
  grid.replaceChildren();
  const demo = demoMode;
  const cards = [
    {
      service: "paperclip",
      title: "Paperclip",
      ok: demo ? null : online === true ? true : online === false ? false : null,
      checked: demo ? null : lastHealthAt,
      detail: demo
        ? copy("conn.demoNote")
        : online === null
          ? copy("conn.notChecked")
          : online
            ? copy("conn.paperclipReady")
            : copy("conn.paperclipDown"),
      testable: true,
    },
    {
      service: "herdr",
      title: "Herdr",
      ok: demo ? null : testResults.herdr ? testResults.herdr.ok : null,
      checked: demo ? null : testResults.herdr?.checkedAt || null,
      detail: demo ? copy("conn.demoNote") : testResults.herdr ? null : copy("conn.notChecked"),
      testable: true,
    },
    {
      service: "openclaw",
      title: "OpenClaw / Model",
      ok: demo ? null : testResults.openclaw ? testResults.openclaw.ok : null,
      checked: demo ? null : testResults.openclaw?.checkedAt || null,
      detail: demo
        ? copy("conn.demoNote")
        : testResults.openclaw
          ? null
          : settingsSnapshot?.groups?.openclaw?.endpoint
            ? copy("conn.notChecked")
            : copy("conn.notConfigured"),
      testable: true,
    },
  ];
  for (const card of cards) {
    const box = el("div", "conn-card");
    const head = el("header");
    head.append(el("b", "", card.title));
    const state =
      card.ok === true
        ? el("span", "status idle", t("conn.stateOk"))
        : card.ok === false
          ? el("span", "status blocked", t("conn.stateFail"))
          : el("span", "status", t("conn.stateUnchecked"));
    head.append(state);
    box.append(head);
    if (card.service === "paperclip" || demo) box.append(el("small", "", card.detail));
    else if (testResults[card.service]) box.append(testResultView(card.service));
    else box.append(el("small", "", card.detail));
    if (card.checked) box.append(el("small", "", copy("conn.checkedAt", { time: fmtTime(card.checked) })));
    if (card.service === "herdr") box.append(el("small", "", t("conn.portNote")));
    // Cards only link to the single connection-tests section in Settings.
    const link = btn(t("conn.openTests"), () => goSettingsTests(), "link");
    box.append(link);
    grid.append(box);
  }
}
function renderNextStep() {
  const box = $("nextStep");
  if (!box) return;
  box.replaceChildren();
  let card;
  const make = (titleKey, bodyKey, actionLabel, action) => {
    card = el("div", "next-card");
    card.append(el("b", "", t(titleKey)), el("small", "", t(bodyKey)));
    if (actionLabel && action) {
      const b = btn(t(actionLabel), action, "primary");
      b.style.marginTop = "8px";
      card.append(b);
    }
  };
  if (demoMode) {
    make("overview.nextDemo", "overview.nextDemoHint", "demo.exit", () => exitDemo());
  } else if (!company) {
    make("overview.nextConnect", "overview.nextConnectHint", "overview.openSettings", () => go("settings"));
  } else if (!projects.length) {
    make("overview.nextScan", "overview.nextScanHint", "overview.ctaScan", () => go("projects"));
  } else if (!members.length) {
    make("overview.nextAgent", "overview.nextAgentHint", "side.manage", () => go("agents"));
  } else if (issues.some((i) => i.status === "in_review")) {
    make("overview.nextReview", "overview.nextReviewHint", "nav.tasks", () => go("tasks"));
  } else if (issues.some((i) => i.status === "backlog")) {
    make("overview.nextRelease", "overview.nextReleaseHint", "overview.openTasks", () => go("tasks"));
  } else if (issues.some((i) => i.status === "blocked")) {
    make("overview.nextBlocked", "overview.nextBlockedHint", "overview.openTasks", () => go("tasks"));
  } else {
    make("overview.nextIdle", "overview.nextIdleHint");
  }
  box.append(card);
}
function issueStamp(issue) {
  const run = latestRunForIssue(issue.id);
  return issue.updatedAt || issue.createdAt || run?.finishedAt || run?.startedAt || run?.createdAt || "";
}
function runStamp(run) {
  return run.finishedAt || run.startedAt || run.createdAt || "";
}
function ticketAnchor(issue) {
  if (!company?.boardUrl || !issue) return null;
  const a = el(
    "a",
    "link",
    t("overview.ticketLabel", { id: ref(issue) }) + " ↗",
  );
  a.href = company.boardUrl + "/issues/" + encodeURIComponent(ref(issue));
  a.target = "_blank";
  a.rel = "noopener noreferrer";
  return a;
}
function queueRow({ title, reason, time, action, extra }) {
  const row = el("div", "queue-item");
  const info = el("div", "queue-info");
  const head = el("b", "", title);
  head.dir = "auto";
  info.append(head, el("small", "", reason));
  if (extra) info.append(extra);
  info.append(
    el(
      "small",
      "queue-time",
      time ? t("overview.lastState", { time: fmtTime(time) }) : t("overview.never"),
    ),
  );
  row.append(info);
  const actions = el("div", "task-actions");
  if (action) actions.append(action);
  row.append(actions);
  return row;
}
function queueGroup(key, titleKey, rows) {
  const group = el("section", "queue-group");
  group.dataset.group = key;
  const head = el("div", "queue-head");
  head.append(el("h3", "", t(titleKey)), el("span", "tab-count", text(rows.length)));
  group.append(head);
  if (!rows.length) group.append(el("div", "empty", t("overview.queueEmpty")));
  else rows.forEach((row) => group.append(row));
  return group;
}
async function checkRunStatus(run) {
  const key = "run:" + run.id;
  if (inFlight.has(key)) return;
  inFlight.add(key);
  render();
  try {
    const data = await api("/api/runs", undefined, { timeout: 15000 });
    if (data.available === true) {
      runs = data.runs || [];
      runsAvailable = true;
      markFresh("runs");
    }
    const fresh = runs.find((r) => r.id === run.id) || latestRunForIssue(run.issueId) || run;
    message(
      "actionFeedback",
      copy("overview.checkingStatusDone", { status: runStatusLabel(fresh) }),
    );
  } catch (e) {
    message("actionFeedback", errorCopy(e), true);
  } finally {
    inFlight.delete(key);
    render();
  }
}
function renderWaiting() {
  const box = $("waitingList");
  if (!box) return;
  box.replaceChildren();
  const reviewRows = [];
  const blockedRows = [];
  const readyRows = [];
  // 1. Waiting for my review
  for (const i of issues.filter((x) => x.status === "in_review")) {
    const owner = memberFor(i.assigneeAgentId);
    const action = company?.boardUrl
      ? boardLink("overview.actionReview", "issues/" + encodeURIComponent(ref(i)))
      : btn(t("overview.actionOpenTasks"), () => go("tasks"), "primary");
    const extra = el(
      "small",
      "queue-meta",
      [ref(i), owner ? t("work.ownerLine", { name: owner.name }) : "", projectNameFor(i.projectId)].filter(Boolean).join(" · "),
    );
    reviewRows.push(queueRow({ title: i.title, reason: t("overview.reasonReview"), time: issueStamp(i), action, extra }));
  }
  // 2. Agent or connection blocked
  for (const i of issues.filter((x) => x.status === "blocked")) {
    const action = company?.boardUrl
      ? boardLink("overview.actionInspect", "issues/" + encodeURIComponent(ref(i)))
      : btn(t("overview.actionOpenTasks"), () => go("tasks"), "primary");
    blockedRows.push(
      queueRow({
        title: i.title,
        reason: t("overview.reasonBlockedTask"),
        time: issueStamp(i),
        action,
        extra: el("small", "queue-meta", ref(i)),
      }),
    );
  }
  for (const r of runs.filter((x) => x.uncertain)) {
    const issue = issues.find((i) => i.id === r.issueId);
    const check = btn(t("overview.actionCheckStatus"), () => checkRunStatus(r), "primary");
    check.disabled = inFlight.has("run:" + r.id);
    const extra = el("small", "queue-meta");
    extra.append(
      t("overview.runIdLabel", { id: r.id || "—" }),
      ...(issue ? [" · ", ticketAnchor(issue) || document.createTextNode(ref(issue))] : []),
    );
    blockedRows.push(
      queueRow({
        title: issue?.title || r.id,
        reason: t("overview.reasonRunUnknown"),
        time: runStamp(r),
        action: check,
        extra,
      }),
    );
  }
  for (const a of members.filter((x) => x.status === "pending_approval" && !x.verificationFailed)) {
    const action = company?.boardUrl
      ? boardLink("overview.actionApprove", "approvals/pending")
      : btn(t("nav.agents"), () => go("agents"), "primary");
    blockedRows.push(
      queueRow({
        title: a.name,
        reason: t("overview.reasonAgentApproval"),
        time: a.lastCheck?.checkedAt || "",
        action,
      }),
    );
  }
  for (const a of members.filter((x) => x.verificationFailed)) {
    const action = company?.boardUrl
      ? boardLink("team.configureTest", "agents/" + encodeURIComponent(a.id) + "/runtime")
      : btn(t("nav.agents"), () => go("agents"), "primary");
    blockedRows.push(
      queueRow({
        title: a.name,
        reason: t("overview.reasonAgentVerify"),
        time: a.lastCheck?.checkedAt || "",
        action,
      }),
    );
  }
  for (const a of members.filter(
    (x) =>
      !x.verificationFailed &&
      x.status !== "pending_approval" &&
      ["paused", "terminated", "error", "blocked"].includes(x.status),
  )) {
    blockedRows.push(
      queueRow({
        title: a.name,
        reason: t("overview.reasonAgentPaused"),
        time: a.lastCheck?.checkedAt || "",
        action: btn(t("nav.agents"), () => go("agents"), "primary"),
      }),
    );
  }
  if (online === false) {
    blockedRows.push(
      queueRow({
        title: "Paperclip",
        reason: t("overview.reasonPaperclipOffline"),
        time: lastHealthAt || "",
        action: btn(t("overview.actionSettings"), () => goSettingsTests(), "primary"),
      }),
    );
  }
  for (const service of ["paperclip", "herdr", "openclaw"]) {
    const r = testResults[service];
    if (!r || r.ok) continue;
    if (service === "paperclip" && online === false) continue;
    const title = service === "openclaw" ? "OpenClaw / Model" : service === "herdr" ? "Herdr" : "Paperclip";
    blockedRows.push(
      queueRow({
        title,
        reason: t("overview.reasonConnFail"),
        time: r.checkedAt || "",
        action: btn(t("overview.actionSettings"), () => goSettingsTests(), "primary"),
      }),
    );
  }
  // 3. Ready to send (draft in backlog with an eligible owner and no uncertain run)
  for (const i of issues.filter((x) => x.status === "backlog")) {
    const owner = memberFor(i.assigneeAgentId);
    if (!owner || !eligible(owner)) continue;
    if (latestRunForIssue(i.id)?.uncertain) continue;
    const action = canWrite()
      ? btn(t("overview.actionRelease"), () => advance(i, "release"), "primary")
      : btn(t("overview.actionOpenTasks"), () => go("tasks"), "primary");
    readyRows.push(
      queueRow({
        title: i.title,
        reason: t("overview.reasonReady"),
        time: issueStamp(i),
        action,
        extra: el(
          "small",
          "queue-meta",
          [ref(i), t("work.ownerLine", { name: owner.name }), projectNameFor(i.projectId)].filter(Boolean).join(" · "),
        ),
      }),
    );
  }
  box.append(
    queueGroup("review", "overview.groupReview", reviewRows),
    queueGroup("blocked", "overview.groupBlocked", blockedRows),
    queueGroup("ready", "overview.groupReady", readyRows),
  );
}
// --- Herdr live discovery (read-only reconciliation with the Paperclip roster) ---
function discoveryReason(row) {
  if (!row) return "";
  return row.i18n ? text(row.i18n) : row.error || "";
}
function bindingForTarget(row) {
  const bindings = discoveryState?.bindings || [];
  return (
    bindings.find((b) => b.identity && b.identity === row.identity && b.state === "ok") || null
  );
}
function readinessChip(value) {
  const level = ["ready", "onboarding", "blocked", "busy", "unknown"].includes(value)
    ? value
    : "unknown";
  const chip = el("span", "chip readiness readiness-" + level, copy(`discovery.readiness.${level}`));
  chip.dataset.readiness = level;
  return chip;
}
function renderHerdrDiscovery() {
  const list = $("discoveryList");
  if (!list) return;
  // Delta guard: skip rebuilding the panel when nothing it shows has changed.
  const signature = JSON.stringify([
    document.documentElement.lang,
    demoMode,
    local,
    canWrite(),
    discoveryBusy,
    discoveryError,
    discoveryState,
  ]);
  if (list.dataset.signature === signature) return;
  list.dataset.signature = signature;
  const stamp = $("discoveryStamp"),
    summary = $("discoverySummary"),
    brokenBox = $("bindingList"),
    legacyBox = $("legacyBox"),
    refreshBtn = $("discoveryRefresh");
  const panel = $("discoveryPanel");
  if (panel) panel.setAttribute("aria-busy", String(discoveryBusy));
  if (refreshBtn) {
    refreshBtn.disabled = discoveryBusy || demoMode || !local;
    refreshBtn.textContent = t(discoveryBusy ? "discovery.refreshing" : "discovery.refresh");
  }
  summary.replaceChildren();
  brokenBox.replaceChildren();
  brokenBox.hidden = true;
  legacyBox.replaceChildren();
  legacyBox.hidden = true;
  list.replaceChildren();
  if (demoMode) {
    stamp.textContent = t("discovery.demo");
    list.append(el("div", "empty", t("discovery.demo")));
    return;
  }
  if (!discoveryState) {
    stamp.textContent = discoveryBusy
      ? t("discovery.refreshing")
      : discoveryError
        ? t("discovery.error", { reason: discoveryError })
        : "";
    return;
  }
  const state = discoveryState;
  const c = state.counts || {};
  stamp.textContent =
    t("discovery.stamp", { time: fmtTime(state.discoveredAt) }) +
    (discoveryBusy ? " · " + t("discovery.refreshing") : "") +
    (discoveryError ? " · " + t("discovery.error", { reason: discoveryError }) : "");
  summary.append(
    el(
      "p",
      "hint",
      copy("discovery.summary", {
        targets: c.targets || 0,
        ready: c.readyTargets || 0,
        unbound: c.unbound || 0,
        broken: c.broken || 0,
      }),
    ),
  );
  if (state.paperclip_online === false) summary.append(el("p", "message warn", copy("discovery.paperclipOffline")));
  for (const err of state.errors || []) {
    summary.append(
      el(
        "p",
        "message warn",
        copy("discovery.sessionError", { session: err.session, reason: discoveryReason(err) }),
      ),
    );
  }
  const rows = state.targets || [];
  if (!rows.length) list.append(el("div", "empty", t("discovery.empty")));
  else {
    const wrap = el("div", "table-wrap");
    wrap.tabIndex = 0;
    wrap.setAttribute("role", "region");
    wrap.setAttribute("aria-label", t("discovery.title"));
    const table = el("table", "data-table");
    const head = el("tr");
    [
      "discovery.colTarget",
      "discovery.colSession",
      "discovery.colKind",
      "discovery.colReadiness",
      "discovery.colBinding",
      "discovery.colAction",
    ].forEach((k) => head.append(el("th", "", t(k))));
    table.append(el("thead"));
    table.tHead.append(head);
    const body = el("tbody");
    for (const row of rows) {
      const tr = el("tr");
      tr.dataset.identity = row.identity || "";
      tr.dataset.readiness = row.readiness || "unknown";
      const targetCell = el("td");
      const name = el("b", "", row.target);
      name.dir = "auto";
      targetCell.append(name);
      if (row.terminal) targetCell.append(el("small", "mono", row.terminal));
      tr.append(targetCell);
      tr.append(el("td", "mono", row.session || "—"));
      const kindCell = el("td");
      kindCell.append(el("span", "", row.kind || "—"));
      kindCell.append(
        el(
          "small",
          "",
          row.adapterKnown
            ? copy("discovery.adapterKnown", { adapter: row.adapterType })
            : copy("discovery.adapterUnknown", { kind: row.kind || "?" }),
        ),
      );
      if (row.adapterKnown === false)
        kindCell.append(
          el("small", "warn-text", copy("discovery.stalled.unknown_kind", { kind: row.kind || "?" })),
        );
      tr.append(kindCell);
      const readyCell = el("td");
      readyCell.append(readinessChip(row.readiness));
      tr.append(readyCell);
      const bound = bindingForTarget(row);
      const bindCell = el("td");
      bindCell.append(
        el(
          "span",
          "chip " + (bound ? "ok" : "warn"),
          bound
            ? copy("discovery.bound", { name: bound.agentName || bound.agentId })
            : copy("discovery.unbound"),
        ),
      );
      tr.append(bindCell);
      const actionCell = el("td");
      if (bound) actionCell.append(el("span", "muted", "—"));
      else {
        const quick = btn(t("discovery.enroll"), () => quickEnroll(row));
        quick.disabled = !canWrite() || discoveryBusy || !["ready", "unknown"].includes(row.readiness);
        quick.setAttribute("aria-label", t("discovery.enroll") + " · " + row.target);
        actionCell.append(quick);
      }
      tr.append(actionCell);
      body.append(tr);
    }
    table.append(body);
    wrap.append(table);
    list.append(wrap);
  }
  const broken = (state.bindings || []).filter((b) => b.state !== "ok");
  if (broken.length) {
    brokenBox.hidden = false;
    brokenBox.append(el("h3", "", t("discovery.brokenTitle")));
    const ul = el("ul", "plain-list");
    for (const b of broken) {
      const li = el("li", "message warn");
      li.dataset.state = b.state;
      li.append(
        el("b", "", b.agentName || b.agentId || "—"),
        " ",
        copy(`discovery.broken.${b.state}`, {
          target: b.target || "—",
          session: b.session || "—",
        }),
      );
      ul.append(li);
    }
    brokenBox.append(ul);
  }
  const legacy = state.legacy || [];
  if (legacy.length) {
    legacyBox.hidden = false;
    legacyBox.append(
      el("h3", "", t("discovery.legacyTitle")),
      el("p", "hint", copy("discovery.legacyHint")),
      el("p", "hint", copy("discovery.migrationNote")),
    );
    const ul = el("ul", "plain-list");
    for (const row of legacy) {
      const li = el("li", "legacy-row");
      li.dataset.state = row.state;
      li.append(
        el("span", "mono", row.key),
        " → ",
        el("span", "mono", row.mappedTarget || "—"),
        " · ",
        el("span", "", row.memberName || "—"),
        " · ",
        el("span", "chip legacy-" + row.state, copy(`discovery.legacy.${row.state}`)),
      );
      if (row.session) li.append(" · ", el("span", "mono", row.session));
      if (["ready", "matched"].includes(row.state) && row.memberId && row.session && row.target) {
        const migrate = btn(t("discovery.migrate"), () => migrateLegacy(row));
        migrate.disabled = !canWrite() || discoveryBusy;
        migrate.setAttribute("aria-label", t("discovery.migrate") + " · " + (row.memberName || row.key));
        li.append(" ", migrate);
      }
      ul.append(li);
    }
    legacyBox.append(ul);
  }
}
async function migrateLegacy(row) {
  if (discoveryBusy || !canWrite() || !company || !row.memberId) return;
  if (
    !confirm(
      t("discovery.confirmMigrate", {
        member: row.memberName || row.memberId,
        session: row.session || "—",
        target: row.target || row.mappedTarget || "—",
        kind: row.kind || "—",
      }),
    )
  )
    return;
  discoveryBusy = true;
  renderHerdrDiscovery();
  try {
    const r = await api("/api/herdr/migrate-legacy", {
      companyId: company.id,
      agentId: row.memberId,
      session: row.session,
      target: row.target,
      terminal: row.terminal || "",
      kind: row.kind,
    });
    message("discoveryFeedback", copy("discovery.migrated", { name: r.agent?.name || row.memberName || row.memberId }));
    discoveryBusy = false;
    await refreshDiscovery(true);
    await refresh();
  } catch (e) {
    message("discoveryFeedback", errorCopy(e), true);
  } finally {
    discoveryBusy = false;
    renderHerdrDiscovery();
  }
}
async function refreshDiscovery(force = false) {
  if (discoveryBusy || demoMode || !local) return;
  discoveryBusy = true;
  discoveryError = null;
  renderHerdrDiscovery();
  try {
    lastHerdrHeaderAttempt = Date.now();
    discoveryState = await api(
      "/api/herdr/discovery" + (force ? "?refresh=1" : ""),
      undefined,
      { timeout: 15000 },
    );
    markFresh("discovery");
  } catch (e) {
    discoveryError = errorCopy(e);
  } finally {
    discoveryBusy = false;
    renderHerdrDiscovery();
    renderHerdrHeader();
  }
}
async function quickEnroll(row) {
  if (discoveryBusy || !canWrite() || !company) return;
  if (!confirm(t("discovery.confirmEnroll", { target: row.target, session: row.session }))) return;
  discoveryBusy = true;
  renderHerdrDiscovery();
  try {
    const r = await api("/api/team/enroll", {
      companyId: company.id,
      name: row.target,
      mode: "agent",
      target: row.target,
      session: row.session,
      terminal: row.terminal || row.target,
      kind: row.kind,
    });
    message("discoveryFeedback", [
      copy(r.existing ? "team.exists" : "team.saved", { name: r.agent.name }),
      " ",
      copy(
        r.needsApproval || r.agent.status === "pending_approval"
          ? "team.approveHint"
          : "team.readyHint",
      ),
    ]);
    discoveryBusy = false;
    await refreshDiscovery(true);
    await refresh();
  } catch (e) {
    message("discoveryFeedback", errorCopy(e), true);
  } finally {
    discoveryBusy = false;
    renderHerdrDiscovery();
  }
}
// --- First-run wizard (Paperclip → company → Herdr → session → target → enroll) ---
function runningHerdrSessions(sessions) {
  return new Set((Array.isArray(sessions) ? sessions : [])
    .filter((s) => s?.running === true && !s.unreachable).map((s) => s.name));
}
function wizardSteps() {
  const c = discoveryState?.counts || {};
  const status = herdrHeaderStatus().state;
  const herdrOk = !["demo", "checking", "missing", "local", "unreachable"].includes(status);
  const running = runningHerdrSessions(discoveryState?.sessions);
  const hasSupportedAgent = Array.isArray(discoveryState?.targets) &&
    discoveryState.targets.some((a) => a?.adapterKnown === true && running.has(a.session));
  return [
    {
      key: "paperclip",
      ok: online === true,
      reason: copy("wizard.reason.paperclipOffline"),
      action: "settings",
    },
    {
      key: "company",
      ok: !!company,
      reason: copy("wizard.reason.noCompany"),
      action: "settings",
    },
    {
      key: "herdr",
      ok: herdrOk,
      reason: copy("wizard.reason.herdrUnavailable", {
        reason: discoveryError || t("state.unknown"),
      }),
      action: "settings",
    },
    {
      key: "session",
      ok: herdrOk && running.size > 0,
      reason: copy(status === "stopped" ? "wizard.reason.sessionStopped" : "wizard.reason.noSession"),
      action: "checkHerdr",
    },
    {
      key: "target",
      ok: herdrOk && hasSupportedAgent,
      reason: copy(status === "partial" ? "wizard.reason.partialTarget" : "wizard.reason.noTarget"),
      action: "checkHerdr",
    },
    {
      key: "enroll",
      ok: (c.linked || 0) > 0,
      reason: copy("wizard.reason.noLinked", { unbound: c.unbound || 0 }),
      action: "agents",
    },
  ];
}
function renderWizard() {
  const panel = $("wizardPanel");
  if (!panel) return;
  const steps = wizardSteps();
  const current = steps.find((step) => !step.ok);
  panel.hidden = demoMode || !current;
  $("optionalHerdr").hidden = panel.hidden;
  const badge = $("wizardBadge"),
    list = $("wizardSteps"),
    actionBox = $("wizardAction");
  list.replaceChildren();
  actionBox.replaceChildren();
  if (!current) {
    badge.textContent = "";
    return;
  }
  const currentIndex = steps.indexOf(current);
  badge.textContent = `${t("wizard.current")} ${text(currentIndex + 1)} / ${text(steps.length)}`;
  steps.forEach((step, index) => {
    const li = el(
      "li",
      "wizard-step " + (step.ok ? "ok" : index === currentIndex ? "current" : "pending"),
    );
    li.dataset.step = step.key;
    li.dataset.state = step.ok ? "ok" : index === currentIndex ? "current" : "pending";
    const mark = el(
      "span",
      "stage " + (step.ok ? "on" : index === currentIndex ? "off" : "na"),
      step.ok ? "✓" : index === currentIndex ? "✕" : "–",
    );
    mark.setAttribute("aria-hidden", "true");
    li.append(mark, el("span", "wizard-label", copy(`wizard.step.${step.key}`)));
    if (!step.ok && index === currentIndex) li.append(el("small", "wizard-reason", step.reason));
    list.append(li);
  });
  actionBox.append(
    btn(
      t(current.action === "checkHerdr" ? "wizard.checkHerdr" :
        current.action === "settings" ? "wizard.openSettings" : "wizard.openAgents"),
      () => current.action === "checkHerdr" ? refresh(true) : go(current.action),
    ),
  );
}
function beginJump(page, id, mode = null) {
  if (mode) {
    $("mode").value = mode;
    // Selecting a route here only changes the form. Herdr discovery remains an explicit check.
    renderMode();
  }
  go(page);
  requestAnimationFrame(() => {
    const target = $(id);
    if (!target || target.closest("[hidden]")) return;
    if (!target.matches("input,select,button,a,[tabindex]")) target.tabIndex = -1;
    target.scrollIntoView({ block: "center" });
    target.focus({ preventScroll: true });
  });
}
function firstCompanyLink() {
  if (rosterProblem?.key !== "err.createCompany") return "";
  try {
    const url = new URL(rosterProblem.vars?.url);
    return ["http:", "https:"].includes(url.protocol) && !url.username && !url.password &&
      !url.search && !url.hash ? url.href : "";
  } catch { return ""; }
}
function openFirstWorkspaceForm() {
  if ($("firstWorkspaceDialog")) return;
  const dialog = el("dialog"), heading = el("h2", "", copy("begin.simpleCreate"));
  dialog.id = "firstWorkspaceDialog";
  heading.id = "firstWorkspaceHeading";
  dialog.setAttribute("aria-labelledby", heading.id);
  const form = el("form"), input = el("input"), label = el("label", "field");
  input.maxLength = 80;
  input.required = true;
  input.dir = "auto";
  label.append(el("span", "", copy("begin.simpleName")), input);
  const feedback = el("p", "hint");
  feedback.setAttribute("role", "status");
  const submit = el("button", "primary", copy("begin.simpleSubmit"));
  submit.type = "submit";
  const cancel = btn(t("begin.simpleCancel"), () => dialog.close());
  const row = el("div", "form-actions");
  row.append(submit, cancel);
  form.append(label, feedback, row);
  dialog.append(heading, el("p", "hint", copy("begin.simpleIntro")), form);
  dialog.addEventListener("close", () => dialog.remove(), { once: true });
  dialog.addEventListener("cancel", (event) => { if (submit.disabled) event.preventDefault(); });
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (submit.disabled || !input.value.trim()) return;
    submit.disabled = cancel.disabled = true;
    feedback.textContent = t("begin.simpleSaving");
    try {
      await api("/api/workspace/first", { name: input.value.trim(), confirm: true });
      dialog.close();
      message("beginFeedback", copy("begin.simpleCreated"));
      await refresh(false, true);
    } catch (error) {
      feedback.textContent = text(errorCopy(error));
      // A refresh is read-only and shows a workspace if the POST actually succeeded.
      await refresh(false, true);
    } finally {
      submit.disabled = cancel.disabled = false;
    }
  });
  document.body.append(dialog);
  dialog.showModal();
  input.focus();
}
function renderBeginGuide() {
  const guide = $("beginGuide"), steps = $("beginSteps"), actions = $("beginAction");
  guide.hidden = demoMode;
  if (demoMode) return;
  const connectionReady = online === true && !!company && !staleDatasets.has("agents");
  const assistantReady = connectionReady && members.some(eligible);
  const projectReady = assistantReady && !staleDatasets.has("projects") && projectChoices().length > 0;
  const companyUrl = firstCompanyLink();
  const simple = rosterProblem?.vars?.simple === true;
  const setupHint = online === null ? "begin.checking" :
    online === false ? "begin.offline" : connectionReady ? "begin.ready" : companyUrl ? "begin.company" : "begin.companyProblem";
  const rows = [
    ["setup", setupHint, connectionReady],
    ["agent", assistantReady ? "begin.agentsReady" : "begin.agentHint", assistantReady],
    ["project", projectReady ? "begin.projectReady" : "begin.projectHint", projectReady],
    ["work", "begin.workHint", false],
  ];
  const next = rows.findIndex((row) => !row[2]);
  const signature = JSON.stringify([rows, local, companyUrl, simple, !!company?.boardUrl, document.documentElement.lang]);
  if (guide.dataset.state === signature) return;
  guide.dataset.state = signature;
  steps.replaceChildren(...rows.map(([key, hint, ready], index) => {
    const row = el("li", "wizard-step " + (ready ? "ok" : index === next ? "current" : "pending"));
    row.dataset.beginStep = key;
    if (index === next) row.setAttribute("aria-current", "step");
    row.append(el("strong", "wizard-label", copy("begin." + key)),
      el("span", "stage", copy(ready ? "begin.done" : index === next ? "begin.next" : "begin.wait")),
      el("small", "wizard-reason", copy(hint)));
    return row;
  }));
  const action = (key, page, id, mode) => {
    const button = btn(t("begin." + key), () => beginJump(page, id, mode));
    button.dataset.beginAction = key;
    return button;
  };
  const buttons = [];
  if (next === 0 && online === true && companyUrl) {
    if (simple) buttons.push(btn(t("begin.simpleCreate"), openFirstWorkspaceForm, "primary"));
    const link = el("a", simple ? "ghost" : "primary", t(simple ? "begin.nativeCreate" : "begin.createCompany"));
    link.href = companyUrl;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    buttons.push(link);
  } else if (next === 0) buttons.push(online === true
    ? action("openSettings", "settings", "settingsPaperclipUrl")
    : action("openServices", "settings", "serviceCenterTitle"));
  if (next === 1) {
    if (local && company?.boardUrl) buttons.push(action("direct", "agents", "mode", "native"));
    if (local) buttons.push(action("manual", "agents", "mode", "manual"), action("terminal", "agents", "mode", "agent"));
    else buttons.push(action("openAgents", "agents", "agentsGrid"));
  }
  if (next === 2) buttons.push(action("openProject", "projects", "pickFolderBtn"));
  if (next === 3) buttons.push(action("openPlan", "projects", "planTitle"), action("openTasks", "tasks", "reviewList"));
  if (next > 1) buttons.push(action("openRoster", "agents", "mode"));
  actions.replaceChildren(...buttons);
}
function renderOverview() {
  if (!$("heroPaperclip")) return;
  $("heroPaperclip").textContent = demoMode
    ? t("demo.badge")
    : t(online === true ? "app.online" : online === false ? "app.offline" : "app.connecting");
  $("heroProjects").textContent = t("overview.projectsCount", { count: projects.length });
  $("heroReview").textContent = t("overview.reviewCount", {
    count: issues.filter((i) => i.status === "in_review").length,
  });
  $("demoTag").hidden = !demoMode;
  renderWaiting();
  renderNextStep();
  renderConnections();
  renderWizard();
  renderBeginGuide();
  // Discovery notice: unbound detected agents or broken bindings need a look.
  const notice = $("overviewDiscovery");
  if (notice) {
    const c = discoveryState?.counts;
    const pending = !demoMode && !!c && (c.unbound > 0 || c.broken > 0);
    notice.hidden = !pending;
    notice.replaceChildren();
    if (pending) {
      const card = (count, key, cls) => {
        const box = el("div", "discovery-card " + cls);
        box.dataset.card = key;
        box.append(el("b", "", count), el("span", "", copy(key)));
        return box;
      };
      notice.append(
        card(c.unbound, "discovery.cardUnbound", "warn"),
        card(c.broken, "discovery.cardBroken", "warn"),
        btn(t("discovery.overviewAction"), () => go("agents")),
      );
    }
  }
  // Compact project overview table.
  const pbox = $("overviewProjects");
  pbox.replaceChildren();
  if (!projects.length) pbox.append(el("div", "empty", t("projects.empty")));
  else {
    const wrap = el("div", "table-wrap");
    const table = el("table", "data-table");
    const head = el("tr");
    ["projects.colProject", "projects.colState", "projects.colReview", "overview.runsTitle"].forEach((k) =>
      head.append(el("th", "", t(k))),
    );
    table.append(el("thead"));
    table.tHead.append(head);
    const body = el("tbody");
    for (const p of projects.slice(0, 5)) {
      const tr = el("tr");
      const nameCell = el("td");
      const b = el("b", "", p.name);
      b.dir = "auto";
      nameCell.append(b, el("small", "mono", p.path));
      tr.append(nameCell);
      tr.append(el("td", "", t("projects.state." + (p.paperclipProjectState || "unverified"))));
      tr.append(el("td", "", text(projectIssues(p.paperclipProjectId).filter((i) => i.status === "in_review").length)));
      const run = projectLastRun(p.paperclipProjectId);
      tr.append(el("td", "", runsAvailable ? (run ? runStatusLabel(run) : t("run.none")) : t("run.unavailable")));
      body.append(tr);
    }
    table.append(body);
    wrap.append(table);
    pbox.append(wrap);
  }
  // Recent runs table.
  const rbox = $("overviewRuns");
  rbox.replaceChildren();
  if (!runsAvailable) rbox.append(el("div", "empty", t("run.unavailable")));
  else if (!runs.length) rbox.append(el("div", "empty", t("run.none")));
  else {
    const wrap = el("div", "table-wrap");
    const table = el("table", "data-table");
    const head = el("tr");
    ["run.colId", "run.colStatus", "run.colTime", "run.colCost"].forEach((k) => head.append(el("th", "", t(k))));
    table.append(el("thead"));
    table.tHead.append(head);
    const body = el("tbody");
    for (const r of runs.slice(0, 5)) {
      const tr = el("tr");
      const idCell = el("td");
      idCell.append(el("span", "mono", r.id || "—"));
      tr.append(idCell);
      tr.append(el("td", "", runStatusLabel(r)));
      tr.append(el("td", "", fmtTime(r.startedAt || r.createdAt || r.finishedAt) || "—"));
      const cost = el("td");
      cost.append(el("span", "", runCostText(r)), el("small", "", runUsageText(r)));
      tr.append(cost);
      body.append(tr);
    }
    table.append(body);
    wrap.append(table);
    rbox.append(wrap);
  }
}

// --- Projects & discovery -----------------------------------------------------
function clearDiscovery() {
  discovery = null;
  discoveryChoice = null;
  renderDiscovery();
}
function renderDiscovery() {
  const results = $("discoverResults");
  const box = $("registerBox");
  if (!results || !box) return;
  results.replaceChildren();
  if (!discovery) {
    results.hidden = true;
    box.hidden = true;
    updateRegisterBox();
    return;
  }
  results.hidden = false;
  const list = el("div", "discover-list");
  if (!discovery.projects.length) {
    list.append(el("div", "empty", t("projects.noneFound")));
  }
  discovery.projects.forEach((candidate, index) => {
    const row = el("label", "discover-item" + (discoveryChoice === index ? " selected" : ""));
    const radio = document.createElement("input");
    radio.type = "radio";
    radio.name = "discoveryChoice";
    radio.value = String(index);
    radio.checked = discoveryChoice === index;
    radio.addEventListener("change", () => {
      discoveryChoice = index;
      results.querySelectorAll(".discover-item").forEach((node, i) => node.classList.toggle("selected", i === index));
      updateRegisterBox(true);
    });
    const grow = el("div", "grow");
    const title = el("b", "", candidate.name);
    title.dir = "auto";
    const path = el("span", "path", candidate.path);
    const meta = el("div", "meta");
    meta.append(
      el(
        "span",
        "status " + (candidate.status === "detected" ? "idle" : "pending_approval"),
        t("projects.confidence." + candidate.status),
      ),
    );
    meta.append(el("small", "", t("projects.markers", { markers: candidate.markers.join(", ") })));
    grow.append(title, path, meta);
    if (candidate.status === "needs_review") grow.append(el("small", "", t("projects.needsReview")));
    row.append(radio, grow);
    list.append(row);
  });
  results.append(list);
  const warningsBox = el("div");
  if (discovery.warnings?.length) {
    const reasons = { denied: "projects.reason.denied", unreadable: "projects.reason.unreadable", unlinked: "projects.reason.unlinked" };
    for (const warn of discovery.warnings.slice(0, 5)) {
      const line = el(
        "div",
        "message warn",
        copy("projects.warning", {
          path: warn.path,
          reason: reasons[warn.reason] ? t(reasons[warn.reason]) : warn.reason,
        }),
      );
      warningsBox.append(line);
    }
  }
  if (discovery.truncated) warningsBox.append(el("div", "message warn", t("projects.truncated")));
  results.append(warningsBox);
  box.hidden = !discovery.projects.length;
  updateRegisterBox();
}
function updateRegisterBox(selectedChanged = false) {
  const box = $("registerBox");
  const btnReg = $("registerProjectBtn");
  if (!box || !btnReg) return;
  const candidate = discovery && discoveryChoice != null ? discovery.projects[discoveryChoice] : null;
  const usable = !!candidate && canWrite() && !registering;
  btnReg.disabled = !usable || !$("registerName").value.trim();
  $("rejectPreview").disabled = registering;
  if (!candidate) {
    $("registerHint").textContent = discovery?.projects?.length ? t("projects.chooseResult") : "";
    return;
  }
  if (selectedChanged || !$("registerName").dataset.touched) $("registerName").value = candidate.name;
  const current = $("registerTarget").value;
  const choices = [["__new__", t("projects.newProject")]].concat(
    paperclipProjects.map((p) => [p.id, p.status ? `${p.name} · ${stateName(p.status)}` : p.name]),
  );
  const existing = paperclipProjects.find(
    (p) => (p.name || "").trim().toLocaleLowerCase() === candidate.name.trim().toLocaleLowerCase(),
  );
  const wanted = selectedChanged ? (existing?.id || "__new__") : current || (existing?.id || "__new__");
  fillSelect($("registerTarget"), choices, wanted);
  $("registerHint").textContent = t(
    $("registerTarget").value === "__new__" ? "projects.registerNewHint" : "projects.registerExistingHint",
  );
}
function renderProjects() {
  if (!$("projectsTable")) return;
  $("projectCount").textContent = text(projects.length);
  const box = $("projectsTable");
  box.replaceChildren();
  if (!projects.length) box.append(el("div", "empty", t("projects.empty")));
  else {
    const wrap = el("div", "table-wrap");
    const table = el("table", "data-table");
    const head = el("tr");
    ["projects.colProject", "projects.colPaperclip", "projects.colRun", "projects.colReview", "projects.colAction"].forEach((k) =>
      head.append(el("th", "", t(k))),
    );
    table.append(el("thead"));
    table.tHead.append(head);
    const body = el("tbody");
    for (const p of projects) {
      const tr = el("tr");
      const nameCell = el("td");
      const b = el("b", "", p.name);
      b.dir = "auto";
      nameCell.append(b, el("span", "mono", p.path), el("small", "", t("projects.markers", { markers: (p.markers || []).join(", ") || "—" })));
      tr.append(nameCell);
      const pc = el("td");
      pc.append(
        el("span", "", p.paperclipProjectName || p.paperclipProject?.name || "—"),
        el("small", "", t("projects.state." + (p.paperclipProjectState || "unverified"))),
      );
      tr.append(pc);
      const managedProject = paperclipProjects.find((item) => item.id === p.paperclipProjectId);
      if (managedProject) pc.append(el("small", "", t("management.projectLead") + ": " +
        (memberFor(managedProject.leadAgentId)?.name || t("management.none"))));
      const run = projectLastRun(p.paperclipProjectId);
      tr.append(
        el(
          "td",
          "",
          runsAvailable
            ? run
              ? `${fmtTime(run.startedAt || run.createdAt)} · ${runStatusLabel(run)}`
              : t("run.none")
            : t("run.unavailable"),
        ),
      );
      const list = projectIssues(p.paperclipProjectId);
      const reviews = list.filter((i) => i.status === "in_review").length;
      tr.append(el("td", "", text(reviews)));
      const actions = el("div", "task-actions");
      actions.append(
        btn(t("projects.newTask"), () => {
          activePlanProject = p.paperclipProjectId || "";
          renderPlanProject();
          $("plannerPanel")?.scrollIntoView({ block: "start" });
          ($("planTitle").hidden ? $("parent") : $("planTitle"))?.focus({ preventScroll: true });
        }),
      );
      actions.append(
        btn(t("projects.viewTasks", { count: list.length }), () => {
          $("filter").value = "";
          $("projectFilter").value = p.paperclipProjectId || "";
          go("tasks");
          renderTasks();
        }),
      );
      if (managedProject && canWrite()) actions.append(btn(t("management.projectLead"), () => projectLeadEditor(managedProject)));
      actions.append(
        btn(t("projects.fixPath"), () => {
          $("relocateDetails").open = true;
          $("relocateSelect").value = p.id;
          $("relocatePath").focus();
        }),
      );
      tr.append(actions);
      body.append(tr);
    }
    table.append(body);
    wrap.append(table);
    box.append(wrap);
  }
  options(
    $("relocateSelect"),
    projects.map((p) => [p.id, `${p.name} — ${p.path}`]),
    t("projects.selectProject"),
  );
  renderDiscovery();
  renderRecentPaths();
}
function renderRecentPaths() {
  const box = $("recentPaths");
  if (!box) return;
  box.replaceChildren();
  const recent = (settingsSnapshot?.groups?.paths?.recent?.length ? settingsSnapshot.groups.paths.recent : recentPaths) || [];
  box.append(el("span", "recent-label", t("projects.recent")));
  if (!recent.length) {
    box.append(el("small", "hint", t("projects.recentEmpty")));
    return;
  }
  for (const path of recent.slice(0, 8)) {
    const chip = el("button", "chip path-chip", path);
    chip.type = "button";
    chip.dir = "ltr";
    chip.title = t("projects.chooseFolderHint");
    chip.addEventListener("click", () => {
      $("discoverRoot").value = path;
      $("discoverRoot").focus();
    });
    box.append(chip);
  }
}
function applyRecent(list) {
  if (!Array.isArray(list)) return;
  recentPaths = list;
  if (settingsSnapshot?.groups?.paths) settingsSnapshot.groups.paths.recent = list;
  renderRecentPaths();
}
async function pickFolder() {
  if (demoMode || !local) {
    return message("discoverFeedback", copy(demoMode ? "demo.readOnly" : "err.localWrite"), true);
  }
  $("pickFolderBtn").disabled = true;
  try {
    const r = await api(
      "/api/projects/pick-folder",
      { initial: $("discoverRoot").value.trim() },
      { timeout: 300000 },
    );
    if (r.cancelled) message("discoverFeedback", copy("projects.pickCancelled"));
    else if (r.path) {
      $("discoverRoot").value = r.path;
      $("discoverRoot").focus();
      message("discoverFeedback", "");
    }
  } catch (e) {
    message("discoverFeedback", errorCopy(e), true);
  } finally {
    $("pickFolderBtn").disabled = false;
  }
}
async function runDiscover(event) {
  if (event) event.preventDefault();
  if (discovering) return;
  if (demoMode || !local) {
    return message("discoverFeedback", copy(demoMode ? "demo.readOnly" : "err.localWrite"), true);
  }
  const root = $("discoverRoot").value.trim();
  if (!root) return message("discoverFeedback", copy("projects.needPath"), true);
  discovering = true;
  discoveryScanId = crypto.randomUUID();
  $("cancelScan").hidden = false;
  $("cancelScan").disabled = false;
  $("discoverBtn").disabled = true;
  discovery = {
    root,
    projects: [],
    warnings: [],
    truncated: false,
    cancelled: false,
    scannedDirs: 0,
    scanId: discoveryScanId,
  };
  discoveryChoice = null;
  delete $("registerName").dataset.touched;
  message("discoverFeedback", copy("projects.scanning"));
  renderDiscovery();
  try {
    const res = await fetch("/api/projects/discover", {
      method: "POST",
      cache: "no-store",
      headers: {
        "Content-Type": "application/json",
        "Accept-Language": document.documentElement.lang,
      },
      body: JSON.stringify({ root, scanId: discoveryScanId, stream: true }),
    });
    if (!res.ok) {
      let value = null;
      try {
        value = await res.json();
      } catch {
        value = null;
      }
      throw Object.assign(new Error(value?.error || `HTTP ${res.status}`), { detail: value?.i18n });
    }
    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    let finished = false;
    while (!finished) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      let index;
      while ((index = buffer.indexOf("\n")) >= 0) {
        const line = buffer.slice(0, index).trim();
        buffer = buffer.slice(index + 1);
        if (!line) continue;
        let ev;
        try {
          ev = JSON.parse(line);
        } catch {
          continue;
        }
        if (ev.type === "project" && ev.project) {
          if (!discovery.projects.some((p) => p.path === ev.project.path)) {
            discovery.projects.push(ev.project);
            if (discoveryChoice == null) discoveryChoice = 0;
            renderDiscovery();
          }
        } else if (ev.type === "warning" && ev.warning) {
          discovery.warnings.push(ev.warning);
          if (discovery.warnings.length <= 5) renderDiscovery();
        } else if (ev.type === "done" && ev.result) {
          Object.assign(discovery, ev.result);
          applyRecent(ev.result.recent);
          finished = true;
        }
      }
    }
    if (discovery.cancelled) {
      discovery = null;
      discoveryChoice = null;
      message("discoverFeedback", copy("projects.cancelled"));
    } else {
      if (discoveryChoice == null && discovery.projects.length === 1) discoveryChoice = 0;
      delete $("registerName").dataset.touched;
      if (!discovery.projects.length) message("discoverFeedback", copy("projects.scanDone", { count: 0 }));
      else if (discovery.truncated)
        message("discoverFeedback", copy("projects.scanTruncated", { count: discovery.projects.length }));
      else if (typeof discovery.elapsedMs === "number")
        message("discoverFeedback", [
          copy("projects.scanDone", { count: discovery.projects.length }),
          " ",
          copy("projects.scanElapsed", { ms: discovery.elapsedMs, dirs: discovery.scannedDirs || 0 }),
        ]);
      else message("discoverFeedback", copy("projects.scanDone", { count: discovery.projects.length }));
    }
  } catch (e) {
    discovery = null;
    discoveryChoice = null;
    message("discoverFeedback", errorCopy(e), true);
  } finally {
    discovering = false;
    discoveryScanId = null;
    $("cancelScan").hidden = true;
    $("discoverBtn").disabled = false;
    renderDiscovery();
  }
}
function headerOffset() {
  const header = document.querySelector("header.top");
  return header ? header.getBoundingClientRect().height + 16 : 16;
}
function revealDiscover() {
  const btnNode = $("discoverBtn");
  if (!btnNode) return;
  const header = document.querySelector("header.top");
  const top = header ? header.getBoundingClientRect().bottom : 0;
  let rect = btnNode.getBoundingClientRect();
  if (rect.top < top + 8 || rect.bottom > window.innerHeight) {
    window.scrollBy(0, rect.top - top - 24);
    rect = btnNode.getBoundingClientRect();
  }
  btnNode.focus({ preventScroll: true });
}
async function cancelDiscover() {
  if (!discoveryScanId) return;
  $("cancelScan").disabled = true;
  try {
    await api("/api/projects/discover/cancel", { scanId: discoveryScanId }, { timeout: 8000 });
    bind("discoverFeedback", copy("projects.cancelling"));
  } catch {
    /* the scan will finish or fail on its own */
  } finally {
    $("cancelScan").disabled = false;
  }
}
async function registerProject() {
  if (registering || !canWrite() || discoveryChoice == null || !discovery) return;
  const candidate = discovery.projects[discoveryChoice];
  const name = $("registerName").value.trim();
  if (!name) return message("discoverFeedback", copy("projects.needName"), true);
  registering = true;
  updateRegisterBox();
  message("discoverFeedback", copy("projects.registering"));
  try {
    const target = $("registerTarget").value;
    const payload = { companyId: company.id, path: candidate.path, name };
    if (target && target !== "__new__") payload.paperclipProjectId = target;
    const r = await api("/api/projects/register", payload, { timeout: 30000 });
    const key = r.existing ? "projects.exists" : r.paperclipCreated ? "projects.created" : "projects.linked";
    message(
      "discoverFeedback",
      copy(key, { name: r.project.paperclipProjectName || r.project.name, path: r.project.path }),
    );
    discovery = null;
    discoveryChoice = null;
  } catch (e) {
    message("discoverFeedback", errorCopy(e), true);
  } finally {
    registering = false;
    renderDiscovery();
    await refresh();
  }
}
async function relocateProject(event) {
  event.preventDefault();
  if (demoMode || !local || !company) return;
  const id = $("relocateSelect").value;
  const path = $("relocatePath").value.trim();
  if (!id || !path) return message("discoverFeedback", copy("projects.relocateNeed"), true);
  try {
    const r = await api("/api/projects/relocate", { companyId: company.id, id, path }, { timeout: 15000 });
    message("discoverFeedback", copy("projects.relocated", { name: r.project.name, path: r.project.path }));
    $("relocatePath").value = "";
  } catch (e) {
    message("discoverFeedback", errorCopy(e), true);
  }
  await refresh();
}

// --- Agents -------------------------------------------------------------------
let managedProfiles = [], loadingProfiles = false;
function updateEnroll() {
  const unselected =
    $("mode").value === "agent" && (scanning || !$("target").value || targetScope !== $("namespace").value);
  const noProfile = $("mode").value === "managed" && (loadingProfiles || !$("managedProfile").value);
  renderNativeEnrollment();
  $("enroll").disabled = $("mode").value === "native" || teamBusy || !local || demoMode || unselected || noProfile;
}
function renderNativeEnrollment() {
  const mode = $("mode");
  const choice = mode.querySelector('option[value="native"]') || el("option");
  if (!choice.parentElement) {
    choice.value = "native";
    choice.dataset.i18n = "team.native";
    mode.append(choice);
  }
  choice.textContent = t("team.native");
  const native = mode.value === "native";
  $("enroll").hidden = native;
  for (const id of ["memberName", "preset"]) $(id).closest("label").hidden = native;
  $("memberName").required = !native;
  let actions = $("nativeEnrollment");
  if (!actions) {
    actions = el("div");
    actions.id = "nativeEnrollment";
    $("modeHint").after(actions);
  }
  actions.hidden = !native;
  if (!native) return;
  $("modeHint").textContent = t("team.nativeHint");
  const destination = !demoMode && company?.boardUrl ? company.boardUrl : "";
  const key = JSON.stringify([destination, t("team.nativeSetup"), t("team.nativeUnavailable")]);
  if (actions.dataset.state !== key) {
    actions.dataset.state = key;
    actions.replaceChildren(destination
      ? boardLink("team.nativeSetup", "agents/new")
      : el("p", "hint", t("team.nativeUnavailable")));
  }
}
function renderMode() {
  const live = $("mode").value === "agent";
  $("targetFields").hidden = !live;
  $("target").required = $("namespace").required = live;
  const managed = $("mode").value === "managed";
  $("profileFields").hidden = !managed;
  $("managedProfile").required = managed;
  $("managedProfile").disabled = !managed || loadingProfiles || !managedProfiles.length;
  $("refreshProfiles").disabled = loadingProfiles;
  $("modeHint").textContent = t(live ? "team.linkedHint" : managed ? "team.managedHint" : "team.manualHint");
  options($("managedProfile"), managedProfiles.map((p) => [p.id, p.label]), t("team.profileChoose"));
  options(
    $("namespace"),
    sessions.map((s) => [s.name, s.name]),
    t("team.selectSession"),
  );
  options(
    $("target"),
    liveTargets.map((s) => [s.target, `${s.target} · ${s.kind} · ${stateName(s.status)}`]),
    t("team.selectAgent"),
  );
  $("namespace").disabled = scanning || !sessions.length;
  $("target").disabled = scanning || !liveTargets.length;
  $("useManual").hidden = scanning || targetListState !== "no-agents";
  $("herdrDiscoveryDiagnostics").hidden = !["unreachable", "failed", "stopped", "no-sessions"].includes(targetListState);
  updateEnroll();
}
function modeChanged() {
  renderMode();
  if ($("mode").value === "agent" && local && !demoMode) scan();
  if ($("mode").value === "managed" && local && !demoMode) loadManagedProfiles();
}
async function loadManagedProfiles() {
  if (!local || demoMode || loadingProfiles) return;
  loadingProfiles = true;
  renderMode();
  try {
    const data = await api("/api/herdr/profiles");
    managedProfiles = data.profiles;
    bind("profileHint", copy(managedProfiles.length ? "team.profilesReady" : "team.profilesEmpty"));
  } catch (e) {
    managedProfiles = [];
    bind("profileHint", errorCopy(e));
  } finally {
    loadingProfiles = false;
    renderMode();
  }
}
function setTargetHint(state, value) {
  targetListState = state;
  $("targetHint").dataset.discoveryState = state;
  bind("targetHint", value);
}
async function scan(refreshSessions = true) {
  if (scanning || !local || demoMode) return;
  scanning = true;
  $("scan").disabled = true;
  liveTargets = [];
  targetScope = null;
  setTargetHint("loading", copy("team.scanning"));
  renderMode();
  let loadingSessions = refreshSessions;
  try {
    if (refreshSessions) {
      const data = await api("/api/herdr/sessions");
      const reported = data.sessions;
      if (!Array.isArray(reported)) throw Object.assign(new Error(), { detail: copy("team.discoveryBadResponse") });
      sessions = reported.filter((s) => s?.running && !s.unreachable && typeof s.name === "string" && s.name);
      loadingSessions = false;
      renderMode();
      if (!sessions.length) {
        const unavailable = reported.some((s) => s?.unreachable);
        const stopped = reported.filter((s) => s?.running === false && !s?.unreachable).length;
        if (unavailable)
          setTargetHint("unreachable", copy("team.discoveryUnreachable", { reason: copy("err.herdrAccess") }));
        else if (stopped)
          setTargetHint("stopped", copy("team.discoveryStopped", { count: stopped }));
        else
          setTargetHint("no-sessions", copy("team.noServer"));
        return;
      }
      if (!$("namespace").value && sessions.length === 1) $("namespace").value = sessions[0].name;
    }
    const session = $("namespace").value;
    if (!session) {
      setTargetHint("choose", copy("team.chooseServer"));
      return;
    }
    const data = await api("/api/herdr/targets?session=" + encodeURIComponent(session));
    if (!Array.isArray(data.targets)) throw Object.assign(new Error(), { detail: copy("team.discoveryBadResponse") });
    targetScope = session;
    liveTargets = data.targets;
    setTargetHint(liveTargets.length ? "loaded" : "no-agents",
      copy(liveTargets.length ? "team.match" : "team.noDetected", { session }));
  } catch (e) {
    if (loadingSessions) sessions = [];
    const reason = errorCopy(e);
    if (e.detail?.key === "err.herdrStopped") {
      setTargetHint("stopped", copy("team.discoveryStopped", { count: 1 }));
    } else if (["err.herdrMissing", "err.herdrExe", "err.herdrAccess", "err.herdrBlocked"].includes(e.detail?.key)) {
      setTargetHint("unreachable", copy("team.discoveryUnreachable", { reason }));
    } else {
      setTargetHint("failed", copy("team.discoveryFailed", { reason }));
    }
  } finally {
    scanning = false;
    $("scan").disabled = false;
    renderMode();
  }
}
async function enroll(event) {
  event.preventDefault();
  if (teamBusy || !local || !company || demoMode || $("mode").value === "native") return;
  const data = {
    companyId: company.id,
    name: $("memberName").value,
    mode: $("mode").value,
    target: $("mode").value === "agent" ? $("target").value : "",
  };
  if (data.mode === "managed") {
    delete data.target;
    data.profileId = $("managedProfile").value;
    if (!managedProfiles.some((p) => p.id === data.profileId)) return;
  }
  if (data.mode === "agent") {
    const selected = liveTargets.find((s) => s.target === data.target);
    if (!selected || scanning || !targetScope || targetScope !== $("namespace").value)
      return message("enrollFeedback", copy("team.pickAgain"), true);
    data.session = targetScope;
    data.kind = selected.kind;
    data.terminal = selected.terminal;
  }
  teamBusy = true;
  $("enrollFields").disabled = true;
  message("enrollFeedback", copy("team.saving"));
  try {
    const r = await api("/api/team/enroll", data);
    message("enrollFeedback", [
      copy(r.existing ? "team.exists" : "team.saved", { name: r.agent.name }),
      " ",
      copy(r.needsApproval || r.agent.status === "pending_approval" ? "team.approveHint" : "team.readyHint"),
    ]);
  } catch (e) {
    message("enrollFeedback", errorCopy(e), true);
  } finally {
    teamBusy = false;
    $("enrollFields").disabled = false;
    await refresh();
  }
}
function agentStages(a) {
  const manual = a.connection?.mode === "manual";
  const native = isHermes(a) && !a.connection;
  const identified = true;
  const configured = !!(a.adapterType || a.connection);
  const tested = manual ? null : a.lifecycleState === "ready" ? true : a.lifecycleState ? false : native ? null : null;
  const checkFailed = a.lastCheck && a.lastCheck.ready === false;
  const ready = eligible(a) && !checkFailed;
  const unavailable = !ready || ["paused", "terminated", "error", "blocked"].includes(a.status) || !!a.verificationFailed;
  return { identified, configured, tested, ready: manual ? null : ready, unavailable: manual ? null : unavailable };
}
function stageChip(key, value) {
  const symbol = value === true ? "✓" : value === false ? "✕" : "–";
  const cls = value === true ? "on" : value === false ? "off" : "na";
  const chip = el("span", "stage " + cls, `${symbol} ${t(key)}`);
  return chip;
}
let teamRenderSignature = null;
function renderTeam() {
  const grid = $("agentsGrid");
  if (!grid) return;
  // Polling an unchanged roster must not replace buttons under a click or keyboard focus.
  const signature = JSON.stringify([
    members, discoveryState?.bindings, company?.id, company?.boardUrl, local, demoMode, canWrite(),
    document.documentElement.lang, [...inFlight].filter((key) => /^(check|wake|manage):/.test(key)).sort(),
  ]);
  if (teamRenderSignature === signature) return;
  teamRenderSignature = signature;
  const focusedEdit = grid.contains(document.activeElement) ? document.activeElement.dataset.manageAgent : null;
  grid.replaceChildren();
  if (!members.length) {
    grid.append(el("div", "empty", t("team.empty")));
    return;
  }
  for (const a of members) {
    const card = el("article", "member"),
      head = el("div", "section-head");
    const phase = a.verificationFailed
      ? "verificationFailed"
      : a.lifecycleState && a.lifecycleState !== "ready"
        ? a.lifecycleState
        : a.status;
    head.append(person(a), status(phase));
    card.append(head);
    // Live discovery outcome for linked members (read-only; never implies a prompt was sent).
    const link =
      a.connection?.mode === "agent"
        ? (discoveryState?.bindings || []).find((b) => b.agentId === a.id)
        : null;
    if (link) {
      card.dataset.outcome = link.state + (link.readiness ? ":" + link.readiness : "");
      if (link.state === "ok")
        card.append(
          el(
            "small",
            "outcome ok",
            copy("discovery.bound", {
              name: [link.session, link.target].filter(Boolean).join(" · ") || a.name,
            }),
          ),
        );
      else
        card.append(
          el(
            "p",
            "message warn",
            copy(`discovery.broken.${link.state}`, {
              target: link.target || "—",
              session: link.session || "—",
            }),
          ),
        );
    }
    const stages = el("div", "stages");
    const st = agentStages(a);
    stages.append(
      stageChip("agents.stage.identified", st.identified),
      stageChip("agents.stage.configured", st.configured),
      stageChip("agents.stage.tested", st.tested),
      stageChip("agents.stage.ready", st.ready),
      stageChip("agents.stage.unavailable", st.unavailable === null ? null : !st.unavailable),
    );
    card.append(stages);
    if (a.title) card.append(el("span", "", a.title));
    if (a.reportsTo) card.append(el("small", "", t("management.reportsTo") + ": " + (memberFor(a.reportsTo)?.name || t("management.none"))));
    if (a.connection?.mode === "managed") card.append(el("small", "", t("team.managedHint")));
    if (a.connection?.mode === "manual") card.append(el("small", "", t("agents.manualNote")));
    if (a.verificationFailed) card.append(el("p", "message warn", t("team.verifyHint")));
    if (isHermes(a) && !a.connection) card.append(el("small", "", t("team.nativeHermes")));
    if (a.legacyBridge) {
      card.append(el("span", "chip legacy-bridge", copy("discovery.legacyBridge")));
      card.append(el("small", "", copy("discovery.legacyBridgeHint")));
    }
    if (a.status === "pending_approval") card.append(el("small", "", t("team.awaiting")));
    // Last explicit check time and reason (never a claim derived from an open port).
    const last = a.lastCheck;
    const checkLine = last
      ? t("agents.lastCheck", {
          time: fmtTime(last.checkedAt),
          result: t(last.ready ? "agents.checkLineOk" : "agents.checkLineFail", {
            reason: last.reasonI18n ? text(last.reasonI18n) : last.reason || t("state.unknown"),
          }),
        })
      : t("agents.neverChecked");
    card.append(el("small", "", checkLine));
    const actions = el("div", "task-actions");
    const checkKey = "check:" + a.id;
    const checkBtn = btn(t("agents.check"), () => checkAgent(a));
    checkBtn.disabled = !local || demoMode || inFlight.has(checkKey);
    actions.append(checkBtn);
    actions.append(
      btn(t("team.memberWork"), () => {
        $("filter").value = a.id;
        go("tasks");
      }),
    );
    if (company?.boardUrl)
      actions.append(
        a.status === "pending_approval"
          ? boardLink("team.approvals", "approvals/pending")
          : boardLink("team.board", "agents/" + encodeURIComponent(a.id)),
      );
    if (company?.boardUrl && (isHermes(a) || a.verificationFailed))
      actions.append(boardLink("team.configureTest", "agents/" + encodeURIComponent(a.id) + "/runtime"));
    if (a.connection?.mode !== "manual" && local && !demoMode) {
      const wake = btn(t("team.wake"), () => {
        if (confirm(t("team.confirmWake", { name: a.name })))
          action(
            "wake:" + a.id,
            () => api(`/api/agents/${encodeURIComponent(a.id)}/heartbeat/invoke`, {}),
            copy("team.woke"),
          );
      });
      wake.disabled = !eligible(a) || inFlight.has("wake:" + a.id);
      actions.append(wake);
      if (a.connection?.mode !== "managed" && (!isHermes(a) || a.hasOutputMapping || a.connection?.mode === "agent"))
        actions.append(btn(t("team.output"), () => showOutput(a)));
    }
    agentManagementButtons(a, actions);
    card.append(actions);
    grid.append(card);
  }
  if (focusedEdit) [...grid.querySelectorAll("[data-manage-agent]")]
    .find((node) => node.dataset.manageAgent === focusedEdit)?.focus({ preventScroll: true });
}
async function checkAgent(a) {
  if (demoMode || !local) return message("actionFeedback", copy(demoMode ? "demo.readOnly" : "err.localWrite"), true);
  const key = "check:" + a.id;
  if (inFlight.has(key)) return;
  inFlight.add(key);
  renderTeam();
  try {
    const r = await api(`/api/agents/${encodeURIComponent(a.id)}/check`, {});
    const reason = r.check.reasonI18n || r.check.reason || "";
    message(
      "actionFeedback",
      copy(r.check.ready ? "agents.checkOk" : "agents.checkFail", {
        name: a.name,
        reason: text(reason),
      }),
      !r.check.ready,
    );
  } catch (e) {
    message("actionFeedback", errorCopy(e), true);
  } finally {
    inFlight.delete(key);
    await refresh();
  }
}
function dialog(title, hint, value) {
  bind("detailTitle", title);
  bind("detailHint", hint);
  bind("detailText", value);
  bind("copyHint", "");
  if (!$("detail").open) $("detail").showModal();
}
async function showOutput(a) {
  dialog(a.name, copy("dialog.output"), copy("dialog.loading"));
  const req = ++outputVersion;
  try {
    const r = await api(`/api/agents/${encodeURIComponent(a.id)}/output`);
    if (req === outputVersion)
      bind(
        "detailText",
        r.success ? r.output || copy("dialog.empty") : r.error || copy("dialog.unavailable"),
      );
  } catch (e) {
    if (req === outputVersion) bind("detailText", errorCopy(e));
  }
}
function sheet(i) {
  ++outputVersion;
  const parent = issues.find((p) => p.id === i.parentId),
    a = memberFor(i.assigneeAgentId);
  dialog(
    copy("dialog.sheet"),
    copy(a?.connection?.mode === "manual" ? "dialog.manual" : "dialog.read"),
    [
      `${ref(i)} · ${i.title}`,
      parent && copy("dialog.parent", { name: parent.title }),
      a && copy("work.ownerLine", { name: a.name }),
      i.description,
    ]
      .filter(Boolean)
      .flatMap((line, idx) => (idx ? ["\n\n", line] : [line])),
  );
}
async function action(key, fn, success) {
  if (!canWrite()) return message("actionFeedback", copy(online === false ? "msg.offline" : "err.localWrite"), true);
  if (inFlight.has(key)) return;
  inFlight.add(key);
  renderTeam();
  renderTasks();
  try {
    await fn();
    message("actionFeedback", success);
  } catch (e) {
    message("actionFeedback", errorCopy(e), true);
  } finally {
    inFlight.delete(key);
    await refresh();
  }
}
function advance(i, op) {
  const manual = memberFor(i.assigneeAgentId)?.connection?.mode === "manual";
  if (
    !confirm(
      t(op === "review" ? "work.confirmReview" : manual ? "work.confirmManual" : "work.confirmRelease"),
    )
  )
    return;
  action(
    i.id,
    () =>
      api("/api/work/advance", {
        companyId: company.id,
        issueId: i.id,
        assigneeAgentId: i.assigneeAgentId,
        action: op,
      }),
    copy(op === "review" ? "work.reviewed" : manual ? "work.started" : "work.released"),
  );
}

// --- Local management: writes always go through verified Paperclip mutations.
function managementDialog(key, hint, inputs, submit, dialogClass = "") {
  if (!canWrite()) return;
  const d = el("dialog", dialogClass), h = el("h2", "", t("management." + key)), f = el("form");
  h.id = "managementDialogTitle";
  d.setAttribute("aria-labelledby", h.id);
  for (const field of inputs) {
    if (Array.isArray(field)) f.append(agentEditorField("management." + field[0], field[1]));
    else f.append(field);
  }
  const feedback = el("p", "message warn");
  feedback.setAttribute("role", "alert");
  feedback.hidden = true;
  const controls = el("div", "task-actions");
  const save = el("button", "primary", t("management.save"));
  save.type = "submit";
  const close = btn(t("management.close"), () => d.close());
  controls.append(save, close);
  f.append(feedback, controls);
  d.addEventListener("cancel", (e) => { if (save.disabled) e.preventDefault(); });
  d.addEventListener("close", () => d.remove(), { once: true });
  f.addEventListener("submit", async (evt) => {
    evt.preventDefault();
    if (save.disabled) return;
    save.disabled = close.disabled = true;
    feedback.hidden = true;
    try {
      if (!canWrite()) throw new Error(t("err.localWrite"));
      await submit();
      d.close();
      message("actionFeedback", copy("management.saved"));
      await refresh();
    } catch (e) {
      feedback.textContent = text(errorCopy(e));
      feedback.hidden = false;
    } finally {
      save.disabled = close.disabled = false;
    }
  });
  d.append(h, el("p", "hint", t("management." + hint)), f);
  document.body.append(d);
  d.showModal();
}
function managementSelect(rows, value, required = false) {
  const select = el("select");
  select.required = required;
  fillSelect(select, [["", t("management.none")], ...rows.map((a) => [a.id, a.name])], value || "");
  return select;
}
function manageAgent(a, action, companyId, extra = {}) {
  return api("/api/team/manage", { companyId, agentId: a.id, expectedStatus: a.status, action, ...extra });
}
function manageWork(i, action, companyId, extra = {}) {
  return api("/api/work/manage", {
    companyId, issueId: i.id, projectId: i.projectId ?? null, expectedStatus: i.status, action, ...extra,
  });
}

const editableAgentRoles = [
  "cto", "cmo", "cfo", "security", "engineer", "designer", "pm", "qa", "devops", "researcher", "general",
];

function agentEditorField(key, input) {
  const label = el("label", "field");
  label.append(el("span", "", t(key)), input);
  return label;
}

function agentRuntimeEditor(a) {
  const section = el("fieldset", "agent-editor-runtime");
  section.append(el("legend", "", t("management.execution")));
  const oldMode = a.runtimeMode || a.connection?.mode || "external";
  const runtimeLabel = (value) => t("management.mode." + value);
  const current = el("p", "agent-editor-current");
  current.append(el("strong", "", t("management.currentRuntime")), el("span", "status", runtimeLabel(oldMode)));
  const location = a.connection?.mode === "agent" ? [a.connection.session, a.connection.target].filter(Boolean).join(" / ")
    : a.connection?.mode === "managed" ? (a.connection.profileId || a.connection.target) : null;
  if (location) {
    const detail = el("small", "", location);
    detail.dir = "auto";
    current.append(detail);
  }
  section.append(current);
  if (oldMode === "native") section.append(el("p", "hint", t("management.nativeHint")));
  if (!a.runtimeEditable || !a.editRevision || !["idle", "paused"].includes(a.status)) {
    section.append(el("p", "hint", t(a.runtimeEditable && a.editRevision ? "management.runtimeBusy" : "management.runtimeReadOnly")));
    if (company?.boardUrl)
      section.append(boardLink("management.runtime", "agents/" + encodeURIComponent(a.id) + "/runtime"));
    return { section, payload: () => ({}) };
  }

  const mode = el("select");
  mode.name = "mode";
  fillSelect(mode, [["", t("management.keepRuntime")],
    ...["manual", "agent", "managed"].map((key) => [key, runtimeLabel(key)])], "");
  const session = el("select"), target = el("select"), profile = el("select");
  session.name = "session";
  target.name = "target";
  profile.name = "profileId";
  for (const select of [session, target, profile]) select.dir = "auto";
  const hint = el("p", "hint", t("management.runtimeNoRun"));
  const progress = el("p", "message");
  progress.setAttribute("aria-live", "polite");
  progress.hidden = true;
  const refreshTargets = btn(t("management.refreshChoices"), () => loadChoices());
  const sessionField = agentEditorField("management.herdrSession", session);
  const targetField = agentEditorField("management.herdrTarget", target);
  const profileField = agentEditorField("management.herdrProfile", profile);
  const dependent = el("div", "agent-editor-runtime-fields");
  dependent.append(sessionField, targetField, profileField, refreshTargets, progress);
  section.append(agentEditorField("management.runtimeChoice", mode), hint, dependent);
  let token = 0, targets = [], profiles = [], targetSession = null, loading = false;

  function displayProgress(value, failed = false) {
    progress.hidden = !value;
    progress.className = "message" + (failed ? " warn" : "");
    progress.textContent = text(value || "");
  }

  function paintOptions() {
    const linked = mode.value === "agent", managed = mode.value === "managed";
    dependent.hidden = !linked && !managed;
    sessionField.hidden = targetField.hidden = !linked;
    profileField.hidden = !managed;
    session.required = target.required = linked;
    profile.required = managed;
    session.disabled = !linked || loading || session.options.length <= 1;
    target.disabled = !linked || loading || !targets.length;
    profile.disabled = !managed || loading || !profiles.length;
    refreshTargets.disabled = loading;
  }

  async function loadChoices(onlyTargets = false) {
    const kind = mode.value, stamp = ++token;
    const currentRequest = () => token === stamp && section.isConnected && mode.value === kind;
    const requestedSession = onlyTargets ? session.value : "";
    const priorSession = session.value, priorProfile = profile.value;
    loading = true;
    targets = [];
    targetSession = null;
    options(target, [], t("team.selectAgent"));
    if (!onlyTargets) {
      profiles = [];
      options(profile, [], t("team.profileChoose"));
    }
    displayProgress(copy("team.scanning"));
    paintOptions();
    try {
      if (kind === "agent") {
        let selected = requestedSession;
        if (!onlyTargets) {
          const data = await api("/api/herdr/sessions");
          if (!currentRequest()) return;
          if (!Array.isArray(data.sessions)) throw new Error(t("team.discoveryBadResponse"));
          const available = data.sessions.filter((s) => s?.running && !s.unreachable && typeof s.name === "string" && s.name);
          fillSelect(session, [["", t("team.selectSession")], ...available.map((s) => [s.name, s.name])],
            priorSession || a.connection?.session || (available.length === 1 ? available[0].name : ""));
          if (!available.length) {
            displayProgress(copy("team.noServer"));
            return;
          }
          if (!session.value && available.length === 1) session.value = available[0].name;
          selected = session.value;
        }
        if (!selected) {
          displayProgress(copy("team.chooseServer"));
          return;
        }
        const data = await api("/api/herdr/targets?session=" + encodeURIComponent(selected));
        if (!currentRequest() || session.value !== selected) return;
        if (!Array.isArray(data.targets)) throw new Error(t("team.discoveryBadResponse"));
        targets = data.targets.filter((s) => typeof s?.target === "string" && s.target && typeof s.kind === "string");
        targetSession = selected;
        // A human must choose the target even when only one is detected.
        options(target, targets.map((s) => [s.target, [s.target, s.kind, stateName(s.status)].join(" / ")]),
          t("team.selectAgent"));
        displayProgress(copy(targets.length ? "team.match" : "team.noDetected", { session: selected }));
      } else if (kind === "managed") {
        const data = await api("/api/herdr/profiles");
        if (!currentRequest()) return;
        if (!Array.isArray(data.profiles)) throw new Error(t("team.discoveryBadResponse"));
        profiles = data.profiles.filter((p) => typeof p?.id === "string" && p.id && typeof p.label === "string");
        fillSelect(profile, [["", t("team.profileChoose")], ...profiles.map((p) => [p.id, p.label])], priorProfile);
        displayProgress(copy(profiles.length ? "team.profilesReady" : "team.profilesEmpty"));
      }
    } catch (e) {
      if (currentRequest()) displayProgress(errorCopy(e), true);
    } finally {
      if (currentRequest()) {
        loading = false;
        paintOptions();
      }
    }
  }

  mode.addEventListener("change", () => {
    token++;
    loading = false;
    displayProgress(null);
    paintOptions();
    if (mode.value === "agent" || mode.value === "managed") loadChoices();
  });
  session.addEventListener("change", () => loadChoices(true));
  paintOptions();

  return {
    section,
    payload() {
      if (!mode.value) return {};
      if (mode.value === "manual") return { mode: "manual" };
      if (mode.value === "managed" && !loading && profiles.some((p) => p.id === profile.value))
        return { mode: "managed", profileId: profile.value };
      const selected = targets.find((s) => s.target === target.value);
      if (mode.value === "agent" && !loading && selected && targetSession && targetSession === session.value)
        return { mode: "agent", session: targetSession, target: selected.target, kind: selected.kind,
          terminal: typeof selected.terminal === "string" ? selected.terminal : "" };
      throw new Error(t("management.chooseVerifiedRuntime"));
    },
  };
}

function editAgent(a, companyId) {
  if (!canWrite() || company?.id !== companyId) return;
  const name = el("input"), title = el("input"), role = el("select");
  name.name = "name";
  name.value = a.name || "";
  name.dir = title.dir = "auto";
  name.maxLength = 80;
  title.maxLength = 120;
  name.required = true;
  name.readOnly = !a.editRevision;
  title.name = "title";
  title.value = a.title || "";
  role.name = "role";
  const roleChoices = editableAgentRoles.map((r) => [r, t("management.role." + r)]);
  role.disabled = !a.editRevision || !editableAgentRoles.includes(a.role);
  fillSelect(role, role.disabled ? [[a.role || "", a.role === "ceo" ? t("management.role.ceo") : (a.role || t("management.none"))]]
    : roleChoices, a.role);
  const manager = managementSelect(members.filter((b) => b.id !== a.id &&
    (b.status !== "terminated" || b.id === a.reportsTo)), a.reportsTo);
  manager.name = "reportsTo";
  const runtime = agentRuntimeEditor(a);
  managementDialog("agentSettings", "agentHint", [
    ["agentName", name], ["agentRole", role], ["agentTitle", title], ["reportsTo", manager], runtime.section,
  ], () => {
    if (company?.id !== companyId) throw new Error(t("management.changed"));
    if (!name.value.trim()) throw new Error(t("management.agentNameRequired"));
    const extra = {
      title: title.value.trim(), reportsTo: manager.value || null,
      expectedTitle: a.title ?? null, expectedReportsTo: a.reportsTo ?? null,
    };
    if (a.editRevision) {
      extra.expectedRevision = a.editRevision;
      extra.expectedName = a.name;
      extra.expectedRole = a.role ?? null;
      if (name.value.trim() !== a.name) extra.name = name.value.trim();
      if (!role.disabled && role.value !== a.role) extra.role = role.value;
    }
    return manageAgent(a, "edit", companyId, { ...extra, ...runtime.payload() });
  }, "agent-editor");
}

function agentManagementButtons(a, actions) {
  if (!canWrite()) return;
  const companyId = company.id, key = "manage:" + a.id;
  const settingsControl = btn(t("management.agentSettings"), () => editAgent(a, companyId), "secondary");
  settingsControl.dataset.manageAgent = a.id;
  actions.prepend(settingsControl);
  if (company?.boardUrl) actions.append(boardLink("management.runtime", "agents/" + encodeURIComponent(a.id) + "/runtime"));
  const op = a.status === "paused" ? "resume" : ["idle", "active", "error"].includes(a.status) ? "pause" : "";
  const add = (label, confirmation, operation) => {
    const control = btn(t("management." + label), () => {
      if (confirm(t("management." + confirmation, { name: a.name })))
        action(key, () => manageAgent(a, operation, companyId), copy("management.saved"));
    });
    control.disabled = inFlight.has(key);
    actions.append(control);
  };
  if (op) add(op, op + "Confirm", op);
  if (["paused", "terminated"].includes(a.status) && a.role !== "ceo") add("deleteAgent", "deleteConfirm", "delete");
}
function projectLeadEditor(p) {
  const companyId = company.id;
  const lead = managementSelect(members.filter(eligible), p.leadAgentId, true);
  managementDialog("projectLead", "leadHint", [["projectLead", lead]],
    () => api("/api/team/manage", { companyId, action: "projectLead", projectId: p.id,
      leadAgentId: lead.value, expectedLeadAgentId: p.leadAgentId ?? null }));
}
function taskManagementButtons(i, actions) {
  if (!canWrite()) return;
  const companyId = company.id, key = "manage:" + i.id;
  if (i.status === "backlog") {
    const assignControl = btn(t("management.assign"), () => {
    const lead = paperclipProjects.find((p) => p.id === i.projectId)?.leadAgentId;
    const owner = managementSelect(members.filter(eligible), i.assigneeAgentId || lead, true);
    managementDialog("assign", "assignHint", [["assign", owner]], () =>
      manageWork(i, "assign", companyId, { assigneeAgentId: owner.value, expectedAssigneeAgentId: i.assigneeAgentId ?? null }));
    });
    assignControl.dataset.manageTask = i.id;
    actions.append(assignControl);
  }
  const op = ["backlog", "todo"].includes(i.status) ? "cancel" : ["done", "cancelled"].includes(i.status) ? "delete" : "";
  if (!op) return;
  const control = btn(t("management." + op), () => {
    if (confirm(t("management." + op + "Confirm", { name: ref(i) })))
      action(key, () => manageWork(i, op, companyId), copy("management.saved"));
  });
  control.disabled = inFlight.has(key);
  actions.append(control);
}

// --- Tasks & review -----------------------------------------------------------
function titleNotice(issue) {
  const note = el("div", "message warn", t("work.titleWarning", { id: ref(issue) }));
  if (/^(?:[?\uFFFD]+\s+)+Paperclip\s*\+\s*Herdr$/iu.test(issue.title.trim())) {
    const line = el("div", "", t("work.suggestDashboardTitle"));
    line.append(" ", el("bdi", "title-example", t("work.dashboardTitleExample")));
    note.append(line);
  }
  if (company?.boardUrl)
    note.append(" ", boardLink("work.editTitle", "issues/" + encodeURIComponent(ref(issue))));
  return note;
}
function renderReviewList() {
  const box = $("reviewList");
  if (!box) return;
  box.replaceChildren();
  const rows = issues.filter((i) => i.status === "in_review");
  if (!rows.length) {
    box.append(el("div", "empty", t("review.empty")));
    return;
  }
  for (const i of rows) {
    const a = memberFor(i.assigneeAgentId);
    const row = el("div", "review-item");
    const info = el("div");
    const title = el("b", "", i.title);
    title.dir = "auto";
    info.append(
      title,
      el("small", "", [ref(i), t("work.ownerLine", { name: a?.name || t("work.unassigned") }), projectNameFor(i.projectId)].join(" · ")),
    );
    row.append(info);
    const actions = el("div", "task-actions");
    if (company?.boardUrl)
      actions.append(boardLink("work.boardReview", "issues/" + encodeURIComponent(ref(i))));
    actions.append(btn(t("work.sheet"), () => sheet(i)));
    row.append(actions);
    box.append(row);
  }
}
function renderTasks() {
  const list = $("ticketsList");
  if (!list) return;
  renderReviewList();
  const ownerFilter = $("filter")?.value || "";
  const projectFilter = $("projectFilter")?.value || "";
  const rows = issues.filter(
    (i) =>
      (!ownerFilter || i.assigneeAgentId === ownerFilter) &&
      (!projectFilter || i.projectId === projectFilter),
  );
  list.replaceChildren();
  if (!rows.length) {
    list.append(el("div", "empty", t("work.empty")));
    return;
  }
  const wrap = el("div", "table-wrap");
  const table = el("table", "data-table tasks-table");
  const head = el("tr");
  ["work.colTask", "work.colOwner", "work.colStatus", "work.colProject", "work.colRun", "work.colActions"].forEach((k) =>
    head.append(el("th", "", t(k))),
  );
  table.append(el("thead"));
  table.tHead.append(head);
  const body = el("tbody");
  for (const i of rows) {
    const a = memberFor(i.assigneeAgentId),
      parent = issues.find((p) => p.id === i.parentId);
    const tr = el("tr", "task");
    // Task cell
    const taskCell = el("td");
    const title = el("h3", "", i.title);
    title.dir = "auto";
    taskCell.append(title, el("small", "", [ref(i), i.parentId ? t("work.parentLine", { name: parent?.title || i.parentId }) : ""].filter(Boolean).join(" · ")));
    if (i.titleWarning) taskCell.append(titleNotice(i));
    tr.append(taskCell);
    // Owner cell
    const ownerCell = el("td");
    ownerCell.append(el("b", "", a?.name || t("work.unassigned")), el("small", "", a ? shortMode(a) : ""));
    tr.append(ownerCell);
    // Status cell
    const statusCell = el("td");
    statusCell.append(status(i.status));
    tr.append(statusCell);
    // Project cell
    tr.append(el("td", "", i.projectId ? projectNameFor(i.projectId) : "—"));
    // Run cell: status/time first; technical run id is under a details disclosure.
    const runCell = el("td");
    const r = latestRunForIssue(i.id);
    if (!runsAvailable && !r) runCell.append(el("small", "", t("run.unavailable")));
    else if (!r) runCell.append(el("small", "", t("run.none")));
    else {
      runCell.append(
        el("span", "", runStatusLabel(r)),
        el("small", "", fmtTime(r.startedAt || r.createdAt || r.finishedAt)),
        el("small", "", t("run.costLine", { cost: runCostText(r) })),
        el("small", "", runUsageText(r)),
      );
      const tech = el("details", "tech");
      tech.append(el("summary", "", t("work.techIds")));
      const rid = el("span", "mono", r.id || "—");
      rid.dir = "ltr";
      tech.append(rid);
      runCell.append(tech);
    }
    tr.append(runCell);
    // Actions cell
    const actionsCell = el("td", "actions-cell");
    const actions = el("div", "task-actions");
    actions.append(btn(t("work.sheet"), () => sheet(i)));
    if (r?.uncertain) {
      const check = btn(t("work.runStatusCheck"), () => checkRunStatus(r), "primary");
      check.disabled = inFlight.has("run:" + r.id);
      actions.append(check);
    }
    if (company?.boardUrl && !i.titleWarning)
      actions.append(
        boardLink(
          i.status === "in_review" ? "work.boardReview" : "work.boardIssue",
          "issues/" + encodeURIComponent(ref(i)),
        ),
      );
    taskManagementButtons(i, actions);
    if (!pendingPlan)
      actions.append(
        btn(
          t("work.split"),
          () => {
            $("parent").value = i.id;
            syncParent();
            go("projects");
          },
          "link",
        ),
      );
    if (
      canWrite() &&
      a &&
      eligible(a) &&
      !r?.uncertain &&
      (i.status === "backlog" || (i.status === "in_progress" && a.connection?.mode === "manual"))
    ) {
      const review = i.status === "in_progress";
      const b = btn(
        t(review ? "work.toReview" : a.connection?.mode === "manual" ? "work.startManual" : "work.release"),
        () => advance(i, review ? "review" : "release"),
        "primary",
      );
      b.disabled = inFlight.has(i.id);
      actions.append(b);
    }
    actionsCell.append(actions);
    tr.append(actionsCell);
    body.append(tr);
  }
  table.append(body);
  wrap.append(table);
  list.append(wrap);
}

// --- Settings & diagnostics ---------------------------------------------------
function populateSettings(snap) {
  if (!snap?.groups) return;
  const g = snap.groups;
  recentPaths = g.paths?.recent || [];
  $("settingsScanRoots").value = (g.paths?.scanRoots || []).join("\n");
  $("settingsPaperclipUrl").value = g.paperclip?.url || "";
  $("settingsCompanyId").value = g.paperclip?.companyId || "";
  $("settingsPaperclipKey").value = "";
  $("settingsPaperclipClear").checked = false;
  $("settingsHerdrExe").value = g.herdr?.executable || "";
  $("settingsOpenclawEndpoint").value = g.openclaw?.endpoint || "";
  $("settingsOpenclawModel").value = g.openclaw?.model || "";
  $("settingsOpenclawKey").value = "";
  $("settingsOpenclawClear").checked = false;
  settingsPopulated = true;
  renderSettings();
}
function openclawChip(labelKey, value, notRun = false) {
  const symbol = value === true ? "✓" : value === false ? "✕" : "–";
  const cls = value === true ? "on" : value === false ? "off" : "na";
  const shown = notRun && value == null ? t("conn.openclawRunNotRun") : value === true ? t("conn.stateYes") : value === false ? t("conn.stateNo") : t("conn.stateUnknown");
  const chip = el("span", "stage " + cls, `${symbol} ${t(labelKey)}: ${shown}`);
  chip.dataset.state = value === true ? "yes" : value === false ? "no" : "unknown";
  return chip;
}
function renderOpenclawStates() {
  const box = $("openclawStates");
  if (!box) return;
  box.replaceChildren();
  const r = testResults.openclaw;
  box.append(
    openclawChip("conn.openclawApi", r ? (r.apiReachable ?? null) : null),
    openclawChip("conn.openclawModel", r ? (r.modelAccess ?? null) : null),
    openclawChip("conn.openclawRun", r ? (r.testRun ?? null) : null, true),
  );
}
function renderTestResult(service) {
  const span = $("testResult" + service[0].toUpperCase() + service.slice(1));
  if (!span) return;
  const r = testResults[service];
  span.textContent = r ? [text(r.detail), fmtTime(r.checkedAt)].filter(Boolean).join(" · ") : "";
  span.className = "test-result" + (r ? (r.ok ? " ok" : " fail") : "");
  span.dir = "auto";
  const b = $("test" + service[0].toUpperCase() + service.slice(1));
  if (b) b.disabled = demoMode || !local || inFlight.has("test:" + service);
  if ($("verifyOpenclaw"))
    $("verifyOpenclaw").disabled = demoMode || !local || inFlight.has("test:openclaw");
  if (service === "openclaw") renderOpenclawStates();
}
function renderSettings() {
  if (!$("settingsForm")) return;
  document.dispatchEvent(new Event("desk-storage-refresh"));
  const disabled = demoMode || !local;
  $("settingsFields").disabled = disabled;
  $("saveSettings").disabled = disabled;
  $("revertSettings").disabled = disabled;
  const pcConfigured = !!settingsSnapshot?.groups?.paperclip?.apiKeyConfigured;
  const ocConfigured = !!settingsSnapshot?.groups?.openclaw?.apiKeyConfigured;
  const pcText = t(pcConfigured ? "settings.secretConfigured" : "settings.secretMissing");
  const ocText = t(ocConfigured ? "settings.secretConfigured" : "settings.secretMissing");
  $("paperclipKeyState").textContent = pcText;
  $("openclawKeyState").textContent = ocText;
  $("settingsPaperclipKey").placeholder = pcText;
  $("settingsOpenclawKey").placeholder = ocText;
  ["paperclip", "herdr", "openclaw"].forEach(renderTestResult);
  $("runDiagnostics").disabled = demoMode || !local;
  renderDashboardRestart();
  renderDemoDocs();
}
async function testConnection(service, opts = {}) {
  if (demoMode || !local) return;
  if (service === "openclaw" && opts.runTest && !confirm(t("conn.openclawRunConfirm"))) return;
  const key = "test:" + service;
  if (inFlight.has(key)) return;
  inFlight.add(key);
  renderConnections();
  renderSettings();
  try {
    const payload = opts.runTest ? { service, runTest: true } : { service };
    const r = await api("/api/settings/test", payload, { timeout: opts.runTest ? 30000 : 15000 });
    testResults[service] = {
      ok: r.ok === true,
      detail: r.i18n || r.message,
      checkedAt: r.checkedAt,
      apiReachable: r.apiReachable ?? null,
      modelAccess: r.modelAccess ?? null,
      testRun: r.testRun ?? null,
      model: r.model || "",
    };
  } catch (e) {
    testResults[service] = { ok: false, detail: errorCopy(e), checkedAt: new Date().toISOString() };
  } finally {
    inFlight.delete(key);
    renderConnections();
    renderSettings();
  }
}
async function saveSettings(event) {
  event.preventDefault();
  if (demoMode || !local || saving) return;
  saving = true;
  $("saveSettings").disabled = true;
  const payload = {
    paths: {
      scanRoots: $("settingsScanRoots")
        .value.split(/\r?\n/)
        .map((s) => s.trim())
        .filter(Boolean),
    },
    paperclip: {
      url: $("settingsPaperclipUrl").value.trim(),
      companyId: $("settingsCompanyId").value.trim(),
      clearApiKey: $("settingsPaperclipClear").checked,
    },
    herdr: { executable: $("settingsHerdrExe").value.trim() },
    openclaw: {
      endpoint: $("settingsOpenclawEndpoint").value.trim(),
      model: $("settingsOpenclawModel").value.trim(),
      clearApiKey: $("settingsOpenclawClear").checked,
    },
  };
  if ($("settingsPaperclipKey").value) payload.paperclip.apiKey = $("settingsPaperclipKey").value;
  if ($("settingsOpenclawKey").value) payload.openclaw.apiKey = $("settingsOpenclawKey").value;
  try {
    const r = await api("/api/settings", payload, { timeout: 20000 });
    settingsSnapshot = r;
    settingsDirty = false;
    populateSettings(r);
    message("settingsFeedback", copy("settings.saved"));
    await refresh();
  } catch (e) {
    message("settingsFeedback", errorCopy(e), true);
  } finally {
    saving = false;
    $("saveSettings").disabled = demoMode || !local;
  }
}
async function revertSettings() {
  if (demoMode || !local) return;
  if (!confirm(t("settings.confirmRevert"))) return;
  try {
    const r = await api("/api/settings/revert", {}, { timeout: 15000 });
    settingsSnapshot = r;
    settingsDirty = false;
    populateSettings(r);
    message("settingsFeedback", copy("settings.reverted"));
    await refresh();
  } catch (e) {
    message("settingsFeedback", errorCopy(e), true);
  }
}
function diagRow(dl, labelKey, value) {
  dl.append(el("dt", "", t(labelKey)));
  const dd = el("dd", "", value == null || value === "" ? "—" : String(value));
  dd.dir = "auto";
  dl.append(dd);
}
function renderDiagnostics() {
  const box = $("diagnosticsOut");
  if (!box) return;
  box.replaceChildren();
  if (!diagnostics) {
    box.append(el("div", "empty", t("settings.diagnosticsEmpty")));
    return;
  }
  const d = diagnostics;
  const dl = el("dl");
  diagRow(dl, "diag.version", d.version);
  diagRow(
    dl,
    "diag.binding",
    `${d.binding?.host}:${d.binding?.port} · ${t(d.binding?.loopbackOnly ? "diag.loopback" : "diag.network")} · ${t("diag.noAuth")}`,
  );
  diagRow(
    dl,
    "diag.paperclip",
    `${d.paperclip?.url || "—"} · ${d.paperclip?.healthState || "—"} · ${t(d.paperclip?.apiKeyConfigured ? "diag.keyConfigured" : "diag.keyMissing")}`,
  );
  diagRow(
    dl,
    "diag.company",
    d.paperclip?.company ? `${d.paperclip.company.name} (${d.paperclip.company.id})` : d.paperclip?.companyError || "—",
  );
  const herdr = d.herdr || {};
  const sessions = Array.isArray(herdr.sessions)
    ? `${herdr.sessions.filter((s) => s.running).length}/${herdr.sessions.length}`
    : "—";
  diagRow(
    dl,
    "diag.herdr",
    `${t(herdr.binaryFound ? "diag.binaryFound" : "diag.binaryMissing")} · ${t("diag.sessions")}: ${sessions}${herdr.error ? " · " + herdr.error : ""}`,
  );
  diagRow(
    dl,
    "diag.openclaw",
    `${t(d.openclaw?.endpointConfigured ? "diag.endpointConfigured" : "diag.endpointMissing")} · ${d.openclaw?.model || "—"} · ${t(d.openclaw?.apiKeyConfigured ? "diag.keyConfigured" : "diag.keyMissing")}`,
  );
  diagRow(
    dl,
    "diag.execution",
    `${t("settings.execution.scheduleShort")} · ${t("settings.execution.confirmShort")} · ${t("settings.execution.concurrentShort")}`,
  );
  diagRow(dl, "diag.projects", d.projectsRegistered ?? "—");
  diagRow(dl, "diag.settingsFile", d.settingsFile);
  diagRow(dl, "diag.secretsStore", d.secretsStore);
  diagRow(dl, "diag.networkNotReady", t("diag.networkNotReady"));
  box.append(dl);
  const raw = el("details", "advanced tech");
  raw.append(el("summary", "", t("diag.raw")));
  const pre = el("pre", "raw-diag", JSON.stringify(d, null, 2));
  pre.dir = "ltr";
  raw.append(pre);
  box.append(raw);
}
function renderDashboardRestart() {
  const available = !demoMode && local && dashboardRuntime?.restartAvailable === true &&
    typeof dashboardRuntime.instanceId === "string" && dashboardRuntime.instanceId !== "";
  $("dashboardRestartControls").hidden = !available;
  $("workspaceStopControls").hidden = !available || dashboardRuntime?.stopAvailable !== true;
  $("stopWorkspace").disabled = dashboardRestartPending || dashboardRestartUnknown;
  $("restartDashboard").disabled = !available || dashboardRestartPending || dashboardRestartUnknown;
}
function applyDashboardServiceSnapshot(snapshot) {
  if (!local || demoMode || dashboardRestartPending || dashboardRestartUnknown) return;
  dashboardRuntime = snapshot;
  renderDashboardRestart();
}
async function checkDashboardRestart() {
  if (!local || demoMode || dashboardRestartPending || dashboardRestartUnknown) return;
  try {
    dashboardRuntime = await api("/api/service/runtime", undefined, { timeout: 3000 });
  } catch {
    dashboardRuntime = null;
  }
  renderDashboardRestart();
}
async function restartOnlyDashboard() {
  if (!local || demoMode || dashboardRestartPending || dashboardRestartUnknown || !dashboardRuntime?.restartAvailable) return;
  const oldInstance = dashboardRuntime.instanceId;
  if (!oldInstance || !window.confirm(t("settings.dashboardRestartConfirm"))) return;
  dashboardRestartPending = true;
  renderDashboardRestart();
  bind("dashboardRestartFeedback", copy("settings.dashboardRestartStarting"));
  try {
    const accepted = await api("/api/service/restart", { confirm: true }, { timeout: 6000 });
    if (accepted?.restarting !== true) {
      dashboardRestartPending = false;
      dashboardRestartUnknown = true;
      renderDashboardRestart();
      bind("dashboardRestartFeedback", copy("settings.dashboardRestartUnknown"));
      return;
    }
  } catch (e) {
    // A dropped transport after the click can mean the restart already began.
    if (!["msg.network", "msg.timeoutUnknown"].includes(e.detail?.key)) {
      bind("dashboardRestartFeedback", copy("settings.dashboardRestartRejected", { reason: errorCopy(e) }));
      dashboardRestartPending = false;
      renderDashboardRestart();
      return;
    }
  }
  const stopAt = Date.now() + 30000;
  while (Date.now() < stopAt) {
    await new Promise((resolve) => setTimeout(resolve, 800));
    try {
      const next = await api("/api/service/runtime", undefined, { timeout: 2000 });
      if (typeof next.instanceId === "string" && next.instanceId && next.instanceId !== oldInstance) {
        window.location.reload();
        return;
      }
    } catch {
      // Temporary unavailability is expected during restart.
    }
  }
  dashboardRestartPending = false;
  dashboardRestartUnknown = true;
  bind("dashboardRestartFeedback", copy("settings.dashboardRestartUnknown"));
  renderDashboardRestart();
}
async function runDiagnostics() {
  if (demoMode || !local) return;
  $("runDiagnostics").disabled = true;
  try {
    diagnostics = await api("/api/diagnostics", undefined, { timeout: 20000 });
    renderDiagnostics();
  } catch (e) {
    message("settingsFeedback", errorCopy(e), true);
  } finally {
    $("runDiagnostics").disabled = false;
  }
}

// --- Demo data ----------------------------------------------------------------
function renderDemoDocs() {
  const box = $("demoDocs");
  if (!box) return;
  box.replaceChildren();
  if (!demoMode || !demoData?.docs?.length) return;
  for (const doc of demoData.docs) {
    const article = el("article", "demo-doc");
    article.append(el("b", "mono", doc.name));
    const pre = el("pre", "", doc.body);
    article.append(pre);
    box.append(article);
  }
}
function applyDemo() {
  if (!demoData) return;
  lastHealthAt = null;
  company = { ...demoData.company };
  members = demoData.agents || [];
  issues = demoData.tickets || [];
  local = false;
  online = false;
  projects = demoData.projects || [];
  paperclipProjects = demoData.paperclipProjects || [];
  runs = demoData.runs || [];
  runsAvailable = demoData.runsAvailable !== false;
  discoveryError = null;
  discoveryBusy = false;
  if (!settingsDirty) {
    settingsSnapshot = demoData.settings || null;
    populateSettings(settingsSnapshot);
  }
}
async function enterDemo() {
  try {
    if (!demoData) {
      const res = await fetch("/demo/workspace.json", { cache: "no-store" });
      if (!res.ok) throw new Error();
      demoData = await res.json();
    }
    demoMode = true;
    ++refreshEpoch;
    clearTimeout(autoTimer);
    loading = refreshQueued = false;
    $("refresh").disabled = false;
    discovery = null;
    discoveryChoice = null;
    testResults = { paperclip: null, herdr: null, openclaw: null };
    diagnostics = null;
    applyDemo();
    render();
    go("overview");
  } catch {
    message("notice", copy("demo.failed"), true);
  }
}
function exitDemo() {
  demoMode = false;
  demoData = null;
  settingsDirty = false;
  discovery = null;
  discoveryChoice = null;
  discoveryState = null;
  diagnostics = null;
  settingsSnapshot = null;
  settingsPopulated = false;
  lastSettingsError = null;
  rosterProblem = null;
  company = null;
  local = false;
  online = null;
  members = [];
  issues = [];
  projects = [];
  paperclipProjects = [];
  runs = [];
  runsAvailable = false;
  staleDatasets.clear();
  lastValidByDataset.clear();
  onlineStreak = 0;
  lastHerdrHeaderAttempt = 0;
  if (currentTab === "overview") {
    render();
    refresh(false, true);
  } else {
    go("overview");
    render();
  }
}

// --- Master render ------------------------------------------------------------
function projectChoices() {
  const map = new Map();
  for (const p of paperclipProjects) if (p.id) map.set(p.id, p.name || p.id);
  for (const p of projects)
    if (p.paperclipProjectId && !map.has(p.paperclipProjectId))
      map.set(p.paperclipProjectId, p.paperclipProjectName || p.name || p.paperclipProjectId);
  return [...map.entries()];
}
function renderPlanProject() {
  const select = $("planProject");
  if (!select) return;
  const choices = projectChoices();
  const ids = choices.map(([id]) => id);
  let wanted = "";
  if (activePlanProject && ids.includes(activePlanProject)) wanted = activePlanProject;
  else if (select.value && ids.includes(select.value)) wanted = select.value;
  if (!wanted) {
    const reg = projects.find((p) => ids.includes(p.paperclipProjectId));
    wanted = reg?.paperclipProjectId || ids[0] || "";
  }
  const signature = JSON.stringify(choices);
  if (select.dataset.options !== signature) {
    const list = choices.length ? choices : [["", t("plan.projectRequired")]];
    fillSelect(select, list, wanted);
    select.dataset.options = signature;
  }
  if (wanted) select.value = wanted;
  activePlanProject = select.value;
  const selected = choices.find(([id]) => id === select.value);
  $("planProjectNote").textContent = selected
    ? t("plan.projectNote", { name: selected[1] })
    : t("plan.projectRequired");
  $("planProjectBox").classList.toggle("missing", !selected);
  const leadButton = $("planManager");
  const managedProject = paperclipProjects.find((p) => p.id === select.value);
  if (leadButton) {
    leadButton.hidden = !managedProject || !canWrite();
    leadButton.onclick = managedProject ? () => projectLeadEditor(managedProject) : null;
  }
}
function herdrHeaderStatus() {
  if (demoMode) return { state: "demo", key: "app.herdrDemo" };
  if (discoveryError) {
    const reason = discoveryError.key;
    if (reason === "err.localSettings" || reason === "err.localTargets")
      return { state: "local", key: "app.herdrLocalOnly" };
    if (reason === "err.herdrMissing" || reason === "err.herdrExe")
      return { state: "missing", key: "app.herdrMissing", detail: discoveryError };
    return { state: "unreachable", key: "app.herdrUnreachable", detail: discoveryError };
  }
  if (!discoveryState) return { state: "checking", key: "app.herdrChecking" };
  if (!Array.isArray(discoveryState.sessions) || !Array.isArray(discoveryState.targets))
    return { state: "unreachable", key: "app.herdrUnreachable" };
  const sessions = discoveryState.sessions;
  const running = runningHerdrSessions(sessions);
  if (running.size === 0) {
    if (sessions.some((s) => s?.unreachable))
      return { state: "unreachable", key: "app.herdrUnreachable" };
    if (sessions.some((s) => s?.running === false))
      return { state: "stopped", key: "app.herdrStopped" };
    return { state: "no-session", key: "app.herdrNoSession" };
  }
  // A shell, an unsupported adapter or an entry from a stopped session
  // cannot substantiate agent readiness. The server classifies live targets.
  const liveTargets = discoveryState.targets.filter((row) => row && running.has(row.session));
  const recognized = liveTargets.filter((row) => row.adapterKnown === true);
  const partial = discoveryState.errors?.length > 0 || sessions.some((s) => s?.unreachable);
  if (!recognized.length) return partial
    ? { state: "partial", key: "app.herdrPending", detail: copy("app.herdrPartial") }
    : liveTargets.length
      ? { state: "unrecognized", key: "app.herdrUnrecognized" }
      : { state: "no-agents", key: "app.herdrNoAgents" };
  const ready = recognized.filter((row) => row.readiness === "ready").length;
  const busy = recognized.filter((row) => row.readiness === "busy").length;
  const blocked = recognized.filter((row) => ["blocked", "onboarding"].includes(row.readiness)).length;
  const vars = { ready, busy, blocked, unknown: recognized.length - ready - busy - blocked, waiting: recognized.length - ready };
  const detail = [copy("app.herdrCounts", vars), partial ? [" ", copy("app.herdrPartial")] : null];
  if (ready) return { state: vars.waiting ? "mixed" : "ready", key: vars.waiting ? "app.herdrMixed" : "app.herdrReady", vars, detail };
  if (busy && blocked) return { state: "busy-blocked", key: "app.herdrBusyBlocked", vars, detail };
  if (blocked) return { state: "blocked", key: "app.herdrBlocked", vars, detail };
  if (busy) return { state: "busy", key: "app.herdrBusy", vars, detail };
  return { state: "partial", key: "app.herdrPending", detail };
}
function renderHerdrHeader() {
  const badge = $("herdrHealth");
  const { state, key, vars, detail } = herdrHeaderStatus();
  const label = t(key, vars);
  if (badge.textContent !== label) badge.textContent = label;
  badge.dataset.state = state;
  badge.title = detail ? text(detail) : label;
  badge.classList.toggle("online", state === "ready");
  badge.classList.toggle("demo-pill", state === "demo");
  badge.classList.toggle("attention", ["mixed", "blocked", "busy-blocked", "missing", "unreachable"].includes(state));
}
function render() {
  renderHerdrHeader();
  $("health").textContent = demoMode
    ? t("demo.badge")
    : t(online == null ? "app.connecting" : online ? "app.online" : "app.offline");
  $("health").classList.toggle("online", online === true && !demoMode);
  $("health").classList.toggle("demo-pill", demoMode);
  $("demoBanner").hidden = !demoMode;
  const staleTag = $("staleTag");
  if (staleTag) {
    const stale = !demoMode && staleDatasets.size > 0;
    staleTag.hidden = !stale;
    staleTag.textContent = stale
      ? t("app.staleAt", { time: fmtTime([...staleDatasets].map((name) => lastValidByDataset.get(name)).filter(Boolean).sort()[0]) || "—" })
      : "";
    staleTag.classList.toggle("stale", stale);
  }
  $("company").textContent = company?.name || t("app.company");
  $("projectCount").textContent = text(projects.length);
  $("agentCount").textContent = text(members.length);
  $("taskCount").textContent = text(issues.length);
  $("teamPreview").replaceChildren(
    ...(members.length ? members.slice(0, 4).map(person) : [el("div", "empty", t("msg.firstMember"))]),
  );
  const parentWas = $("parent").value;
  options(
    $("parent"),
    issues.map((i) => [i.id, `${ref(i)} · ${i.titleWarning ? t("work.checkTitle") + " · " : ""}${i.title}`]),
    t("plan.newParent"),
  );
  if (parentWas && !$("parent").value && !pendingPlan) message("planFeedback", copy("msg.parentGone"), true);
  syncParent();
  const choices = members.filter(eligible).map((a) => [a.id, a.name]);
  document.querySelectorAll(".assignee").forEach((s) => options(s, choices, t("step.select")));
  options(
    $("filter"),
    members.map((a) => [a.id, a.name]),
    t("work.all"),
  );
  const projectChoicesList = projectChoices();
  options($("projectFilter"), projectChoicesList, t("work.allProjects"));
  renderPlanProject();
  $("savePlan").textContent = t(pendingPlan && !saving ? "msg.retry" : "plan.save");
  syncPlanSave();
  updateEnroll();
  renderTeam();
  renderHerdrDiscovery();
  renderTasks();
  renderOverview();
  renderProjects();
  renderSettings();
  renderDiagnostics();
  renderRecentPaths();
}

// --- Existing planner/enrol helpers ------------------------------------------
function syncParent() {
  const existing = !!$("parent").value;
  $("titleLabel").hidden = existing;
  $("planTitle").required = !existing;
  const issue = issues.find((i) => i.id === $("parent").value);
  const warning = $("parentWarning");
  warning.hidden = !issue?.titleWarning;
  warning.replaceChildren(...(issue?.titleWarning ? [titleNotice(issue)] : []));
}
function numberSteps() {
  [...$("steps").children].forEach(
    (r, i) => (r.querySelector(".step-num").textContent = t("step.number", { n: i + 1 })),
  );
}
function addStep(title = "") {
  if ($("steps").children.length >= 20) return message("planFeedback", copy("msg.maxSteps"), true);
  const row = $("stepTemplate").content.firstElementChild.cloneNode(true);
  DeskLocale.apply(row);
  row.querySelector(".step-title").value = title;
  options(
    row.querySelector("select"),
    members.filter(eligible).map((a) => [a.id, a.name]),
    t("step.select"),
  );
  const select = row.querySelector(".assignee");
  select.onchange = () => onOwnerChanged(row);
  row.querySelector(".remove").onclick = () => {
    row.remove();
    if (!$("steps").children.length) addStep();
    numberSteps();
  };
  $("steps").append(row);
  numberSteps();
  return row;
}
function suggestOwner(prefer, pool) {
  const all = pool.filter(eligible);
  const linked = all.filter((a) => a.connection?.mode === "agent");
  const manual = all.filter((a) => a.connection?.mode === "manual");
  const linkedReady = linked.filter((a) => a.lastCheck?.ready === true);
  const manualReady = manual.filter((a) => a.lastCheck?.ready === true);
  const first = (list, reasonKey) => (list.length ? { member: list[0], reasonKey } : null);
  if (prefer === "linked") {
    return (
      first(linkedReady, "template.ownerReason.readyLinked") ||
      first(linked, "template.ownerReason.linked") ||
      first(all, "template.ownerReason.fallback") || { member: null, reasonKey: "" }
    );
  }
  if (prefer === "manual") {
    return (
      first(manualReady, "template.ownerReason.readyManual") ||
      first(manual, "template.ownerReason.manual") ||
      first(all, "template.ownerReason.fallback") || { member: null, reasonKey: "" }
    );
  }
  return (
    first(linkedReady, "template.ownerReason.readyLinked") ||
    first(manualReady, "template.ownerReason.readyManual") ||
    first(linked, "template.ownerReason.linked") ||
    first(manual, "template.ownerReason.manual") ||
    first(all, "template.ownerReason.fallback") || { member: null, reasonKey: "" }
  );
}
function setOwner(row, member, reasonKey) {
  const select = row.querySelector(".assignee");
  const reason = row.querySelector(".owner-reason");
  if (member) select.value = member.id;
  row.dataset.suggested = member?.id || "";
  row.dataset.reasonKey = reasonKey || "";
  if (reason) reason.textContent = member && reasonKey ? t(reasonKey, { name: member.name }) : "";
}
function onOwnerChanged(row) {
  const select = row.querySelector(".assignee");
  const chosen = memberFor(select.value);
  const reason = row.querySelector(".owner-reason");
  if (!reason) return;
  if (!chosen) {
    reason.textContent = "";
    return;
  }
  if (select.value === row.dataset.suggested && row.dataset.reasonKey)
    reason.textContent = t(row.dataset.reasonKey, { name: chosen.name });
  else reason.textContent = t("template.ownerReason.user");
}
const TEMPLATES = {
  dcc: ["template.dcc.1", "template.dcc.2", "template.dcc.3"],
  pdf: ["template.pdf.1", "template.pdf.2", "template.pdf.3"],
  research: ["template.research.1", "template.research.2", "template.research.3"],
};
const TEMPLATE_PREF = {
  dcc: ["any", "linked", "manual"],
  pdf: ["any", "linked", "manual"],
  research: ["any", "linked", "manual"],
};
function template() {
  const id = $("templateSelect")?.value || "";
  if (!id || !TEMPLATES[id]) return message("planFeedback", copy("template.noneSelected"), true);
  const parent = issues.find((i) => i.id === $("parent").value);
  let topic = ($("parent").value ? parent?.title : $("planTitle").value)?.trim();
  if (!topic) {
    if ($("parent").value) return message("planFeedback", copy("template.needTitle"), true);
    topic = t("template." + id + ".name");
    $("planTitle").value = topic;
  }
  if (parent?.titleWarning || unreadableTitle(topic))
    return message("planFeedback", copy("msg.templateTitle"), true);
  const rows = [...$("steps").children];
  if (
    rows.length === 1 &&
    !rows[0].querySelector("input").value &&
    !rows[0].querySelector("select").value &&
    !rows[0].querySelector("textarea").value
  )
    rows[0].remove();
  if ($("steps").children.length > 20 - TEMPLATES[id].length)
    return message("planFeedback", copy("msg.templateFull"), true);
  const excerpt = topic.slice(0, 160).replace(/[\uD800-\uDBFF]$/u, "");
  TEMPLATES[id].forEach((stepKey, idx) => {
    // A template fills the draft only. It never calls the API, wakes an agent or sends a message.
    const row = addStep(`${t(stepKey)} — ${excerpt}`);
    const choice = suggestOwner(TEMPLATE_PREF[id][idx] || "any", members);
    if (choice.member) setOwner(row, choice.member, choice.reasonKey);
  });
  numberSteps();
  message("planFeedback", copy("template.applied", { name: t("template." + id + ".name") }));
}
function planManagerMember() {
  const project = paperclipProjects.find((p) => p.id === $("planProject").value);
  return members.find((a) => a.id === project?.leadAgentId && eligible(a));
}
function managerHandoff() {
  return !$("parent").value && $("toProjectManager").checked;
}
function syncManagerMode() {
  const attached = Boolean($("parent").value);
  const lead = planManagerMember(), active = managerHandoff();
  $("managerMode").hidden = attached || !paperclipProjects.some((p) => p.id === $("planProject").value);
  $("managerBriefField").hidden = !active;
  $("managerBrief").disabled = !active;
  $("managerBrief").required = active;
  $("planStepsGroup").hidden = active;
  $("planStepsGroup").disabled = active;
  $("managerModeHint").textContent = active
    ? t(lead ? lead.connection?.mode === "manual" ? "plan.managerManual" : "plan.managerSelected" : "plan.managerMissing",
      {name:lead?.name || ""})
    : "";
}
function syncPlanSave() {
  syncManagerMode();
  const eligibleMembers = members.filter(eligible);
  const hint = !canWrite() ? "begin.planNotConnected" :
    !eligibleMembers.length ? "begin.planNeedAgent" :
    !$("parent").value && !$("planProject").value ? "begin.planNeedProject" :
    managerHandoff() && !planManagerMember() ? "plan.managerMissing" : "begin.planSaveHint";
  bind("planSaveHint", copy(hint));
  $("savePlan").disabled =
    saving ||
    !canWrite() ||
    (!pendingPlan &&
      (!eligibleMembers.length || (!$("parent").value && !$("planProject").value) ||
       (managerHandoff() && (!planManagerMember() || !$("managerBrief").value.trim()))));
}
function unlockPlan() {
  pendingPlan = null;
  $("planFields").disabled = false;
  $("discard").hidden = true;
  $("savePlan").textContent = t("plan.save");
}
async function savePlan(event) {
  event.preventDefault();
  if (saving || !canWrite() || !company) return;
  if (!pendingPlan) {
    const manager = managerHandoff() ? planManagerMember() : null;
    if (managerHandoff() && (!manager || !$("managerBrief").value.trim())) return;
    const rows = manager ? [] : [...$("steps").children];
    const badParent = !$("parent").value && unreadableTitle($("planTitle").value);
    const badStep = rows.findIndex((row) => unreadableTitle(row.querySelector(".step-title").value));
    if (badParent || badStep !== -1) {
      const field = badParent ? copy("field.parentTitle") : copy("step.number", { n: badStep + 1 });
      (badParent ? $("planTitle") : rows[badStep].querySelector(".step-title")).focus();
      return message("planFeedback", copy("err.unreadableTitle", { field }), true);
    }
    const needsProject = !$("parent").value;
    if (needsProject && !$("planProject").value) {
      $("planProject").focus();
      return message("planFeedback", copy("plan.projectRequired"), true);
    }
    pendingPlan = {
      companyId: company.id,
      requestId: crypto.randomUUID(),
      parentId: $("parent").value,
      title: $("parent").value ? "" : $("planTitle").value,
      projectId: needsProject ? $("planProject").value : "",
      ...(manager ? {managerAgentId:manager.id, managerBrief:$("managerBrief").value.trim()} : {}),
      steps: rows.map((r) => ({
        title: r.querySelector("input").value,
        assigneeAgentId: r.querySelector("select").value,
        description: r.querySelector("textarea").value,
      })),
    };
  }
  saving = true;
  $("savePlan").disabled = true;
  $("discard").hidden = true;
  $("planFields").disabled = true;
  message("planFeedback", copy("msg.saving"));
  try {
    const data = await api("/api/plans", pendingPlan);
    const sentToManager = Boolean(pendingPlan.managerAgentId);
    unlockPlan();
    $("toProjectManager").checked = false;
    $("managerBrief").value = "";
    $("planTitle").value = "";
    $("parent").value = "";
    syncParent();
    if (data.parent?.projectId) {
      activePlanProject = data.parent.projectId;
      const pf = $("projectFilter");
      if (pf) pf.value = data.parent.projectId;
    }
    $("steps").replaceChildren();
    addStep();
    message(
      "planFeedback",
      copy(sentToManager ? "msg.managerSaved" : "msg.saved", { id: ref(data.parent), count: data.children.length }),
      false,
      true,
    );
  } catch (e) {
    message("planFeedback", [errorCopy(e), "\n", copy("msg.retryHelp")], true);
    $("discard").hidden = false;
    $("savePlan").textContent = t("msg.retry");
  } finally {
    saving = false;
    syncPlanSave();
    await refresh();
  }
}

// --- Pointer tilt (showcase card only; mouse + fine pointer + motion on) ------
function initTilt() {
  const fine = window.matchMedia ? window.matchMedia("(hover: hover) and (pointer: fine)") : null;
  const reduced = window.matchMedia ? window.matchMedia("(prefers-reduced-motion: reduce)") : null;
  document.querySelectorAll("[data-ca-tilt]").forEach((sensor) => {
    const card = sensor.querySelector(".ca-depth-card");
    if (!card) return;
    const reset = () => {
      card.style.setProperty("--tilt-x", "0deg");
      card.style.setProperty("--tilt-y", "0deg");
    };
    sensor.addEventListener("pointermove", (e) => {
      if (
        e.pointerType !== "mouse" ||
        !fine?.matches ||
        reduced?.matches ||
        document.documentElement.dataset.motion === "off"
      )
        return;
      const rect = sensor.getBoundingClientRect();
      if (!rect.width || !rect.height) return;
      const cap = Number(sensor.dataset.caTilt) || 8;
      const px = Math.min(1, Math.max(-1, (e.clientX - rect.left - rect.width / 2) / (rect.width / 2)));
      const py = Math.min(1, Math.max(-1, (e.clientY - rect.top - rect.height / 2) / (rect.height / 2)));
      card.style.setProperty("--tilt-x", (-py * cap).toFixed(2) + "deg");
      card.style.setProperty("--tilt-y", (px * cap).toFixed(2) + "deg");
      card.style.setProperty("--spot-x", (((e.clientX - rect.left) / rect.width) * 100).toFixed(1) + "%");
      card.style.setProperty("--spot-y", (((e.clientY - rect.top) / rect.height) * 100).toFixed(1) + "%");
    });
    sensor.addEventListener("pointerleave", reset);
    sensor.addEventListener("pointercancel", reset);
    window.addEventListener("blur", reset);
  });
}

// --- Start --------------------------------------------------------------------
async function start() {
  const refreshButton = $("refresh");
  refreshButton.disabled = true;
  try {
    await DeskLocale.load();
  } catch {
    message("notice", "\u0641\u0627\u06cc\u0644 \u0632\u0628\u0627\u0646 \u0628\u0627\u0631\u06af\u06cc\u0631\u06cc \u0646\u0634\u062f. \u0628\u0631\u0627\u06cc \u062a\u0644\u0627\u0634 \u062f\u0648\u0628\u0627\u0631\u0647\u060c \u00ab\u062a\u0627\u0632\u0647\u200c\u0633\u0627\u0632\u06cc\u00bb \u0631\u0627 \u0628\u0632\u0646\u06cc\u062f. / Could not load the language file. Use Refresh to retry.", true);
    refreshButton.onclick = start;
    return;
  } finally {
    refreshButton.disabled = false;
  }
  message("notice", "");
  wireAppearance();
  const guide = $("beginGuide");
  try { guide.open = localStorage.getItem("desk.beginGuide") !== "closed"; } catch { /* optional */ }
  guide.addEventListener("toggle", () => {
    try { localStorage.setItem("desk.beginGuide", guide.open ? "open" : "closed"); } catch { /* optional */ }
  });
  initTilt();
  document.querySelectorAll("[data-lang]").forEach(
    (b) =>
      (b.onclick = () => {
        DeskLocale.select(b.dataset.lang);
        renderMode();
        numberSteps();
        render();
        bindings.forEach((binding, id) => paint(id, binding));
      }),
  );
  document
    .querySelectorAll("[data-tab],[data-go]")
    .forEach((b) => b.addEventListener("click", () => go(b.dataset.tab || b.dataset.go)));
  $("refresh").onclick = () => refresh(true);
  $("discoveryRefresh").onclick = () => refreshDiscovery(true);
  $("enterDemo").onclick = enterDemo;
  $("enterDemo2").onclick = enterDemo;
  $("exitDemo").onclick = exitDemo;
  $("discoverForm").onsubmit = runDiscover;
  $("cancelScan").onclick = cancelDiscover;
  $("pickFolderBtn").onclick = pickFolder;
  $("rejectPreview").onclick = () => {
    clearDiscovery();
    message("discoverFeedback", copy("projects.rejected"));
    // Return focus and scroll so the scan button is visible below the sticky header.
    revealDiscover();
    requestAnimationFrame(revealDiscover);
  };
  $("registerProjectBtn").onclick = registerProject;
  $("registerName").oninput = () => {
    $("registerName").dataset.touched = "1";
    updateRegisterBox();
  };
  $("registerTarget").onchange = () => updateRegisterBox();
  $("relocateForm").onsubmit = relocateProject;
  $("settingsForm").oninput = () => {
    settingsDirty = true;
  };
  $("settingsForm").onsubmit = saveSettings;
  $("revertSettings").onclick = revertSettings;
  $("testPaperclip").onclick = () => testConnection("paperclip");
  $("testHerdr").onclick = () => testConnection("herdr");
  $("testOpenclaw").onclick = () => testConnection("openclaw");
  $("verifyOpenclaw").onclick = () => testConnection("openclaw", { runTest: true });
  $("runDiagnostics").onclick = runDiagnostics;
  $("restartDashboard").onclick = restartOnlyDashboard;
  $("stopWorkspace").onclick = async () => {
    if (!local || demoMode || dashboardRestartPending || dashboardRestartUnknown ||
        dashboardRuntime?.stopAvailable !== true || !window.confirm(t("settings.workspaceStopConfirm"))) return;
    dashboardRestartPending = true;
    renderDashboardRestart();
    try {
      await api("/api/service/stop", { confirm: true });
      bind("dashboardRestartFeedback", copy("settings.workspaceStopRequested"));
    } catch (e) {
      dashboardRestartPending = false;
      bind("dashboardRestartFeedback", copy("settings.dashboardRestartRejected", { reason: errorCopy(e) }));
      renderDashboardRestart();
    }
  };
  $("parent").onchange = () => {
    syncParent();
    syncPlanSave();
  };
  $("planProject").onchange = () => {
    activePlanProject = $("planProject").value;
    renderPlanProject();
    syncPlanSave();
  };
  $("projectFilter").onchange = renderTasks;
  $("addStep").onclick = () => addStep()?.querySelector("input").focus();
  $("template").onclick = template;
  $("discard").onclick = () => {
    if (confirm(t("msg.unlockConfirm"))) {
      unlockPlan();
      message("planFeedback", copy("msg.unlocked"));
    }
  };
  $("toProjectManager").onchange = syncPlanSave;
  $("managerBrief").oninput = syncPlanSave;
  $("planForm").onsubmit = savePlan;
  $("preset").onchange = () => {
    const p = $("preset").value;
    $("memberName").value = p === "other" ? "" : p;
    $("mode").value = p === "Antigravity" ? "agent" : "manual";
    modeChanged();
  };
  $("mode").onchange = modeChanged;
  $("scan").onclick = () => scan();
  $("namespace").onchange = () => scan(false);
  $("herdrDiscoveryDiagnostics").onclick = () => {
    go("settings");
    requestAnimationFrame(() => {
      const button = $("runDiagnostics");
      button?.scrollIntoView({ block: "center" });
      button?.focus({ preventScroll: true });
    });
  };
  $("target").onchange = updateEnroll;
  $("managedProfile").onchange = updateEnroll;
  $("refreshProfiles").onclick = loadManagedProfiles;
  $("useManual").onclick = () => {
    $("mode").value = "manual";
    modeChanged();
  };
  $("enrollForm").onsubmit = enroll;
  $("filter").onchange = renderTasks;
  $("closeDetail").onclick = () => $("detail").close();
  $("copy").onclick = async () => {
    try {
      await navigator.clipboard.writeText($("detailText").value);
      bind("copyHint", copy("dialog.copied"));
    } catch {
      $("detailText").select();
      bind("copyHint", copy("dialog.selectCopy"));
    }
  };
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden && !demoMode) scheduleAutoRefresh();
  });
  addStep();
  renderMode();
  render();
  refresh();
}
start();

/* No browser request may select a path or run an operation. */
document.addEventListener("DOMContentLoaded", () => {
  const button = document.getElementById("openStorageManager");
  if (!button) return;
  const status = document.getElementById("storageFeedback");
  let currentMessage = "";
  const locale = () => document.documentElement.lang.startsWith("fa") ? "fa" : "en";
  const render = () => { status.textContent = currentMessage ? t("storage.feedback." + currentMessage) : ""; };
  const show = (key) => { currentMessage = key; render(); };
  new MutationObserver(render).observe(document.documentElement, { attributes: true, attributeFilter: ["lang"] });
  let requested = false;
  let info = null;
  let busy = false;
  const section = button.closest("[data-page]");
  const location = document.getElementById("storageLocation");
  const usable = () => !demoMode && local;
  const showControls = () => {
    location.hidden = !usable() || !info?.path;
    document.getElementById("storagePath").textContent = location.hidden ? "" : info.path;
    button.disabled = busy || !usable() || !info?.available;
    if (!usable()) show("unavailable");
  };
  const update = () => {
    showControls();
    if (section.hidden || !usable() || requested) return;
    requested = true;
    fetch("/api/storage/status", { cache: "no-store" }).then(async (response) => {
      if (!response.ok) throw new Error("status");
      info = await response.json();
      showControls();
      show(info.available && usable() ? "" : info.reason === "different-root" ? "differentRoot" : "unavailable");
    }).catch(() => show("unavailable"));
  };
  new MutationObserver(update).observe(section, { attributes: true, attributeFilter: ["hidden"] });
  document.addEventListener("desk-storage-refresh", update);
  update();

  button.addEventListener("click", async () => {
    if (!usable() || !info?.available || busy) return;
    busy = true;
    showControls();
    show("opening");
    try {
      const response = await fetch("/api/storage/open-manager", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ language: locale() })
      });
      if (!response.ok) throw new Error("open");
      show("opened");
    } catch (_) {
      show("failed");
    } finally {
      busy = false;
      showControls();
    }
  });
});
