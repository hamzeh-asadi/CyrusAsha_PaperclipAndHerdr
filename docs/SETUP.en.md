# Setting up the Paperclip × Herdr team desk

[Back to the bilingual overview](../README.md) · [راهنمای فارسی](SETUP.fa.md) · [Team Desk workflow](DESK_REDESIGN.en.md)

This guide covers the **Cyrus Asha Tech Team Desk** version `1.2.0`: install, start, configure, operate, test, troubleshoot and roll back. The desk is a **single-user, loopback-only** local tool. It has no login and is **not ready for network or public use**.

## Quick start on Windows, no PowerShell commands

1. Double-click `setup-dashboard.cmd` and click **Open Dashboard**. Choose a private local data folder outside the app only on the first run. If Team Desk is already running, the button opens it without starting a second instance.
2. If Python or Node.js is missing, install the prerequisites below and run the same file again. Herdr is optional and is not started by this shortcut.
3. In Overview, follow **Set up your first team**. On an empty, locally managed installation, choose **Create a workspace without an AI key** to start with manual work, or open the full Paperclip setup to connect a model.
4. Add one assistant: **Direct** if Paperclip supports it; **Manual** if you copy the task into your own chat app; **Terminal** only if you have a compatible assistant in Herdr. Add a second assistant to split a job into steps. Use **Edit agent** to set who reports to whom; reporting lines do not send tasks.
5. Choose and register a project folder, then write your first task. Saving the plan does not send it. Open **Tasks and Review** to release a connected task, copy a manual handoff, and review the result.

To hand work to a manager, set the project manager in Projects. In a new task, choose **Let the project manager split the work** and describe the outcome. Saving creates one backlog task for the manager. Release it from Tasks and Review when appropriate. A manual manager uses the work sheet; use Split this task to enter and assign the resulting steps. Connected managers need a working runtime and permission to create and assign child tasks. Setting a manager does not start or split a task automatically.

Switch **فارسی / English** in the launcher. Select **Advanced options** to enable Herdr or manage individual components. To move workspace data or restore a backup, use `manage-storage.cmd`; do not delete the original folder.

On a new installation, the launcher follows the Windows display language if supported, otherwise it uses English. Your language choice is remembered. After an interruption, **Open Dashboard** tries to reuse the same workspace without a Windows restart. It restarts only after it can verify that the previous services are no longer active. If it cannot verify that, it protects your existing data and does not launch a second copy. Leave PostgreSQL lock files alone.

## 1. Requirements and installation

From the repository root (the directory containing `package.json`), use Node **24.15.0 or newer in the 24.x line, or 26+**, npm **11.16+** and Python **3.10+**. The npm dependency is the official `paperclipai` package, not the similarly named `paperclip` package. Python uses only the standard library; there is no `pip install` step. You do **not** need Herdr, an LLM key, Hermes, MCP, Git Bash or jq just to open the desk and plan manual work.

**Windows, one command:** double-click `setup-dashboard.cmd` or run `.\setup-dashboard.cmd` in PowerShell. The launcher finds a working Python interpreter directly (PyManager is not required), checks Paperclip readiness and starts the default local server only when the port is free. To reuse a server you recognize, pass the explicit -ExistingOnly switch. The first `npm ci` and embedded PostgreSQL setup can take time and disk space; the readiness timeout starts **after** installation.

```powershell
.\setup-dashboard.cmd -PythonVersion 3.14
.\setup-dashboard.cmd -PythonExe "D:\Tools\Python315\python.exe"
.\setup-dashboard.cmd -PaperclipUrl http://localhost:3200 -DashboardPort 8080
```

**Two-terminal alternative (Windows/macOS/Linux):**

```sh
npm ci
npm start                                   # Paperclip → http://localhost:3100
```

```sh
python dashboard/app.py --open-browser      # Team Desk → http://127.0.0.1:8000
```

Use `python3` or `npm.cmd` where appropriate. Paperclip normally listens at `http://localhost:3100`; check its printed URL and `/api/health` (`status: "ok"`). The desk normally listens at `http://127.0.0.1:8000`. **Do not start a second server for the same instance.** For a custom data directory, use the same OS user and directory every time, for example `npm start -- --data-dir "D:/AI-Workspace/paperclip-data"`. Do not delete existing data to fix a startup failure. Optional Copilot assets are not needed for this desk; `npm run setup:copilot` is an opt-in step for that adapter on supported platforms.

