# Threat model — Cyrus Asha Tech Team Desk

This document describes the local Team Desk in this repository. It is a **single-user, loopback-only** coordinator for Paperclip and Herdr. It is not a multi-user service and not ready for public network exposure.

## 1. System overview and trust boundaries

| Component | Runs where | Trust boundary |
| --- | --- | --- |
| Team Desk (`dashboard/app.py`, browser UI) | Local machine, `127.0.0.1:8000` | Trusted local user; no login. Must stay loopback-only. |
| Paperclip (`paperclipai@2026.1106.0`, embedded PostgreSQL) | Local machine, `http://localhost:3100` | Stores companies, projects, members, issues, runs and review decisions. Board/company credentials are sensitive. |
| Herdr + coding agent terminal | Local machine, user-owned sessions | Receives prompts and can edit the workspace. Treat the executable, session and checkout as trusted. |
| Local state (`dashboard/state/`, `dashboard/.env`) | Local disk | Contains settings, folder map and DPAPI-encrypted keys. Never commit. |
| OpenClaw / model endpoint (optional) | Loopback or user-configured URL | Sends a minimal chat request for the explicit verified test; key is sensitive. |
| Folder scan and project registry | Local disk | Reads directory names only; never file contents. |

Out of scope: multi-user access, internet-facing deployment, untrusted issue authors, untrusted agent tools, sandboxing coding agents, and protecting data from a compromised local OS account.

## 2. STRIDE threats and mitigations

| Threat | Example | Mitigation in this codebase |
| --- | --- | --- |
| **Spoofing** | A website sends a cross-origin POST to the local desk, or a DNS-rebinding page reads the API. | All mutations require a loopback peer and Host and a same-origin browser context; forwarded headers grant no privilege. Server refuses non-loopback `DASHBOARD_HOST`. There is no login, so loopback is the boundary. |
| **Tampering** | A scanned folder is a junction/symlink to another tree, or a corrupt project registry is overwritten. | `project_scan` skips symlinks/junctions/reparse points (including Python 3.10/3.11 fallback), rejects link roots and registration paths, bounds depth/counts, and never overwrites a corrupt registry. Settings validation rejects invalid URLs, paths and policy changes. |
| **Repudiation** | An operator cannot tell whether work was released or reviewed. | Release and review transitions use Paperclip's own status/version and a human-only confirmation; the desk does not mark work `done`. Run identity, target checks and ambiguous-failure handling are recorded in Paperclip. |
| **Information disclosure** | API keys appear in responses, logs, `.env`, screenshots or Git; a network client reads issue text. | Keys are stored with Windows DPAPI (or user-only file permissions without DPAPI), never returned by `/api/settings` or diagnostics, migrated out of `.env`, and excluded from Git. Raw exception strings are not returned by API handlers. Scan reads names only. Loopback default plus non-loopback startup refusal; no public exposure. |
| **Denial of service** | Scanning a huge folder blocks the desk; a long-running agent blocks the UI. | Scan is bounded (depth 4, 2000 directories, 100 results, 50 warnings), streams NDJSON and checks cancellation per entry. Page-dependent refresh pauses when hidden and slows offline. Worker prompt waits are bounded (30 minutes). |
| **Elevation of privilege** | Browser input chooses a command, executable path, environment or arbitrary keystroke; a worker leaks the board key to the child. | Enrollment uses Paperclip's normal hire route; commands, arguments, working directory and linked CLI path are generated server-side. Workers use the run's credentials, and the Herdr child receives no `PAPERCLIP_*` variables. Manual members never receive automated input. Local-only routes check the local operator context. |

## 3. Abuse and misuse cases

- **Untrusted issue text or repository:** the desk does not sandbox the agent. A coding agent can act in its workspace; use a trusted repository, review task text and do not point the desk at untrusted work.
- **Shared terminal:** two workers or the legacy `bridge.sh` on one interactive terminal can interfere. Use separate terminals/worktrees.
- **Approval policies:** the desk requests a normal Paperclip hire and never self-approves. Review pending hires and reviews in Paperclip.
- **OpenClaw endpoint:** the verified test is a minimal chat completion, not proof of every model, gateway stop or cost accounting. Use HTTPS for non-loopback URLs.
- **Legacy Bash bridge:** `bridge.sh` has different semantics, including posting terminal output in comments; it is not the enrolled worker.

## 4. Open security work before network use

Before any network or multi-user use, the project needs authentication, authorization/roles, CSRF/origin hardening beyond loopback, audit logging, TLS/reverse-proxy guidance, rate limits and a reviewed threat model for shared deployment. None of these are claimed in version 1.2.0.
