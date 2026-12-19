# Cyrus Asha Tech Team Desk — workflow guide (English)

**Cyrus Asha Technology** (short name **Cyrus Asha Tech**) is the project and brand name. The workspace/repository folder remains `CyrusAsha_PaperclipAndHerdr`.

The Team Desk (`dashboard/`) has five views: **Overview**, **Projects**, **Agents**, **Tasks & review**, and **Settings & diagnostics**. Paperclip remains the only store for companies, projects, agents, tasks, runs and review. The desk keeps only local settings, an encrypted local secret file and a folder-to-Paperclip-project map. There is no separate task database, scheduler or second UI. Full Persian guide: [DESK_REDESIGN.fa.md](DESK_REDESIGN.fa.md).

## Install and start

```bash
npm ci
npm start                                  # Paperclip on http://localhost:3100, create/choose a company
python dashboard/app.py --open-browser      # desk on http://127.0.0.1:8000 (loopback only)
```

Windows can use `setup-dashboard.cmd`. Python 3.10+ and Node 24 LTS/26+ are required. The desk rejects a non-loopback `DASHBOARD_HOST` (for example `0.0.0.0`) at startup. It is a single-user loopback tool: there is no login, role, permission test or network readiness yet.

## The daily flow: project → task → suggested owner → confirmation → review

1. **Overview — “What do I do now?”**: only three action groups are shown: **Waiting for my review**, **Agent or connection blocked**, and **Ready to send**. Each row has one primary action, a reason and the last state time.
   - A run with unknown status shows the ticket link, the run ID and **Check status** — never a re-run button.
   - “Stopped” is shown as successful only when the adapter confirms it (`providerStopped: true`); otherwise the run stays uncertain and is not retried automatically.
2. **Projects — folder and project**:
   - Beside the path field there is **Choose folder** (Windows native folder dialog) and **Recent paths**. Manual path entry remains as the alternative on every platform.
   - Scanning is read-only, bounded (depth 4, 2000 folders, 100 results) and checks marker names only (`.git`, `*.sln`, `*.csproj`, `package.json`, `pyproject.toml`, `AGENTS.md`). Contents, keys and logs are never read. Only the chosen root is traversed; junctions, symlinks, `node_modules`, caches and build output are skipped.
   - Large folders are scanned as a stream (NDJSON: `project`, `warning`, `done`) and cancellation is checked for every directory entry instead of listing and sorting a whole folder first.
   - **Reject preview** registers nothing. It clears the preview, returns focus to the scan button and scrolls so the button is below the sticky header. The real-click tests at 360/1440 in Persian/English and the keyboard test cover this path.
   - Registering links the folder to the matching or a new Paperclip project; **Fix path** is under a details section and keeps the Paperclip project and tasks.
   - **New task / Tasks (n)** on a project row opens the planner with that Paperclip project shown explicitly. The server validates `projectId` inside the current company and stores it on the parent and every child in the same create call. A missing project or a project of another company is rejected with 409. A double click or a lost response with the same `requestId` returns the same issues; no duplicate or projectless task is created. The CLI (`scripts/paperclip_pm.py plan`) sends `projectId` in the create payload too and does not PATCH after create.
3. **Planner and templates**: three usable draft templates exist: **DCC demo & delivery**, **PDF translation sample**, and **Market research & intro draft**. A template only fills a draft. It never starts an agent, sends a message or email, or publishes anything. The desk suggests an owner from capability and last readiness check, shows the reason, and lets the operator change the owner; a manual choice is labeled as such. Saving creates backlog issues; releasing work always asks for explicit confirmation before a status change that may start a run.
4. **Agents and Tasks & review**: manual members never run anything. Linked members use a live Herdr session; readiness is a separate recorded check. Workflow: backlog draft → released → exactly one confirmed run → human review (`in_review`) → done in Paperclip. `in_review` is not `done`. Ticket links and run IDs, technical IDs and raw output are under details. Cost/usage is “Unknown” unless valid data exists.
5. **Demo**: static synthetic data in `dashboard/demo/workspace.json`, clearly labeled and read-only.

## Connections, OpenClaw and speed