<a id="paperclip"></a>

<a id="postgres-reuse"></a>

### “Refusing to reuse PostgreSQL: its data directory belongs to another instance” (Windows)

This is Paperclip stopping **before** the desk starts. After finding a live PID in the embedded cluster's `postmaster.pid`, Paperclip asks PostgreSQL which directory it serves. In the pinned version **both** a failed SQL lookup and a nonmatching path produce this message. A passing directory check in `doctor` does not prove the connection works. The launcher's exit code is a consequence, not the cause.

**If your original board is already open**, check the API URL printed by that server (not the database port):

```powershell
$board = 'http://127.0.0.1:3100' # replace with the original board's actual base URL
(Invoke-RestMethod "$board/api/health" -TimeoutSec 5).status
```

If it returns `ok` **and you recognize your existing company/tickets in that board**, connect the desk without bootstrapping:

```powershell
.\setup-dashboard.cmd -ExistingOnly -PaperclipUrl "$board"
```

**Otherwise, diagnose the existing instance first** under the same Windows account and environment used to launch Paperclip:

```powershell
$cfg = Read-Host 'Paste the path after Config: in the failed start (without quotes)'
.\setup-dashboard.cmd -DiagnosePostgres -ConfigPath "$cfg"
```

Without `-ConfigPath` the check uses `PAPERCLIP_CONFIG`, the nearest `.paperclip/config.json`, or the current Paperclip home/instance. `-ConfigPath` is **only** for this diagnostic; Paperclip's own `--data-dir` selects its **home**, not a PostgreSQL `db` folder. The check inspects the declared embedded config, not `.env` overrides. It installs nothing, starts/stops no service, runs no repair and changes no config, data or lock file. Only after verifying the PID, Windows listener owner and lock directory does it run one read-only SQL query on `127.0.0.1` using the **port in the lock**.

| `DB-CHECK` result | Meaning and next step |
|---|---|
| `server-dir-matches` | The server returned the expected path **now**. Check the original Paperclip console/API and company; this is not permission to start a second server. |
| `same-dir-different-spelling` / `dir-identity-unverified` | The paths differ after Node normalization. In the first case filesystem IDs match; in the second the identity is unknown. Check the original path spelling, drive or junction. Do not bypass the upstream guard or rename the directory. |
| `server-dir-differs` / `pid-file-dir-differs` / `listener-owner-differs` / `pid-not-postgres` | Conflicting directory, lock or process evidence. The PID might even have been recycled. Leave it alone. Identify the original instance, owner and launch command before any restart. |
| `sql-auth-failed` | Login or reading the setting was denied. Inspect that instance's local PostgreSQL log/access settings; do not reset a role or change authentication to get past the check. |
| `sql-not-ready` / `sql-timeout` / `sql-unavailable` | The lookup did not complete. If the original service is starting, let it finish and repeat **the check**, not setup. A different directory has not been established. |
| Missing/unreadable config or lock, missing PID/listener, `*-unverified` or `probe-unavailable` | No conclusion about ownership. Confirm the `Config:` path, same account and original launch environment. For the SQL probe, `node.exe` and the project's already-installed `postgres` dependency must be available. |

Do not delete `postmaster.pid`, kill a PID, create a fresh home, or point this installation at a different database as a workaround. If a restart is necessary, stop **only your identified original instance** normally through its own console/service manager. Before any database repair, verify the instance and its backup. For support share **only** `DB-CHECK: …`, whether `/api/health` returned `ok`, and whether the printed config matched the original. Do not post `.env`, a connection string, full config/logs or private paths.

<a id="company"></a>

## 2. Pick the company, then register the team

Create or open a company in Paperclip (`http://localhost:3100`). A healthy server with an empty roster is normal. The desk selects a sole company automatically. If there are several, set `PAPERCLIP_COMPANY_ID` in `dashboard/.env` or in **Settings & diagnostics**, or use the launcher's `-CompanyId`. Confirm the company name in the desk header before writing anything.

