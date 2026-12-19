#!/usr/bin/env python3
"""Antigravity Project Manager CLI for Paperclip + Team Desk.

Allows Antigravity (as Paperclip CEO / Project Manager) to inspect the board,
create task plans linked to a project, assign work, release issues, print
manual work sheets for desktop agents (QwenWork, DeepAI Code, Freebuff),
request human review, post comments, and wake Herdr-linked agents.
"""

import argparse
import json
import sys
import uuid
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "dashboard"))

import app  # noqa: E402
import team_desk as desk  # noqa: E402
from paperclip_client import PaperclipError  # noqa: E402

DEFAULT_PROJECT_NAME = "Cyrus Asha Technology"
LEGACY_PROJECT_NAMES = ("CyrusAsha_PaperclipAndHerdr",)


def _resolve_agent(agents, ref):
    """Resolve an agent by exact id, urlKey, or case-insensitive name."""
    target = ref.strip().casefold()
    for row in agents:
        if row["id"].casefold() == target or (row.get("urlKey") or "").casefold() == target:
            return row
    for row in agents:
        if row.get("name", "").strip().casefold() == target:
            return row
    raise SystemExit(f"Agent not found: {ref}")


def _resolve_project(cid, ref=None):
    """Resolve a Paperclip project by id, urlKey, or name (defaults to repo name)."""
    projects = app.paperclip_json(f"/api/companies/{quote(cid, safe='')}/projects")
    if not ref:
        for wanted in (DEFAULT_PROJECT_NAME, *LEGACY_PROJECT_NAMES):
            for proj in projects:
                if proj.get("name") == wanted:
                    return proj
        return projects[0] if len(projects) == 1 else None
    target = ref.strip().casefold()
    for proj in projects:
        if (
            proj["id"].casefold() == target
            or (proj.get("urlKey") or "").casefold() == target
            or proj.get("name", "").strip().casefold() == target
        ):
            return proj
    raise SystemExit(f"Project not found: {ref}")


def _resolve_issue(cid, ref):
    """Resolve an issue by UUID or identifier (e.g. CYR-12)."""
    needle = ref.strip().casefold()
    issues = app.paperclip_json(f"/api/companies/{quote(cid, safe='')}/issues")
    for issue in issues:
        if issue["id"].casefold() == needle or (issue.get("identifier") or "").casefold() == needle:
            return issue
    raise SystemExit(f"Issue not found: {ref}")


def _print_sheet(issue, agents_by_id, parent_title=""):
    """Print a copy-ready work sheet for manual desktop agents."""
    owner = agents_by_id.get(issue.get("assigneeAgentId"), {}).get("name", "Unassigned")
    ref = issue.get("identifier") or issue["id"]
    print("=== WORK SHEET / برگهٔ کار ===")
    print(f"Ticket: {ref} — {issue.get('title', '')}")
    if parent_title:
        print(f"Parent: {parent_title}")
    print(f"Owner:  {owner}")
    if issue.get("description"):
        print("\nInstructions:\n" + issue["description"])
    print("===============================")


