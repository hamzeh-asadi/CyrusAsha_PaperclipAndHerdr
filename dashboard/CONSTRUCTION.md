# Working on the local team desk

See the [Persian dashboard guide](README.md), [English setup guide](../docs/SETUP.en.md) and [SERVER_ARCHITECTURE.md](SERVER_ARCHITECTURE.md) for the API and state transitions. From the repository root:

```sh
python -m unittest discover -s dashboard -v   # independent mock boards / run identities
python -m unittest tests/test_paperclip_pm.py -v
python -m unittest tests/test_bridge.py -v    # separate, legacy Bash bridge fixtures (POSIX)
node --check dashboard/i18n.js                # no JS build or install needed
node --check dashboard/desk.js
python dashboard/test_connectivity.py         # read-only check of your configured Paperclip
```

When changing behavior, add tests at the relevant boundary:

- `test_apis.py`: live loopback HTTP fixtures for readiness, company resolution, credentials and launcher compatibility.
- `test_locale.py`: catalog coverage, matching arguments across languages, local asset routes and the HTTP error contract in both languages.
- `test_team_desk.py`: desk HTTP ACLs, approval-preserving hires, plan validation, partial creation/replay and manual handoff.
- `test_herdr_worker.py`: run identity and issue scope, checkout conflicts, target identity, CLI failure and human-review bookkeeping. Do not inject a dashboard board key to make a worker test pass.
- `test_commercial.py`: folder scan limits, junction/symlink refusal (including the Python 3.10/3.11 reparse fallback), registry, streaming scan, settings validation, DPAPI migration/revert, OpenClaw three-state probe, project-scoped plans and runs.

The Windows workflow also downloads the checksum-pinned native Herdr v0.9.5 package to the runner’s temp directory and runs `tests/smoke_herdr_session.py <absolute path to herdr.exe>`. It starts an isolated named server, distinguishes it from the stopped default, reads the empty agent list, and stops its own server. No user board, credentials, or coding agent is used. Full prompt delivery is tested with fixtures, not by calling a provider in CI.

## Bilingual browser check & README images

`tests/ui/desk.cjs` opens the actual frontend against a temporary loopback fixture with sample companies/issues. It does not read `.env`, start Paperclip/Herdr or contact real agents. It checks FA/EN direction and persistence, all five views on mobile and desktop, an edited draft, retained assignee/filter, appearance/palette persistence, read-only demo, page-dependent fetching, stale rows, and an identical plan retry across a language change. Without `UI_SHOTS_DIR` it writes no images. Browser tools are **optional development tools**, not dashboard dependencies.

With Node 24+, an installed Chromium/Chrome/Edge, and `puppeteer-core` in a disposable directory (for example `test-tools/`, Git-ignored):

```powershell
$tools = Join-Path $env:TEMP 'cyrusasha-desk-ui'
npm.cmd install --prefix $tools --ignore-scripts --no-audit --no-fund puppeteer-core@26.3.0
$env:NODE_PATH = Join-Path $tools 'node_modules'
$env:CHROME_BIN = 'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe' # or actual Chrome path
node tests/ui/desk.cjs
$env:UI_SHOTS_DIR = Join-Path $env:TEMP 'cyrusasha-desk-shots'
node tests/ui/desk.cjs    # writes optional screenshots, including view-<tab>-<lang>-1440.png
```

On Linux/macOS set `NODE_PATH` and `CHROME_BIN` to the corresponding local paths. Screenshots are taken after fonts load, with a separately selected sample dataset for each capture; changing the real UI language never translates issue titles. Add labels to `strings.json` in **both** languages, using the same `{placeholders}`. The default UI language is Persian; diagnostics without an explicit `Accept-Language` use English. Do not replace translated text with HTML. Only sample-data captures belong in `docs/screenshots/`; remove private screenshots and temporary browser profiles.

## Optional full-stack acceptance check

Use a **disposable local Paperclip instance and a test company** (for example `paperclipai test-drive` with a temporary data directory). Enrollment, release and review write real records. Do not point a smoke test at an operator's board or coding-agent terminal. A simulated `herdr` on a test PATH can return the real JSON shapes (`sessions` for `session list --json`; `result.agents`, `result.agent` with `terminal_id`, `agent`, readiness and status for the explicitly selected namespace); label that as a simulated CLI, not a real coding-agent run.

1. Open the desk locally in either language. Register a manual member and a detected test session. Repeat one registration: the same member must be returned. Enable hire approval on the test company to check that a pending hire is visible but cannot be assigned until approved and active.
2. Create a project and two assigned steps. Confirm `backlog`, the same `projectId` and `parentId`, distinct assignees and **zero** runs until release. Repeat the exact plan request: same parent and child IDs. Try splitting an existing open ticket and a project from another company.
3. Release one manual step, copy the sheet, then request review. Verify a pending human confirmation in Paperclip, no terminal input and no automatic run.
4. Release the connected step. Verify the prompt at the selected target only; check the actual run, issue status and pending interaction. A missing/busy/blocked/replaced terminal or failed checkout must not produce a successful review. Never treat idle as proof the implementation is correct.
5. Open a task and pending hire from the dashboard on the actual board; check all five views, RTL and LTR at a narrow viewport, appearance and keyboard access to form fields. Verify the page remains understandable when Paperclip or Herdr is unavailable.
6. Check Settings: save a fake key (never a real one), confirm it is not returned by the API or rendered in the page, then revert and confirm the previous snapshot is restored.

Keep instance data, keys, run logs, personal screenshots, browser tooling and drafts out of the repository. Only the explicitly generated sample images belong in `docs/screenshots/`. The optional font in `fonts/` is the Arabic subset of Vazirmatn, redistributed with its SIL OFL license; it does not require network access at runtime.