For a **linked** member, install **[Herdr](https://github.com/herdrdev/herdr)** using its platform instructions (not `npm install herdr`). Start `herdr` from the directory the agent should edit. For a **manual** member you can skip Herdr entirely; this does not need an LLM key either. Use the official [Antigravity](https://antigravity.google) or [Freebuff](https://freebuff.com) installer as appropriate, and open the agent once to complete sign-in.

- **Manual (Freebuff or another tool):** in **Agents**, choose the preset or enter a name, select **Manual**, and register. This creates a real company member for assignment. Open the agent application yourself; starting work later gives you a copy-ready work sheet. No automated input goes to a shell or an unrecognized TUI.
- **Linked (e.g. Antigravity CLI):** install the agent and sign in according to its vendor's instructions. Start Herdr in the project directory, then run the agent (e.g. `agy`) **inside a Herdr pane**, not a nested copy of Herdr. In the desk select **the running Herdr server session**, then **the detected agent inside it**, and register. See the [Windows checks](#desk-diagnostics) if either list is empty. Prefer a stable name; an unnamed agent is pinned to its terminal identity, not just a recyclable pane number. An empty target list is not an empty Paperclip roster.
- **Already in Paperclip:** existing eligible members can own subtasks without re-enrollment. Their native adapters are not overwritten. Hermes is optional; if used, configure its supported Paperclip adapter and model separately. You do not need a manager agent to split work in this desk.
- **Approvals:** the desk uses Paperclip's normal hire route. Review pending hires in the company's **Approvals**; wait for provisioning to finish. Only ready members can be selected as owners. A name or target collision does not silently repurpose another member.

A new linked `process` adapter stores the selected server name, Herdr executable, and Python and worker paths. Existing unscoped workers are not silently rebound. Keep the checkout and interpreter accessible to Paperclip. Docker, WSL and native Windows do not necessarily share these paths or a Herdr session. Use separate terminals/worktrees when independent agents edit the same repository. The desk does not create worktrees or merge branches.

<a id="projects"></a>

## 3. Projects and folders

The **Projects** view links a local folder to a Paperclip project:

1. Choose a folder with **Choose folder** (Windows native dialog) or type/paste a path. **Recent paths** keeps a short local history.
2. Run **Scan**. The scan is read-only and bounded: depth 4, 2000 folders, 100 results, 50 warnings. It checks marker names only (`.git`, `package.json`, `pyproject.toml`, `*.sln`, `*.csproj`, `AGENTS.md`) and never opens file contents, keys or logs. Symlinks, Windows junctions/reparse points, `node_modules`, caches and build output are skipped. Results stream in as NDJSON and **Cancel** stops between directory entries.
3. **Reject preview** clears the preview and writes nothing. **Register** links the chosen folder to a matching or new Paperclip project; **Fix path** moves an existing local link while keeping the Paperclip project and tasks. Registration refuses link paths and paths outside the scanned validation rules.

A corrupt `dashboard/state/projects.json` is reported and never overwritten. Deleting that file only clears the local folder map; Paperclip projects, issues and real folders are untouched.

<a id="daily"></a>

## 4. Plan, release, verify

1. In **Tasks & review** (or from **New task** on a project row), choose a Paperclip project and a new or existing parent, then enter 1–20 assigned steps. Each child is a Paperclip issue with its own assignee and parent. The three templates are editable drafts only; the order of rows does not create scheduling dependencies.
2. Saving writes **backlog** issues and **sends no prompt**. `projectId` must belong to the current company and is stored at creation on the parent and every child. If a response is lost, retry the same request from the still-open page; the same per-row keys prevent duplicates. The browser stores language and appearance preferences only; a reload loses the pending request and draft. Check the board before recreating anything.
3. In **Overview** use the three groups: **Waiting for my review**, **Agent or connection blocked**, and **Ready to send**. For a connected member, release checks the run, assignee, checkout and ready Herdr target first. For a manual member, opening work gives you the **work sheet** to paste into the agent application, not a shell.
4. A verified idle/done return on the same terminal leads to **human review** (`in_review`), not automatic completion. For manual work, use **Ready for review** after checking the result. Open the issue in Paperclip to accept or reject. If a target blocks, disappears, times out (30 minutes) or only final bookkeeping fails, inspect the run and terminal before sending any work again.

The **فارسی / English** control changes the desk immediately. It does not translate saved issues, rename agents, change Paperclip's own UI language, issue a wake or discard the current plan. **Overview** and the other views fetch only what they need; refresh slows when offline and pauses when the tab is hidden. On an error, the last valid rows stay visible with a **Stale** label.

### Demo and optional CLI

- **Demo** uses static synthetic data from `dashboard/demo/workspace.json`. It is clearly labeled, read-only and never mixes with a real company.
- `scripts/paperclip_pm.py` is an optional local CLI for a manager agent or operator: `status`, `plan` (sends `projectId` in the create payload), `assign`, `release`, `sheet`, `review`, `comment`, `wake`. See `python scripts/paperclip_pm.py --help`.

<a id="settings"></a>

<a id="help"></a>

## 5. Settings, secrets and diagnostics

`dashboard/.env` overrides the corresponding shell environment keys; the file is optional for defaults. Values saved in **Settings & diagnostics** live in `dashboard/state/settings.json` and win over `.env`; use **Revert** or delete that file to return to `.env`/defaults. Copy [the example](../dashboard/.env.example) if needed. Restart **the dashboard** after changing `.env` by hand. Windows launcher reruns preserve unrelated settings.

| Setting | Purpose |
|---|---|
| `PAPERCLIP_API_URL` | Base URL, no `/api` suffix. Default `http://localhost:3100`. |
| `PAPERCLIP_COMPANY_ID` | Explicit company ID if automatic single-company selection is unsuitable. |
| `PAPERCLIP_API_KEY` | Only for authenticated access: scoped credential authorized for the intended operation. Server-side only. |
| `DASHBOARD_HOST` / `DASHBOARD_PORT` | Default `127.0.0.1:8000`. Non-loopback hosts are **rejected at startup**. No user login. |
| `HERDR_DESK_EXE` | Optional absolute path to the trusted `herdr.exe` (or `herdr`); use a stable install path. No arguments or `%VARIABLE%` expansion. Otherwise uses PATH, then the standard Windows compatibility alias. |
| `HERDR_AGENT_MAP` | Optional **read-output** mapping for legacy members with different names. It neither registers agents nor routes work. |
| `HERDR_CACHE_TTL` | Seconds to cache the Herdr agent list. Default `10`. |
| `OPENCLAW_API_URL` | Optional OpenClaw/Gateway base URL, e.g. `http://127.0.0.1:18789`. |
| `OPENCLAW_MODEL` | Optional model name used by the OpenClaw verified test. |
| `OPENCLAW_API_KEY` | Optional OpenClaw key; stored like the Paperclip key. |

**Secrets:** on Windows, `PAPERCLIP_API_KEY` and `OPENCLAW_API_KEY` are encrypted with Windows **DPAPI** in `dashboard/state/secrets.dpapi`. Legacy plaintext key lines in `dashboard/.env` are migrated once and removed; **Revert** restores only the encrypted previous snapshot. On systems without DPAPI the store has user-only file permissions, **not encryption**. Local non-secret settings live in `dashboard/state/settings.json`, the folder map in `dashboard/state/projects.json`. None of these files are in Git.

**OpenClaw:** `/v1/models` alone is not “ready”. The desk shows three separate states: API reachability, model access and a verified test run. The verified test is an explicit action that sends one minimal chat-completion request. A failed or unreachable gateway shows honest failure and no false readiness.

**Connection tests:** all tests live in **Settings & diagnostics** (Paperclip, Herdr, OpenClaw). Use `python dashboard/test_connectivity.py` for a read-only check of your own Paperclip and `npm run doctor` for Paperclip (pass the same `--data-dir` as at startup). On Windows:

```powershell
curl.exe --noproxy "*" --max-time 8 http://127.0.0.1:3100/api/health
Get-NetTCPConnection -State Listen -LocalPort 3100 -ErrorAction SilentlyContinue
```

If Python was selected successfully but `/api/health` times out, check Paperclip's terminal, port and process; `-StartupTimeout 300` is available for a slow cold start. If `localhost` fails and `127.0.0.1` works, use `-PaperclipUrl http://127.0.0.1:3100`. For a missing native module or `EBADENGINE`, check Node/npm versions, platform (Windows embedded PostgreSQL: x64), disk space and the **first npm error**. Do not disable required install scripts or remove optional platform dependencies.

<a id="desk-diagnostics"></a>

### Windows: separate the server, pane and agent

From a fresh **ordinary PowerShell** on the same Windows account and installation as the desk:

```powershell
Get-Command herdr.exe -ErrorAction SilentlyContinue
herdr --version
(herdr session list --json | ConvertFrom-Json).sessions | Select-Object name,running
```

- **Command not found:** install the [official native Herdr release](https://github.com/herdrdev/herdr/releases), open a new terminal and restart the desk. If it works in your shell but not the desk, set `HERDR_DESK_EXE` in `dashboard/.env` or Settings to the full path of the installed CLI. Keep the adjacent runtime files. The installer’s stable alias is normally `%LOCALAPPDATA%\Programs\Herdr\bin\herdr.exe`.
- **No running session:** in the project directory in another terminal, start `herdr` (or `herdr --session studio` for a named session). Inside one of **its panes** start `agy`, sign in and wait for the agent prompt. Do not start a second Herdr inside the first, or type a work sheet into PowerShell.
- **Server running, agent missing:** in the *outside* terminal run the following. Replace `studio` with the actual running name (`default` is a name too):

```powershell
herdr --session studio pane list
herdr --session studio agent list
```

`pane list` shows terminals; only `result.agents` in `agent list` contains detected agents. There is no `--json` flag on `agent list`. An ordinary shell or a separate desktop window is not a candidate. Rescan, choose that server and that agent. If there is still no detected target, **Manual** works without Herdr. The desk enumerates local default/named servers, not arbitrary remote/custom sockets. Use the same account, elevation and Herdr configuration root for Paperclip, the desk and Herdr; Windows and WSL are separate. For a protocol mismatch, compare `herdr --version` with `herdr --session studio status`; save open work before restarting/upgrading a server (stopping it closes panes).

<a id="verification"></a>

### Hermes-CEO: verification is not a run

On the **saved member's** card choose **Configuration & agent test** (Paperclip: **Harness / Runtime → Run test → Test details**). Check the actual adapter type, not the name “CEO”. Fix the first **error**, or the first **warning** if there is no error, save changes and test again. Then use **Retry now** if verification is still pending. It retries provisioning, not an issue. A member that has not reached `ready` cannot be woken or assigned by the desk. The desk never runs this test automatically; a managed test can contact a model provider.

| Adapter / check in pinned Paperclip | What to check |
|---|---|
| `hermes_local` · CLI not found / version failed | Use the [official Hermes installer](https://github.com/NousResearch/hermes-agent#installation). In the environment that **starts Paperclip**, check `Get-Command hermes -All` and `hermes --version`. The adapter directly executes the CLI: a PowerShell alias, a `.cmd` wrapper alone, a Desktop shortcut, or Hermes in another WSL distro does not prove `hermes.exe` is available. If using a custom command, point it at the real CLI executable. |
| `hermes_python_missing` / `hermes_python_old` | The unmanaged local adapter checks **`python3 --version`** (3.10+), not `py` or the `python.exe` selected by the desk launcher. Ensure a working `python3` is available on Paperclip’s PATH. After a PATH change, safely restart the **Paperclip process** from a new terminal using its existing instance, once active work is safe. |
| `hermes_no_api_keys`, provider mismatch, `hermes_hello_probe_failed` | For local credentials use `hermes setup` for the intended provider/model. For a managed AI connection check the saved agent's selected connection, endpoint and model. The managed probe tests that connection, not a separate interactive login. In this Paperclip version even an overall **warn** without a successful verification probe can hold the member in verification. |
| `hermes_gateway` · missing URL/key or health failure | This adapter talks to a Hermes **API server**, not to a local CLI or Herdr pane. Verify the API base URL, matching credential and reachability from Paperclip; use HTTPS for non-loopback gateways. A gateway credential is not a Paperclip board key. |
| HTTP `500` with `EBUSY` on `…\.install.lock` | The test-environment API returns only the failed lock removal and hides the real test result. Paperclip hands Hermes a **fresh temporary home** for each test; if dependency sync fails there (on Windows often `OSError: [Errno 22]`), `.install.lock` is still held during cleanup and `unlink` fails with `EBUSY` (errno `-4082`). Run **one** environment test at a time, wait 30–60 seconds, clear leftover homes with `Remove-Item "$env:TEMP\paperclip-ai-*" -Recurse -Force` and test again. While local environment tests are the bottleneck, deliver to Hermes-CEO manually or through the `process` adapter. |
| Ticket blocked · `legacy_execution_requires_reconciliation` | A ticket turning blocked with this reason after a failed delivery means the earlier run never sent a prompt and its outcome is unverified. Resolve the pending recovery action with outcome `restored`, `sourceIssueStatus` `todo` and `executionReconciliation` (`runId` of the failed run, `providerStopped: true`, `actionOutcome: "not_performed"` and one sentence of evidence). Then wake the member once. |
| Herdr pane waiting for an approval | A linked run ends with **“Agent did not finish on the same terminal”** because Herdr reports the pane as `blocked` while the agent shows a permission, question or trust dialog. Answer that dialog in the Herdr pane (approve or deny it) and release the task again. No second prompt is sent, and the desk never marks the task reviewed or done; only Paperclip records the failed run. |
| Herdr 0.9.5 · `interactive_ready` missing | Herdr 0.9.5 does not emit `interactive_ready`. The desk treats a missing flag as deliverable. Only an explicit `false` blocks a release. |

<a id="issue-title"></a>

### What should I call `CYR-2`?

`CYR-2` is the **issue identifier**, not its title. If the description is about building this dashboard, a suitable Persian title is **ایجاد داشبورد یکپارچه Paperclip+Herdr** (Build a unified Paperclip+Herdr dashboard). This is a suggestion, not a decoding of the question marks.

Open **Paperclip → Issues → CYR-2** or follow **Edit the title in Paperclip** from the desk. If the board title is already correct, leave it alone. Otherwise click the title on that same issue, enter the text appropriate to its description and press **Enter**. Refresh the desk: the ID stays the same. Do not recreate the issue or include the ID in its title.

The desk preserves the title it received. New parent/subtask titles with standalone words of three or more ASCII `?` or the replacement character `�` are rejected before any issues are created; normal questions (`Why?`, `چرا؟`) are valid. An existing parent can still be split using manually entered, readable subtask titles. This read-only local check prints just the ID and marker for an open issue:

```powershell
(Invoke-RestMethod http://127.0.0.1:8000/api/tickets).tickets | Where-Object identifier -eq 'CYR-2' | Select-Object identifier,titleWarning
```

`literal_question_marks` / `replacement_character` describes the text, not the cause. No row? Check the active company and open the issue directly on the board (the desk lists open work). When reporting a problem, share only the marker, the first failing Hermes check (message/code with private details removed), Herdr version, and whether a server and agent were listed. Do not share `.env`, keys, full test responses or pane output.

<a id="rollback"></a>

## 6. Rollback

1. **Before updating,** back up `dashboard/` and the whole `dashboard/state/` folder (`secrets.dpapi`, `secrets.bak.dpapi`, `settings.json`, `settings.bak.json`, `projects.json`) plus `dashboard/.env` if present. None of these are in Git.
2. **Settings:** use **Revert** in the new UI, or delete `dashboard/state/settings.json` to return to defaults. That resets settings only; Paperclip, folders and tasks are untouched.
3. **Code:** restore the previous commit/tag or your backup of `dashboard/` (`git restore --source=<old-commit> -- dashboard/`). New modules (`project_scan.py`, `settings_store.py`, `theme-init.js`, `demo/`) can remain; older code does not require them.
4. **Secrets on rollback to an old plaintext version:** older code reads keys from `dashboard/.env`, not the DPAPI store. Enter the keys again in the old version's Settings, or move `dashboard/state/secrets*.dpapi` aside and delete them for a clean start. Do not keep plaintext `.env` copies as routine backups; the new version migrates and removes them on next start.
5. **Folder map:** delete `dashboard/state/projects.json` to clear only the local path map.
6. Restart the dashboard. The older version uses the same Paperclip APIs and needs no data migration.

## 7. Tests and verification

```sh
python -m unittest discover -s dashboard -v    # offline, no network, npm or Herdr
python -m unittest tests/test_paperclip_pm.py -v
node --check dashboard/i18n.js && node --check dashboard/desk.js
python dashboard/test_connectivity.py          # read-only check of your own Paperclip
```

Optional browser check with a fixed fixture (no real board, `.env` or agents):

```sh
NODE_PATH=test-tools/node_modules CHROME_BIN=/path/to/chrome node tests/ui/desk.cjs
```

A simulated Herdr CLI in an integration test does **not** validate a real coding-agent session or model on your machine. Real Herdr and a manual Edge/Chrome GUI check require your own machine and access. See [dashboard/CONSTRUCTION.md](../dashboard/CONSTRUCTION.md) and [PROJECT_STATUS.md](../PROJECT_STATUS.md) for the latest test report and limits.

<a id="legacy"></a>

## 8. Legacy Bash bridge (not required)

Previously configured members may use [`bridge.sh`](../bridge.sh) with Bash, curl, jq and Herdr. This is **not** the Python worker enrolled by the desk. Its adapter environment accepts `HERDR_TARGET`, `HERDR_MODE` (`agent` or experimental `pane`), `WAIT_MS` (default 1800000), `QUIET_SEC` (45) and `DONE_STATUS` (`in_review`). It can publish terminal output in issue comments. Screen quietness in pane mode is not proof of completion. The pinned Paperclip may reject a bare transition to review with HTTP 422 if no valid reviewer path exists. Inspect the work; do not redispatch a completed task to repair its status. Never point two workers or bridges at the same interactive terminal.

## Links

- [Team Desk workflow guide](DESK_REDESIGN.en.md) · [Architecture](../dashboard/SERVER_ARCHITECTURE.md) · [Test notes](../dashboard/CONSTRUCTION.md)
- [Security policy](../SECURITY.md) · [Threat model](../THREAT-MODEL.md) · [Project status](../PROJECT_STATUS.md) · [Contributing](../CONTRIBUTING.md) · [License](../LICENSE)


## Private storage and recovery on Windows

The launcher asks for an absolute local folder outside any Git checkout; no drive letter is assumed. Later launches use the saved user-level CYRUSASHA_DESK_DATA_ROOT value. Choose its work/ subfolder for your agents' private exports. The dashboard/ and paperclip/ subfolders hold application settings and local Paperclip data. Third-party caches and externally stored project folders are not moved.

Choose M to copy old data after closing both apps, or N to start empty. The old data is not deleted. Verify the new board and attachments before removing the old folder. Close the old server before verifying a new local start. The managed launcher refuses to reuse an already-running local server whose data folder it cannot verify. Use -ExistingOnly only for a server you mean to reuse.

If a saved folder has an incomplete embedded PostgreSQL layout, interactive double-click setup looks inside and alongside the saved folder for prepared embedded PostgreSQL copies with a complete directory layout. Select a numbered result, enter a path elsewhere with B, or cancel. It does not patch the incomplete directory or substitute a fresh workspace. A backup is not a runnable folder: restore it with the Storage Manager first. Scripts with arguments can pass the validated folder explicitly with `-DataRoot`; an invalid path stops startup.

For an offline snapshot: setup-dashboard.cmd -StorageAction Backup -DataRoot "your data folder" -BackupPath "a new backup folder". To restore, replace Backup with Restore and select a new empty data folder with -DataRoot. The snapshot verifies file hashes and the directory layout, including empty PostgreSQL folders. Version-1 snapshots can still be restored if their embedded PostgreSQL layout is complete; if an older backup is incomplete, recover from the intact original instead. Snapshots contain sensitive Paperclip data and server files. Keep it off Git, preferably on a separate encrypted drive. Re-enter Windows DPAPI-backed dashboard API keys after reinstalling; check any external paths and endpoints. External PostgreSQL needs a separate administered database backup.

## Optional Windows storage manager

Open **Settings & diagnostics → Storage & backup → Open storage manager**, or double-click `manage-storage.cmd` in the repository. This opens a separate Windows dialog; the web dashboard cannot move files itself. Close Team Desk and Paperclip before copying. Restart using `setup-dashboard.cmd` after a successful move or restore.

- **Change folder:** choose a new or empty local folder on any drive. The manager verifies the copy and switches the next launch only after success. It leaves the old folder in place. Verify your projects, attachments and work files before removing any old copy.
- **Back up:** choose a separate location. Backups contain private data; keep an encrypted copy on a separate physical drive if you are planning a Windows reinstall or disk replacement.
- **Restore:** choose a snapshot and a new or empty destination. The manager checks the snapshot before restoring. Dashboard credentials protected by Windows are not in a portable backup; enter them again as needed. External PostgreSQL and paths outside the managed storage need their own backup.

## Windows dependency setup

In normal mode, `setup-dashboard.cmd` verifies Herdr and the locked Paperclip CLI before it starts the dashboard. It reuses a working native Herdr installation. When Herdr is missing, it installs the pinned native archive under `tools/herdr` in your selected data folder and verifies its checksum and version. The launcher uses that path directly; a separate PowerShell window does not need it on PATH. The project’s Paperclip packages are checked against the lockfile; missing or invalid packages are repaired before a local launch. Paperclip also has to pass the API readiness check after startup.

**Managed Windows workspace.** Open Dashboard starts PostgreSQL, Paperclip, and Team Desk when needed. To also start a named Herdr session, enable **Advanced options → Also start Herdr when opening the dashboard**. This preference is remembered. Opening the session does not start an AI agent. To open its terminal use `setup-dashboard.cmd -OpenHerdr` with the same data folder. To exit, choose **Stop workspace** in Settings or press Ctrl+C in the launcher. Closing a browser tab alone does not stop the workspace. **Restart dashboard only** does not restart the other services. In `-ExistingOnly` mode, services started outside Team Desk are not stopped.

An occupied database port or a shutdown the launcher cannot verify blocks the next start. Check `-DiagnoseServices` and the private workspace logs; do not delete PostgreSQL lock files or pick a second port for a running database. Managed local startup suppresses scheduled AI jobs by default; opt in with `HEARTBEAT_SCHEDULER_ENABLED=true` before launching if required.

Use `setup-dashboard.cmd -CheckDependencies -DataRoot "your prepared data folder"` to install or verify the two local runtimes without starting either application or switching the saved data folder. Use `-ExistingOnly` when you intentionally connect to a separately managed Paperclip service. For a deliberate manual-only workspace without Herdr, pass `-WithoutHerdr`. Backup, restore, and diagnostic modes do not install either runtime.


## Edit existing agents and check services in Team Desk

1. Open **Agents → Edit agent** on an existing member. Edit its name, role, title and direct manager there. Changing the direct manager is different from choosing the lead of a particular project; change the project lead in project management.
2. For Desk-owned runtimes, keep the existing setup, use manual handoff, pick a verified running Herdr target, or select an approved managed CLI profile. Saving does not launch the agent or dispatch a task. Native Paperclip and externally managed runtimes keep their parameters; the runtime settings link takes you to their owning UI.
3. Open **Settings & diagnostics → Service Center**. Check whether Paperclip is online and whether Herdr has a running session **and** a recognized CLI agent. In an owned local Windows workspace, **Open Herdr terminal** opens its managed console. Start your intended compatible CLI there, return to Team Desk, and check again. No CLI command, executable, or session name is accepted by that button.
4. **Restart dashboard only** does not restart Paperclip, PostgreSQL or Herdr. **Stop workspace** stops the managed stack after confirmation. When the dashboard itself is off, double-click `setup-dashboard.cmd` to start it again. These management actions are local; the read-only mobile board cannot perform them.

## Choose whether to use Herdr

- **Native agent:** in **Agents → Register an agent**, select **Native Paperclip (no Herdr)**. Continue in the company's Paperclip setup. Paperclip owns the harness, model, sign-in and environment check. Team Desk does not launch Herdr for it.
- **Herdr linked:** choose a verified live CLI in Herdr. **Herdr managed:** select a locally approved CLI profile. **Manual:** copy and paste the task yourself; neither backend runs it.
- On Windows, open **Settings & diagnostics → Service Center → Install or start services**. If the browser dashboard is not running, double-click `manage-services.cmd` in the checkout. The independent window lets you verify dependencies, install or repair the pinned components separately, choose **Paperclip only** or **Paperclip + Herdr**, and open Herdr on its own. It does not start installation merely by opening.
- Choose **Paperclip only** if all your agents are native or manual. A Windows startup choice does not switch a saved agent's runtime. Backups and existing configurations remain in their own workflows. None of these controls is exposed to the read-only mobile board.
