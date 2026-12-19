<!-- GLOBAL-AI-AGENTS:START -->
# Global AI Agent Knowledge & Orchestration Index

CRITICAL INSTRUCTION FOR ALL AI CODING AGENTS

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
- **Project lead is configuration**, not a hard-coded agent. Read the selected project's `leadAgentId` from Paperclip, and verify the selected company/project before planning. The company CEO is a separate role.
- Change a lead or direct reporting line through Team Desk/Paperclip. A change does not dispatch an agent. For planning, release a single planning task to the verified lead; review the proposed subtasks before releasing them.
- `scripts/paperclip_pm.py` supports status, plan, assignment, release, work sheets, review, comments and wake when configured. Use only the intended project, and verify a supported runtime before treating any roster entry as runnable.

## 2. Verification & Quality Gates
- `python -m unittest discover -s dashboard -v`
- `python -m unittest tests/test_paperclip_pm.py -v`
- `python dashboard/test_connectivity.py`


<!-- CAT-SKILLS:START -->
## Cyrus Asha Technology: CAT skills
Before planning or acting, read .agents/rules/01-cat-skills.md in the project root, or ~/.agents/rules/01-cat-skills.md if the project link is missing, and apply its CAT policies.
<!-- CAT-SKILLS:END -->
