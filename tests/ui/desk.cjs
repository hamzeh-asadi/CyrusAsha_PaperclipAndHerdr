/* Optional browser acceptance check for the Team Desk.
 * Fixed fixture only: no Paperclip, .env, CLI or real company.
 * Run with Edge or Chromium:
 *   NODE_PATH=test-tools/node_modules CHROME_BIN=<browser> node tests/ui/desk.cjs
 * Screenshots (optional): UI_SHOTS_DIR=<temp folder>
 */
const assert = require("node:assert/strict");
const http = require("node:http");
const fs = require("node:fs/promises");
const path = require("node:path");
const puppeteer = require("puppeteer-core");

const root = path.resolve(__dirname, "../..");
const shotsDir = process.env.UI_SHOTS_DIR || "";
const staticFiles = {
  "/": ["index.html", "text/html"],
  "/desk.css": ["desk.css", "text/css"],
  "/service-center.js": ["service-center.js", "text/javascript"],
  "/service-center.css": ["service-center.css", "text/css"],
  "/desk.js": ["desk.js", "text/javascript"],
  "/i18n.js": ["i18n.js", "text/javascript"],
  "/theme-init.js": ["theme-init.js", "text/javascript"],
  "/strings.json": ["strings.json", "application/json"],
  "/demo/workspace.json": ["demo/workspace.json", "application/json"],
  "/fonts/vazirmatn-arabic.woff2": ["fonts/vazirmatn-arabic.woff2", "font/woff2"],
  "/brand/desk-mark.png": ["brand/desk-mark.png", "image/png"],
};

const members = [
  {
    id: "linked",
    name: "Antigravity",
    status: "idle",
    lifecycleState: "ready",
    adapterType: "process",
    connection: { mode: "agent", target: "agy-studio", session: "studio" },
    companyId: "fixture",
  },
  {
    id: "manual",
    name: "Freebuff",
    role: "general",
    editRevision: "fixture-manual-original",
    runtimeMode: "manual",
    runtimeEditable: true,
    status: "idle",
    lifecycleState: "ready",
    adapterType: "process",
    connection: { mode: "manual" },
    companyId: "fixture",
  },
  { id: "qa", name: "Studio QA", status: "pending_approval", connection: { mode: "manual" }, companyId: "fixture" },
  {
    id: "legacy-1",
    name: "Legacy One",
    status: "idle",
    lifecycleState: "ready",
    adapterType: "process",
    hasOutputMapping: true,
    legacyBridge: true,
    companyId: "fixture",
  },
];
const tickets = [
  { id: "t-review", identifier: "TST-21", title: "بازبینی نتیجهٔ جست‌وجو", status: "in_review", projectId: "p1", assigneeAgentId: "manual", updatedAt: "2026-12-16T11:20:00Z" },
  { id: "t-progress", identifier: "TST-22", title: "ساخت فیلتر جست‌وجو", status: "in_progress", projectId: "p1", parentId: "t-review", assigneeAgentId: "manual", updatedAt: "2026-12-16T11:10:00Z" },
  { id: "t-backlog", identifier: "TST-23", title: "آزمون حالت خالی", status: "backlog", projectId: "p1", parentId: "t-review", assigneeAgentId: "linked", updatedAt: "2026-12-16T10:00:00Z" },
];
const runs = [
  { id: "run-0001", agentId: "manual", issueId: "t-progress", status: "running", createdAt: "2026-12-16T11:00:00Z", startedAt: "2026-12-16T11:00:05Z", costKnown: false, costUsd: null, usageKnown: false, uncertain: true, stopConfirmed: false },
  { id: "run-0002", agentId: "manual", issueId: "t-review", status: "failed", createdAt: "2026-12-16T10:30:00Z", startedAt: "2026-12-16T10:30:05Z", finishedAt: "2026-12-16T10:31:00Z", costKnown: true, costUsd: 0.0123, usageKnown: true, inputTokens: 1200, outputTokens: 300, uncertain: false, stopConfirmed: false },
];
const sampleProjects = [
  { path: "D:\\Sample Workspace\\Atlas Sample", name: "Atlas Sample", markers: [".git", "package.json", "AGENTS.md"], status: "detected" },
  { path: "D:\\Sample Workspace\\یادداشت نمونه", name: "یادداشت نمونه", markers: ["AGENTS.md"], status: "needs_review" },
];
const sampleWarnings = [{ path: "D:\\Sample Workspace\\secret-link", reason: "unlinked" }];

let settingsState = {
  groups: {
    paths: { scanRoots: [], recent: ["D:\\Sample Workspace"] },
    paperclip: { url: "http://localhost:3100", companyId: "", apiKeyConfigured: false },
    herdr: { executable: "" },
    openclaw: { endpoint: "http://127.0.0.1:18789", model: "fast-model", apiKeyConfigured: false },
    execution: { confirmRelease: true, scheduledRuns: false, automaticRuns: false, maxConcurrentRuns: 1 },
  },
  updatedAt: "",
};
let previousSettings = null;
const registered = [];
const writes = [];
const submissions = [];
const checks = {};
const requestLog = [];
let planCalls = 0;
let discoverCancel = false;
let discoverPosts = 0;
let discoveryCalls = 0;
let failTickets = false;
let malformedTickets = false;
let failLocale = false;
let paperclipHealthy = true;
let beginnerEmptyRoster = false;
let beginnerNoCompany = false;
let beginnerOwned = false;
let holdTickets = null;
let failRuns = false;
let failAgents = false;
let sessionFixture = { sessions: [{ name: "studio", running: true }] };
let targetFixtureEmpty = false;
let headerDiscoveryFixture = null;
let runtimeFixtureAvailable = false;
let restartFixtureRequested = false;
let instancePolls = 0;

