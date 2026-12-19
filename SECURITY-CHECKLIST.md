# Pre-release and deployment security checklist

Use this checklist before publishing a release or deploying the desk on a new machine.

## Repository hygiene

- [ ] `git status` shows no `dashboard/.env`, `dashboard/state/`, `test-tools/`, logs, databases or personal screenshots.
- [ ] `git ls-files` contains no `.env`, `.dpapi`, `.key`, `.pem`, `.db`, `.sqlite`, `state/` or `test-tools/` paths.
- [ ] Secret scan of tracked and untracked files is clean (no real API keys, tokens, private paths or personal contact links).
- [ ] `LICENSE` is present and matches `package.json` (`MIT`); artwork/font notices are intact (`assets/README.md`, `dashboard/fonts/OFL.txt`).
- [ ] `.gitignore` excludes `.env*` (except examples), `*.dpapi`, `*.key`, `*.pem`, `*.log`, `*.db*`, `*.sqlite*`, `dashboard/state/`, `test-tools/`, `node_modules/`, `.venv/`, caches and editor/OS files.
- [ ] README and FA/EN guides describe the current five-view Team Desk, loopback-only limit and rollback.

## Application and local security

- [ ] `DASHBOARD_HOST` is `127.0.0.1` (or another loopback address); startup refuses non-loopback values.
- [ ] No reverse proxy rewrites `Host` or forwards external traffic to the desk; there is no login.
- [ ] API keys are entered in Settings or migrated from `dashboard/.env` to DPAPI; no plaintext key remains in `.env` or backups.
- [ ] `/api/settings` and `/api/diagnostics` responses contain no secret values.
- [ ] `dashboard/state/` and `dashboard/.env` have restrictive local permissions; backups are stored outside the repository.
- [ ] Browser tests use fake keys only; no real company data appears in screenshots or fixtures.
- [ ] Folder scan is bounded and refuses links/junctions; tested with a temporary junction/symlink.
- [ ] Linked workers use per-run credentials; the Herdr child has no `PAPERCLIP_*` variables; only one worker uses an interactive terminal.

## Dependencies and tests

- [ ] `npm ci` succeeds with the lockfile; `npm ls --depth=0` is clean.
- [ ] `npm audit` reports no critical, high or moderate findings; overrides in `package.json` match `SECURITY.md`.
- [ ] `python -m unittest discover -s dashboard -v` passes on supported Python versions.
- [ ] `python -m unittest tests/test_paperclip_pm.py -v` passes.
- [ ] `python dashboard/test_connectivity.py` passes against the intended Paperclip instance (read-only).
- [ ] Browser fixture test passes on Edge and Chromium in FA/EN at 360 and 1440 widths.
- [ ] Disposable Paperclip test-drive passes for project registration, plan creation, release, human review and duplicate/dropped-request retry.
- [ ] Real Herdr and real model execution are checked manually when available; simulated CLI tests are not reported as real agent runs.

## Release decision

- [ ] Version numbers match in `package.json`, `package-lock.json`, `README.md` and `CHANGELOG.md`.
- [ ] No secrets or raw logs are included in the release notes or issue reports.
- [ ] The release remains marked **loopback-only / not network-ready**.