- **All connection tests live in one Settings section** (`Connection tests`): Paperclip, Herdr and OpenClaw. Overview cards only link to that section.
- OpenClaw shows **three separate states**: API reachability, model access and a verified test run. `/v1/models` alone is not “ready”. The verified test is an explicit “Run verified test” action that sends a minimal chat completion request; a failed or unreachable gateway shows honest failure and no false readiness.
- Fetching depends on the page: Overview fetches health/agents/tickets/projects/runs, Agents fetches agents/settings, Tasks fetches tickets/agents/runs, Settings fetches settings/diagnostics, Projects fetches projects/settings. The old fixed 5-second all-data poll is gone; refresh slows down when the connection is offline and pauses when the tab is hidden.
- The last valid data stays visible on an error, marked **Stale**, with the error reason; tables are not cleared without reason.

## Appearance

One appearance button in the header opens system/light/dark mode, 12 palettes and reduced motion. Persian RTL / English LTR switch in the header. The 3D card exists only on the Overview hero; data tables stay flat, dense and readable, with in-frame horizontal scrolling at 360 px. Reduced motion follows both the OS preference and the in-panel toggle.

## Local data, secrets and security

| Data | Location | In Git? |
|---|---|---|
| Non-secret settings (paths, URLs, model, fixed execution policy) | `dashboard/state/settings.json` | No (`dashboard/.gitignore` → `state/`) |
| Folder ↔ Paperclip project map | `dashboard/state/projects.json` | No |
| API keys (Paperclip, OpenClaw) | `dashboard/state/secrets.dpapi` — **Windows DPAPI**, current user | No |
| Previous snapshot for **Revert** | `dashboard/state/settings.bak.json` + `dashboard/state/secrets.bak.dpapi` (encrypted) | No |
| Demo data | `dashboard/demo/workspace.json` | Yes (static) |

- Key values never appear in settings JSON, project files, API responses, UI, diagnostics or exports. The UI only shows saved/not saved.
- On startup, legacy plaintext `PAPERCLIP_API_KEY` / `OPENCLAW_API_KEY` lines from `dashboard/.env` are encrypted into the DPAPI store and removed from `.env` (other comments/settings stay). The old plaintext backup `state/.secrets.bak` is deleted. **Revert** restores only the encrypted snapshot; it never writes a plaintext copy of a key.
- On systems without Windows DPAPI (non-Windows fallback), the local store is user-only file permissions, not encrypted; treat it as private local data.
- Release audit: `npm audit` reports **0 critical / 0 high / 0 moderate / 0 low**. Compatible overrides close the findings without downgrading the runtime: `cross-spawn 7.1.2`, `dompurify 3.5.1`, `ws 8.23.3`, `zod 4.6.7` and `uuid 11.1.1` (used by `svix` only for `v4`, which remains compatible). Existing `better-auth` and `@vercel/oidc` overrides are kept. Do not run `npm audit fix --force`.
- The desk remains loopback-only and is **not** declared ready for network or multi-user/client use until authentication and permissions are built and tested.

## Real limitations in this version

- Single-user local desk, loopback only; no login, roles, audit log, automatic backup or network capability. Windows startup refuses a non-loopback host.
- Folder picker is a Windows native dialog; manual path input is the alternative. A single directory entry read can still block briefly, even though cancel is checked for every entry; access-denied folders appear as warnings.
- Project registration and task creation attach to a real Paperclip project; task creation requires the project to exist in the same company. Deletion of projects is not in the UI; only path relocation is offered.
- Herdr is optional for planning and manual handoff. Linked-agent release needs a live, detected Herdr agent. OpenClaw verified test is a minimal chat completion; it does not prove every agent, Gateway stop or cost accounting. A stop is shown successful only with adapter confirmation.
- Only one encrypted previous settings snapshot is kept. Scheduled and automatic execution stay fixed off.
- The local folder map and demo are separate from Paperclip/Herdr; demo is synthetic and read-only.

## Rollback

1. **Before updating**, back up the `dashboard/` code plus the whole `dashboard/state/` folder (including `secrets.dpapi`, `secrets.bak.dpapi`, `settings.json`, `projects.json`) and `dashboard/.env` if present. None of these are in Git.
2. **Restore code** from the old commit/tag or backup (`git restore --source=<old-commit> -- dashboard/` or the backup files). New modules (`project_scan.py`, `settings_store.py`, `theme-init.js`, `demo/`) can remain; the old code does not require them.
3. **Settings**: use **Revert** in the new UI, or delete `dashboard/state/settings.json` to return to defaults. That resets settings only; Paperclip, folders and tasks are untouched.
4. **Secrets on rollback to an old plaintext version**: older code reads keys from `dashboard/.env`, not the DPAPI store. Enter the keys again in the old version's Settings or copy the encrypted state aside and delete `state/secrets*.dpapi` if a clean start is wanted. Do not create plaintext `.env` copies as a routine backup; the new version migrates and removes them on next start.
5. **Folder map**: delete `dashboard/state/projects.json` to clear only the local path map. Paperclip projects, issues and real folders are never changed by the desk.
6. Restart the dashboard. The old version uses the same Paperclip APIs and needs no data migration.

