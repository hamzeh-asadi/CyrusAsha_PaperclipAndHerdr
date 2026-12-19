(() => {
  "use strict";
  const panel = document.getElementById("serviceCenter");
  if (!panel) return;
  const root = document.documentElement;
  const status = panel.querySelector("[data-sc-status]");
  const summary = panel.querySelector("[data-sc-summary]");
  const refresh = panel.querySelector("[data-sc-refresh]");
  const open = panel.querySelector("[data-sc-open]");
  const jump = panel.querySelector("[data-sc-agents]");
  const manager = panel.querySelector("[data-sc-manager]");
  const startupMode = panel.querySelector("[data-sc-mode]");
  const controls = panel.querySelector("[data-sc-controls]");
  for (const id of ["dashboardRestartControls", "workspaceStopControls", "dashboardRestartFeedback"]) {
    const node = document.getElementById(id);
    if (node) controls.append(node);
  }
  const words = {
    en: {
      title: "Service Center", intro: "Native Paperclip agents do not need Herdr. Add Herdr only for terminal-based agents that need it.",
      manager: "Install or start services", managerAsk: "Open the Windows Service Manager? No download or startup begins until you choose an action.",
      managerOpened: "Service Manager requested. Choose which service to install or start in the Windows window.",
      managerAlready: "The Service Manager window is already open.",
      managerFailed: "Could not open Service Manager. Double-click manage-services.cmd in the project folder.",
      paperclipOnly: "Startup mode: Paperclip only. Herdr is optional and was not started by Team Desk.",
      paperclipHerdr: "Startup mode: Paperclip + Herdr. Native agents still run directly in Paperclip.",
      paperclipExternal: "Startup mode: external services. Team Desk does not take ownership of their processes.",
      optionalInactive: "Optional, not started by Team Desk",
      refresh: "Check services", open: "Open Herdr terminal", agents: "Go to Agents",
      desk: "Team Desk", paper: "Paperclip", herdr: "Herdr",
      ready: "Online", stopped: "Offline", unknown: "Not verified", missing: "Not detected",
      managed: "Managed by Team Desk", external: "Not managed by this dashboard",
      noSession: "No running session", noTarget: "Running, no recognized CLI agent",
      hasTarget: "Recognized CLI agents:", sessions: "Running sessions:",
      running: "Checking services…", readyMsg: "Service status checked.",
      blocked: "Some service checks failed. Unverified states are shown above.",
      next: "For linked mode, open Herdr, start a supported CLI agent in a terminal, then check services again.",
      desktopOnly: "The button opens the Windows terminal on this computer, not in the browser. If the whole desk is stopped, double-click setup-dashboard.cmd to start it.",
      notStarted: "No live managed session is available. Start the workspace with setup-dashboard.cmd.",
      requested: "Asked Windows to open Herdr. Start your CLI agent there, then check services again.",
      already: "Team Desk already opened a Herdr window. Return to that window.",
      failure: "Herdr could not be opened. Check services again or use the Windows launcher.",
      confirm: "Open the current managed Herdr session in a Windows terminal? No agent will be started.",
    },
    fa: {
      title: "مرکز سرویس‌ها", intro: "ایجنت‌های بومی Paperclip به Herdr نیاز ندارند. Herdr را فقط برای ایجنت‌های ترمینالیِ نیازمند آن اضافه کنید.",
      manager: "نصب یا راه‌اندازی سرویس‌ها", managerAsk: "مدیر سرویس‌های ویندوز باز شود؟ تا خودتان عملی را انتخاب نکنید، نصب یا راه‌اندازی انجام نمی‌شود.",
      managerOpened: "درخواست باز شدن مدیر سرویس‌ها به ویندوز رسید. در پنجرهٔ آن، سرویس و عملیات دلخواه را انتخاب کنید.",
      managerAlready: "مدیر سرویس‌ها از قبل باز است.",
      managerFailed: "مدیر سرویس‌ها باز نشد. در پوشهٔ پروژه روی manage-services.cmd دوبار کلیک کنید.",
      paperclipOnly: "حالت راه‌اندازی: فقط Paperclip. میز کار Herdr را راه نینداخته و استفاده از آن اختیاری است.",
      paperclipHerdr: "حالت راه‌اندازی: Paperclip و Herdr. ایجنت‌های بومی همچنان مستقیم در Paperclip اجرا می‌شوند.",
      paperclipExternal: "حالت راه‌اندازی: سرویس‌های بیرونی. میز کار مالک فرایندهای آن‌ها نیست.",
      optionalInactive: "اختیاری؛ میز کار آن را راه نینداخته",
      refresh: "بررسی سرویس‌ها", open: "باز کردن ترمینال Herdr", agents: "رفتن به ایجنت‌ها",
      desk: "میز کار", paper: "Paperclip", herdr: "Herdr",
      ready: "آنلاین", stopped: "آفلاین", unknown: "تأیید نشده", missing: "پیدا نشد",
      managed: "تحت مدیریت میز کار", external: "خارج از مدیریت این داشبورد",
      noSession: "بدون نشست در حال اجرا", noTarget: "فعال، بدون ایجنت CLI شناخته‌شده",
      hasTarget: "ایجنت‌های CLI شناخته‌شده:", sessions: "نشست‌های فعال:",
      running: "در حال بررسی سرویس‌ها…", readyMsg: "وضعیت سرویس‌ها بررسی شد.",
      blocked: "بعضی بررسی‌ها انجام نشدند. موارد تأییدنشده در بالا مشخص‌اند.",
      next: "برای اتصال، Herdr را باز کنید، یک ایجنت CLI سازگار را در ترمینال آن اجرا کنید و دوباره بررسی بزنید.",
      desktopOnly: "ترمینال روی همین ویندوز باز می‌شود، نه داخل مرورگر. اگر کل برنامه متوقف است، روی setup-dashboard.cmd دوبار کلیک کنید.",
      notStarted: "نشست مدیریت‌شدهٔ زنده‌ای پیدا نشد. میز کار را با setup-dashboard.cmd اجرا کنید.",
      requested: "درخواست باز کردن Herdr به ویندوز رسید. ایجنت CLI را آنجا اجرا کنید و دوباره بررسی بزنید.",
      already: "میز کار قبلاً یک پنجرهٔ Herdr باز کرده. به همان پنجره برگردید.",
      failure: "Herdr باز نشد. دوباره وضعیت را بررسی کنید یا از راه‌انداز ویندوز استفاده کنید.",
      confirm: "نشست مدیریت‌شدهٔ Herdr در ترمینال ویندوز باز شود؟ هیچ ایجنتی اجرا نمی‌شود.",
    }
  };
  let current = null, feedback = "", busy = false, opening = false, managing = false;
  const lang = () => root.lang === "fa" ? "fa" : "en";
  const say = (key) => words[lang()][key];
  const num = (value) => new Intl.NumberFormat(lang()).format(value);
  function render() {
    for (const node of panel.querySelectorAll("[data-sc-copy]")) node.textContent = say(node.dataset.scCopy);
    const {runtime = null, diagnostics = null, discovery = null} = current || {};
    const activity = Array.isArray(diagnostics?.herdr?.sessions)
      ? diagnostics.herdr.sessions.filter((s) => s?.running === true && s?.unreachable !== true).length : null;
    const targets = Array.isArray(discovery?.targets) ? discovery.targets.length : null;
    const upstream = diagnostics?.paperclip?.online;
    const h = diagnostics?.herdr;
    const modeKey = {"paperclip-only":"paperclipOnly","paperclip-herdr":"paperclipHerdr","external":"paperclipExternal"}[runtime?.stackMode];
    startupMode.textContent = modeKey ? say(modeKey) : "";
    const deliberatelyInactive = runtime?.stackMode === "paperclip-only" && (activity === 0 || h?.binaryFound === false);
    const serviceRows = [
      [say("desk"), say(runtime || diagnostics || discovery ? "ready" : "unknown"), runtime ? say(runtime.stopAvailable ? "managed" : "external") : ""],
      [say("paper"), say(upstream === true ? "ready" : upstream === false ? "stopped" : "unknown"), ""],
      [say("herdr"), deliberatelyInactive ? say("optionalInactive") : h?.binaryFound === false ? say("missing") : activity === 0 ? say("noSession") :
        activity > 0 && targets === 0 ? say("noTarget") : activity > 0 && targets > 0 ?
          say("hasTarget") + " " + num(targets) : say("unknown"),
      activity === null ? "" : say("sessions") + " " + num(activity)]
    ];
    summary.replaceChildren(...serviceRows.map(([name, value, detail]) => {
      const group = document.createElement("div");
      for (const [tag, text] of [["dt", name], ["dd", value], ["dd", detail]]) {
        if (!text) continue;
        const child = document.createElement(tag);
        child.textContent = text;
        group.append(child);
      }
      return group;
    }));
    refresh.disabled = busy;
    manager.disabled = managing || runtime?.serviceManagerAvailable !== true;
    open.disabled = opening || busy || runtime?.herdrConsoleAvailable !== true || activity < 1;
    const next = panel.querySelector("[data-sc-next]");
    next.hidden = !(activity > 0 && targets === 0);
    status.textContent = feedback ? say(feedback) : "";
  }
  async function request(path, method = "GET", ms = 9500, payload = {confirm: true}) {
    const abort = new AbortController();
    const timer = setTimeout(() => abort.abort(), ms);
    try {
      const response = await fetch(path, {
        credentials: "same-origin", cache: "no-store", signal: abort.signal, method,
        headers: method === "POST" ? {"Content-Type":"application/json"} : undefined,
        body: method === "POST" ? JSON.stringify(payload) : undefined
      });
      if (!response.ok) throw new Error("unavailable");
      const result = await response.json();
      if (result === null || typeof result !== "object" || Array.isArray(result)) throw new Error("invalid response");
      return result;
    } finally { clearTimeout(timer); }
  }
  async function check(force = false) {
    if (busy) return;
    busy = true;
    feedback = "running";
    render();
    try {
      const [runtime, diagnostics, discovery] = await Promise.allSettled([
        request("/api/service/runtime"), request("/api/diagnostics"),
        request("/api/herdr/discovery" + (force ? "?refresh=1" : ""), "GET", 14500)
      ]);
      current = {runtime: runtime.value, diagnostics: diagnostics.value, discovery: discovery.value};
      if (typeof applyDashboardServiceSnapshot === "function") {
        applyDashboardServiceSnapshot(current.runtime || null);
      }
      feedback = [runtime, diagnostics, discovery].some((r) => r.status === "rejected") ? "blocked" : "readyMsg";
    } finally { busy = false; render(); }
  }
  refresh.addEventListener("click", () => void check(true));
  jump.addEventListener("click", () => document.querySelector('button[data-tab="agents"]')?.click());
  manager.addEventListener("click", async () => {
    if (manager.disabled || managing || !window.confirm(say("managerAsk"))) return;
    managing = true;
    render();
    try {
      const result = await request("/api/service/open-manager", "POST", 9500, {language: lang(), confirm: true});
      feedback = {"requested":"managerOpened","already-open":"managerAlready"}[result.state] || "managerFailed";
    } catch { feedback = "managerFailed"; }
    finally { managing = false; render(); }
  });
  open.addEventListener("click", async () => {
    if (opening || open.disabled || !window.confirm(say("confirm"))) return;
    opening = true;
    render();
    try {
      const result = await request("/api/service/herdr-console", "POST");
      feedback = {"requested":"requested","already-open":"already","session-not-ready":"notStarted"}[result.state] || "failure";
    } catch { feedback = "failure"; }
    finally { opening = false; render(); }
  });
  new MutationObserver(render).observe(root, {attributes: true, attributeFilter: ["lang"]});
  if ("IntersectionObserver" in window) {
    const firstView = new IntersectionObserver((entries, watcher) => {
      if (entries.some((entry) => entry.isIntersecting)) { watcher.disconnect(); void check(); }
    });
    firstView.observe(panel);
  }
  render();
})();
