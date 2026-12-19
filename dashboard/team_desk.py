"""Company-scoped operations for the local team desk. Paperclip is the sole store."""

import hashlib
import hmac
import json
import re
import secrets
import threading
import sys
import uuid
from pathlib import Path
from urllib.parse import quote, urlencode

from desk_text import Message, error_detail
from herdr_worker import bound_agent, herdr_binary, live_sessions, live_targets, prompt_ready, safe_session
from paperclip_client import PaperclipError, request_human_review
import agent_discovery
from managed_herdr import profile as managed_profile

ASSIGNABLE = ("active", "idle", "running")
AGENT_EDIT_ROLES = {"cto", "cmo", "cfo", "security", "engineer", "designer", "pm", "qa", "devops", "researcher", "general"}
_NATIVE_RUNNER = "paperclip_runner"
_EDIT_KEY = secrets.token_bytes(32)
_EDIT_LOCK = threading.Lock()
NATIVE_ADAPTERS = {
    "claude_local", "codex_local", "cursor_cloud", "cursor", "gemini_local",
    "grok_local", "hermes_local", "hermes_gateway", "kimi_local", "openclaw_gateway",
    "opencode_local", "pi_local",
}
AGENT_FIELDS = ("id", "name", "role", "adapterType", "status", "lastHeartbeatAt", "title", "reportsTo")
ISSUE_FIELDS = ("id", "identifier", "title", "description", "status", "parentId", "assigneeAgentId", "projectId", "updatedAt")
WORKER = Path(__file__).resolve().with_name("herdr_worker.py")


def reject(message, status=400):
    """Raise a PaperclipError that carries a desk Message and its HTTP status."""
    raise PaperclipError(message, status)


def fields(value, allowed):
    """Reject payloads that carry keys the desk does not accept."""
    if not isinstance(value, dict) or set(value) - set(allowed):
        reject(Message("err.fields"))


def text(value, label, limit=240, optional=False):
    """Validate one short single-line field and return it stripped."""
    if (
        not isinstance(value, str)
        or (not optional and not value.strip())
        or len(value) > limit
        or "\x00" in value
    ):
        reject(Message("err.fieldText", field=label, limit=limit))
    try:
        value.encode("utf-8")
    except UnicodeError:
        reject(Message("err.unicode"))
    return value.strip()


def company_path(company):
    """Build the company API path with a quoted company id."""
    return "/api/companies/" + quote(company, safe="")


def roster(api, company):
    """Fetch the company roster, refusing a malformed or foreign response."""
    rows = api(company_path(company) + "/agents")
    if not isinstance(rows, list) or not all(
        isinstance(r, dict) and r.get("id") and r.get("companyId", company) == company for r in rows
    ):
        reject(Message("err.roster"), 502)
    return rows


def connection(record):
    """Return the saved Herdr binding ``{mode, target[, session]}`` for a member."""
    meta = record.get("metadata")
    link = meta.get("herdrDesk") if isinstance(meta, dict) else None
    if isinstance(link, dict) and link.get("mode") in ("manual", "agent", "managed"):
        result = {"mode": link["mode"], "target": link.get("target", "")}
        if link["mode"] == "agent" and "session" in link:
            result["session"] = link["session"]
        return result
    return None


def eligible(record):
    """True when a member is healthy enough to be assigned or released."""
    return (
        record.get("status") in ASSIGNABLE
        and record.get("lifecycleState", "ready") == "ready"
        and (record.get("orgChainHealth") or {}).get("status") != "invalid_org_chain"
    )


