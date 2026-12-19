"""Read-only Herdr discovery helpers: classify, reconcile and preview legacy maps.

This module is pure data logic (no dashboard configuration, no subprocess calls) so
the discovery rules can be unit-tested without a live Herdr server or Paperclip board.
It never writes state and never sends prompts.
"""

import re

READINESS = ("ready", "onboarding", "blocked", "busy", "unknown")
STALL_CAUSES = ("blocked", "onboarding", "target_missing", "unknown_kind", "marker_missing", "unknown")

# Known Herdr agent kinds mapped to the Paperclip adapter family used by the desk.
# Unknown kinds still enrol through the generic `process` adapter (manual-safe).
_KIND_ADAPTERS = {
    "agy": "process",
    "antigravity": "process",
    "codex": "process",
    "claude": "process",
    "claude-code": "process",
    "freebuff": "process",
    "gemini": "process",
    "opencode": "process",
    "qwen": "process",
    "aider": "process",
    "goose": "process",
    "amp": "process",
    "cursor-agent": "process",
    "copilot": "process",
    "hermes": "hermes_local",
}


def normalize_key(value):
    """Lowercase a name/id and collapse every non-alphanumeric run into one dash."""
    return re.sub(r"[^a-z0-9]+", "-", (value or "").strip().lower()).strip("-")


def name_candidates(name):
    """Name forms to compare, ignoring a trailing role word (Worker, Coder, ...)."""
    if not name:
        return set()
    normalized = normalize_key(name)
    root = re.sub(r"-(worker|coder|agent|bot)$", "", normalized)
    return {value for value in (normalized, root) if value}


def adapter_for_kind(kind):
    """Return ``{adapterType, adapterKnown}`` for one detected Herdr agent kind."""
    key = (kind or "").strip().lower()
    if key.startswith("hermes"):
        return {"adapterType": "hermes_local", "adapterKnown": True}
    if key in _KIND_ADAPTERS:
        return {"adapterType": _KIND_ADAPTERS[key], "adapterKnown": True}
    return {"adapterType": "process", "adapterKnown": False}


def readiness(target):
    """Classify one detected target from Herdr's status and ``interactive_ready`` flag.

    Mirrors ``herdr_worker.prompt_ready``: a missing flag (older Herdr servers) is
    deliverable; only an explicit ``false`` means the agent is still onboarding or
    showing a sign-in / permission screen.
    """
    status = str((target or {}).get("status") or "unknown").strip().lower()
    if status == "blocked":
        return "blocked"
    if status in ("idle", "done"):
        return "onboarding" if (target or {}).get("interactive_ready") is False else "ready"
    if status in ("running", "busy", "working"):
        return "busy"
    return "unknown"


def fingerprint(target):
    """Adapter/CLI fingerprint for one detected target.

    ``detection`` is ``native`` when the desk recognises the kind (and therefore
    expects Herdr to have a detection rule for it) and ``fallback`` when Herdr
    can only rely on its idle fallback, which is what produces
    ``agent_prompt_stalled``. ``markerFallback`` is always true: the desk worker
    appends the completion-marker instruction to every prompt it sends.
    """
    kind = str((target or {}).get("kind") or "").strip().lower()
    adapter = adapter_for_kind(kind)
    return {
        "kind": kind,
        "adapterType": adapter["adapterType"],
        "adapterKnown": adapter["adapterKnown"],
        "detection": "native" if adapter["adapterKnown"] else "fallback",
        "markerFallback": True,
    }


def stalled_cause(target=None, binding_state=None, marker_seen=None):
    """Explain the likely cause of a Herdr ``agent_prompt_stalled`` outcome.

    Precedence follows what an operator can act on first: a broken binding, then
    a blocked or onboarding pane, then an unknown kind (no Herdr detection rule),
    then a missing completion marker.
    """
    if binding_state in ("missing", "session_stopped", "session_unknown", "ambiguous"):
        return "target_missing"
    if isinstance(target, dict):
        state = target.get("readiness") or readiness(target)
        if state == "blocked":
            return "blocked"
        if state == "onboarding":
            return "onboarding"
        if not adapter_for_kind(target.get("kind"))["adapterKnown"]:
            return "unknown_kind"
    if marker_seen is False:
        return "marker_missing"
    return "unknown"


def identity(session, target):
    """Stable identity for one detected target: session plus terminal when present."""
    terminal = target.get("terminal") or ""
    return f"{session}:{terminal or target.get('target', '')}"


