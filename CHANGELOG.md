# Changelog

All notable changes to **Cyrus Asha Tech Team Desk** are recorded here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [1.2.0] — 2026-12-17

### Added

- Read-only live discovery (`GET /api/herdr/discovery`): running Herdr sessions and detected agents reconciled with the Paperclip roster — readiness (`ready`/`onboarding`/`blocked`/`busy`/`unknown`), unbound targets, broken bindings, legacy `HERDR_AGENT_MAP` preview and counts. Cached with `HERDR_CACHE_TTL` and single-flight; `?refresh=1` bypasses the cache. Never enrols or prompts.
- `dashboard/agent_discovery.py`: pure discovery rules (readiness mirroring `prompt_ready`, identity `session:terminal`, adapter fingerprints for new agent kinds, legacy-map preview, stalled-cause diagnosis).
- Agents view discovery panel: detected-agents table with adapter hint, readiness chip, binding status and **Quick enroll**; broken-bindings list; read-only legacy map with confirmed **Migrate to linked worker** (`POST /api/herdr/migrate-legacy`), which re-validates the live target and updates only that member's worker config and explicit `herdrDesk` link. `.env` maps are never rewritten.
- Legacy bridge members are flagged on roster cards (`legacyBridge`) with guidance.
- First-run setup wizard on Overview (Paperclip → company → Herdr → session → target → enroll) with live step checks and clear reasons; Overview discovery cards for unbound agents and broken bindings.
- Stalled-prompt guidance: unknown kinds show that Herdr may report `agent_prompt_stalled` and that the worker then waits for the `PAPERCLIP_DONE_<run>` marker.
- Offline benchmarks `tests/perf/bench_dashboard.py` (cached discovery p95, single-flight, gzip ratio, synthetic scan).

### Changed

- Static assets support gzip (`Accept-Encoding: gzip`) with encoding-specific ETags and `Vary: Accept-Encoding`; 304 revalidation retained.
- Identical concurrent GETs are shared in the browser; the discovery panel skips rebuilding when nothing it shows changed.
- Discovery cache resets after enrolment, migration and settings changes.
- Version set to `1.2.0`; docs, vault notes and tests updated.

### Security

- Discovery and migration routes are local-only; migration is a same-origin POST with a field whitelist and live-target revalidation. No automatic rebinding, migration or dialog approval.

## [1.1.0] — 2026-12-17

### Added

- Five-view Team Desk UI: **Overview**, **Projects**, **Agents**, **Tasks & review**, **Settings & diagnostics**, with 12 palettes, light/dark/system mode, reduced motion and RTL/LTR switching.
- Overview queue with three action groups (**Waiting for my review**, **Agent or connection blocked**, **Ready to send**) and a **Check status** action for uncertain runs.
- Projects view: bounded read-only folder scan (streaming NDJSON, cancellable, names only), junction/symlink refusal, native folder picker on Windows, recent paths, local project registry, registration, path relocation and project-scoped task creation.
- Three draft-only plan templates with suggested owner and reason; `projectId` validated and stored at creation for parent and children.
- Settings and diagnostics view: encrypted DPAPI secret store, one-step encrypted revert, recent settings snapshot, connection tests for Paperclip, Herdr and OpenClaw, and a three-state OpenClaw probe.
- Read-only synthetic demo (`dashboard/demo/workspace.json`).
- Optional CLI `scripts/paperclip_pm.py` for status, plans, assign, release, sheet, review, comment and wake.
- Offline tests for scanning, registry, settings/DPAPI, OpenClaw, project-scoped plans and runs (`dashboard/test_commercial.py`), plus CLI tests (`tests/test_paperclip_pm.py`).
- Repository files: `LICENSE` (MIT), `CHANGELOG.md`, `CODE_OF_CONDUCT.md`, project-specific `SECURITY.md`, `THREAT-MODEL.md`, `SECURITY-CHECKLIST.md`, `CONTRIBUTING.md` and refreshed `.gitignore`/`.gitattributes`.

### Changed

- Brand and documentation aligned to **Cyrus Asha Technology** / **Cyrus Asha Tech** across README, FA/EN setup guides, workflow guide and agent guidance.
- README rewritten for the five-view Team Desk, with current configuration keys, tests, troubleshooting and rollback.
- `dashboard/SERVER_ARCHITECTURE.md` and `dashboard/CONSTRUCTION.md` updated to describe current endpoints, page-dependent fetching, streaming scan, settings and test tooling.
- Page-dependent fetching replaces the fixed all-data poll; stale rows stay visible with a **Stale** label on errors.
- API handlers return a localized generic error for unexpected failures instead of raw exception text.
- Dependency overrides updated; `uuid` overridden to `11.1.1` so `npm audit` reports **0 vulnerabilities** while keeping `paperclipai@2026.1106.0`.
- `project_scan` detects Windows junctions/reparse points on Python 3.10/3.11 without `os.path.isjunction`.
- `scripts/windows-paperclip.ps1` checks all security overrides before reusing an install.
- Package version set to `1.1.0` with repository, bugs, homepage and MIT license metadata.

### Removed

- Personal Telegram contact link from `setup-dashboard.cmd`.
- Stale three-page screenshots from `docs/screenshots/` (replaced by five-view sample captures).

### Security

- Loopback-only startup enforcement (`DASHBOARD_HOST` non-loopback is rejected).
- Local-only routes check the local operator context.
- Secrets never appear in API snapshots or diagnostics; legacy plaintext keys migrate to DPAPI and are removed from `.env`.

## [1.0.0] — 2026-11-18

### Added

- Initial local Team Desk for Paperclip + Herdr with company roster, manual and linked members, plan creation in `backlog`, explicit release to `todo`, worker delivery to a bound Herdr agent, and human-only review (`in_review`).
- Bilingual Persian/English interface, Windows launcher, PostgreSQL diagnostics, legacy Bash bridge and Windows CI checks.

[Unreleased]: https://github.com/hamzeh-asadi/CyrusAsha_PaperclipAndHerdr/compare/v1.2.0...HEAD
[1.2.0]: https://github.com/hamzeh-asadi/CyrusAsha_PaperclipAndHerdr/releases/tag/v1.2.0
[1.1.0]: https://github.com/hamzeh-asadi/CyrusAsha_PaperclipAndHerdr/releases/tag/v1.1.0
[1.0.0]: https://github.com/hamzeh-asadi/CyrusAsha_PaperclipAndHerdr/releases/tag/v1.0.0