def _edit_revision(record):
    """Opaque per-process token for the profile and redacted runtime seen by the board."""
    keys = (*AGENT_FIELDS, "companyId", "updatedAt", "metadata", "adapterConfig", "runtimeConfig",
            "lifecycleState", "pauseReason", "defaultEnvironmentId")
    # Heartbeats should not invalidate an otherwise unchanged editor.
    observed = {k: record.get(k) for k in keys if k != "lastHeartbeatAt"}
    serialized = json.dumps(observed, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hmac.new(_EDIT_KEY, serialized.encode(), hashlib.sha256).hexdigest()


def _desk_runtime_editable(record):
    """Only alter a real desk worker, never replace an arbitrary process or native harness."""
    link = connection(record)
    adapter = record.get("adapterConfig")
    runtime = record.get("runtimeConfig")
    if not link or record.get("adapterType") != "process" or not isinstance(adapter, dict) or not isinstance(runtime, dict):
        return False
    args = adapter.get("args")
    # These are the exact leading flags and entry point written by worker_config.
    return (isinstance(args, list) and len(args) >= 4 and args[:4] == ["-E", "-s", str(WORKER), link["mode"]]
            and isinstance(adapter.get("env", {}), dict)
            and isinstance(runtime.get("heartbeat", {}), dict))


def native_adapter(record):
    """Paperclip owns these runtimes; Herdr is not part of their readiness."""
    return record.get("adapterType") in NATIVE_ADAPTERS | {_NATIVE_RUNNER}


def agent_summary(record):
    """Public member view: no adapter config, environment values or raw errors."""
    summary = {k: record[k] for k in AGENT_FIELDS if k in record}
    if "lifecycleState" in record:
        summary["lifecycleState"] = record["lifecycleState"]
        if record["lifecycleState"] == "verifying" and record.get("lifecycleError"):
            summary["verificationFailed"] = True  # never expose raw errors or configuration
    if not eligible(record):
        summary["assignable"] = False
    link = connection(record)
    if link:
        if link["mode"] == "agent":
            saved = record["metadata"]["herdrDesk"]
            link.update({k: saved[k] for k in ("terminal", "kind") if isinstance(saved.get(k), str)})
        summary["connection"] = link
    summary["runtimeMode"] = (link["mode"] if link else
                              "native" if native_adapter(record) else "external")
    summary["runtimeEditable"] = _desk_runtime_editable(record)
    summary["editRevision"] = _edit_revision(record)
    return summary


def title_marker(value):
    """Evidence from decoded API text, not a guess at the missing characters."""
    if isinstance(value, str):
        if "\ufffd" in value:
            return "replacement_character"
        if re.search(r"(?<!\S)\?{3,}(?!\S)", value):
            return "literal_question_marks"
    return None


def plan_title(value, label, *, creating=True):
    """Validate a title, refusing unreadable markers when creating new work."""
    title = text(value, label, optional=not creating)
    # A selected parent is referenced by ID, never renamed as part of a plan.
    if creating and title_marker(title):
        reject(Message("err.unreadableTitle", field=label))
    return title


def issue_summary(record):
    """Public issue view, plus a marker when the stored title is unreadable."""
    summary = {k: record[k] for k in ISSUE_FIELDS if k in record}
    if marker := title_marker(record.get("title")):
        summary["titleWarning"] = marker
    return summary


def worker_config(name, mode, link, binary=None):
    """Desk worker adapter config for one member. Paths, command and env never come from the browser."""
    args = ["-E", "-s", str(WORKER), mode]
    if mode == "agent":
        args.extend([link["target"], link["terminal"], link["kind"], link["session"]])
    if mode == "managed":
        args.append(link["target"])
    config = {
        "name": name,
        "role": "engineer",
        "adapterType": "process",
        "adapterConfig": {
            "command": sys.executable,
            "args": args,
            "cwd": str(WORKER.parent),
            "timeoutSec": 1900,
        },
        "runtimeConfig": {
            "heartbeat": {"enabled": False, "wakeOnDemand": mode in ("agent", "managed"), "maxConcurrentRuns": 1}
        },
        "metadata": {"herdrDesk": link},
    }
    if mode in ("agent", "managed"):
        config["adapterConfig"]["env"] = {"HERDR_DESK_EXE": binary}
    return config


def _require_live_target(session, target, expected_terminal, expected_kind):
    """Re-check one selected target against live Herdr discovery; returns the binding row."""
    try:
        binary = herdr_binary()
        # Match the spelling Herdr enumerated, including on case-insensitive Windows.
        running = {s["name"] for s in live_sessions() if s["running"]}
        candidates = live_targets(session) if session in running else []
        matches = [row for row in candidates if row["target"] == target]
    except RuntimeError as exc:
        reject(error_detail(exc), 503)
    if len(matches) != 1 or (matches[0]["terminal"], matches[0]["kind"]) != (
        expected_terminal,
        expected_kind,
    ):
        reject(Message("err.staleTarget"), 409)
    return matches[0], binary


def enroll(api, company, payload):
    """Register one member with a manual or Herdr-linked binding, re-checking the target."""
    fields(payload, ("companyId", "name", "mode", "target", "terminal", "kind", "session", "profileId"))
    name = text(payload.get("name"), Message("field.name"), 80)
    mode = payload.get("mode")
    target = text(payload.get("target", ""), Message("field.target"), 120, True)
    if mode not in ("agent", "manual", "managed") or (mode == "agent") != bool(target):
        reject(Message("err.handoff"))
    if mode == "managed":
        if set(payload) - {"companyId", "name", "mode", "profileId"}:
            reject(Message("err.fields"))
        target = payload.get("profileId")
        try:
            managed_profile(target)
        except (RuntimeError, ValueError, OSError):
            reject(Message("err.managedProfile"), 409)
    elif "profileId" in payload:
        reject(Message("err.fields"))
    link = {"mode": mode, "target": target}
    session = payload.get("session")
    if mode == "agent":
        if not safe_session(session):
            reject(Message("err.sessionName"))
        link["session"] = session
    elif session is not None:
        reject(Message("err.fields"))
    expected_kind = text(payload.get("kind", ""), Message("field.kind"), 100, True)
    expected_terminal = text(payload.get("terminal", ""), Message("field.terminal"), 200, True)
    if (mode == "agent" and not expected_kind) or (mode == "manual" and (expected_kind or expected_terminal)):
        reject(Message("err.reselect"))
    rows = roster(api, company)
    for row in rows:
        if row.get("status") == "terminated":
            continue
        if row.get("name", "").strip().casefold() == name.casefold():
            if connection(row) == link:
                saved = row["metadata"]["herdrDesk"]
                if mode == "agent" and (saved.get("terminal"), saved.get("kind")) != (
                    expected_terminal,
                    expected_kind,
                ):
                    reject(
                        Message("err.oldBinding"),
                        409,
                    )
                return {"agent": agent_summary(row), "existing": True}
            reject(Message("err.duplicateName"), 409)
        other = connection(row) or {}
        if (
            mode == "agent"
            and other.get("mode") == "agent"
            and other.get("target") == target
            and (not other.get("session") or other["session"] == session)
        ):
            reject(Message("err.duplicateTarget"), 409)
    binary = None
    if mode == "agent":
        binding, binary = _require_live_target(session, target, expected_terminal, expected_kind)
        link.update(terminal=binding["terminal"], kind=binding["kind"])
    if mode == "managed":
        try:
            binary = herdr_binary()
        except RuntimeError as exc:
            reject(error_detail(exc), 503)
    # Paths, command, environment and adapter type are NOT browser inputs.
    config = worker_config(name, mode, link, binary)
    # Preserve the company's hiring/approval policy. Never auto-approve a hire.
    result = api(company_path(company) + "/agent-hires", "POST", data=config)
    if (
        not isinstance(result, dict)
        or not isinstance(result.get("agent"), dict)
        or not result["agent"].get("id")
    ):
        reject(Message("err.hire"), 502)
    return {
        "agent": agent_summary(result["agent"]),
        "existing": False,
        "needsApproval": bool(result.get("approval")),
    }


def migrate_legacy(api, company, payload, legacy_map=None):
    """Turn one legacy ``HERDR_AGENT_MAP`` member into an explicitly linked desk worker.

    Only called after the operator previewed the legacy row and confirmed: the
    member's adapter becomes the desk worker and ``herdrDesk`` gets an explicit
    ``{mode, target, session, terminal, kind}`` link. The ``.env`` map itself is
    never edited, so other legacy members keep their read-only mapping.
    """
    fields(payload, ("companyId", "agentId", "session", "target", "terminal", "kind"))
    agent_id = text(payload.get("agentId"), Message("field.agent"), 100)
    target = text(payload.get("target"), Message("field.target"), 120)
    session = payload.get("session")
    if not safe_session(session):
        reject(Message("err.sessionName"))
    expected_kind = text(payload.get("kind", ""), Message("field.kind"), 100)
    expected_terminal = text(payload.get("terminal", ""), Message("field.terminal"), 200, True)
    if not expected_kind:
        reject(Message("err.reselect"))
    rows = roster(api, company)
    row = next((r for r in rows if r.get("id") == agent_id), None)
    if not row or row.get("status") == "terminated":
        reject(Message("err.agent"), 404)
    if connection(row):
        reject(Message("err.alreadyLinked"), 409)
    mapping = legacy_map or {}
    keys = [
        agent_discovery.normalize_key(row.get("id", "")),
        *sorted(agent_discovery.name_candidates(row.get("name")), key=len, reverse=True),
    ]
    legacy_target = next((mapping[key] for key in keys if key in mapping), None)
    if not legacy_target:
        reject(Message("err.notLegacy"), 409)
    if legacy_target != target:
        reject(Message("err.legacyChanged"), 409)
    binding, binary = _require_live_target(session, target, expected_terminal, expected_kind)
    link = {
        "mode": "agent",
        "target": target,
        "session": session,
        "terminal": binding["terminal"],
        "kind": binding["kind"],
    }
    config = worker_config(row["name"], "agent", link, binary)
    # Keep unrelated metadata keys; only the explicit link and worker config change.
    metadata = dict(row.get("metadata") or {})
    metadata["herdrDesk"] = link
    patch = {
        "adapterType": config["adapterType"],
        "adapterConfig": config["adapterConfig"],
        "runtimeConfig": config["runtimeConfig"],
        "metadata": metadata,
    }
    updated = api("/api/agents/" + quote(agent_id, safe=""), "PATCH", data=patch)
    if not isinstance(updated, dict) or updated.get("id") != agent_id:
        reject(Message("err.migrate"), 502)
    return {"agent": agent_summary(updated), "migrated": True, "previousLegacyTarget": legacy_target}


def get_issue(api, company, issue_id):
    """Fetch one issue and prove it belongs to this company."""
    path = "/api/issues/" + quote(text(issue_id, Message("field.issue"), 100), safe="")
    issue = api(path)
    if not isinstance(issue, dict) or issue.get("companyId") != company or issue.get("id") != issue_id:
        reject(Message("err.otherCompany"), 404)
    return issue


def save_plan(api, company, payload):
    """Create the parent issue and its assigned subtasks in backlog without waking anyone."""
    fields(payload, ("companyId", "requestId", "parentId", "title", "projectId", "steps",
                     "managerAgentId", "managerBrief"))
    to_manager = "managerAgentId" in payload or "managerBrief" in payload
    manager_id = text(payload.get("managerAgentId"), Message("work.owner"), 100) if to_manager else ""
    manager_brief = text(payload.get("managerBrief"), Message("plan.managerBrief"), 3000) if to_manager else ""
    try:
        key = "herdr-desk:" + str(uuid.UUID(str(payload.get("requestId"))))
    except ValueError:
        reject(Message("err.planId"))
    parent_id = text(payload.get("parentId", ""), Message("field.parent"), 100, True)
    project_id = text(payload.get("projectId", ""), Message("field.project"), 100, True)
    title = plan_title(payload.get("title", ""), Message("field.parentTitle"), creating=not parent_id)
    if to_manager and (parent_id or payload.get("steps") != []):
        reject(Message("err.managerPlanShape"), 409)
    if not parent_id:
        # Every new plan must belong to a project of this company.
        if not project_id:
            reject(Message("err.projectRequired"), 409)
        rows = api(company_path(company) + "/projects")
        selected = next((row for row in rows if isinstance(row, dict) and row.get("id") == project_id
                         and row.get("companyId", company) == company), None) if isinstance(rows, list) else None
        if not selected:
            reject(Message("err.projectMissing"), 409)
        if to_manager and selected.get("leadAgentId") != manager_id:
            reject(Message("err.managerChanged"), 409)
    elif project_id:
        rows = api(company_path(company) + "/projects")
        if not isinstance(rows, list) or not any(
            isinstance(row, dict) and row.get("id") == project_id for row in rows
        ):
            reject(Message("err.projectMissing"), 409)
    steps = payload.get("steps")
    if not isinstance(steps, list) or not (0 if to_manager else 1) <= len(steps) <= 20:
        reject(Message("err.stepCount"))
    members = {a["id"] for a in roster(api, company) if eligible(a)}
    if to_manager and manager_id not in members:
        reject(Message("err.managerChanged"), 409)
    children = []
    for n, step in enumerate(steps, 1):
        fields(step, ("title", "description", "assigneeAgentId"))
        assignee = text(step.get("assigneeAgentId"), Message("work.owner"), 100)
        if assignee not in members:
            reject(Message("err.assignee"), 409)
        children.append(
            {
                "title": plan_title(step.get("title"), Message("step.number", n=n)),
                "assigneeAgentId": assignee,
                "description": text(step.get("description", ""), Message("step.description"), 3000, True),
            }
        )
    # Validate every row BEFORE the first write. Backlog deliberately does not wake agents.
    route = company_path(company) + "/issues"

    def create(suffix, data):
        """Create one idempotent issue and verify the stored fields match."""
        row = api(
            route,
            "POST",
            data={**data, "status": "backlog", "idempotencyKey": key + ":" + suffix, "allowDuplicate": True},
        )
        if not isinstance(row, dict) or not row.get("id") or row.get("companyId") != company:
            reject(Message("err.createIssue"), 502)
        if any(
            field in data and data[field] is not None and row.get(field) != data[field]
            for field in ("title", "parentId", "assigneeAgentId", "projectId")
        ) or ("description" in data and (row.get("description") or "") != data["description"]):
            reject(Message("err.replay"), 409)
        return row

    if parent_id:
        parent = get_issue(api, company, parent_id)
        if project_id and parent.get("projectId") and project_id != parent.get("projectId"):
            reject(Message("err.projectMismatch"), 409)
        target_project = parent.get("projectId") or ""
        if not target_project:
            reject(Message("err.projectRequired"), 409)
    else:
        parent_data = {"title": title, "projectId": project_id}
        if to_manager:
            parent_data.update(assigneeAgentId=manager_id, description=manager_brief)
        parent = create("parent", parent_data)
        target_project = project_id
    if parent.get("status") in ("done", "cancelled"):
        reject(Message("err.closed"), 409)
    created = []
    for index, child in enumerate(children):
        data = {
            **child,
            "parentId": parent["id"],
            "projectId": target_project or parent.get("projectId"),
            "visibility": parent.get("visibility") or "open",
        }
        try:
            created.append(issue_summary(create(str(index), data)))
        except PaperclipError as exc:
            raise PaperclipError(
                Message(
                    "err.partial",
                    id=parent.get("identifier") or parent["id"],
                    count=len(created),
                    total=len(children),
                    reason=error_detail(exc),
                ),
                exc.status,
            ) from exc
    return {"parent": issue_summary(parent), "children": created}


def require_ready_target(member):
    """A release must not queue work to an agent that is still onboarding."""
    link = (member.get("metadata") or {}).get("herdrDesk") or {}
    target = link.get("target", "")
    if not link:
        if native_adapter(member) and member.get("lifecycleState") == "ready":
            return
        reject(Message("err.notReady"), 409)
    if link.get("mode") == "managed":
        try:
            managed_profile(target)
            herdr_binary()
        except (RuntimeError, ValueError, OSError):
            reject(Message("err.managedProfile"), 409)
        return
    try:
        info = bound_agent(target, link.get("terminal", ""), link.get("kind", ""), link.get("session"))
    except (RuntimeError, ValueError):
        reject(Message("err.targetUnavailable", target=target), 409)
    if not prompt_ready(info):
        # Onboarding, a sign-in screen or a busy turn would block the ticket later.
        reject(Message("err.targetNotReady", target=target, state=str(info.get("agent_status") or "unknown")), 409)


def advance(api, company, payload):
    """Queue a released issue, or park a manual one in review, after re-checking ownership."""
    fields(payload, ("companyId", "issueId", "assigneeAgentId", "action"))
    issue = get_issue(api, company, payload.get("issueId"))
    member = next(
        (
            a
            for a in roster(api, company)
            if a["id"] == issue.get("assigneeAgentId")
            and a["id"] == payload.get("assigneeAgentId")
            and eligible(a)
        ),
        None,
    )
    if not member:
        reject(Message("err.ownerChanged"), 409)
    manual = (connection(member) or {}).get("mode") == "manual"
    if payload.get("action") == "release" and issue["status"] == "backlog":
        status = "in_progress" if manual else "todo"
    elif payload.get("action") == "review" and manual and issue["status"] == "in_progress":
        status = "in_review"
    else:
        reject(Message("err.transition"), 409)
    if status == "todo":
        require_ready_target(member)
    path = "/api/issues/" + quote(issue["id"], safe="")
    if status == "in_review":
        result = request_human_review(api, path, f"{issue['id']}:{issue['statusVersion']}")
    else:
        patch = {"status": status}
        if status == "todo":
            patch["expectedStatusVersion"] = issue["statusVersion"]
        result = api(path, "PATCH", data=patch)
    if not isinstance(result, dict) or result.get("id") != issue["id"] or result.get("status") != status:
        reject(Message("err.update"), 409)
    return {"issue": issue_summary(result)}


def _company_rows(api, company, path):
    rows = api(company_path(company) + path)
    if not isinstance(rows, list) or not all(
        isinstance(row, dict) and row.get("companyId", company) == company for row in rows
    ):
        reject(Message("management.badResponse"), 502)
    return rows


def _agent_route(agent_id):
    return "/api/agents/" + quote(agent_id, safe="")


def _verify_change(result, company, resource_id, expected=None):
    if (not isinstance(result, dict) or result.get("id") != resource_id
        or result.get("companyId") != company
        or any(result.get(k) != v for k, v in (expected or {}).items())):
        reject(Message("management.badResponse"), 502)
    return result


def _runtime_edit(agent, members, payload):
    """Build a narrowly scoped runtime edit using only server-known Herdr selections."""
    if not _desk_runtime_editable(agent):
        reject(Message("management.runtimeReadOnly"), 409)
    if agent.get("status") not in ("idle", "paused"):
        reject(Message("management.runtimeBusy"), 409)
    mode = payload.get("mode")
    supplied = set(payload) & {"target", "terminal", "kind", "session", "profileId"}
    binary = None
    prior_link = agent["metadata"]["herdrDesk"]
    if mode == "manual" and not supplied:
        link = {"mode": mode, "target": ""}
    elif mode == "managed" and supplied == {"profileId"}:
        target = text(payload.get("profileId"), Message("field.target"), 120)
        try:
            managed_profile(target)
            binary = herdr_binary()
        except (RuntimeError, ValueError, OSError):
            reject(Message("err.managedProfile"), 409)
        link = {"mode": mode, "target": target}
    elif mode == "agent" and supplied == {"target", "terminal", "kind", "session"}:
        session = payload.get("session")
        if not safe_session(session):
            reject(Message("err.sessionName"))
        target = text(payload.get("target"), Message("field.target"), 120)
        kind = text(payload.get("kind"), Message("field.kind"), 100)
        terminal = text(payload.get("terminal"), Message("field.terminal"), 200, True)
        for other in members.values():
            other_link = connection(other) or {}
            if (other["id"] != agent["id"] and other.get("status") != "terminated"
                and other_link.get("mode") == "agent" and other_link.get("target") == target
                and (not other_link.get("session") or other_link["session"] == session)):
                reject(Message("err.duplicateTarget"), 409)
        binding, binary = _require_live_target(session, target, terminal, kind)
        link = {"mode": mode, "target": target, "session": session,
                "terminal": binding["terminal"], "kind": binding["kind"]}
    else:
        reject(Message("err.handoff"))
    # Keep non-desk settings. Paperclip merges adapter config and restores redacted
    # secret values from its own latest record; never accept config from the browser.
    if link == prior_link:
        return {}, None
    generated = worker_config(agent["name"], mode, link, binary)
    old_adapter = agent["adapterConfig"]
    adapter = {key: generated["adapterConfig"][key] for key in ("command", "args", "cwd")}
    if binary is not None:
        adapter["env"] = {**old_adapter.get("env", {}), "HERDR_DESK_EXE": binary}
    runtime = {**agent["runtimeConfig"]}
    runtime["heartbeat"] = {
        **runtime.get("heartbeat", {}),
        **generated["runtimeConfig"]["heartbeat"],
    }
    return {
        "adapterConfig": adapter,
        "runtimeConfig": runtime,
        "metadata": {**agent["metadata"], "herdrDesk": link},
    }, link


def manage_team(api, company, payload):
    """Serialize desk mutations; upstream Paperclip remains the canonical store."""
    with _EDIT_LOCK:
        return _manage_team(api, company, payload)


def _manage_team(api, company, payload):
    """Board lifecycle/configuration operations; never send executable adapter config."""
    op = payload.get("action")
    if op == "projectLead":
        fields(payload, ("companyId", "action", "projectId", "leadAgentId", "expectedLeadAgentId"))
        project_id = text(payload.get("projectId"), Message("field.project"), 100)
        path = "/api/projects/" + quote(project_id, safe="")
        project = _verify_change(api(path), company, project_id)
        if project.get("leadAgentId") != payload.get("expectedLeadAgentId"):
            reject(Message("management.changed"), 409)
        lead = text(payload.get("leadAgentId"), Message("work.owner"), 100)
        if not any(row["id"] == lead and eligible(row) for row in roster(api, company)):
            reject(Message("err.assignee"), 409)
        current = _verify_change(api(path, "PATCH", data={"leadAgentId": lead}), company, project_id, {"leadAgentId": lead})
        return {"project": {k: current.get(k) for k in ("id", "name", "leadAgentId")}}

    base = ("companyId", "action", "agentId", "expectedStatus")
    profile_fields = ("title", "reportsTo", "expectedTitle", "expectedReportsTo")
    expanded_fields = ("name", "role", "expectedName", "expectedRole", "expectedRevision",
                       "mode", "target", "terminal", "kind", "session", "profileId")
    fields(payload, base + (profile_fields + expanded_fields if op == "edit" else ()))
    agent_id = text(payload.get("agentId"), Message("field.agent"), 100)
    members = {a["id"]: a for a in roster(api, company)}
    agent = members.get(agent_id)
    if not agent:
        reject(Message("err.agent"), 404)
    state = agent.get("status")
    if state != payload.get("expectedStatus"):
        reject(Message("management.changed"), 409)
    path = _agent_route(agent_id)
    if op == "edit":
        if agent.get("title") != payload.get("expectedTitle") or agent.get("reportsTo") != payload.get("expectedReportsTo"):
            reject(Message("management.changed"), 409)
        title = text(payload.get("title", ""), Message("management.agentTitle"), 120, True) or None
        reports_to = text(payload.get("reportsTo") or "", Message("management.reportsTo"), 100, True) or None
        if reports_to != agent.get("reportsTo") and reports_to:
            parent_id = reports_to
            visited = {agent_id}
            while parent_id:
                parent = members.get(parent_id)
                if parent_id in visited or not parent or parent.get("status") == "terminated":
                    reject(Message("management.invalidManager"), 409)
                visited.add(parent_id)
                parent_id = parent.get("reportsTo")
        expanded = set(payload).intersection(expanded_fields)
        if expanded:
            revision = payload.get("expectedRevision")
            if (not isinstance(revision, str) or len(revision) != 64 or not revision.isascii()
                or not hmac.compare_digest(revision, _edit_revision(agent))):
                reject(Message("management.changed"), 409)
        change = {"title": title, "reportsTo": reports_to}
        if "name" in payload:
            if agent.get("name") != payload.get("expectedName"):
                reject(Message("management.changed"), 409)
            name = text(payload["name"], Message("field.name"), 80)
            if name != agent.get("name") and any(
                other["id"] != agent_id and other.get("status") != "terminated"
                and (other.get("name") or "").strip().casefold() == name.casefold()
                for other in members.values()
            ):
                reject(Message("err.duplicateName"), 409)
            if name != agent.get("name"):
                change["name"] = name
        if "role" in payload:
            if agent.get("role") != payload.get("expectedRole"):
                reject(Message("management.changed"), 409)
            role = text(payload["role"], Message("management.agentRole"), 32)
            if role != agent.get("role"):
                if role not in AGENT_EDIT_ROLES or agent.get("role") == "ceo":
                    reject(Message("management.agentProtected"), 409)
                change["role"] = role
        check = dict(change)
        selected = expanded & {"mode", "target", "terminal", "kind", "session", "profileId"}
        link = None
        if selected:
            change_runtime, link = _runtime_edit(agent, members, payload)
            if change_runtime:
                runs = _company_rows(api, company, "/heartbeat-runs?" + urlencode(
                    {"agentId": agent_id, "summary": "true", "limit": 100}))
                if any(row.get("agentId") != agent_id or not isinstance(row.get("status"), str) for row in runs):
                    reject(Message("management.badResponse"), 502)
                if any(row["status"] in ("queued", "running") for row in runs):
                    reject(Message("management.runtimeBusy"), 409)
            change.update(change_runtime)
        # A no-op may still be presented as a successful save.
        if all(agent.get(key) == value for key, value in change.items()):
            current = agent
        else:
            current = _verify_change(api(path, "PATCH", data=change), company, agent_id, check)
        if link is not None and ((current.get("metadata") or {}).get("herdrDesk") != link
                                 or not _desk_runtime_editable(current)):
            reject(Message("management.badResponse"), 502)
    elif op in ("pause", "resume"):
        if (op == "pause" and state not in ("active", "idle", "error")) or (op == "resume" and state != "paused"):
            reject(Message("management.changed"), 409)
        current = _verify_change(api(path + "/" + op, "POST"), company, agent_id)
        if (op == "pause" and current.get("status") != "paused") or (op == "resume" and current.get("status") not in ASSIGNABLE):
            reject(Message("management.badResponse"), 502)
    elif op == "delete":
        if state not in ("paused", "terminated") or agent.get("role") == "ceo":
            reject(Message("management.agentProtected"), 409)
        if any(a.get("reportsTo") == agent_id for a in members.values()):
            reject(Message("management.agentInUse"), 409)
        if any(p.get("leadAgentId") == agent_id for p in _company_rows(api, company, "/projects")):
            reject(Message("management.agentInUse"), 409)
        if _company_rows(api, company, "/issues?" + urlencode({"assigneeAgentId": agent_id, "limit": 1})):
            reject(Message("management.agentInUse"), 409)
        result = api(path, "DELETE")
        if not isinstance(result, dict) or result.get("ok") is not True:
            reject(Message("management.badResponse"), 502)
        return {"deleted": True, "agentId": agent_id}
    else:
        reject(Message("management.unsupported"))
    return {"agent": agent_summary(current)}


def manage_work(api, company, payload):
    """Change backlog ownership, cancel unfinished backlog, or delete a terminal leaf."""
    op = payload.get("action")
    base = ("companyId", "action", "issueId", "projectId", "expectedStatus")
    fields(payload, base + (("assigneeAgentId", "expectedAssigneeAgentId") if op == "assign" else ()))
    issue_id = text(payload.get("issueId"), Message("field.issue"), 100)
    issue = get_issue(api, company, issue_id)
    state = issue.get("status")
    if issue.get("projectId") != payload.get("projectId") or state != payload.get("expectedStatus"):
        reject(Message("management.changed"), 409)
    if issue.get("checkoutRunId") or issue.get("executionRunId"):
        reject(Message("management.activeTask"), 409)
    path = "/api/issues/" + quote(issue_id, safe="")
    if op == "assign" and state == "backlog":
        if issue.get("assigneeAgentId") != payload.get("expectedAssigneeAgentId"):
            reject(Message("management.changed"), 409)
        assignee = text(payload.get("assigneeAgentId"), Message("work.owner"), 100)
        if not any(a["id"] == assignee and eligible(a) for a in roster(api, company)):
            reject(Message("err.assignee"), 409)
        update = {"assigneeAgentId": assignee}
    elif op == "cancel" and state in ("backlog", "todo"):
        update = {"status": "cancelled"}
    elif op == "delete" and state in ("done", "cancelled"):
        if _company_rows(api, company, "/issues?" + urlencode({"parentId": issue_id, "limit": 1})):
            reject(Message("management.hasChildren"), 409)
        _verify_change(api(path, "DELETE"), company, issue_id)
        return {"deleted": True, "issueId": issue_id}
    else:
        reject(Message("management.activeTask"), 409)
    current = _verify_change(
        api(path, "PATCH", data=update), company, issue_id,
        {"projectId": issue.get("projectId"), **update},
    )
    return {"issue": issue_summary(current)}