def enrich_targets(targets):
    """Return discovered targets with ``session``, ``identity``, readiness and adapter hint."""
    rows = []
    for raw in targets or []:
        if not isinstance(raw, dict) or not raw.get("session") or not raw.get("target"):
            continue
        row = dict(raw)
        row["identity"] = identity(raw["session"], raw)
        row["readiness"] = readiness(raw)
        print_hint = fingerprint(raw)
        row["adapterType"] = print_hint["adapterType"]
        row["adapterKnown"] = print_hint["adapterKnown"]
        row["detection"] = print_hint["detection"]
        row["markerFallback"] = print_hint["markerFallback"]
        rows.append(row)
    return rows


def legacy_preview(members, live, legacy_map):
    """Preview ``HERDR_AGENT_MAP`` entries against live targets without changing anything."""
    rows = []
    for key, mapped in sorted((legacy_map or {}).items()):
        member = None
        for record in members or []:
            if not isinstance(record, dict):
                continue
            if normalize_key(record.get("id", "")) == key or key in name_candidates(record.get("name")):
                member = record
                break
        matches = [
            row for row in live if mapped in (row.get("target"), row.get("pane_id"), row.get("terminal"))
        ]
        match = matches[0] if len(matches) == 1 else None
        if member is None:
            state = "no_member"
        elif not matches:
            state = "missing"
        elif match is None:
            state = "ambiguous"
        elif match["readiness"] == "ready":
            state = "ready"
        else:
            state = "matched"
        rows.append(
            {
                "key": key,
                "memberId": member.get("id") if member else None,
                "memberName": member.get("name") if member else None,
                "mappedTarget": mapped,
                "session": match.get("session") if match else None,
                "target": match.get("target") if match else None,
                "terminal": match.get("terminal") if match else None,
                "kind": match.get("kind") if match else None,
                "identity": match.get("identity") if match else None,
                "readiness": match.get("readiness") if match else None,
                "state": state,
            }
        )
    return rows


def _binding_state(member, running, by_session_target, live):
    """Resolve one saved linked binding against the live discovery snapshot."""
    link = member.get("connection") or {}
    session = link.get("session") or ""
    target = link.get("target") or ""
    if session:
        if session not in running:
            return "session_unknown", None
        if not running[session]:
            return "session_stopped", None
        match = by_session_target.get((session, target))
        return ("ok", match) if match else ("missing", None)
    # Legacy unscoped binding: search every live target, refuse ambiguous matches.
    matches = [row for row in live if row.get("target") == target]
    if len(matches) == 1:
        return "ok", matches[0]
    return ("ambiguous" if matches else "missing"), None


def overview(members, sessions, targets, legacy_map=None):
    """Reconcile the Paperclip roster with live Herdr discovery.

    Returns plain data only: enriched ``targets``, per-member ``bindings``,
    ``unbound`` detected targets, ``legacy`` preview rows and summary ``counts``.
    """
    live = enrich_targets(targets)
    running = {
        row.get("name"): bool(row.get("running"))
        for row in (sessions or [])
        if isinstance(row, dict) and row.get("name")
    }
    by_session_target = {(row["session"], row["target"]): row for row in live}
    bindings = []
    bound_ids = set()
    manual = 0
    for member in members or []:
        if not isinstance(member, dict):
            continue
        link = member.get("connection")
        mode = (link or {}).get("mode")
        if mode == "manual":
            manual += 1
            continue
        if mode != "agent":
            continue
        state, match = _binding_state(member, running, by_session_target, live)
        if match:
            bound_ids.add(match["identity"])
        bindings.append(
            {
                "agentId": member.get("id"),
                "agentName": member.get("name"),
                "session": (link or {}).get("session") or "",
                "target": (link or {}).get("target") or "",
                "state": state,
                "readiness": match["readiness"] if match else None,
                "identity": match["identity"] if match else None,
            }
        )
    unbound = [row for row in live if row["identity"] not in bound_ids]
    legacy = legacy_preview(members, live, legacy_map)
    counts = {
        "sessions": len(running),
        "runningSessions": sum(1 for value in running.values() if value),
        "targets": len(live),
        "readyTargets": sum(1 for row in live if row["readiness"] == "ready"),
        "linked": len(bindings),
        "boundOk": sum(1 for row in bindings if row["state"] == "ok"),
        "broken": sum(1 for row in bindings if row["state"] != "ok"),
        "unbound": len(unbound),
        "manual": manual,
        "legacy": len(legacy),
        "legacyMatched": sum(1 for row in legacy if row["state"] in ("ready", "matched")),
    }
    return {"targets": live, "bindings": bindings, "unbound": unbound, "legacy": legacy, "counts": counts}