## What was tested in this environment

Environment: Windows, Python 3.15.2, Node.js 26.13.0. Browser tools are optional portable development tools under `test-tools/` (Git-ignored).

| Check | Result |
|---|---|
| `python -m unittest discover -s dashboard` | **PASS — 80 tests OK** (scanner stream + cancel, junction/reparse fallback for Python 3.10/3.11, registry, DPAPI migration/revert with a fake key, company-scoped `projectId`, duplicate/dropped retry, stop confirmation, streaming discover/recent/pick-folder HTTP, OpenClaw three states, away-from-loopback refusal, existing workflow/HTTP/locale tests) |
| `python -m unittest tests/test_paperclip_pm.py` | **PASS — 3 tests OK** (payload `projectId`, no PATCH after create) |
| `node tests/ui/desk.cjs` fixed fixture, real mouse clicks | **PASS** on installed **Microsoft Edge** and on portable Chromium headless shell `159.0.8154.107`: five views, 12 palettes, reduced motion, queue three groups, unknown run Check status, templates 3 drafts + owner change reason, explicit project, pick-folder/recent, real-click scan → reject → scan at **360/1440 in FA/EN** (button focused and below sticky header), **keyboard-only** rescan, register/relocate, projectId in retried same-request plan, OpenClaw three states (models alone not ready → verified run), stale label keeping rows, page-dependent requests, read-only demo, no page overflow, no page errors. Recorded fixture scan time 48–70 ms, 12 discovery requests, 259–262 total requests, stale kept rows = 2. A flaky wait for the plan-feedback loading text was fixed to wait for the actual error text; both browsers passed after the fix. |
| Real isolated Paperclip test instance (`paperclipai test-drive`, data dir in `%TEMP%`, company **Cyrus Asha Tech Test**) | **PASS** for: register folder → real Paperclip project; enroll one linked process agent; cross-company project rejected 409; missing project rejected 409; parent and child created under the project in backlog (projectId stored at creation); double click retry returns same IDs with no duplicates; TCP response dropped then retried → exactly one parent; desk release confirmation → **exactly one run** (`succeeded` on real Paperclip heartbeat) → issue **`in_review`** in the human review queue; Paperclip API confirms child `projectId` and `parentId`. |
| Gateway cut | **PASS** for unreachable OpenClaw endpoint (`127.0.0.1:19999`): `ok:false`, `apiReachable:false`, `modelAccess:null`, `testRun:null`, no false “ready”. A real OpenClaw Gateway was not exercised. |
| DPAPI fake-key migration on real Windows | **PASS**: `_dpapi_available()=True`, fake key encrypted (`DPAPI1` file, key bytes absent), removed from `.env`, no plaintext in any state file after save + revert, old plaintext backup absent. |
| `python dashboard/test_connectivity.py` against the disposable test instance | **PASS**: `/api/health: ok`, company accessible, 1 agent. |
| `npm audit` / `npm ls --depth=0` | **PASS**: 0 critical, 0 high, 0 moderate, 0 low with `uuid 11.1.1` and the existing overrides. `npm ls --depth=0` is clean; Paperclip started and ran the full E2E on the updated install. No downgrade of `paperclipai` is needed. |
| Real Herdr / real model agent | **NOT RUN**: no real `herdr.exe` exists in this environment (`~/.herdr` release folder is empty). The isolated E2E used a clearly labeled **simulated Herdr CLI** (`test-tools/herdr/herdr.exe`) with the real Paperclip process-agent worker; it is not a real terminal or model run. |
| Manual Edge GUI / real device review | **NOT RUN**: automated Edge ran headless; visual check was on screenshots from the portable browser, not a person-driven Edge GUI. |

## CAT rules

- `cat-context-governance` applied; Context Mode tools were not available in this session, so bounded reads, counts and short summaries were used. No keys or raw logs were put into this report.
- `cat-cyrusasha-design-system` applied via the design-system alias at `.agents/skills/cat-3d-design-system/` (`SKILL.md`, `DESIGN.md`, `assets/palettes.css`); the exact named path was not available.
- `cat-dotnet-clean-cqrs-blueprint` not applied: no .NET change.