async function fixture(req, res) {
  const { pathname: route } = new URL(req.url, "http://fixture.invalid");
  requestLog.push({ method: req.method, route, at: Date.now() });
  if (failLocale && route === "/strings.json") {
    res.writeHead(503, { "Cache-Control": "no-store" });
    return res.end("temporarily unavailable");
  }
  if (req.method === "GET" && Object.hasOwn(staticFiles, route)) {
    const [file, type] = staticFiles[route];
    res.writeHead(200, {
      "Content-Type": type,
      "Content-Security-Policy": "default-src 'self'; object-src 'none'",
      "Cache-Control": "no-store",
    });
    return res.end(await fs.readFile(path.join(root, "dashboard", file)));
  }
  const send = (code, value) => {
    res.writeHead(code, { "Content-Type": "application/json", "Cache-Control": "no-store" });
    res.end(JSON.stringify(value));
  };
  const body = async () => {
    let text = "";
    for await (const chunk of req) text += chunk;
    return text ? JSON.parse(text) : {};
  };
  if (req.method === "POST" && route === "/api/workspace/first") {
    assert.equal(beginnerNoCompany, true);
    assert.deepEqual(await body(), {name:"Test Workspace",confirm:true});
    beginnerNoCompany=false;
    return send(200, {created:true});
  }
  if (req.method === "GET") {
    if (route === "/health") return send(200, { status: "ok", paperclip: paperclipHealthy });
    if (route === "/api/agents") {
      if (beginnerNoCompany) return send(409, {
        error:"No workspace yet", i18n:{key:"err.createCompany", vars:{url:"http://" + req.headers.host, simple:beginnerOwned}}
      });
      if (failAgents) return send(503, { error: "agents unavailable" });
      return send(200, {
        company: { id: "fixture", name: "شرکت نمونه", boardUrl: "/sample-board" },
        agents: beginnerEmptyRoster ? [] : members.map((m) => (checks[m.id] ? { ...m, lastCheck: checks[m.id] } : m)),
        localControl: true,
        paperclip_online: true,
      });
    }
    if (route === "/api/tickets") {
      if (holdTickets) await holdTickets;
      if (malformedTickets) return send(200, { tickets: null });
      if (failTickets) return send(503, { error: "tickets unavailable" });
      return send(200, { tickets, paperclip_online: true });
    }
    if (route === "/api/projects")
      return send(200, {
        projects: registered,
        paperclipProjects: [{ id: "p1", name: "Atlas Sample", status: "in_progress", leadAgentId: "manual" }],
        company: { id: "fixture", name: "شرکت نمونه", issuePrefix: "TST" },
        paperclip_online: true,
      });
    if (route === "/api/runs") {
      if (failRuns) return send(200, { runs: [], available: false });
      return send(200, { runs, available: true });
    }
    if (route === "/api/storage/status") return send(200, { available: true, path: "X:/Local Storage Sample" });
    if (route === "/api/settings") return send(200, settingsState);
    if (route === "/api/diagnostics")
      return send(200, {
        version: "1.2.0",
        binding: { host: "127.0.0.1", port: 8765, loopbackOnly: true, localOperator: true, authentication: "none" },
        paperclip: {
          url: settingsState.groups.paperclip.url,
          healthState: "ok",
          online: true,
          companyId: "",
          apiKeyConfigured: settingsState.groups.paperclip.apiKeyConfigured,
          company: { id: "fixture", name: "شرکت نمونه" },
          companyError: null,
        },
        herdr: { executableConfigured: false, binaryFound: false, sessions: null, error: null },
        openclaw: {
          endpointConfigured: !!settingsState.groups.openclaw.endpoint,
          model: settingsState.groups.openclaw.model,
          apiKeyConfigured: settingsState.groups.openclaw.apiKeyConfigured,
        },
        execution: { confirmRelease: true, scheduledRuns: false, automaticRuns: false, maxConcurrentRuns: 1 },
        projectsRegistered: registered.length,
        settingsFile: "dashboard/state/settings.json",
        secretsStore: "Windows DPAPI secrets (dashboard/state/secrets.dpapi, current user)",
        networkReady: false,
      });
    if (route === "/api/service/runtime") {
      if (restartFixtureRequested) instancePolls += 1;
      return send(200, { restartAvailable: runtimeFixtureAvailable, instanceId: instancePolls >= 2 ? "new" : "old" });
    }
    if (route === "/api/herdr/sessions") {
      await new Promise((resolve) => setTimeout(resolve, 100));
      if (sessionFixture.errorKey)
        return send(503, { error: "fixture", i18n: { key: sessionFixture.errorKey } });
      return send(200, sessionFixture);
    }
    if (route === "/api/herdr/discovery") {
      discoveryCalls += 1;
      if (headerDiscoveryFixture?.errorKey) {
        const key = headerDiscoveryFixture.errorKey;
        return send(key === "err.localSettings" ? 403 : 503, { error: "fixture", i18n: { key } });
      }
      if (headerDiscoveryFixture) return send(200, headerDiscoveryFixture);
      return send(200, {
        targets: [
          { target: "agy-studio", kind: "agy", terminal: "", status: "idle", interactive_ready: true, session: "studio", identity: "studio:agy-studio", readiness: "ready", adapterType: "process", adapterKnown: true },
          { target: "codex-worker", kind: "mystery", terminal: "term-2", status: "idle", interactive_ready: true, session: "studio", identity: "studio:term-2", readiness: "ready", adapterType: "process", adapterKnown: false },
        ],
        bindings: [
          { agentId: "linked", agentName: "Antigravity", session: "studio", target: "agy-studio", state: "ok", readiness: "ready", identity: "studio:agy-studio" },
          { agentId: "stale", agentName: "Old Link", session: "studio", target: "gone", state: "missing", readiness: null, identity: null },
        ],
        unbound: [
          { target: "codex-worker", kind: "mystery", terminal: "term-2", status: "idle", interactive_ready: true, session: "studio", identity: "studio:term-2", readiness: "ready", adapterType: "process", adapterKnown: false },
        ],
        legacy: [
          { key: "legacy-1", memberId: "legacy-1", memberName: "Legacy One", mappedTarget: "codex-worker", session: "studio", target: "codex-worker", terminal: "term-2", kind: "mystery", identity: "studio:term-2", readiness: "ready", state: "ready" },
        ],
        counts: { sessions: 1, runningSessions: 1, targets: 2, readyTargets: 2, linked: 2, boundOk: 1, broken: 1, unbound: 1, manual: 1, legacy: 1, legacyMatched: 1 },
        sessions: [{ name: "studio", running: true }],
        errors: [],
        discoveredAt: "2026-12-16T12:00:00Z",
        cached: false,
        paperclip_online: true,
        company: { id: "fixture", name: "شرکت نمونه", boardUrl: "/sample-board" },
        paperclipError: null,
      });
    }
    if (route === "/api/herdr/targets") {
      const scope = new URL(req.url, "http://fixture.invalid").searchParams.get("session");
      return send(
        200,
        scope === "studio" || scope === "moved"
          ? { targets: targetFixtureEmpty ? [] : [{ target: "agy-studio", kind: "agy", terminal: "", status: "idle" }] }
          : { error: "bad scope" },
      );
    }
    if (route === "/api/herdr/profiles") return send(200, { profiles: [{ id: "approved", label: "Approved fixture profile" }] });
    if (route === "/api/agents/linked/output")
      return send(200, { success: true, output: "<نمونه خروجی>\n✓ OK" });
  }
  if (req.method === "POST") {
    writes.push(route);
    const data = await body();
    if (route === "/api/service/restart") {
      if (data.confirm !== true || !runtimeFixtureAvailable) return send(400, { error: "fixture" });
      restartFixtureRequested = true;
      return send(202, { restarting: true });
    }
    if (route === "/api/team/manage") {
      assert.equal(data.companyId, "fixture");
      if (data.action === "edit" && data.agentId === "manual") {
        const m = members.find((row) => row.id === data.agentId);
        assert.equal(data.expectedRevision, m.editRevision);
        assert.equal(data.expectedName, m.name);
        assert.equal(data.expectedRole, m.role);
        if (data.mode === "managed") {
          assert.equal(data.profileId, "approved");
          if (m.editRevision === "fixture-manual-original")
            return send(409, { i18n: { key: "management.changed" } });
          assert.equal("name" in data, false);
          assert.equal("role" in data, false);
          Object.assign(m, { runtimeMode: "managed", connection: { mode: "managed", target: data.profileId },
            editRevision: "fixture-manual-managed" });
          return send(200, { agent: { ...m } });
        }
        assert.deepEqual([data.name, data.role, data.title, data.reportsTo], ["Fixture operator", "engineer", "Ops lead", "linked"]);
        assert.equal("mode" in data, false);
        Object.assign(m, { name: data.name, role: data.role, title: data.title, reportsTo: data.reportsTo, editRevision: "fixture-manual-updated" });
        return send(200, { agent: { ...m } });
      }
      if (data.action === "edit") {
        assert.equal(data.agentId, "linked");
        assert.equal(data.title, "Fixture research");
        assert.equal(data.reportsTo, "manual");
        return send(200, { agent: { ...members[0], title: data.title, reportsTo: data.reportsTo } });
      }
      assert.deepEqual([data.action, data.projectId, data.leadAgentId], ["projectLead", "p1", "manual"]);
      return send(200, { project: { id: "p1", leadAgentId: "manual" } });
    }
    if (route === "/api/work/manage") {
      assert.deepEqual([data.action, data.issueId, data.projectId, data.assigneeAgentId, data.expectedStatus],
        ["assign", "t-backlog", "p1", "manual", "backlog"]);
      return send(200, { issue: { ...tickets[2], assigneeAgentId: "manual" } });
    }
    if (route === "/api/storage/open-manager") {
      assert.deepEqual(data, { language: "en" });
      return send(200, { opened: true });
    }
    if (route === "/api/projects/discover") {
      discoverCancel = false;
      discoverPosts += 1;
      const makeProject = (item) => ({
        ...item,
        projects: sampleProjects,
        warnings: sampleWarnings,
        truncated: false,
        cancelled: false,
        scannedDirs: 4,
        limits: { maxDepth: 4, maxDirs: 2000, maxResults: 100 },
        scanId: data.scanId,
      });
      if (data.stream) {
        const recent = [data.root, ...settingsState.groups.paths.recent.filter((p) => p !== data.root)].slice(0, 8);
        settingsState.groups.paths.recent = recent;
        res.writeHead(200, { "Content-Type": "application/x-ndjson; charset=utf-8", "Cache-Control": "no-store" });
        const events = [
          { type: "project", project: sampleProjects[0] },
          { type: "warning", warning: sampleWarnings[0] },
          { type: "project", project: sampleProjects[1] },
          {
            type: "done",
            result: { ...makeProject({ root: data.root }), elapsedMs: 14, recent },
          },
        ];
        for (const ev of events) res.write(JSON.stringify(ev) + "\n");
        return res.end();
      }
      return send(200, makeProject({ root: data.root }));
    }
    if (route === "/api/projects/discover/cancel") {
      discoverCancel = true;
      return send(200, { cancelled: true });
    }
    if (route === "/api/projects/pick-folder") return send(200, { path: "D:\\Chosen Folder", cancelled: false });
    if (route === "/api/projects/register") {
      const found = registered.find((p) => p.path === data.path);
      if (found) return send(200, { project: found, existing: true, paperclipCreated: false });
      const project = {
        id: "local-" + (registered.length + 1),
        companyId: "fixture",
        paperclipProjectId: "p1",
        paperclipProjectName: "Atlas Sample",
        name: data.name,
        path: data.path,
        markers: ["package.json", "AGENTS.md"],
        createdAt: "2026-12-16T09:00:00Z",
        updatedAt: "2026-12-16T09:00:00Z",
        paperclipProjectState: "linked",
      };
      registered.push(project);
      return send(200, { project, existing: false, paperclipCreated: true });
    }
    if (route === "/api/projects/relocate") {
      const project = registered.find((p) => p.id === data.id);
      if (!project) return send(404, { error: "missing" });
      project.path = data.path;
      return send(200, { project, relocated: true });
    }
    if (route === "/api/settings") {
      previousSettings = JSON.parse(JSON.stringify(settingsState));
      const g = data.paperclip || {};
      if (typeof g.url === "string") settingsState.groups.paperclip.url = g.url;
      if (typeof g.companyId === "string") settingsState.groups.paperclip.companyId = g.companyId;
      if (g.apiKey) settingsState.groups.paperclip.apiKeyConfigured = true;
      if (g.clearApiKey) settingsState.groups.paperclip.apiKeyConfigured = false;
      const o = data.openclaw || {};
      if (typeof o.endpoint === "string") settingsState.groups.openclaw.endpoint = o.endpoint;
      if (typeof o.model === "string") settingsState.groups.openclaw.model = o.model;
      if (o.apiKey) settingsState.groups.openclaw.apiKeyConfigured = true;
      if (o.clearApiKey) settingsState.groups.openclaw.apiKeyConfigured = false;
      return send(200, { ...settingsState, saved: true });
    }
    if (route === "/api/settings/revert") {
      if (previousSettings) settingsState = previousSettings;
      return send(200, { ...settingsState, reverted: true });
    }
    if (route === "/api/settings/test") {
      const checkedAt = "2026-12-16T12:00:00Z";
      if (data.service === "paperclip")
        return send(200, {
          service: "paperclip",
          ok: true,
          message: "Paperclip ready",
          i18n: { key: "conn.paperclipOk", vars: { url: "http://localhost:3100", company: "شرکت نمونه" } },
          checkedAt,
        });
      if (data.service === "openclaw") {
        if (data.runTest === true)
          return send(200, {
            service: "openclaw",
            ok: true,
            apiReachable: true,
            modelAccess: true,
            testRun: true,
            model: "fast-model",
            message: "Verified test run",
            i18n: { key: "conn.openclawVerified", vars: { model: "fast-model" } },
            checkedAt,
          });
        return send(200, {
          service: "openclaw",
          ok: false,
          apiReachable: true,
          modelAccess: true,
          testRun: null,
          model: "fast-model",
          message: "API and model answered, no verified run",
          i18n: { key: "conn.openclawModelOkNoRun", vars: { model: "fast-model" } },
          checkedAt,
        });
      }
      return send(200, {
        service: data.service,
        ok: true,
        message: "ok",
        i18n: { key: "conn.herdrOk", vars: { count: 1, total: 1 } },
        checkedAt,
      });
    }
    if (route === "/api/agent" || (route.startsWith("/api/agents/") && route.endsWith("/check"))) {
      const id = route.split("/")[3];
      checks[id] = { checkedAt: "2026-12-16T12:05:00Z", ready: true, executable: false, reason: "" };
      return send(200, { agentId: id, check: { ...checks[id], mode: "manual" } });
    }
    if (route === "/api/plans") {
      planCalls += 1;
      submissions.push(JSON.stringify(data));
      if (!data.parentId && data.projectId !== "p1")
        return send(409, {
          error: "project",
          i18n: { key: "err.projectMissing", vars: {} },
        });
      if (planCalls === 1)
        return send(503, {
          error: "قطعی آزمایشی",
          i18n: { key: "err.partial", vars: { id: "TST-90", count: 1, total: 2, reason: "(fixture)" } },
        });
      const projectId = data.parentId ? "p1" : data.projectId;
      return send(200, {
        parent: { id: "t-new", identifier: "TST-90", title: data.title, status: "backlog", projectId },
        children: data.steps.map((s, i) => ({ ...s, id: "t-child-" + i, status: "backlog", projectId })),
      });
    }
    if (route === "/api/herdr/migrate-legacy") {
      return send(200, {
        agent: { ...members.find((m) => m.id === data.agentId), connection: { mode: "agent", target: data.target, session: data.session } },
        migrated: true,
        previousLegacyTarget: data.target,
      });
    }
    if (route === "/api/team/enroll") {
      if (data.mode === "agent")
        return send(200, { agent: { ...members[0], name: data.name, session: data.session }, existing: false });
      const agent = { ...members[1], name: data.name };
      members.push(agent);
      return send(200, { agent, existing: false });
    }
    if (route === "/api/work/advance")
      return send(200, { issue: { ...tickets[0], status: data.action === "review" ? "in_review" : "in_progress" } });
  }
  return send(404, { error: "Fixture route only", path: route });
}

