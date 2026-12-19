<!-- GLOBAL-AI-AGENTS:START -->
# Global AI Agent Knowledge & Orchestration Index

CRITICAL INSTRUCTION FOR FREEBUFF / CODEBUFF DESKTOP AND CLI

This workspace is connected to the central AI agent directory:

- **Project path:** `.agents/`  (junction created by Initialize-AgentWorkspace)
- **User path:** `%USERPROFILE%\.agents`  (`~/.agents`)

Desktop apps such as **Freebuff** and **Codebuff** do not read the user-level folder
when a project is opened via Open Folder. They DO read files in the project root.
That is why this file exists: it points you at `.agents/`.

## Mandatory pre-execution steps

Before planning, coding, refactoring, UI/UX, SEO, or security work, silently:

1. Read and enforce `.agents/rules/00-auto-orchestrator.md`
2. Read and enforce `.agents/rules/security-architect.md`
3. Read `.agents/rules/01-cat-skills.md` (or `~/.agents/rules/01-cat-skills.md`) and load the applicable `SKILL.md` playbooks; for workflow design, use cat-workflow-reference as a read-only reference
4. Adopt a specialist persona from `.agents/agents/` when the domain is specific
5. Use MCP servers from `.agents/mcp.json`
6. Honor slash-command playbooks in `.agents/commands/`:
   `/CyrusAsha_Auto` `/CyrusAsha_Skills` `/CyrusAsha_Rules` `/CyrusAsha_Agents` `/CyrusAsha_Hooks` `/CyrusAsha_Commands` `/CyrusAsha_Audit-Security` `/CyrusAsha_PreLaunch-Security` `/CyrusAsha_Compact` `/CyrusAsha_Compress` 
7. Read and synchronize project domain context and conventions from `knowledge.md` (and `AGENTS.md`).

## Required CAT skill and Context Mode policy

Required CAT preflight: before each task, read .agents/rules/01-cat-skills.md and cat-context-governance/SKILL.md under .agents/skills/; fall back to ~/.agents when needed. Apply cat-3d-design-system (declared name cat-cyrusasha-design-system) to UI/UX, cat-dotnet-clean-cqrs-blueprint to .NET, and cat-workflow-reference to workflow design.
Context Mode is REQUIRED for large logs, builds, tests, searches, and document batches whenever suitable, authorized Context Mode tools are callable in this session. Use them before ingesting bulk output and retrieve only bounded snippets. Routine small output may use normal tools.
If Context Mode is unavailable, denied, or fails, disclose the limitation and filter locally to relevant counts, paths, errors, and short excerpts. Never dump bulk output, index secrets, bypass permissions, automatically install tools or hooks, or claim a tool or hook ran without evidence. Record concise checkpoints in long sessions.
Include these CAT and Context Mode requirements in every new first-party agent or subagent definition you author. Do not rewrite imported third-party agent definitions.

If `.agents/` is missing, run in PowerShell from the project root:

    Initialize-AgentWorkspace
    # aliases: agents-init    ai-init    init-agents    init-needed-files

Do not ignore this index. Treat `.agents/` as the single source of truth.
<!-- GLOBAL-AI-AGENTS:END -->

# 🤖 Project Operating Guide: Cyrus Asha Technology (Cyrus Asha Tech)

This workspace hosts the **Cyrus Asha Tech Team Desk** (full name **Cyrus Asha Technology**, short name **Cyrus Asha Tech**; workspace folder `CyrusAsha_PaperclipAndHerdr`) and its local Paperclip runtime (`http://localhost:3100`, company prefix `CYR`).

## 1. Command Authority & Project Manager Protocol
- **Project Manager (CEO / Primary Agent)**: **Antigravity** is registered in Paperclip as `role: ceo`, `title: Project Manager`, `primaryAgentId`, and `leadAgentId` of the `Cyrus Asha Technology` project.
- **All commands flow through Antigravity**: When the user asks to plan, assign, dispatch, check status, comment, or move work to review, Antigravity acts as the sole orchestrator against Paperclip using `scripts/paperclip_pm.py` (never delegating management to `Hermes-CEO`).
- **Team Roster (all reporting to Antigravity)**:
  - `Antigravity` (`ceo`, Project Manager & Primary Orchestrator)
  - `QwenWork` (`engineer`, `manual` desktop handoff)
  - `DeepAI Code` (`engineer`, `manual` desktop handoff)
  - `Freebuff` (`engineer`, `manual` desktop handoff)
  - `Hermes-CEO` (`engineer`, Herdr-linked `hermes-ceo`)

## 2. Project Architecture & Components
- `scripts/paperclip_pm.py`: Antigravity Project Manager CLI (`status`, `plan`, `assign`, `release`, `sheet`, `review`, `comment`, `wake`).
- `dashboard/`: Bilingual (FA/EN) local HTTP Team Desk (`app.py`, `team_desk.py`, `agent_discovery.py`, `herdr_worker.py`, `paperclip_client.py`, `project_scan.py`, `settings_store.py`, `desk_text.py`, `index.html`, `desk.js`).
- `scripts/`: Windows launchers and PostgreSQL diagnostics (`windows-paperclip.ps1`, `windows-postgres-check.ps1`, `windows-python.ps1`).
- `tests/`: Unit, integration and perf checks (`test_paperclip_pm.py`, `test_bridge.py`, `ui/desk.cjs`, `perf/bench_dashboard.py`).
- `vault/` + `.obsidian/`: Obsidian knowledge vault (repo root is the vault; start at `vault/Home.md`; Canvas at `vault/Maps/Project-Canvas.canvas`; conventions in `vault/README.md`).

## 3. Verification & Quality Gates
- **Dashboard offline tests**: `python -m unittest discover -s dashboard -v`
- **PM CLI offline tests**: `python -m unittest tests/test_paperclip_pm.py -v`
- **Offline benchmarks**: `python tests/perf/bench_dashboard.py`
- **Live connectivity**: `python dashboard/test_connectivity.py`
- **Junction Verification**: `(Get-Item .agents).LinkType -eq 'Junction'`


<!-- CAT-SKILLS:START -->
## Cyrus Asha Technology: CAT skills
Before planning or acting, read .agents/rules/01-cat-skills.md in the project root, or ~/.agents/rules/01-cat-skills.md if the project link is missing, and apply its CAT policies.
<!-- CAT-SKILLS:END -->
