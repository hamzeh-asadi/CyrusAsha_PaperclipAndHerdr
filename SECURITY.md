# Security Policy

## Supported versions

| Version | Supported | Status |
| --- | :---: | --- |
| 1.1.x | :white_check_mark: | Active |
| 1.0.x | :warning: | Superseded |

## Reporting a vulnerability

Report vulnerabilities **privately** through the repository's GitHub **Security → Advisories → Report a vulnerability** page, or contact the maintainer through GitHub. Do not open a public issue with a vulnerability, API key, `.env` content, raw logs, terminal output or private paths.

Please include the affected version, the smallest safe reproduction, and the impact you observed. Remove all secrets and personal paths before sending anything.

## Security model (2026-12-17)

The Team Desk is a **single-user, loopback-only** local tool. It has **no login, roles, permission tests or network hardening**; it is not ready for public network exposure, shared hosting or multi-user use.

- **Loopback only:** the desk listens on `127.0.0.1:8000` by default and **refuses to start** when `DASHBOARD_HOST` is non-loopback (for example `0.0.0.0` or a LAN address). Local-only routes also check the loopback operator context. Do not put a reverse proxy in front of it or rewrite `Host`/forwarded headers; forwarded headers grant no privilege.
- **No secrets in Git:** `dashboard/.env`, `dashboard/state/` (settings, folder registry, encrypted secrets, backups), `test-tools/`, logs, databases and Python caches are ignored by `.gitignore` and `dashboard/.gitignore`. Never commit real API keys, `.env` files, screenshots of private boards or terminal output.
- **Secret storage:** on Windows, `PAPERCLIP_API_KEY` and `OPENCLAW_API_KEY` are encrypted with Windows **DPAPI** (`CryptProtectData`, current user) in `dashboard/state/secrets.dpapi`. Legacy plaintext key lines in `dashboard/.env` are migrated once and removed; **Revert** restores only the encrypted snapshot. On systems without Windows DPAPI the store has user-only file permissions, **not encryption**; treat it as private local data.
- **Local trust boundary:** treat Paperclip board data, task text, terminal output, the checkout and the `herdr` executable as trusted local data. A local operator can start real work in an existing agent session. The desk is not a sandbox for untrusted issue authors, untrusted repositories or untrusted agent tools.
- **Mutations:** all POST requests require a loopback peer and Host and a same-origin browser context, with strict field whitelists and a 128 KiB body limit. Enrollment uses Paperclip's normal hire/approval route; browser input cannot choose commands, executable paths, environment variables or arbitrary pane keystrokes. Work stays in `backlog` until released; releasing a connected/native task can trigger a run immediately.
- **Workers:** desk-created `process` workers use the run's credentials, not the dashboard's `.env`. The Herdr child receives no `PAPERCLIP_*` variables. Do not share one interactive terminal between workers, companies or the legacy `bridge.sh`. Manual members never receive automated input.
- **Human review:** review confirmation is requested in Paperclip and is never inferred from terminal text. If delivery or bookkeeping is ambiguous, inspect the issue and terminal before any re-execution.
- **Unexpected errors:** API handlers return a localized generic error for unexpected failures; exception strings and internals are not sent to the browser.
- **File scanning:** folder discovery reads directory/file **names only**, never file contents. Symlinks, Windows junctions/reparse points, `node_modules`, caches and build output are skipped, including on Python 3.10/3.11. Registration refuses link paths.
- **OpenClaw:** the optional verified test sends one minimal chat-completion request to the configured endpoint. A `/v1/models` response alone is never reported as ready. Use HTTPS for non-loopback endpoints and keep the key in the DPAPI store.

## Dependencies and audit

The project pins the official `paperclipai@2026.1106.0` in the lockfile. The workstation install uses these compatible overrides to close known advisories without rolling back the CLI:

| Override | Version | Purpose |
| --- | --- | --- |
| `@paperclipai/server@2026.1106.0` | nested `better-auth` 1.7.7, `ws` 8.23.3, `zod` 4.6.7 | Patched upstream server dependencies |
| `@microsoft/signalr` | `ws` 8.23.3 | Patched WebSocket dependency |
| `@vercel/oidc@3.8.9` | `@vercel/cli-config` 0.3.6 | Patched config dependency |
| `cross-spawn` | 7.1.2 | Patched process-spawn dependency |
| `dompurify` | 3.5.1 | Patched sanitizer dependency |
| `ws` | 8.23.3 | Patched WebSocket dependency |
| `zod` | 4.6.7 | Patched schema dependency |
| `uuid` | 11.1.1 | Patched transitive dependency used by `svix` (`v4` API remains compatible) |

At review time (2026-12-17), `npm audit` on the lockfile reported **0 critical, 0 high, 0 moderate, 0 low**. An audit result is not proof of exploitability or a production security clearance. Track stable upstream Paperclip updates; do not run `npm audit fix --force` or edit files in `node_modules` manually. Global/npm-cache installations of `paperclipai` do **not** use this lockfile or these overrides.

The legacy optional `bridge.sh` is separate from the enrolled worker and has different semantics, including posting terminal output to issue comments. If you use it, review its configuration and do not point two workers at one terminal.