async function run() {
  const server = http.createServer((req, res) =>
    fixture(req, res).catch((e) => {
      res.destroy(e);
    }),
  );
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  let browser;
  const errors = [];
  try {
    browser = await puppeteer.launch({
      executablePath: process.env.CHROME_BIN,
      headless: true,
      args: process.env.CHROME_NO_SANDBOX === "1" ? ["--no-sandbox"] : [],
    });
    const page = await browser.newPage();
    page.on("pageerror", (e) => errors.push(e.message));
    let acceptBrowserDialog = true;
    page.on("dialog", (d) => acceptBrowserDialog ? d.accept() : d.dismiss());
    const url = `http://127.0.0.1:${server.address().port}`;
    const clickText = async (selector, label) =>
      page.evaluate(
        (s, l) => {
          const b = [...document.querySelectorAll(s)].find((n) => n.textContent.trim() === l);
          if (!b) throw Error("Missing " + l);
          b.click();
        },
        selector,
        label,
      );
    const ready = () => page.waitForSelector("#health.online");
    const idle = () => page.waitForFunction(() => !document.getElementById("refresh").disabled);
    const settle = () => new Promise((r) => setTimeout(r, 250));
    const switchTo = async (lang) => {
      await page.click(`[data-lang="${lang}"]`);
      assert.deepEqual(
        await page.evaluate(() => [
          document.documentElement.lang,
          document.documentElement.dir,
          ...Array.from(document.querySelectorAll('[data-lang][aria-pressed="true"]'), (b) => b.dataset.lang),
        ]),
        [lang, lang === "fa" ? "rtl" : "ltr", lang],
      );
    };
    const fill = (selector, value) =>
      page.$eval(
        selector,
        (n, v) => {
          n.value = v;
          n.dispatchEvent(new Event("input", { bubbles: true }));
          n.dispatchEvent(new Event("change", { bubbles: true }));
        },
        value,
      );
    if (shotsDir) await fs.mkdir(shotsDir, { recursive: true });
    const shot = async (name) => {
      if (!shotsDir) return;
      await page.evaluate(() => {
        document.activeElement?.blur();
        return document.fonts.ready;
      });
      await page.mouse.move(0, 0);
      await page.screenshot({ path: path.join(shotsDir, name + ".png"), fullPage: true });
    };
    const noOverflow = async (label) =>
      assert(
        await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1),
        label + " overflow",
      );
    const discoverVisible = async (label) =>
      assert(
        await page.evaluate(() => {
          const header = document.querySelector("header.top");
          const btn = document.getElementById("discoverBtn");
          const top = header ? header.getBoundingClientRect().bottom : 0;
          const r = btn.getBoundingClientRect();
          return (
            document.activeElement === btn &&
            r.top >= top - 1 &&
            r.bottom <= innerHeight + 1 &&
            r.height > 0
          );
        }),
        label + " scan button covered or unfocused",
      );
    const waitDiscover = () =>
      page.waitForFunction(() => {
        const box = document.getElementById("discoverResults");
        return box && !box.hidden && box.querySelectorAll(".discover-item").length === 2 && !document.getElementById("discoverBtn").disabled;
      });

    // 1440 / FA overview: five views, one appearance button, three action groups.
    await page.setViewport({ width: 1440, height: 900, deviceScaleFactor: 1 });
    failLocale = true;
    await page.goto(url);
    await page.waitForFunction(() => document.querySelector("#notice").textContent.includes("Use Refresh"));
    failLocale = false;
    await page.click("#refresh");
    await ready();
    await ready();
    assert.equal(await page.$eval("html", (n) => n.lang), "fa");
    assert.equal(await page.$eval("html", (n) => n.dir), "rtl");
    assert.equal(await page.$$eval("[data-tab]", (nodes) => nodes.length), 6);
    await page.click('[data-tab="guide"]');
    assert.equal(await page.$eval('#workGuideTitle', n => n.textContent), "راهنمای کار");
    assert.equal(await page.$eval('[data-page="guide"] code', n => n.textContent), "freebuff");
    assert.equal(await page.$eval('[data-tab="guide"]', n => n.getAttribute("aria-current")), "page");
    assert.equal(await page.$eval('#workGuideTitle', n => n === document.activeElement), true);
    await page.click('[data-lang="en"]');
    assert.equal(await page.$eval('#workGuideTitle', n => n.textContent), "Work guide");
    assert.equal(await page.$eval('html', n => n.dir), "ltr");
    await page.setViewport({width:320,height:568});
    assert.equal(await page.$eval('.work-guide-paths', n => getComputedStyle(n).gridTemplateColumns.split(' ').length), 1);
    assert.equal(await page.$eval('html', n => n.scrollWidth <= n.clientWidth), true);
    await page.setViewport({width:1440,height:900,deviceScaleFactor:1});
    await page.click('[data-lang="fa"]');
    await page.click('[data-page="guide"] [data-go="agents"]');
    assert.equal(await page.$eval('[data-page="agents"]', n => n.hidden), false);
    await page.click('[data-page="agents"] [data-go="guide"]');
    assert.equal(await page.$eval('[data-page="guide"]', n => n.hidden), false);
    await page.click('[data-tab="overview"]');
    await ready();
    assert.equal(await page.$$eval("[data-palette]", (nodes) => nodes.length), 12);
    assert.equal(await page.$eval("#appearanceBtn", (n) => n.getAttribute("aria-controls")), "appearancePanel");
    assert.deepEqual(
      await page.$$eval("#waitingList .queue-group", (nodes) => nodes.map((n) => n.dataset.group)),
      ["review", "blocked", "ready"],
    );
    assert.match(await page.$eval('[data-group="review"]', (n) => n.textContent), /TST-21/);
    const blockedText = await page.$eval('[data-group="blocked"]', (n) => n.textContent);
    assert.match(blockedText, /run-0001/);
    assert.match(blockedText, /بررسی وضعیت/);
    assert.match(await page.$eval('[data-group="ready"]', (n) => n.textContent), /TST-23/);
    assert.match(await page.$eval("#connectionGrid", (n) => n.textContent), /آزمون‌های اتصال/);
    assert.equal(await page.$$eval("#connectionGrid button", (nodes) => nodes.length), 3);
    assert.equal(await page.$$eval("#connectionGrid .test-row", (nodes) => nodes.length), 0);
    assert.match(await page.$eval("#nextStep", (n) => n.textContent), /پوشه/);
    assert.match(await page.$eval("#overviewRuns", (n) => n.textContent), /نامشخص/);
    // A fresh workspace gets direct/manual choices even when Herdr is not needed.
    beginnerEmptyRoster = true;
    const newcomer = await browser.newPage();
    try {
      await newcomer.setViewport({width:320,height:568});
      const startingPosts = requestLog.filter(r => r.method === "POST").length;
      beginnerNoCompany = true;
      beginnerOwned = true;
      await newcomer.goto(url);
      const firstCompany = await newcomer.waitForSelector("#beginAction a", {visible:true});
      assert.equal(await firstCompany.evaluate(n => n.href), url + "/");
      assert.equal(await firstCompany.evaluate(n => n.target), "_blank");
      assert.equal(await newcomer.$eval('#beginSteps [aria-current="step"]', n => n.dataset.beginStep), "setup");
      await newcomer.click("#beginAction button.primary");
      await newcomer.waitForSelector("#firstWorkspaceDialog[open]");
      await newcomer.click("#firstWorkspaceDialog .ghost");
      assert.equal(requestLog.filter(r => r.method === "POST").length, startingPosts);
      await newcomer.click("#beginAction button.primary");
      await newcomer.type("#firstWorkspaceDialog input","Test Workspace");
      await newcomer.click("#firstWorkspaceDialog button[type=submit]");
      await newcomer.waitForSelector("#firstWorkspaceDialog", {hidden:true});
      const direct = await newcomer.waitForSelector('[data-begin-action="direct"]', {visible:true});
      assert.equal(await newcomer.$eval('#beginSteps [aria-current="step"]', n => n.dataset.beginStep), "agent");
      assert(await newcomer.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
      await direct.asElement().click();
      assert.equal(await newcomer.$eval("#mode", n => n.value), "native");
      await newcomer.waitForSelector('#nativeEnrollment a[href="/sample-board/agents/new"]');
      await newcomer.click('[data-tab="overview"]');
      await newcomer.waitForSelector('[data-begin-action="manual"]', {visible:true});
      await newcomer.click('[data-begin-action="manual"]');
      assert.equal(await newcomer.$eval("#mode", n => n.value), "manual");
      assert.equal(requestLog.filter(r => r.method === "POST").length, startingPosts + 1);
    } finally {
      await newcomer.close();
      beginnerOwned = false;
      beginnerNoCompany = false;
      beginnerEmptyRoster = false;
    }
    // Advanced Herdr checks are not required for the beginner guide.
    // Setup wizard hides once every step is satisfied; discovery cards show counts.
    assert.equal(await page.$eval("#wizardPanel", (n) => n.hidden), true);
    assert.equal(await page.$$eval("#overviewDiscovery .discovery-card", (nodes) => nodes.length), 2);
    await shot("01-overview-fa-1440");

    // Compare all CAT palettes in both display modes, then exercise the
    // single popover at narrow/mobile and short landscape sizes in FA and EN.
    await page.click("#appearanceBtn");
    const verifiedSwatches = await page.$$eval(".palette-swatch", (dots) =>
      dots.map((n) => getComputedStyle(n).backgroundImage),
    );
    assert.equal(verifiedSwatches.length, 12);
    assert.equal(new Set(verifiedSwatches).size, 12);
    const paletteSlugs = await page.$$eval("[data-palette]", (nodes) =>
      nodes.map((n) => n.dataset.palette),
    );
    for (const mode of ["light", "dark"]) {
      await page.click(`[data-mode-choice="${mode}"]`);
      for (const palette of paletteSlugs) {
        await page.click(`[data-palette="${palette}"]`);
        assert.deepEqual(await page.evaluate(() => {
          const root = document.documentElement;
          return [root.dataset.mode, root.dataset.theme,
            document.querySelectorAll('[data-palette][aria-pressed="true"]').length];
        }), [mode, palette, 1]);
      }
    }
    await page.keyboard.press("Escape");
    for (const lang of ["fa", "en"]) {
      await page.click(`[data-lang="${lang}"]`);
      for (const [width, height] of [[320, 568], [640, 320]]) {
        await page.setViewport({ width, height, hasTouch: true });
        const before = await page.$eval("header.top", (el) => el.offsetHeight);
        await page.tap("#appearanceBtn");
        assert.equal(await page.$eval("#appearanceBtn", (n) => n.getAttribute("aria-expanded")), "true");
        assert.equal(await page.$eval("header.top", (el) => el.offsetHeight), before);
        assert.deepEqual(await page.$eval("#appearancePanel", (el) => {
          const r = el.getBoundingClientRect();
          return [r.left >= 0 && r.right <= innerWidth, r.top >= 0 && r.bottom <= innerHeight,
            document.documentElement.scrollWidth <= innerWidth,
            el.querySelector(".palettes button").getBoundingClientRect().height >= 44];
        }), [true, true, true, true]);
        await page.focus("#appearanceBtn");
        await page.keyboard.press("Tab");
        assert.equal(await page.evaluate(() => document.activeElement?.dataset.modeChoice), "system");
        await page.focus("#reducedMotionToggle");
        await page.keyboard.press("Tab");
        assert.equal(await page.$eval("#appearancePanel", (n) => n.hidden), true);
        await page.click("#appearanceBtn");
        await page.click("header .brand");
        assert.equal(await page.$eval("#appearancePanel", (n) => n.hidden), true);
      }
    }
    await page.setViewport({ width: 1440, height: 900, deviceScaleFactor: 1 });
    await page.click('[data-lang="fa"]');

    // Appearance: mode, palette, reduced motion, Escape and persistence.
    await page.focus("#appearanceBtn");
    await page.keyboard.press("Enter");
    assert.equal(await page.$eval("#appearancePanel", (n) => n.hidden), false);
    await page.click('[data-mode-choice="light"]');
    await page.click('[data-palette="teal"]');
    await page.click("#reducedMotionToggle");
    assert.equal(await page.$eval("#reducedMotionToggle", (n) => n.getAttribute("aria-pressed")), "true");
    assert.deepEqual(
      await page.evaluate(() => [
        document.documentElement.dataset.mode,
        document.documentElement.dataset.theme,
        document.documentElement.dataset.motion,
      ]),
      ["light", "teal", "off"],
    );
    await page.keyboard.press("Escape");
    assert.equal(await page.$eval("#appearancePanel", (n) => n.hidden), true);
    assert.equal(await page.evaluate(() => document.activeElement?.id), "appearanceBtn");
    await page.reload();
    await ready();
    assert.deepEqual(
      await page.evaluate(() => [
        document.documentElement.dataset.mode,
        document.documentElement.dataset.theme,
        document.documentElement.dataset.motion,
      ]),
      ["light", "teal", "off"],
    );
    await page.evaluate(() => {
      localStorage.setItem("cyrusasha.desk.mode", "dark");
      localStorage.setItem("cyrusasha.desk.palette", "cyrus-gold");
      localStorage.setItem("cyrusasha.desk.motion", "on");
    });
    await page.reload();
    await ready();

    // Overview: uncertain run offers check status (not re-run) and ticket link.
    await clickText("#waitingList button", "بررسی وضعیت");
    await page.waitForFunction(() => document.getElementById("actionFeedback")?.textContent.includes("بررسی شد"));

    // Projects: recent paths, pick folder, explicit project, streaming rescan with real clicks.
    await page.click('[data-tab="projects"]');
    await page.waitForSelector("#recentPaths .path-chip");
    assert.match(await page.$eval("#recentPaths", (n) => n.textContent), /D:\\Sample Workspace/);
    await page.click("#pickFolderBtn");
    await page.waitForFunction(() => document.getElementById("discoverRoot").value === "D:\\Chosen Folder");
    await fill("#discoverRoot", "D:\\Sample Workspace");
    assert.equal(await page.$eval("#planProject", (n) => n.value), "p1");
    assert.match(await page.$eval("#planProjectNote", (n) => n.textContent), /Atlas Sample/);
    const beforeScan = discoverPosts;
    const scanStart = Date.now();
    await page.click("#discoverBtn");
    await waitDiscover();
    const scanMs = Date.now() - scanStart;
    assert.equal(discoverPosts, beforeScan + 1);
    assert(scanMs < 5000, "scan took too long: " + scanMs);
    assert.match(await page.$eval("#discoverResults", (n) => n.textContent), /نیازمند بررسی/);
    assert.match(await page.$eval("#discoverResults", (n) => n.textContent), /Junction/);
    assert.match(await page.$eval("#discoverFeedback", (n) => n.textContent), /تمام شد/);
    await page.click(".discover-item:nth-child(1) input");
    assert.equal(await page.$eval("#registerBox", (n) => n.hidden), false);
    await page.click("#rejectPreview");
    assert.equal(await page.$eval("#registerBox", (n) => n.hidden), true);
    assert.equal(writes.filter((w) => w === "/api/projects/register").length, 0);
    await discoverVisible("reject preview");
    // The second scan is a real mouse click, never a programmatic .click().
    await page.click("#discoverBtn");
    await waitDiscover();
    assert.equal(discoverPosts, beforeScan + 2);
    await page.click(".discover-item:nth-child(1) input");
    assert.equal(await page.$eval("#registerName", (n) => n.value), "Atlas Sample");
    await page.click("#registerProjectBtn");
    await page.waitForSelector("#projectsTable table tbody tr");
    assert.match(await page.$eval("#projectsTable", (n) => n.textContent), /Atlas Sample/);
    assert.equal(writes.filter((w) => w === "/api/projects/register").length, 1);
    // Recent path now includes the scanned root and chip fills the field.
    await page.waitForFunction(() =>
      [...document.querySelectorAll("#recentPaths .path-chip")].some((n) => n.textContent === "D:\\Sample Workspace"),
    );
    // Fix path stays under details and keeps the same local project.
    await page.click("#relocateDetails summary");
    await page.select("#relocateSelect", "local-1");
    await fill("#relocatePath", "D:\\Moved Workspace\\Atlas Sample 2");
    await page.click("#relocateBtn");
    await page.waitForFunction(() =>
      document.querySelector("#projectsTable")?.textContent.includes("Atlas Sample 2"),
    );
    // Project row actions: new task selects the project explicitly; tasks filter by project.
    await page.click("#projectsTable tbody tr button");
    assert.equal(await page.$eval("#planProject", (n) => n.value), "p1");
    await shot("02-projects-fa-1440");

    // Templates: three draft-only samples, suggested owner with reason, user can change it.
    await page.select("#templateSelect", "dcc");
    await page.click("#template");
    await page.waitForFunction(() => document.querySelectorAll("#steps .step").length === 3);
    assert.match(await page.$eval("#planTitle", (n) => n.value), /DCC/);
    const reasons = await page.$$eval("#steps .owner-reason", (nodes) => nodes.map((n) => n.textContent));
    assert(reasons.every((r) => r.trim().length > 0), "every step must show an owner reason");
    assert.match(reasons.join(" | "), /Antigravity|Freebuff/);
    const firstRow = await page.$("#steps .step");
    await firstRow.$eval(".assignee", (n) => {
      n.value = "manual";
      n.dispatchEvent(new Event("change", { bubbles: true }));
    });
    assert.match(await firstRow.$eval(".owner-reason", (n) => n.textContent), /خودتان/);
    assert.equal(writes.filter((w) => w === "/api/plans").length, 0);
    await fill("#planTitle", "ساخت صفحهٔ اصلی");
    // Failed first save is retried with the same requestId and the explicit projectId.
    await page.click("#savePlan");
    await page.waitForFunction(() => document.querySelector("#planFeedback")?.textContent.includes("از ۲"));
    assert.match(await page.$eval("#planFeedback", (n) => n.textContent), /از ۲/);
    assert.equal(await page.$eval("#planFields", (n) => n.disabled), true);
    await page.click("#savePlan");
    await page.waitForFunction(() => document.querySelector("#planFields")?.disabled === false);
    assert.equal(submissions.length, 2);
    assert.equal(submissions[0], submissions[1]);
    assert.equal(JSON.parse(submissions[0]).projectId, "p1");
    assert.equal(JSON.parse(submissions[0]).steps.length, 3);

    // Manager path saves one owned parent, hides step inputs, and never releases.
    await page.click("#toProjectManager");
    assert(await page.$eval("#planStepsGroup", n=>n.hidden && n.disabled));
    assert(await page.$eval("#savePlan", n=>n.disabled));
    await fill("#planTitle", "Manager-first test task");
    await fill("#managerBrief", "Split into two internal steps and leave them in backlog.");
    const advancesBefore = writes.filter(w=>w==="/api/work/advance").length;
    await page.click("#savePlan");
    await page.waitForFunction(() => document.querySelector("#planFields")?.disabled === false);
    const handoff = JSON.parse(submissions.at(-1));
    assert.equal(handoff.managerAgentId,"manual");
    assert.deepEqual(handoff.steps,[]);
    assert.equal(handoff.managerBrief,"Split into two internal steps and leave them in backlog.");
    assert.equal(writes.filter(w=>w==="/api/work/advance").length,advancesBefore);
    // Agents: stages, live discovery, explicit manual check, output, enroll.
    await page.click('[data-tab="agents"]');
    await idle();
    assert.match(await page.$eval("#agentsGrid", (n) => n.textContent), /شناسایی‌شده/);
    assert.match(await page.$eval("#agentsGrid", (n) => n.textContent), /عضو دستی/);
    assert.match(await page.$eval("#discoveryList", (n) => n.textContent), /agy-studio/);
    assert.match(await page.$eval("#discoveryList", (n) => n.textContent), /codex-worker/);
    assert.match(await page.$eval("#discoveryList", (n) => n.textContent), /آداپتور process/);
    assert.match(await page.$eval("#discoveryList", (n) => n.textContent), /agent_prompt_stalled/);
    assert.equal(await page.$eval("#bindingList", (n) => n.hidden), false);
    assert.match(await page.$eval("#bindingList", (n) => n.textContent), /Old Link/);
    assert.equal(await page.$eval("#legacyBox", (n) => n.hidden), false);
    assert.match(await page.$eval("#legacyBox", (n) => n.textContent), /legacy-1/);
    assert.match(await page.$eval("#agentsGrid", (n) => n.textContent), /پل قدیمی/);
    assert.match(await page.$eval("#overviewDiscovery", (n) => n.textContent), /ثبت‌نشده/);
    const beforeDiscovery = discoveryCalls;
    await page.click("#discoveryRefresh");
    await page.waitForFunction(() => !document.getElementById("discoveryRefresh").disabled);
    await settle();
    assert(discoveryCalls > beforeDiscovery, "discovery refresh must call the endpoint");
    // Legacy migration requires an explicit click; the dialog is accepted by the fixture.
    await clickText("#legacyBox button", "مهاجرت به worker متصل");
    await page.waitForFunction(() => !document.getElementById("refresh").disabled);
    await settle();
    assert(writes.includes("/api/herdr/migrate-legacy"), "migration must call the endpoint");
    assert.match(await page.$eval("#discoveryFeedback", (n) => n.textContent), /Legacy One/);
    await page.evaluate(() => {
      const card = [...document.querySelectorAll(".member")].find((n) => n.textContent.includes("Freebuff"));
      const button = [...card.querySelectorAll("button")].find((b) => b.textContent.trim() === "بررسی آمادگی");
      if (!button) throw Error("Missing manual readiness check");
      button.click();
    });
    await page.waitForFunction(() =>
      [...document.querySelectorAll(".member")].some(
        (n) => n.textContent.includes("Freebuff") && n.textContent.includes("آخرین بررسی") && n.textContent.includes("آماده"),
      ),
    );
    assert.equal(checks.manual.ready, true);
    assert.equal(Object.hasOwn(checks, "linked"), false);
    await clickText(".member button", "خروجی Herdr");
    await page.waitForSelector("dialog[open]");
    assert.match(await page.$eval("#detailText", (n) => n.value), /نمونه خروجی/);
    await page.click("#closeDetail");
    await page.select("#preset", "Antigravity");
    await page.waitForSelector('#target option[value="agy-studio"]');
    assert.equal(await page.$eval("#namespace", (n) => n.value), "studio");
    async function checkSessionState(state) {
      await page.click("#scan");
      await page.waitForSelector('#targetHint[data-discovery-state="loading"]');
      await page.waitForSelector('#targetHint[data-discovery-state="' + state + '"]');
    }
    sessionFixture = { sessions: [{ name: "moved", running: true }] };
    targetFixtureEmpty = true;
    await checkSessionState("no-agents");
    assert.equal(await page.$eval("#namespace", (n) => n.value), "moved");
    assert.equal(await page.$eval("#mode", (n) => n.value), "agent");
    assert.equal(await page.$eval("#enroll", (n) => n.disabled), true);
    sessionFixture = { sessions: [{ name: "moved", running: false }] };
    await checkSessionState("stopped");
    assert.equal(await page.$eval("#useManual", (n) => n.hidden), true);
    sessionFixture = { sessions: [] };
    await checkSessionState("no-sessions");
    sessionFixture = { sessions: [{ name: "moved", running: false, unreachable: true }] };
    await checkSessionState("unreachable");
    sessionFixture = { errorKey: "err.herdrMissing" };
    await checkSessionState("unreachable");
    await page.click("#herdrDiscoveryDiagnostics");
    await page.waitForFunction(() => document.activeElement?.id === "runDiagnostics");
    await page.click('[data-tab="agents"]');
    sessionFixture = { errorKey: "err.herdrJson" };
    await checkSessionState("failed");
    sessionFixture = { sessions: [{ name: "studio", running: true }] };
    targetFixtureEmpty = false;
    await checkSessionState("loaded");
    await page.select("#target", "agy-studio");
    await page.click("#enroll");
    await page.waitForFunction(() => document.querySelector("#enrollFeedback")?.textContent.includes("ثبت شد"));
    await switchTo("en");
    await shot("03-agents-en-1440");

    // Tasks & review: dense table, project filter, unknown run check, work sheet, tech IDs under details.
    await page.click('[data-tab="tasks"]');
    await idle();
    assert.equal(await page.$$eval("tr.task", (n) => n.length), 3);
    assert.match(await page.$eval("#reviewList", (n) => n.textContent), /TST-21/);
    assert.match(await page.$eval("#ticketsList", (n) => n.textContent), /Run status unknown/);
    assert.match(await page.$eval("#ticketsList", (n) => n.textContent), /Unknown/);
    assert.equal(await page.$$eval("#ticketsList details.tech", (n) => n.length), 2);
    await page.select("#projectFilter", "p1");
    assert.equal(await page.$$eval("tr.task", (n) => n.length), 3);
    await page.select("#filter", "manual");
    await clickText(".task button", "Work sheet");
    await page.waitForSelector("dialog[open]");
    assert.match(await page.$eval("#detailText", (n) => n.value), /Owner: Freebuff/);
    await page.click("#closeDetail");
    await switchTo("fa");
    assert.equal(await page.$eval("#filter", (n) => n.value), "manual");
    assert.equal(await page.$eval('[data-page="tasks"]', (n) => n.hidden), false);
    await switchTo("en");
    assert.match(await page.$eval('[data-page="tasks"] .hint.warn-hint', (n) => n.textContent), /may start a Paperclip run/);

    // Settings: one connection-tests section, OpenClaw 3 states (models alone is not ready), save/revert, diagnostics.
    await page.click('[data-tab="settings"]');
    await idle();
    assert.equal(await page.$eval("#settingsFields", (n) => n.disabled), false);
    await page.waitForFunction(() => document.querySelector("#openStorageManager")?.disabled === false);
    assert.equal(await page.$eval("#storagePath", (n) => n.textContent), "X:/Local Storage Sample");
    assert.equal(await page.$eval("#storagePath", (n) => n.dir), "ltr");
    await page.focus("#openStorageManager");
    await page.keyboard.press("Enter");
    await page.waitForFunction(() => document.getElementById("storageFeedback")?.textContent.includes("Windows dialog"));
    assert(writes.includes("/api/storage/open-manager"));
    const storageViewport = page.viewport();
    await page.setViewport({ width: 360, height: 780 });
    await page.$eval('[data-lang="fa"]', (n) => n.click());
    await page.waitForFunction(() => document.documentElement.dir === "rtl" &&
      document.querySelector("#storageTitle")?.textContent.includes("\u0630\u062e\u06cc\u0631\u0647"));
    assert(await page.$eval("#storageSettings", (n) => n.scrollWidth <= n.clientWidth + 1));
    assert.equal(await page.$eval("#storagePath", (n) => n.dir), "ltr");
    await page.setViewport(storageViewport);
    await page.$eval('[data-lang="en"]', (n) => n.click());
    await page.waitForFunction(() => document.documentElement.dir === "ltr");


    assert.equal(await page.$$eval("#connTests .test-row", (n) => n.length), 3);
    assert.match(await page.$eval("#openclawStates", (n) => n.textContent), /Not run/);
    await page.click("#testPaperclip");
    await page.waitForSelector("#testResultPaperclip.ok");
    assert.match(await page.$eval("#testResultPaperclip", (n) => n.textContent), /Paperclip is ready/);
    await page.click("#testOpenclaw");
    await page.waitForSelector("#testResultOpenclaw.fail");
    assert.deepEqual(
      await page.$$eval("#openclawStates .stage", (nodes) => nodes.map((n) => n.dataset.state)),
      ["yes", "yes", "unknown"],
    );
    assert.match(await page.$eval("#testResultOpenclaw", (n) => n.textContent), /not “ready”|not .ready./i);
    await page.click("#verifyOpenclaw");
    await page.waitForSelector("#testResultOpenclaw.ok");
    assert.deepEqual(
      await page.$$eval("#openclawStates .stage", (nodes) => nodes.map((n) => n.dataset.state)),
      ["yes", "yes", "yes"],
    );
    await page.click("#runDiagnostics");
    await page.waitForSelector("#diagnosticsOut dl dt");
    assert.match(await page.$eval("#diagnosticsOut", (n) => n.textContent), /loopback only/i);
    assert.match(await page.$eval("#diagnosticsOut", (n) => n.textContent), /secret/i);
    assert.equal(await page.$$eval("#diagnosticsOut details.tech", (n) => n.length), 1);
    const fakeSecret = "sk-browser-SECRET-778899";
    await fill("#settingsPaperclipUrl", "http://localhost:3111");
    await fill("#settingsPaperclipKey", fakeSecret);
    await page.click("#saveSettings");
    await page.waitForFunction(() => document.querySelector("#settingsFeedback")?.textContent.includes("Settings saved"));
    assert.equal(await page.$eval("#settingsPaperclipKey", (n) => n.value), "");
    assert(!(await page.evaluate(() => document.documentElement.outerHTML)).includes(fakeSecret));
    assert.equal(settingsState.groups.paperclip.url, "http://localhost:3111");
    assert.equal(settingsState.groups.paperclip.apiKeyConfigured, true);
    await page.click("#revertSettings");
    await page.waitForFunction(() => document.querySelector("#settingsFeedback")?.textContent.includes("restored"));
    assert.equal(await page.$eval("#settingsPaperclipUrl", (n) => n.value), "http://localhost:3100");
    await shot("04-settings-en-1440");

    // Page-dependent fetching and stale data on error.
    await page.click('[data-tab="overview"]');
    await idle();
    let mark = requestLog.length;
    await page.click("#refresh");
    await settle();
    let routes = requestLog.slice(mark).map((r) => r.route);
    assert(routes.includes("/health") && routes.includes("/api/tickets") && routes.includes("/api/runs"));
    assert(!routes.includes("/api/settings"), "overview must not fetch settings");
    await page.click('[data-tab="agents"]');
    await idle();
    mark = requestLog.length;
    await page.click("#refresh");
    await settle();
    routes = requestLog.slice(mark).map((r) => r.route);
    assert.deepEqual([...new Set(routes)].sort(), ["/api/agents", "/api/herdr/discovery", "/api/settings", "/health"]);
    await page.click('[data-tab="tasks"]');
    await idle();
    assert.equal(await page.$eval("#staleTag", (n) => n.hidden), true);
    const rowsBefore = await page.$$eval("tr.task", (n) => n.length);
    assert(rowsBefore > 0);
    failTickets = true;
    await page.click("#refresh");
    await page.waitForFunction(() => document.getElementById("staleTag").hidden === false);
    assert.match(await page.$eval("#staleTag", (n) => n.textContent), /Stale/);
    assert.equal(await page.$$eval("tr.task", (n) => n.length), rowsBefore, "stale error must not clear the table");
    failTickets = false;
    await page.click("#refresh");
    await page.waitForFunction(() => document.getElementById("staleTag").hidden === true);

    malformedTickets = true;
    await page.click("#refresh");
    await idle();
    assert.equal(await page.$$eval("tr.task", (n) => n.length), rowsBefore);
    assert.match(await page.$eval("#notice", (n) => n.textContent), /unreadable response/);
    malformedTickets = false;

    // Settings must fetch without waiting for a stuck request from the old tab.
    let releaseTickets;
    holdTickets = new Promise((resolve) => { releaseTickets = resolve; });
    mark = requestLog.length;
    await page.click("#refresh");
    try {
      await page.waitForFunction(() => document.getElementById("refresh").disabled);
      await page.click('[data-tab="settings"]');
      await idle();
      assert(requestLog.slice(mark).some((entry) => entry.route === "/api/settings"));
      assert.equal(await page.$eval('[data-tab="settings"]', (n) => n.getAttribute("aria-current")), "page");
    } finally {
      holdTickets = null;
      releaseTickets();
    }
    await page.click('[data-tab="agents"]');
    await idle();
    paperclipHealthy = false;
    await page.click("#refresh");
    await idle();
    assert.equal(await page.$eval("#health", (n) => n.classList.contains("online")), false);
    assert.equal(await page.$('[data-manage-agent="manual"]'), null);
    paperclipHealthy = true;
    await page.click("#refresh");
    await ready();
    await page.waitForSelector('[data-manage-agent="manual"]');

    // Demo is clearly separated and read-only.
    await page.click('[data-tab="overview"]');
    await page.click("#enterDemo");
    await page.waitForSelector("#demoBanner:not([hidden])");
    assert.equal(await page.$eval("#health", (n) => n.textContent), "Demo data");
    assert.equal(await page.$eval("#herdrHealth", (n) => n.dataset.state), "demo");
    assert.equal(await page.$eval("#demoTag", (n) => n.hidden), false);
    assert.match(await page.$eval("#nextStep", (n) => n.textContent), /synthetic demo/i);
    assert.match(await page.$eval("#heroProjects", (n) => n.textContent), /1 projects/);
    await page.click('[data-tab="settings"]');
    assert.equal(await page.$eval("#settingsFields", (n) => n.disabled), true);
    assert.equal(await page.$eval("#saveSettings", (n) => n.disabled), true);
    assert.equal(await page.$$eval("#demoDocs .demo-doc", (n) => n.length), 2);
    const writesInDemo = writes.length;
    await page.click('[data-tab="projects"]');
    assert.equal(await page.$eval("#savePlan", (n) => n.disabled), true);
    await fill("#discoverRoot", "D:\\Demo");
    await page.evaluate(() => document.getElementById("discoverForm").requestSubmit());
    await page.waitForFunction(() => document.querySelector("#discoverFeedback")?.textContent.includes("read-only"));
    assert.equal(writes.length, writesInDemo);
    await switchTo("fa");
    await page.click('[data-tab="overview"]');
    await page.click("#exitDemo");
    await page.waitForFunction(() => document.querySelector("#demoBanner")?.hidden === true);
    await ready();

    // Responsive + real mouse rescan at 360/1440, FA/EN, and keyboard rescan.
    const rescanTotals = [];
    for (const width of [360, 1440]) {
      await page.setViewport({ width, height: width === 360 ? 800 : 900 });
      for (const lang of ["fa", "en"]) {
        await switchTo(lang);
        await page.click('[data-tab="projects"]');
        await idle();
        for (const tab of ["overview", "projects", "agents", "tasks", "settings"]) {
          await page.click(`[data-tab="${tab}"]`);
          await idle();
          await noOverflow(`${lang} ${width} ${tab}`);
          if (width === 1440) await shot(`view-${tab}-${lang}-1440`);
        }
        await page.click('[data-tab="projects"]');
        await idle();
        await fill("#discoverRoot", "D:\\Sample Workspace");
        const before = discoverPosts;
        await page.click("#discoverBtn");
        await waitDiscover();
        await page.click("#rejectPreview");
        await discoverVisible(`${lang} ${width} rescan`);
        await page.click("#discoverBtn");
        await waitDiscover();
        assert.equal(discoverPosts, before + 2, `${lang} ${width} second scan click did not reach the button`);
        rescanTotals.push(`${lang}/${width}:2`);
        await page.click("#rejectPreview");
        await discoverVisible(`${lang} ${width} after reject`);
        if (width === 360) {
          await page.click('[data-tab="overview"]');
          await shot(`06-overview-${lang}-360`);
          await page.click('[data-tab="tasks"]');
          await shot(`07-tasks-${lang}-360`);
        }
      }
    }
    // Keyboard-only rescan: focus scan button, Enter; reject preview with Enter; Enter scans again.
    await page.setViewport({ width: 1440, height: 900 });
    await switchTo("en");
    await page.click('[data-tab="projects"]');
    await idle();
    await fill("#discoverRoot", "D:\\Sample Workspace");
    const beforeKeyboard = discoverPosts;
    await page.focus("#discoverBtn");
    await page.keyboard.press("Enter");
    await waitDiscover();
    await page.focus("#rejectPreview");
    await page.keyboard.press("Enter");
    await discoverVisible("keyboard rescan");
    await page.keyboard.press("Enter");
    await waitDiscover();
    assert.equal(discoverPosts, beforeKeyboard + 2);
    await page.click("#rejectPreview");

    // Reduced motion is honoured in CSS and the tilt stays off on touch.
    const motionOn = await page.evaluate(() => {
      document.documentElement.dataset.motion = "on";
      const s = getComputedStyle(document.querySelector(".ca-depth-card"));
      return [s.transitionDuration, s.animationName];
    });
    const motionOff = await page.evaluate(() => {
      document.documentElement.dataset.motion = "off";
      const s = getComputedStyle(document.querySelector(".ca-depth-card"));
      return [s.transitionDuration, s.animationName];
    });
    assert.notDeepEqual(motionOn, motionOff);
    assert.equal(motionOff[1], "none");
    assert.equal(motionOff[0].split(",").every((v) => v.trim() === "0s"), true);
    // Keyboard focus remains visible.
    await page.click('[data-tab="overview"]');
    await page.focus('[data-tab="overview"]');
    await page.keyboard.press("Tab");
    assert(
      await page.evaluate(() => {
        const a = document.activeElement;
        if (!a || a === document.body) return false;
        const s = getComputedStyle(a);
        return a.matches(":focus-visible") || s.outlineStyle !== "none" || s.boxShadow !== "none";
      }),
    );
    // Native management forms: fixture-only mutations, checked in FA/EN.
    for (const [language, width] of [["fa", 320], ["en", 1440]]) {
      await page.setViewport({ width, height: 700 });
      await switchTo(language);
      await page.click('[data-tab="agents"]');
      const beforeNative = writes.length;
      await page.select("#mode", "native");
      await page.waitForSelector('#nativeEnrollment a[href="/sample-board/agents/new"]', { visible: true });
      assert(await page.$eval("#enroll", (b) => b.hidden && b.disabled));
      assert(await page.$eval("#targetFields", (box) => box.hidden));
      assert(await page.$eval("#profileFields", (box) => box.hidden));
      await page.$eval("#enrollForm", (form) => form.dispatchEvent(new Event("submit", { cancelable: true })));
      await idle();
      assert.equal(writes.length, beforeNative, "native setup is not a Desk enrollment and writes nothing");
      await page.select("#mode", "manual");
      await page.waitForSelector("#enroll", { visible: true });
      assert(await page.$eval("#nativeEnrollment", (box) => box.hidden));
      await page.waitForSelector('[data-manage-agent="linked"]', { visible: true });
      await page.locator('[data-manage-agent="linked"]').click();
      const dialog = 'dialog[aria-labelledby="managementDialogTitle"][open]';
      await page.waitForSelector(dialog, { visible: true });
      assert(await page.$eval(dialog, (node) => {
        const box = node.getBoundingClientRect();
        return box.left >= 0 && box.right <= innerWidth && document.activeElement !== document.body;
      }));
      await page.type(dialog + " input[name=title]", "Fixture research");
      await page.select(dialog + " select[name=reportsTo]", "manual");
      await page.click(dialog + " button[type=submit]");
      await page.waitForSelector(dialog, { hidden: true });
      await idle();
      await page.click('[data-tab="projects"]');
      await page.select("#planProject", "p1");
      await page.click("#planManager");
      await page.waitForSelector(dialog, { visible: true });
      await page.select(dialog + " select", "manual");
      await page.click(dialog + " button[type=submit]");
      await page.waitForSelector(dialog, { hidden: true });
      await idle();
      await page.click('[data-tab="tasks"]');
      await page.select("#filter", "");
      await page.select("#projectFilter", "");
      await page.waitForSelector('[data-manage-task="t-backlog"]', { visible: true });
      await page.click('[data-manage-task="t-backlog"]');
      await page.waitForSelector(dialog, { visible: true });
      await page.select(dialog + " select", "manual");
      await page.click(dialog + " button[type=submit]");
      await page.waitForSelector(dialog, { hidden: true });
      await idle();
    }
    assert.equal(writes.filter((path) => path === "/api/team/manage").length, 4);
    assert.equal(writes.filter((path) => path === "/api/work/manage").length, 2);
    // A previously enrolled manual member can change profile and reporting line without
    // rewriting its runtime. Independent linked/managed choices do not start a task.
    await page.setViewport({ width: 320, height: 700 });
    await switchTo("fa");
    await page.click('[data-tab="agents"]');
    const editor = 'dialog.agent-editor[open]';
    await page.waitForSelector('[data-manage-agent="manual"]', { visible: true });
    assert.deepEqual(await page.$eval('[data-manage-agent="manual"]', (node) =>
      [...node.closest("article").querySelectorAll(".stages .stage")].slice(2).map((chip) => chip.className)),
      ["stage na", "stage na", "stage na"]);
    await page.locator('[data-manage-agent="manual"]').click();
    assert.equal(await page.$eval(editor + " input[name=name]", (n) => n.value), "Freebuff");
    assert.equal(await page.$eval(editor + " select[name=role]", (n) => n.value), "general");
    assert.equal(await page.$eval(editor + " select[name=mode]", (n) => n.value), "");
    await page.select(editor + " select[name=mode]", "agent");
    await page.waitForFunction(() => [...document.querySelector('dialog.agent-editor select[name=target]').options]
      .some((o) => o.value === "agy-studio"));
    assert.equal(await page.$eval(editor + " select[name=target]", (n) => n.value), "");
    const priorWrites = writes.length;
    await page.click(editor + " button[type=submit]");
    assert.equal(writes.length, priorWrites);
    await page.select(editor + " select[name=mode]", "managed");
    await page.waitForFunction(() => [...document.querySelector('dialog.agent-editor select[name=profileId]').options]
      .some((o) => o.value === "approved"));
    await page.select(editor + " select[name=profileId]", "approved");
    await page.click(editor + " button[type=submit]");
    await page.waitForSelector(editor + " [role=alert]", { visible: true });
    assert.equal(await page.$eval(editor + " select[name=profileId]", (n) => n.value), "approved");
    await page.select(editor + " select[name=mode]", "");
    await page.$eval(editor + " input[name=name]", (n) => { n.value = ""; });
    await page.type(editor + " input[name=name]", "Fixture operator");
    await page.select(editor + " select[name=role]", "engineer");
    await page.type(editor + " input[name=title]", "Ops lead");
    await page.select(editor + " select[name=reportsTo]", "linked");
    await page.click(editor + " button[type=submit]");
    await page.waitForSelector(editor, { hidden: true });
    await page.waitForFunction(() => document.getElementById("agentsGrid").textContent.includes("Fixture operator"));
    await page.locator('[data-manage-agent="manual"]').click();
    assert.equal(await page.$eval(editor + " input[name=name]", (n) => n.value), "Fixture operator");
    assert.equal(await page.$eval(editor + " select[name=reportsTo]", (n) => n.value), "linked");
    await page.select(editor + " select[name=mode]", "managed");
    await page.waitForFunction(() => [...document.querySelector('dialog.agent-editor select[name=profileId]').options]
      .some((o) => o.value === "approved"));
    await page.select(editor + " select[name=profileId]", "approved");
    await page.click(editor + " button[type=submit]");
    await page.waitForSelector(editor, { hidden: true });
    await idle();
    await page.locator('[data-manage-agent="manual"]').click();
    assert.equal(await page.$eval(editor + " .agent-editor-current small", (n) => n.textContent), "approved");
    await page.keyboard.press("Escape");
    await page.waitForSelector(editor, { hidden: true });
    await page.locator('[data-manage-agent="legacy-1"]').click();
    assert.equal(await page.$(editor + " select[name=mode]"), null);
    await page.keyboard.press("Escape");
    await page.waitForSelector(editor, { hidden: true });
    await switchTo("en");
    await page.setViewport({ width: 1440, height: 700 });
    await page.click('[data-tab="settings"]');
    await idle();
    assert.equal(await page.$eval("#dashboardRestartControls", (n) => n.hidden), true);
    const activeSession = { name: "status-test", running: true };
    const active = (readiness) => ({ session: "status-test", adapterKnown: true, readiness });
    async function checkHeader(state, fixture) {
      headerDiscoveryFixture = fixture;
      await page.click("#refresh");
      await page.waitForFunction((expected) => document.querySelector("#herdrHealth").dataset.state === expected, {}, state);
      await idle();
      assert.equal(await page.$eval("#health", (n) => n.classList.contains("online")), true);
    }
    await checkHeader("missing", { errorKey: "err.herdrMissing" });
    await checkHeader("local", { errorKey: "err.localSettings" });
    await checkHeader("unreachable", { sessions: [{ name: "status-test", running: false, unreachable: true }], targets: [] });
    await checkHeader("stopped", { sessions: [{ name: "status-test", running: false }], targets: [active("ready")] });
    const wizardSession = '#wizardSteps [data-step="session"]';
    const wizardTarget = '#wizardSteps [data-step="target"]';
    assert.equal(await page.$eval(wizardSession, n => n.dataset.state), "current");
    assert.match(await page.$eval(wizardSession, n => n.textContent), /session is stopped/);
    assert.match(await page.$eval(wizardSession, n => n.textContent), /-OpenHerdr/);
    assert.doesNotMatch(await page.$eval(wizardSession, n => n.textContent), /A Herdr session is running/);
    assert.equal(await page.$eval(wizardTarget, n => n.dataset.state), "pending");
    await switchTo("fa");
    assert.match(await page.$eval(wizardSession, n => n.textContent), /متوقف است/);
    await switchTo("en");
    await checkHeader("no-session", { sessions: [], targets: [] });
    await checkHeader("no-agents", { sessions: [activeSession], targets: [] });
    await checkHeader("unrecognized", { sessions: [activeSession], targets: [{ ...active("ready"), adapterKnown: false }] });
    assert.equal(await page.$eval(wizardSession, n => n.dataset.state), "ok");
    assert.equal(await page.$eval(wizardTarget, n => n.dataset.state), "current");
    assert.match(await page.$eval(wizardTarget, n => n.textContent), /no supported coding agent/);
    assert.equal(await page.$eval("#wizardAction button", n => n.textContent), "Check Herdr again");
    await checkHeader("partial", { sessions: [activeSession], targets: [], errors: [{ session: "status-test" }] });
    await checkHeader("ready", { sessions: [activeSession], targets: [active("ready")] });
    await checkHeader("mixed", { sessions: [activeSession], targets: [active("ready"), active("blocked")] });
    await checkHeader("busy", { sessions: [activeSession], targets: [active("busy")] });
    await checkHeader("blocked", { sessions: [activeSession], targets: [active("onboarding")] });
    await checkHeader("busy-blocked", { sessions: [activeSession], targets: [active("busy"), active("blocked")] });
    await page.setViewport({ width: 320, height: 568, hasTouch: true });
    for (const lang of ["en", "fa"]) {
      await switchTo(lang);
      assert(await page.$eval("#herdrHealth", (n) => {
        const b = n.getBoundingClientRect();
        return b.width > 0 && b.left >= 0 && b.right <= innerWidth &&
          document.documentElement.scrollWidth <= innerWidth;
      }));
    }
    await page.setViewport({ width: 1440, height: 900 });
    await switchTo("en");
    headerDiscoveryFixture = null;
    runtimeFixtureAvailable = true;
    await page.click('[data-tab="overview"]');
    await page.click('[data-tab="settings"]');
    await page.waitForSelector("#restartDashboard", { visible: true });
    acceptBrowserDialog = false;
    await page.click("#restartDashboard");
    assert.equal(restartFixtureRequested, false);
    acceptBrowserDialog = true;
    const reload = page.waitForNavigation({ waitUntil: "domcontentloaded", timeout: 8000 });
    await page.click("#restartDashboard");
    await page.waitForFunction(() => document.querySelector("#restartDashboard")?.disabled);
    await reload;
    assert(instancePolls >= 2);
    assert.equal(writes.filter((v) => v === "/api/service/restart").length, 1);
    await ready();
    assert.deepEqual(errors, []);
    console.log(
      JSON.stringify({
        ok: true,
        browser: process.env.CHROME_BIN || "default",
        scanMs,
        discoverPosts,
        realRescan: rescanTotals,
        keyboardRescan: "ok",
        staleKeptRows: rowsBefore,
        requests: requestLog.length,
        note: "fixed fixture only; no real Paperclip or writes",
      }),
    );
  } finally {
    if (browser) await browser.close();
    await new Promise((resolve) => server.close(resolve));
  }
}

run().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