def cmd_status(args):
    """Print company, primary agent, projects, agents, and open issues."""
    company = app.resolve_company()
    cid = company["id"]
    primary = app.paperclip_json(f"/api/companies/{quote(cid, safe='')}/primary-agent/me")
    projects = app.paperclip_json(f"/api/companies/{quote(cid, safe='')}/projects")
    agents = desk.roster(app.paperclip_json, cid)
    issues = app.company_collection("issues")
    agents_by_id = {a["id"]: a for a in agents}
    if args.json:
        print(
            json.dumps(
                {
                    "company": {"id": cid, "name": company.get("name"), "issuePrefix": company.get("issuePrefix")},
                    "primaryAgentId": primary.get("primaryAgentId"),
                    "projects": [{"id": p["id"], "name": p["name"], "status": p.get("status"), "leadAgentId": p.get("leadAgentId")} for p in projects],
                    "agents": [desk.agent_summary(a) | {"reportsTo": a.get("reportsTo")} for a in agents],
                    "issues": [desk.issue_summary(i) | {"projectId": i.get("projectId")} for i in issues],
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return
    pm_name = agents_by_id.get(primary.get("primaryAgentId"), {}).get("name", primary.get("primaryAgentId"))
    print(f"Company: {company.get('name')} ({company.get('issuePrefix')}) | Primary Agent: {pm_name}")
    print("\nProjects:")
    for proj in projects:
        lead = agents_by_id.get(proj.get("leadAgentId"), {}).get("name", "-")
        print(f"  - {proj['name']} [{proj.get('status')}] lead={lead} id={proj['id']}")
    print("\nAgents:")
    for row in agents:
        link = desk.connection(row) or {}
        mode = link.get("mode", row.get("adapterType"))
        boss = agents_by_id.get(row.get("reportsTo"), {}).get("name", "-")
        print(f"  - {row['name']} ({row.get('role')}) status={row.get('status')} mode={mode} reportsTo={boss}")
    open_issues = [i for i in issues if i.get("status") not in ("done", "cancelled")]
    print(f"\nOpen Issues ({len(open_issues)}):")
    for issue in open_issues:
        owner = agents_by_id.get(issue.get("assigneeAgentId"), {}).get("name", "unassigned")
        print(f"  - {issue.get('identifier') or issue['id']} [{issue.get('status')}] ({owner}) {issue.get('title')}")


def cmd_plan(args):
    """Create a parent issue (or attach to existing) and assigned subtasks in backlog."""
    cid = app.resolve_company_id()
    agents = desk.roster(app.paperclip_json, cid)
    raw_steps = []
    if args.steps_json:
        raw_steps = json.loads(args.steps_json)
    for spec in args.step or []:
        parts = spec.split("::", 2)
        if len(parts) < 2:
            raise SystemExit(f"Invalid --step format '{spec}'. Expected 'Title::Assignee[::Description]'.")
        raw_steps.append(
            {
                "title": parts[0].strip(),
                "assignee": parts[1].strip(),
                "description": parts[2].strip() if len(parts) == 3 else "",
            }
        )
    if not raw_steps:
        raise SystemExit("Provide at least one --step or --steps-json.")
    steps = []
    for item in raw_steps:
        owner_ref = item.get("assigneeAgentId") or item.get("assignee")
        owner = _resolve_agent(agents, owner_ref)
        steps.append(
            {
                "title": item["title"],
                "assigneeAgentId": owner["id"],
                "description": item.get("description", ""),
            }
        )
    parent_id = ""
    if args.parent:
        parent_id = _resolve_issue(cid, args.parent)["id"]
    project = _resolve_project(cid, args.project) if args.project or not parent_id else None
    payload = {
        "companyId": cid,
        "requestId": str(uuid.uuid4()),
        "parentId": parent_id,
        "title": "" if parent_id else (args.title or ""),
        "steps": steps,
    }
    if project and not parent_id:
        # The project travels with the create call; no follow-up PATCH can leave an orphan.
        payload["projectId"] = project["id"]
    result = desk.save_plan(app.paperclip_json, cid, payload)
    print(f"Plan saved under {result['parent'].get('identifier') or result['parent']['id']}: {result['parent']['title']}")
    for child in result["children"]:
        print(f"  - {child.get('identifier') or child['id']}: {child['title']}")


def cmd_assign(args):
    """Assign an issue to an agent (and optionally link it to a project)."""
    cid = app.resolve_company_id()
    agents = desk.roster(app.paperclip_json, cid)
    agent = _resolve_agent(agents, args.to)
    issue = _resolve_issue(cid, args.issue)
    patch = {"assigneeAgentId": agent["id"]}
    if args.project:
        patch["projectId"] = _resolve_project(cid, args.project)["id"]
    updated = app.paperclip_json(f"/api/issues/{quote(issue['id'], safe='')}", "PATCH", data=patch)
    print(f"Assigned {updated.get('identifier') or updated['id']} -> {agent['name']}")


def cmd_release(args):
    """Release a backlog issue (manual -> in_progress + sheet; linked -> todo)."""
    cid = app.resolve_company_id()
    issue = _resolve_issue(cid, args.issue)
    assignee_id = issue.get("assigneeAgentId")
    if not assignee_id:
        raise SystemExit("Issue has no assignee. Use 'assign' first.")
    res = desk.advance(
        app.paperclip_json,
        cid,
        {"companyId": cid, "issueId": issue["id"], "assigneeAgentId": assignee_id, "action": "release"},
    )
    updated = res["issue"]
    print(f"Released {updated.get('identifier') or updated['id']} -> status={updated['status']}")
    agents = {a["id"]: a for a in desk.roster(app.paperclip_json, cid)}
    if (desk.connection(agents[assignee_id]) or {}).get("mode") == "manual":
        parent_title = ""
        if updated.get("parentId"):
            parent_title = _resolve_issue(cid, updated["parentId"]).get("title", "")
        _print_sheet(updated, agents, parent_title)


def cmd_sheet(args):
    """Print the copy-ready work sheet for an issue."""
    cid = app.resolve_company_id()
    issue = _resolve_issue(cid, args.issue)
    agents = {a["id"]: a for a in desk.roster(app.paperclip_json, cid)}
    parent_title = _resolve_issue(cid, issue["parentId"]).get("title", "") if issue.get("parentId") else ""
    _print_sheet(issue, agents, parent_title)


def cmd_review(args):
    """Move a manual in_progress issue to in_review with human confirmation."""
    cid = app.resolve_company_id()
    issue = _resolve_issue(cid, args.issue)
    res = desk.advance(
        app.paperclip_json,
        cid,
        {"companyId": cid, "issueId": issue["id"], "assigneeAgentId": issue.get("assigneeAgentId"), "action": "review"},
    )
    print(f"Moved {res['issue'].get('identifier') or res['issue']['id']} -> {res['issue']['status']}")


def cmd_comment(args):
    """Add a comment to a Paperclip issue."""
    cid = app.resolve_company_id()
    issue = _resolve_issue(cid, args.issue)
    app.paperclip_json(
        f"/api/issues/{quote(issue['id'], safe='')}/comments",
        "POST",
        data={"body": args.body},
    )
    print(f"Comment added to {issue.get('identifier') or issue['id']}.")


def cmd_wake(args):
    """Wake a Herdr-linked agent via Paperclip heartbeat."""
    cid = app.resolve_company_id()
    agents = desk.roster(app.paperclip_json, cid)
    agent = _resolve_agent(agents, args.agent)
    if (desk.connection(agent) or {}).get("mode") == "manual":
        raise SystemExit(f"{agent['name']} is in manual mode; paste its work sheet in the desktop app.")
    resp = app.paperclip_json(f"/api/agents/{quote(agent['id'], safe='')}/heartbeat/invoke", "POST")
    print(f"Woke {agent['name']}: {resp}")


def build_parser():
    """Build the CLI argument parser."""
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    p_status = sub.add_parser("status", help="Show company, projects, agents, and open issues")
    p_status.add_argument("--json", action="store_true")
    p_status.set_defaults(func=cmd_status)

    p_plan = sub.add_parser("plan", help="Create a parent issue and assigned subtasks in backlog")
    p_plan.add_argument("--title", help="New parent issue title")
    p_plan.add_argument("--parent", help="Existing parent issue id or identifier")
    p_plan.add_argument("--project", help="Project name or id (default: Cyrus Asha Technology)")
    p_plan.add_argument("--step", action="append", help="Subtask as 'Title::Assignee[::Description]'")
    p_plan.add_argument("--steps-json", help="JSON array of {title, assignee, description?}")
    p_plan.set_defaults(func=cmd_plan)

    p_assign = sub.add_parser("assign", help="Assign an issue to an agent")
    p_assign.add_argument("--issue", required=True)
    p_assign.add_argument("--to", required=True)
    p_assign.add_argument("--project")
    p_assign.set_defaults(func=cmd_assign)

    p_release = sub.add_parser("release", help="Release a backlog issue to todo or in_progress")
    p_release.add_argument("--issue", required=True)
    p_release.set_defaults(func=cmd_release)

    p_sheet = sub.add_parser("sheet", help="Print work sheet for an issue")
    p_sheet.add_argument("--issue", required=True)
    p_sheet.set_defaults(func=cmd_sheet)

    p_review = sub.add_parser("review", help="Mark a manual in_progress issue ready for human review")
    p_review.add_argument("--issue", required=True)
    p_review.set_defaults(func=cmd_review)

    p_comment = sub.add_parser("comment", help="Add a comment to an issue")
    p_comment.add_argument("--issue", required=True)
    p_comment.add_argument("--body", required=True)
    p_comment.set_defaults(func=cmd_comment)

    p_wake = sub.add_parser("wake", help="Wake a Herdr-linked agent")
    p_wake.add_argument("--agent", required=True)
    p_wake.set_defaults(func=cmd_wake)

    return parser


def main():
    """Run the PM CLI and translate PaperclipError into clean exit messages."""
    args = build_parser().parse_args()
    try:
        args.func(args)
    except PaperclipError as exc:
        raise SystemExit(f"Paperclip error ({exc.status}): {exc}") from exc


if __name__ == "__main__":
    main()
