#!/usr/bin/env python3
"""
Backend server for Paperclip+Herdr unified dashboard.
Company roster, Herdr handoffs, task decomposition, and human review.
"""

import argparse
import gzip
import hashlib
import json
import math
import os
import re
import secrets
import subprocess
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, Optional
from urllib.parse import parse_qs, quote, urlencode, urlparse

from desk_text import Message, error_detail, preferred_language
from paperclip_client import PaperclipError, PaperclipConnectionError, is_loopback, request_json
from herdr_worker import bound_agent, cli_text, herdr_binary, live_sessions, prompt_ready, safe_session, safe_target
import agent_discovery
import project_scan
import settings_store
import storage_manager
from service_center import HerdrConsole
import team_desk as desk

ENV_FILE = os.fspath(settings_store.ENV_PATH)


def load_env_file(path: str) -> None:
    """Load KEY=VALUE pairs from a .env file.

    The .env file always wins over existing environment variables so that
    the dashboard configuration is deterministic regardless of shell state.
    Reads with utf-8-sig so the BOM written by PowerShell's Set-Content -Encoding UTF8
    does not corrupt the first key.
    """
    if not os.path.isfile(path):
        return
    with open(path, "r", encoding="utf-8-sig") as handle:
        for raw in handle:
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            key = key.strip()
            if key:
                os.environ[key] = value.strip().strip('"').strip("'")


# This one-shot control is supplied by the parent process, never by .env.
SUPERVISED_RESTART = os.name == "nt" and os.getenv("CYRUSASHA_DESK_SUPERVISED_RESTART") == "1"
OWNED_WORKSPACE = os.name == "nt" and os.getenv("CYRUSASHA_DESK_OWNED_WORKSPACE") == "1"
OWNED_WORKSPACE_ID = os.getenv("CYRUSASHA_DESK_WORKSPACE_ID", "") if OWNED_WORKSPACE else ""
OWNED_PAPERCLIP_BASE = os.getenv("PAPERCLIP_API_URL", "").strip().rstrip("/") if OWNED_WORKSPACE else ""
_first_workspace_lock = threading.Lock()
# Use only the verified launcher's inherited binary/session for the native console.
# Runtime settings and HTTP bodies cannot replace the command or target.
OWNED_HERDR_CONSOLE = HerdrConsole(os.getenv("HERDR_DESK_EXE"), os.getenv("HERDR_SESSION"),
                                  dict(os.environ)) if OWNED_WORKSPACE else None
# Pin native GUI paths before workspace settings load.
_SERVICE_MANAGER_SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "windows-service-manager.ps1"
_SERVICE_MANAGER_SHELL = Path(os.environ.get("SystemRoot", "")) / "System32/WindowsPowerShell/v1.0/powershell.exe"
load_env_file(ENV_FILE)

# Configuration
PAPERCLIP_URL = (os.getenv("PAPERCLIP_API_URL") or "http://127.0.0.1:3100").strip().rstrip("/")
COMPANY_ID = os.getenv("PAPERCLIP_COMPANY_ID", "").strip()
PAPERCLIP_API_KEY = os.getenv("PAPERCLIP_API_KEY", "").strip()
# Explicit Paperclip -> Herdr mapping for agents whose names differ, e.g.
#   HERDR_AGENT_MAP=856affb4-...=agy-worker,Freebuff-Coder=w2:p1
# Keys may be a Paperclip agent id or agent name; values are Herdr names or pane ids.
HERDR_AGENT_MAP = os.getenv("HERDR_AGENT_MAP", "")
HERDR_CACHE_TTL = float(os.getenv("HERDR_CACHE_TTL", "10"))
DASHBOARD_VERSION = "1.2.0"

# In-memory local checks and scan cancellation tokens (never persisted).
_agent_checks: Dict[str, Dict[str, Any]] = {}
_scan_cancels: Dict[str, threading.Event] = {}
_scan_lock = threading.Lock()

_storage_manager_process = None
_service_manager_process = None
_service_manager_lock = threading.Lock()


def open_service_manager(language):
    # Open the fixed local consent UI; browser requests never install or start a service.
    global _service_manager_process
    with _service_manager_lock:
        if _service_manager_process is not None and _service_manager_process.poll() is None:
            return "already-open"
        if not service_manager_available():
            return "unavailable"
        args = [str(_SERVICE_MANAGER_SHELL), "-NoProfile", "-ExecutionPolicy", "Bypass",
                "-STA", "-File", str(_SERVICE_MANAGER_SCRIPT), "-Language", language]
        selected = Path(ENV_FILE).parent.parent
        if selected.is_absolute() and (selected / ".team-desk-storage.json").is_file():
            args.extend(["-DataRoot", str(selected)])
        # Keep normal Windows user context, never forward service credentials to a GUI.
        env = {k: v for k, v in os.environ.items() if not k.upper().startswith(
            ("PAPERCLIP_", "OPENCLAW_", "CYRUSASHA_DESK_OWNED_", "CYRUSASHA_DESK_SUPERVISED_"))
            and k.upper() != "DATABASE_URL"}
        _service_manager_process = subprocess.Popen(
            args, cwd=str(_SERVICE_MANAGER_SCRIPT.parent.parent), env=env,
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP)
        return "requested"


def service_manager_available():
    return (os.name == "nt" and _SERVICE_MANAGER_SHELL.is_absolute()
            and _SERVICE_MANAGER_SHELL.is_file() and _SERVICE_MANAGER_SCRIPT.is_file())
_storage_manager_lock = threading.Lock()
_STORAGE_MANAGER_SUPPORTED = os.name == "nt"
_STORAGE_MANAGER_FILE = Path(__file__).resolve().with_name("storage_manager.py")


def storage_manager_status():
    """Show the configured path without exposing config or credentials."""
    path = str(Path(ENV_FILE).parent.parent) if Path(ENV_FILE).parent != Path(__file__).resolve().parent else None
    available = _STORAGE_MANAGER_SUPPORTED and _STORAGE_MANAGER_FILE.is_file()
    mismatch = available and not storage_manager.matches_dashboard_root(path or "")
    result = {"available": available and not mismatch, "path": path}
    if mismatch:
        result["reason"] = "different-root"
    return result


def launch_storage_manager(language):
    """Open the native consent UI. No data operation is exposed over HTTP."""
    global _storage_manager_process
    with _storage_manager_lock:
        if _storage_manager_process is not None and _storage_manager_process.poll() is None:
            return
        status = storage_manager_status()
        if not status["available"]:
            raise OSError("Storage manager is unavailable for this dashboard.")
        args = [sys.executable, str(_STORAGE_MANAGER_FILE), "--dashboard-pid", str(os.getpid()), "--lang", language,
                "--expected-root=" + (status["path"] or "")]
        _storage_manager_process = subprocess.Popen(
            args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP,
        )



def pick_local_folder(initial=""):
    """Open one local OS folder chooser and return only the chosen root path.

    The helper never lists the chosen folder or follows links; the normal scan
    rules apply afterwards. When no native dialog is available the UI keeps
    manual path entry as the fallback.
    """
    initial_dir = initial if isinstance(initial, str) and initial and os.path.isdir(initial) else ""
    if os.name == "nt":
        script = (
            "Add-Type -AssemblyName System.Windows.Forms | Out-Null; "
            "$d = New-Object System.Windows.Forms.FolderBrowserDialog; "
            "$d.Description = 'Select project folder'; "
            "$d.ShowNewFolderButton = $false; "
            "if ($env:DESK_PICK_INITIAL) { $d.SelectedPath = $env:DESK_PICK_INITIAL }; "
            "if ($d.ShowDialog() -eq [System.Windows.Forms.DialogResult]::OK) "
            "{ [Console]::Out.Write($d.SelectedPath) }"
        )
        env = {**os.environ, "DESK_PICK_INITIAL": initial_dir}
        try:
            done = subprocess.run(
                ["powershell.exe", "-NoProfile", "-STA", "-Command", script],
                capture_output=True,
                text=True,
                timeout=300,
                env=env,
            )
        except (OSError, subprocess.TimeoutExpired):
            return {"error": "unavailable"}
        if done.returncode != 0:
            return {"error": "unavailable"}
        path = (done.stdout or "").strip().strip('"')
        if not path:
            return {"path": "", "cancelled": True}
        if len(path) > 500 or any(ord(ch) < 32 or ord(ch) == 127 for ch in path) or not os.path.isdir(path):
            return {"error": "invalid"}
        return {"path": path, "cancelled": False}
    return {"error": "unavailable"}


def sync_runtime_from_settings() -> None:
    """Apply saved local desk settings to the running process. Secrets stay protected."""
    global PAPERCLIP_URL, COMPANY_ID, PAPERCLIP_API_KEY
    settings_store.migrate_legacy_secrets()
    current = settings_store.effective()
    secret = settings_store.secret_value("PAPERCLIP_API_KEY")
    if secret:
        os.environ["PAPERCLIP_API_KEY"] = secret
    else:
        os.environ.pop("PAPERCLIP_API_KEY", None)
    PAPERCLIP_URL = (current["paperclip"]["url"] or "http://127.0.0.1:3100").strip().rstrip("/")
    COMPANY_ID = current["paperclip"]["companyId"].strip()
    PAPERCLIP_API_KEY = os.environ.get("PAPERCLIP_API_KEY", "").strip()
    herdr_exe = current["herdr"]["executable"].strip()
    if herdr_exe:
        os.environ["HERDR_DESK_EXE"] = herdr_exe
    else:
        os.environ.pop("HERDR_DESK_EXE", None)
    os.environ["OPENCLAW_API_URL"] = current["openclaw"]["endpoint"].strip()
    os.environ["OPENCLAW_MODEL"] = current["openclaw"]["model"].strip()


sync_runtime_from_settings()


def paperclip_json(path: str, method: str = "GET", timeout: float = 5, *, base_url: Optional[str] = None,
                   data: Optional[dict] = None) -> Any:
    """Call Paperclip's JSON API with the board credentials, or a bare health probe."""
    return request_json(base_url if base_url is not None else PAPERCLIP_URL, path, method, timeout,
                        key=PAPERCLIP_API_KEY if base_url is None else "", data=data)


def paperclip_health_state(base_url: Optional[str] = None, timeout: float = 3) -> str:
    """One public readiness probe, shared by the Windows launcher and the dashboard."""
    try:
        data = paperclip_json("/api/health", timeout=timeout, base_url=base_url)
    except PaperclipConnectionError as exc:
        return exc.state
    if not isinstance(data, dict) or data.get("status") not in ("ok", "starting"):
        raise PaperclipError(Message("err.health"))
    return data["status"]


def check_paperclip_online() -> bool:
    """Service readiness is independent of companies, agents and board credentials."""
    try:
        return paperclip_health_state() == "ok"
    except (PaperclipError, ValueError):
        return False


def can_create_first_workspace() -> bool:
    """Only the verified owned loopback service may be initialized from this shortcut."""
    if not OWNED_PAPERCLIP_BASE or COMPANY_ID or PAPERCLIP_URL != OWNED_PAPERCLIP_BASE:
        return False
    url = urlparse(OWNED_PAPERCLIP_BASE)
    return url.scheme == "http" and url.hostname in ("localhost", "127.0.0.1") and url.path in ("", "/")


def create_first_workspace(data: dict) -> dict:
    if not can_create_first_workspace():
        raise PaperclipError(Message("err.firstWorkspaceUnavailable"), 409)
    raw = data.get("name")
    if (set(data) != {"name", "confirm"} or data.get("confirm") is not True
            or not isinstance(raw, str) or not 1 <= len(raw.strip()) <= 80
            or any(ord(char) < 32 or ord(char) == 127 for char in raw)):
        raise PaperclipError(Message("err.firstWorkspaceName"), 400)
    # Do not reuse a configured key or a mutable settings URL during first setup.
    base = OWNED_PAPERCLIP_BASE
    with _first_workspace_lock:
        companies = paperclip_json("/api/companies", base_url=base)
        if not isinstance(companies, list):
            raise PaperclipError(Message("err.companyList"), 502)
        if companies:
            raise PaperclipError(Message("err.firstWorkspaceExists"), 409)
        created = paperclip_json("/api/companies", method="POST", base_url=base,
                                 data={"name": raw.strip()}, timeout=20)
        if not isinstance(created, dict) or not isinstance(created.get("id"), str):
            raise PaperclipError(Message("err.companyId"), 502)
        return {"created": True}


def resolve_company() -> dict:
    """Return the configured company or the only one; refuse an ambiguous board."""
    if COMPANY_ID:
        # Some collection endpoints return [] even for an unknown company.
        try:
            company = paperclip_json(f"/api/companies/{quote(COMPANY_ID, safe='')}")
        except PaperclipError as exc:
            if exc.status != 404:
                raise
            company = None
        if not isinstance(company, dict) or company.get("id") != COMPANY_ID:
            raise PaperclipError(Message("err.unknownCompany"), 409)
        return company

    companies = paperclip_json("/api/companies")
    if not isinstance(companies, list):
        raise PaperclipError(Message("err.companyList"))
    if not companies:
        extra = {"simple": True} if can_create_first_workspace() else {}
        raise PaperclipError(Message("err.createCompany", url=PAPERCLIP_URL, **extra), 409)
    if len(companies) > 1:
        raise PaperclipError(Message("err.chooseCompany"), 409)
    company = companies[0]
    if not isinstance(company, dict) or not isinstance(company.get("id"), str) or not company["id"]:
        raise PaperclipError(Message("err.companyId"))
    return company


def resolve_company_id() -> str:
    """Return only the resolved company id."""
    return resolve_company()["id"]


def company_collection(collection: str) -> list:
    """List a company-scoped collection such as ``issues`` or ``agents``."""
    company_id = quote(resolve_company_id(), safe="")
    rows = paperclip_json(f"/api/companies/{company_id}/{collection}")
    if not isinstance(rows, list):
        raise PaperclipError(Message("err.list"))
    return rows


def list_agents_from_paperclip() -> Dict[str, Any]:
    """Summarise the company roster for the desk, never returning adapter secrets."""
    company = resolve_company()
    rows = desk.roster(paperclip_json, company["id"])
    summaries = [desk.agent_summary(a) for a in rows]
    mapping = parse_agent_map(HERDR_AGENT_MAP)
    for member in summaries:
        if mapping and mapped_output(member, mapping):
            member['hasOutputMapping'] = True
            if not member.get('connection'):
                member['legacyBridge'] = True
    for member in summaries:
        if member["id"] in _agent_checks:
            member["lastCheck"] = _agent_checks[member["id"]]
    return {"agents": summaries, "paperclip_online": True,
            "company": {"id": company["id"], "name": company.get("name", ""), "issuePrefix": company.get("issuePrefix")}}


# --- Herdr agent mapping -----------------------------------------------------

_herdr_agents_cache: Dict[str, Any] = {"at": 0.0, "agents": None}
_discovery_cache: Dict[str, Any] = {"at": 0.0, "value": None}
_discovery_lock = threading.Lock()


def _utc_now() -> str:
    """Current UTC time in the ISO form used by every desk endpoint."""
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def collect_herdr_discovery() -> Dict[str, Any]:
    """Read-only snapshot of Herdr sessions and every running session's detected agents.

    Bounded to local sessions listed by Herdr; one failing session is reported in
    ``errors`` without hiding the others. Never sends prompts or reads pane output.
    """
    sessions = live_sessions()
    targets: list = []
    errors: list = []
    for row in sessions:
        if not isinstance(row, dict) or not row.get("running") or not safe_session(row.get("name")):
            continue
        name = row["name"]
        try:
            for item in desk.live_targets(name):
                targets.append({**item, "session": name})
        except (RuntimeError, ValueError) as exc:
            errors.append({"session": name, "detail": error_detail(exc)})
    return {"sessions": sessions, "targets": targets, "errors": errors, "discoveredAt": _utc_now()}


def herdr_discovery(use_cache: bool = True):
    """Return ``(snapshot, cached)``. Single-flight: concurrent readers share one Herdr call."""
    if use_cache and _discovery_cache["value"] is not None and time.time() - _discovery_cache["at"] < HERDR_CACHE_TTL:
        return _discovery_cache["value"], True
    with _discovery_lock:
        if (
            use_cache
            and _discovery_cache["value"] is not None
            and time.time() - _discovery_cache["at"] < HERDR_CACHE_TTL
        ):
            return _discovery_cache["value"], True
        value = collect_herdr_discovery()
        _discovery_cache.update(at=time.time(), value=value)
        return value, False


def reset_discovery_cache() -> None:
    """Drop cached discovery and legacy agent lists (settings changed or explicit refresh)."""
    _herdr_agents_cache.update(at=0.0, agents=None)
    _discovery_cache.update(at=0.0, value=None)


def _normalize_agent_key(value: str) -> str:
    """Lowercase a name/id and collapse every non-alphanumeric run into one dash."""
    return re.sub(r"[^a-z0-9]+", "-", (value or "").strip().lower()).strip("-")


def parse_agent_map(raw: str) -> Dict[str, str]:
    """Parse HERDR_AGENT_MAP into {normalized key: Herdr target}.

    Accepts comma, semicolon or newline separated ``key=target`` pairs. Keys are
    Paperclip agent ids or agent names, values are Herdr agent names or pane ids
    such as ``w1:p2`` (the two target forms Herdr itself accepts).
    """
    mapping: Dict[str, str] = {}
    for chunk in re.split(r"[,;\n]+", raw or ""):
        chunk = chunk.strip()
        if not chunk or chunk.startswith("#") or "=" not in chunk:
            continue
        key, _, value = chunk.partition("=")
        key = _normalize_agent_key(key)
        value = value.strip()
        if key and value:
            mapping[key] = value
    return mapping


def list_herdr_agents(use_cache: bool = True) -> list:
    """Return the live Herdr agents as {name, target, pane_id, status} dicts.

    ``target`` is what ``herdr agent read`` accepts: the unique live agent name,
    or the pane id for agents that were launched manually (Herdr leaves those
    unnamed). Raises when the Herdr CLI is missing or the server is unreachable;
    callers decide how to report that.
    """
    now = time.time()
    if (
        use_cache
        and _herdr_agents_cache["agents"] is not None
        and now - _herdr_agents_cache["at"] < HERDR_CACHE_TTL
    ):
        return _herdr_agents_cache["agents"]  # type: ignore[return-value]

    agents = desk.live_targets()
    _herdr_agents_cache.update(at=now, agents=agents)
    return agents


def _name_candidates(name: Optional[str]) -> set:
    """Name forms to compare, ignoring a trailing role word (Worker, Coder, ...)."""
    if not name:
        return set()
    normalized = _normalize_agent_key(name)
    root = re.sub(r"-(worker|coder|agent|bot)$", "", normalized)
    return {value for value in (normalized, root) if value}


def mapped_output(record, mapping):
    """Return the legacy HERDR_AGENT_MAP target for a member, or ``None``."""
    names = _name_candidates(record.get('name'))
    for key in [_normalize_agent_key(record['id']), *sorted(names, key=len, reverse=True)]:
        if key in mapping:
            return mapping[key]
    return None


def output_target(record):
    """Desk members only expose the chosen agent. Legacy maps are for reading, never dispatch."""
    link = desk.connection(record)
    if link:
        if link['mode'] in ('manual', 'managed'):
            raise PaperclipError(Message("err.manualOutput"), 409)
        binding = record['metadata']['herdrDesk']
        bound_agent(link['target'], binding.get('terminal'), binding.get('kind'), link.get('session'))
        return link['target'], link.get('session')
    if mapped := mapped_output(record, parse_agent_map(HERDR_AGENT_MAP)):
        return mapped, None
    if record.get('adapterType') in ('hermes_local', 'hermes_gateway'):
        raise PaperclipError(Message("err.hermesOutput"), 409)
    names = _name_candidates(record.get('name'))
    live = list_herdr_agents()
    matches = {row['target'] for row in live if names & _name_candidates(row.get('name'))
               or record['id'] in (row['target'], row.get('pane_id'))}
    if len(matches) == 1:
        return matches.pop(), None
    raise PaperclipError(Message("err.outputMap"), 409)


# Only these known repository files are served; no generic file-system route.
STATIC_TYPES = {
    "/strings.json": "application/json",
    "/i18n.js": "application/javascript",
    "/theme-init.js": "application/javascript",
    "/desk.js": "application/javascript",
    "/desk.css": "text/css",
    "/service-center.css": "text/css",
    "/service-center.js": "application/javascript",
    "/demo/workspace.json": "application/json",
    "/brand/desk-mark.png": "image/png",
    "/fonts/vazirmatn-arabic.woff2": "font/woff2",
    "/fonts/OFL.txt": "text/plain",
}

class DashboardHandler(BaseHTTPRequestHandler):
    """HTTP handler exposing dashboard APIs."""

    def log_message(self, format, *args):
        """Silence the base class access log; the desk reports errors as JSON."""
        pass

    def send_json(self, data: Any, status: int = 200, *, lang: Optional[str] = None):
        """Helper to send JSON response."""
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        if lang:
            self.send_header("Content-Language", lang)
            self.send_header("Vary", "Accept-Language")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(json.dumps(data, ensure_ascii=False).encode("utf-8"))

    def send_error_json(self, message, status: int = 500):
        """Helper to send JSON error."""
        detail = error_detail(message)
        if isinstance(detail, Message):
            lang = preferred_language(self.headers.get("Accept-Language", ""))
            self.send_json({"error": detail.render(lang), "i18n": detail.wire()}, status, lang=lang)
        else:
            self.send_json({"error": str(detail)}, status)

    def do_GET(self):
        """Serve read-only desk endpoints and the fixed asset table only."""
        parsed = urlparse(self.path)
        query = parse_qs(parsed.query)

        # A loopback-only desk must not expose private board reads to rebound hostnames.
        if parsed.path.startswith('/api/') and is_loopback(self.server.server_address[0]) and not self.is_local_operator():
            self.send_error_json(Message("err.local"), 403)
            return
        if parsed.path == "/api/service/runtime":
            if not self._require_local():
                return
            snapshot = {"restartAvailable": bool(getattr(self.server, "desk_restart", None)),
                        "instanceId": getattr(self.server, "desk_instance_id", None)}
            if getattr(self.server, "desk_stop", None) is not None:
                snapshot["stopAvailable"] = True
                if OWNED_WORKSPACE_ID:
                    snapshot["workspaceId"] = OWNED_WORKSPACE_ID
            console = getattr(self.server, "desk_herdr_console", None)
            if getattr(self.server, "desk_service_manager", None) is not None:
                snapshot["serviceManagerAvailable"] = True
            mode = getattr(self.server, "desk_stack_mode", None)
            if mode:
                snapshot["stackMode"] = mode
            if console is not None and console.configured:
                snapshot["herdrConsoleAvailable"] = True
            self.send_json(snapshot)
            return
        if parsed.path in STATIC_TYPES:
            self.send_asset(parsed.path[1:], STATIC_TYPES[parsed.path])
            return
        if parsed.path == "/api/herdr/discovery":
            self.handle_discovery(query)
            return
        if parsed.path == "/api/herdr/profiles":
            if not self.is_local_operator():
                self.send_error_json(Message("err.localTargets"), 403)
                return
            from managed_herdr import profiles
            try:
                self.send_json({"profiles": [{"id": key, "label": row["label"]}
                                             for key, row in profiles().items()]})
            except (ValueError, OSError):
                self.send_error_json(Message("err.managedProfile"), 409)
            return
        if parsed.path in ('/api/herdr/targets', '/api/herdr/sessions'):
            if not self.is_local_operator():
                self.send_error_json(Message("err.localTargets"), 403)
                return
            try:
                if parsed.path.endswith('/sessions'):
                    self.send_json({'sessions': live_sessions()})
                else:
                    params = parse_qs(parsed.query, keep_blank_values=True)
                    names = params.get('session', [None])
                    if len(names) != 1 or (names[0] is not None and not safe_session(names[0])):
                        self.send_error_json(Message("err.sessionName"), 400)
                        return
                    self.send_json({'targets': desk.live_targets(names[0])})
            except (ValueError, TypeError, RuntimeError) as exc:
                self.send_error_json(exc, 503)
            return
        # Scan all agents
        if parsed.path == "/api/agents":
            self.handle_agents(query)
        # List tickets (optional filter by agent)
        elif parsed.path == "/api/tickets":
            self.handle_tickets(query)
        # Registered local projects and Paperclip project choices (local operator only)
        elif parsed.path == "/api/projects":
            self.handle_projects()
        # Recent run identities and honest cost/token summary
        elif parsed.path == "/api/runs":
            self.handle_runs()
        # Local grouped settings and diagnostics (local operator only)
        elif parsed.path == "/api/storage/status":
            self.send_json(storage_manager_status())
        elif parsed.path == "/api/settings":
            self.handle_settings_get()
        elif parsed.path == "/api/diagnostics":
            self.handle_diagnostics()
        # Recent output for an agent
        elif parsed.path.startswith("/api/agents/") and parsed.path.endswith("/output"):
            agent_id = parsed.path[len("/api/agents/"):-len("/output")]
            self.handle_agent_output(agent_id, query)
        # Health check
        elif parsed.path == "/health":
            self.send_json({"status": "ok", "paperclip": self.check_paperclip_online()})
        # Index
        elif parsed.path == "/":
            self.send_html_index()
        else:
            self.send_error_json(Message("err.notFound"), status=404)

    def do_POST(self):
        """Accept same-origin mutations only, then dispatch to the desk."""
        parsed = urlparse(self.path)

        # This local dashboard uses server-side credentials. Only same-origin
        # browser requests (or a non-browser client) may trigger actions.
        origin = self.headers.get("Origin")
        host = self.headers.get("Host", "").lower()
        if self.headers.get("Sec-Fetch-Site") == "cross-site" or (
            origin and origin.lower() not in (f"http://{host}", f"https://{host}")
        ):
            self.send_error_json(Message("err.origin"), status=403)
            return

        if not self.is_local_operator():
            self.send_error_json(Message("err.localWrite"), 403)
            return
        if parsed.path in ("/api/service/restart", "/api/service/stop"):
            self.handle_desk_restart(origin, host, stop=parsed.path.endswith("/stop"))
            return
        if parsed.path == "/api/service/open-manager":
            if origin is None or origin.lower() != f"http://{host}" or self.headers.get("Sec-Fetch-Site", "same-origin") != "same-origin":
                self.send_error_json(Message("err.origin"), 403)
                return
            try:
                data = self.read_json_object()
                if set(data) != {"language", "confirm"} or data["confirm"] is not True or data["language"] not in ("fa", "en"):
                    self.send_error_json("Service manager requires a language and confirmation.", 400)
                    return
                manager = getattr(self.server, "desk_service_manager", None)
                self.send_json({"state": manager(data["language"]) if manager is not None else "unavailable"})
            except PaperclipError as exc:
                self.send_error_json(exc, exc.status)
            except (OSError, ValueError):
                self.send_json({"state": "launch-failed"}, 503)
            return
        if parsed.path == "/api/service/herdr-console":
            if origin is None or origin.lower() != f"http://{host}" or self.headers.get("Sec-Fetch-Site", "same-origin") != "same-origin":
                self.send_error_json(Message("err.origin"), 403)
                return
            try:
                data = self.read_json_object()
                if set(data) != {"confirm"} or data["confirm"] is not True:
                    self.send_error_json("Herdr console requires explicit confirmation.", 400)
                    return
                console = getattr(self.server, "desk_herdr_console", None)
                self.send_json({"state": console.open() if console is not None else "unavailable"})
            except PaperclipError as exc:
                self.send_error_json(exc, exc.status)
            return
        if parsed.path == "/api/storage/open-manager":
            if origin is None or origin.lower() != f"http://{host}" or self.headers.get("Sec-Fetch-Site", "same-origin") != "same-origin":
                self.send_error_json(Message("err.origin"), status=403)
                return
            try:
                data = self.read_json_object()
                if set(data) != {"language"} or data["language"] not in ("fa", "en"):
                    self.send_error_json("Invalid storage manager request.", status=400)
                else:
                    status = storage_manager_status()
                    if not status["available"]:
                        detail = ("This session uses a different storage folder. To manage the saved folder, run manage-storage.cmd."
                                  if status.get("reason") == "different-root" else "Storage manager is unavailable.")
                        self.send_error_json(detail, status=409)
                    else:
                        launch_storage_manager(data["language"])
                        self.send_json({"opened": True})
            except PaperclipError as exc:
                self.send_error_json(exc, exc.status)
            except OSError:
                self.send_error_json("The Windows storage manager could not be opened.", status=503)
            return
        if parsed.path == "/api/workspace/first":
            try:
                if origin is None or origin.lower() != f"http://{host}" or self.headers.get("Sec-Fetch-Site", "same-origin") != "same-origin":
                    raise PaperclipError(Message("err.origin"), 403)
                self.send_json(create_first_workspace(self.read_json_object()))
            except PaperclipError as exc:
                self.send_error_json(exc, exc.status)
            return
        if parsed.path in ("/api/team/manage", "/api/work/manage"):
            try:
                if origin is None or self.headers.get("Sec-Fetch-Site") == "cross-site":
                    raise PaperclipError(Message("err.origin"), 403)
                data = self.read_json_object()
                company = resolve_company_id()
                if data.get("companyId") != company:
                    raise PaperclipError(Message("err.companyChanged"), 409)
                operation = desk.manage_team if parsed.path == "/api/team/manage" else desk.manage_work
                if (operation is desk.manage_team and data.get("action") == "edit" and "mode" in data
                    and not is_loopback(urlparse(PAPERCLIP_URL).hostname or "")):
                    raise PaperclipError(Message("err.localHire"), 409)
                result = operation(paperclip_json, company, data)
                if operation is desk.manage_team:
                    reset_discovery_cache()
                self.send_json(result)
            except PaperclipError as exc:
                self.send_error_json(exc, exc.status)
            return
        if parsed.path in ('/api/team/enroll', '/api/herdr/migrate-legacy', '/api/plans', '/api/work/advance'):
            try:
                data = self.read_json_object()
                company = resolve_company_id()
                if data.get('companyId') != company:
                    raise PaperclipError(Message("err.companyChanged"), 409)
                if parsed.path == '/api/team/enroll':
                    if not is_loopback(urlparse(PAPERCLIP_URL).hostname or ''):
                        raise PaperclipError(Message("err.localHire"), 409)
                    result = desk.enroll(paperclip_json, company, data)
                    reset_discovery_cache()
                elif parsed.path == '/api/herdr/migrate-legacy':
                    if not is_loopback(urlparse(PAPERCLIP_URL).hostname or ''):
                        raise PaperclipError(Message("err.localHire"), 409)
                    result = desk.migrate_legacy(
                        paperclip_json, company, data, legacy_map=parse_agent_map(HERDR_AGENT_MAP)
                    )
                    reset_discovery_cache()
                elif parsed.path == '/api/plans':
                    result = desk.save_plan(paperclip_json, company, data)
                else:
                    result = desk.advance(paperclip_json, company, data)
                self.send_json(result)
            except PaperclipError as exc:
                self.send_error_json(exc, exc.status)
            return
        if parsed.path in (
            "/api/projects/discover",
            "/api/projects/discover/cancel",
            "/api/projects/pick-folder",
            "/api/projects/register",
            "/api/projects/relocate",
            "/api/settings",
            "/api/settings/revert",
            "/api/settings/test",
        ):
            try:
                data = self.read_json_object()
                if parsed.path == "/api/projects/discover":
                    self.handle_discover(data)
                elif parsed.path == "/api/projects/discover/cancel":
                    self.handle_discover_cancel(data)
                elif parsed.path == "/api/projects/pick-folder":
                    self.handle_pick_folder(data)
                elif parsed.path == "/api/projects/register":
                    self.handle_register(data)
                elif parsed.path == "/api/projects/relocate":
                    self.handle_relocate(data)
                elif parsed.path == "/api/settings":
                    self.handle_settings_save(data)
                elif parsed.path == "/api/settings/revert":
                    self.handle_settings_revert(data)
                else:
                    self.handle_settings_test(data)
            except PaperclipError as exc:
                self.send_error_json(exc, exc.status)
            return
        if parsed.path.startswith("/api/agents/") and parsed.path.endswith("/check"):
            agent_id = parsed.path[len("/api/agents/"):-len("/check")]
            try:
                data = self.read_json_object()
                self.handle_agent_check(agent_id, data)
            except PaperclipError as exc:
                self.send_error_json(exc, exc.status)
            return
        # Trigger heartbeat manually via POST
        if parsed.path.startswith("/api/agents/") and parsed.path.endswith("/heartbeat/invoke"):
            agent_id = parsed.path[len("/api/agents/"):-len("/heartbeat/invoke")]
            self.handle_heartbeat(agent_id, {})
        else:
            self.send_error_json(Message("err.notFound"), status=404)

    def handle_desk_restart(self, origin, host, *, stop=False):
        """Request an owned dashboard restart or cooperative workspace shutdown."""
        if not origin or origin.lower() != f"http://{host}" or self.headers.get("Sec-Fetch-Site", "same-origin") != "same-origin":
            self.send_error_json(Message("err.origin"), 403)
            return
        expected = self.headers.get("X-Team-Desk-Instance")
        if expected is not None and expected != getattr(self.server, "desk_instance_id", None):
            self.send_error_json("The workspace changed. Recheck its status.", 409)
            return
        event = getattr(self.server, "desk_stop" if stop else "desk_restart", None)
        if event is None:
            self.send_error_json("This action requires the appropriate managed Windows launcher.", 409)
            return
        try:
            data = self.read_json_object()
            if set(data) != {"confirm"} or data["confirm"] is not True:
                self.send_error_json(Message("err.fields"), 400)
                return
        except PaperclipError as exc:
            self.send_error_json(exc, exc.status)
            return
        with self.server.desk_restart_lock:
            opposite = getattr(self.server, "desk_restart" if stop else "desk_stop", None)
            if opposite is not None and opposite.is_set():
                self.send_error_json("A different service action is already in progress.", 409)
                return
            already_requested = event.is_set()
            event.set()
        try:
            self.send_json({"stopping" if stop else "restarting": True}, status=202)
            self.wfile.flush()
        finally:
            if not already_requested:
                # shutdown() runs outside serve_forever's main thread. Non-daemon
                # request threads are drained before the launcher creates a new desk.
                threading.Thread(target=self.server.shutdown, name="desk-restart", daemon=True).start()

    def is_local_operator(self):
        """True only for a loopback Host from a loopback client, never via a proxy."""
        # A DNS-rebound hostname or a network/proxy client is not a local operator.
        # Do not trust X-Forwarded-* headers in this unauthenticated application.
        try:
            host = urlparse('//' + self.headers.get('Host', '')).hostname or ''
            return is_loopback(host) and is_loopback(self.client_address[0])
        except ValueError:
            return False

    def read_json_object(self):
        """Read one small JSON object body; reject other media types and sizes."""
        if self.headers.get_content_type() != 'application/json':
            raise PaperclipError(Message("err.media"), 415)
        try:
            size = int(self.headers.get('Content-Length', '0'))
            if not 0 < size <= 128 * 1024:
                raise PaperclipError(Message("err.size"), 413)
            value = json.loads(self.rfile.read(size).decode('utf-8'))
        except (ValueError, RecursionError):
            raise PaperclipError(Message("err.json"), 400) from None
        if not isinstance(value, dict):
            raise PaperclipError(Message("err.object"), 400)
        return value

    def check_paperclip_online(self) -> bool:
        """Delegate to the module-level helper (kept as a method for existing callers)."""
        return check_paperclip_online()

    def handle_agents(self, query: Dict[str, list]) -> None:
        """List all agents from Paperclip."""
        try:
            agents = self.list_agents_from_paperclip()
            agents["localControl"] = self.is_local_operator()
            prefix = agents['company'].get('issuePrefix')
            if prefix and agents['localControl']:
                # Top-level navigation to the actual board, never an XHR or a credential-bearing link.
                agents['company']['boardUrl'] = PAPERCLIP_URL + '/' + quote(prefix, safe='')
            self.send_json(agents)
        except PaperclipError as e:
            self.send_error_json(e, status=e.status)
        except Exception:
            self.send_error_json(Message("err.internal"), status=500)

    def list_agents_from_paperclip(self) -> Dict[str, Any]:
        """Delegate to the module-level helper (kept as a method for existing callers)."""
        return list_agents_from_paperclip()

    def handle_heartbeat(self, agent_id: str, query: Dict[str, list]) -> None:
        """Trigger a heartbeat for the specified agent."""
        try:
            result = self.trigger_heartbeat(agent_id)
            self.send_json(result)
        except PaperclipError as e:
            self.send_error_json(e, status=e.status)
        except Exception:
            self.send_error_json(Message("err.internal"), status=500)

    def trigger_heartbeat(self, agent_id: str) -> Dict[str, Any]:
        """Call Paperclip's heartbeat endpoint for the agent."""
        agent = next((a for a in self.list_agents_from_paperclip()['agents'] if a['id'] == agent_id), None)
        if not agent:
            raise PaperclipError(Message("err.agent"), 404)
        if (agent.get('connection') or {}).get('mode') == 'manual':
            raise PaperclipError(Message("err.manualWake"), 409)
        if agent.get('assignable') is False:
            raise PaperclipError(Message("err.notReady"), 409)
        resp = paperclip_json(f"/api/agents/{quote(agent_id, safe='')}/heartbeat/invoke", method="POST")
        return {"agent_id": agent_id, "status": "triggered", "response": {k: resp.get(k) for k in ("id", "status")} if isinstance(resp, dict) else {}}

    def handle_tickets(self, query: Dict[str, list]) -> None:
        """List tickets (optional filter by agent)."""
        try:
            tickets = self.list_tickets_from_paperclip(query)
            self.send_json(tickets)
        except PaperclipError as e:
            self.send_error_json(e, status=e.status)
        except Exception:
            self.send_error_json(Message("err.internal"), status=500)

    def list_tickets_from_paperclip(self, query: Dict[str, list]) -> Dict[str, Any]:
        """Fetch tickets from Paperclip API."""
        assignee = query.get("assigneeAgentId", [""])[0] if query.get("assigneeAgentId") else ""
        status = query.get("status", ["backlog,todo,in_progress,in_review,blocked"])[0]
        params = {"status": status}
        if assignee:
            params["assigneeAgentId"] = assignee
        data = company_collection(f"issues?{urlencode(params)}")
        return {"tickets": [desk.issue_summary(t) for t in data], "paperclip_online": True}

    def handle_agent_output(self, agent_id: str, query: Dict[str, list]) -> None:
        """Get recent output for the specified agent from Herdr."""
        if not self.is_local_operator():
            self.send_error_json(Message("err.localOutput"), 403)
            return
        try:
            member = next((row for row in desk.roster(paperclip_json, resolve_company_id()) if row['id'] == agent_id), None)
            if not member:
                raise PaperclipError(Message("err.agent"), 404)
            lines = query.get('lines', ['120'])[0]
            source = query.get('source', ['recent-unwrapped'])[0]
            if not lines.isdecimal() or len(lines) > 3 or not 1 <= int(lines) <= 200 or source not in ('recent-unwrapped', 'visible'):
                raise PaperclipError(Message("err.outputArgs"), 400)
            target, session = output_target(member)
            if not safe_target(target):
                raise PaperclipError(Message("err.target"), 400)
            output = cli_text('agent', 'read', target, '--source', source, '--lines', lines,
                              session=session)
            self.send_json({'agent_id': agent_id, 'herdr_agent_name': target, 'output': output, 'success': True})
        except PaperclipError as exc:
            self.send_error_json(exc, exc.status)
        except ValueError as exc:
            detail = error_detail(exc)
            self.send_error_json(detail if isinstance(detail, Message) else Message("err.target"), 400)
        except RuntimeError as exc:
            detail = error_detail(exc)
            self.send_error_json(detail if isinstance(detail, Message) else Message("err.unreachable"), 503)

    # --- Redesigned desk endpoints -------------------------------------------

    def handle_discovery(self, query: Dict[str, list]) -> None:
        """Live Herdr discovery reconciled with the Paperclip roster (read-only, local only)."""
        if not self._require_local():
            return
        refresh = (query.get("refresh", [""])[0] or "").lower() in ("1", "true")
        try:
            snapshot, cached = herdr_discovery(use_cache=not refresh)
        except (ValueError, TypeError, RuntimeError) as exc:
            detail = error_detail(exc)
            if not isinstance(detail, Message):
                detail = Message("err.herdrList")
            message, wire = self._render_message(detail)
            self.send_json({"error": message, "i18n": wire}, 503)
            return
        members: list = []
        company = None
        online = False
        paperclip_error = None
        try:
            roster = self.list_agents_from_paperclip()
            members = roster["agents"]
            company = roster["company"]
            online = True
        except PaperclipError as exc:
            message, wire = self._render_message(error_detail(exc))
            paperclip_error = {"error": message, "i18n": wire}
        except Exception:  # never expose internals; discovery still works offline
            paperclip_error = {"error": self._render_message(Message("err.internal"))[0]}
        summary = agent_discovery.overview(
            members, snapshot["sessions"], snapshot["targets"], parse_agent_map(HERDR_AGENT_MAP)
        )
        errors = []
        for item in snapshot["errors"]:
            message, wire = self._render_message(item["detail"])
            errors.append({"session": item["session"], "error": message, "i18n": wire})
        self.send_json(
            {
                **summary,
                "sessions": snapshot["sessions"],
                "errors": errors,
                "discoveredAt": snapshot["discoveredAt"],
                "cached": cached,
                "paperclip_online": online,
                "company": company,
                "paperclipError": paperclip_error,
            }
        )

    def _require_local(self) -> bool:
        """Local-only data (paths, settings, diagnostics) never leaves the host."""
        if not self.is_local_operator():
            self.send_error_json(Message("err.localSettings"), 403)
            return False
        return True

    def _render_message(self, detail) -> tuple[str, Any]:
        """Return (rendered text, wire object) for a Message or plain text."""
        if isinstance(detail, Message):
            lang = preferred_language(self.headers.get("Accept-Language", ""))
            return detail.render(lang), detail.wire()
        return str(detail), None

    def handle_projects(self) -> None:
        """Local project folders + Paperclip project choices for registration."""
        if not self._require_local():
            return
        online = False
        board_projects = []
        company = None
        error = None
        error_wire = None
        try:
            online = self.check_paperclip_online()
            if online:
                resolved = resolve_company()
                company = {
                    "id": resolved["id"],
                    "name": resolved.get("name", ""),
                    "issuePrefix": resolved.get("issuePrefix"),
                }
                board_projects = project_scan.fetch_projects(paperclip_json, resolved["id"])
        except PaperclipError as exc:
            detail = error_detail(exc)
            error, error_wire = self._render_message(detail)
        except Exception:  # never expose internals
            error, error_wire = self._render_message(Message("err.internal"))
        try:
            records = project_scan.list_registered(company["id"] if company else None)
            if company is None:
                records = project_scan.list_registered()
        except PaperclipError as exc:
            self.send_error_json(exc, exc.status)
            return
        by_project = {p["id"]: p for p in board_projects}
        merged = []
        for row in records:
            project = by_project.get(row["paperclipProjectId"])
            merged.append(
                {
                    **row,
                    "paperclipProject": project,
                    "paperclipProjectState": "linked" if project else ("unverified" if not online else "missing"),
                }
            )
        payload = {
            "projects": merged,
            "paperclipProjects": board_projects,
            "company": company,
            "paperclip_online": online,
        }
        if error:
            payload["error"] = error
            if error_wire:
                payload["i18n"] = error_wire
        self.send_json(payload)

    def handle_discover(self, data: dict) -> None:
        """Bounded read-only folder scan. Nothing is written or executed."""
        desk.fields(data, ("root", "scanId", "stream"))
        scan_id = data.get("scanId")
        stream = data.get("stream", False)
        if not isinstance(stream, bool):
            raise PaperclipError(Message("err.fields"), 400)
        event = threading.Event()
        if scan_id is not None:
            if not isinstance(scan_id, str) or not re.fullmatch(r"[A-Za-z0-9-]{8,64}", scan_id):
                raise PaperclipError(Message("err.scanId"), 400)
            with _scan_lock:
                _scan_cancels[scan_id] = event
        try:
            if stream:
                # Validate before sending headers so bad roots still get a normal JSON error.
                project_scan.validate_directory(data.get("root"))
                self.send_response(200)
                self.send_header("Content-Type", "application/x-ndjson; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.end_headers()
                final = None
                for item in project_scan.scan_stream(data.get("root"), cancel=event):
                    if item["type"] == "done":
                        final = item["result"]
                        final["scanId"] = scan_id
                        try:
                            final["recent"] = settings_store.record_recent_path(final["root"])
                        except PaperclipError:
                            final["recent"] = []
                        item = {"type": "done", "result": final}
                    try:
                        self.wfile.write((json.dumps(item, ensure_ascii=False) + "\n").encode("utf-8"))
                        self.wfile.flush()
                    except (BrokenPipeError, ConnectionError):
                        event.set()
                        break
                return
            result = project_scan.scan(data.get("root"), cancel=event)
            try:
                result["recent"] = settings_store.record_recent_path(result["root"])
            except PaperclipError:
                result["recent"] = []
        finally:
            if scan_id is not None:
                with _scan_lock:
                    _scan_cancels.pop(scan_id, None)
        result["scanId"] = scan_id
        self.send_json(result)

    def handle_pick_folder(self, data: dict) -> None:
        """Open the local native folder chooser; returns one root path only."""
        desk.fields(data, ("initial",))
        initial = data.get("initial", "")
        if not isinstance(initial, str) or len(initial) > 500 or any(ord(ch) < 32 for ch in initial):
            raise PaperclipError(Message("err.scanPath"), 400)
        result = pick_local_folder(initial.strip())
        if result.get("error"):
            raise PaperclipError(Message("err.pickFolder"), 503)
        self.send_json(result)

    def handle_discover_cancel(self, data: dict) -> None:
        desk.fields(data, ("scanId",))
        scan_id = data.get("scanId")
        if not isinstance(scan_id, str):
            raise PaperclipError(Message("err.scanId"), 400)
        with _scan_lock:
            event = _scan_cancels.get(scan_id)
        if event is not None:
            event.set()
        self.send_json({"cancelled": event is not None})

    def handle_register(self, data: dict) -> None:
        """Register a chosen folder under a Paperclip project (company re-checked)."""
        desk.fields(data, ("companyId", "path", "name", "paperclipProjectId", "createNew"))
        company = resolve_company_id()
        if data.get("companyId") != company:
            raise PaperclipError(Message("err.companyChanged"), 409)
        result = project_scan.register_project(paperclip_json, company, data)
        try:
            settings_store.record_recent_path(result["project"]["path"])
        except PaperclipError:
            pass
        self.send_json(result)

    def handle_relocate(self, data: dict) -> None:
        """Point an existing local record at a moved folder; keeps the Paperclip project."""
        desk.fields(data, ("companyId", "id", "path"))
        company = resolve_company_id()
        if data.get("companyId") != company:
            raise PaperclipError(Message("err.companyChanged"), 409)
        result = project_scan.relocate_project(data, company)
        self.send_json(result)

    def handle_runs(self) -> None:
        """Recent Paperclip runs with only safe identity/status/usage fields."""
        try:
            company = resolve_company_id()
            rows = paperclip_json(
                f"/api/companies/{quote(company, safe='')}/heartbeat-runs?limit=30"
            )
        except PaperclipError:
            self.send_json({"runs": [], "available": False})
            return
        except Exception:
            self.send_json({"runs": [], "available": False})
            return
        if not isinstance(rows, list):
            self.send_json({"runs": [], "available": False})
            return
        self.send_json({"runs": [safe_run_summary(r) for r in rows[:30] if isinstance(r, dict)], "available": True})

    def handle_agent_check(self, agent_id: str, data: dict) -> None:
        """Explicit local readiness check for one member; never claims a manual run."""
        if data:
            raise PaperclipError(Message("err.fields"), 400)
        member = next(
            (row for row in desk.roster(paperclip_json, resolve_company_id()) if row["id"] == agent_id),
            None,
        )
        if not member:
            raise PaperclipError(Message("err.agent"), 404)
        link = desk.connection(member) or {}
        mode = link.get("mode")
        checked_at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        executable = False
        ready = False
        reason = None
        native = not link and desk.native_adapter(member)
        if mode == "manual":
            # The desk sends nothing to a manual member; readiness is only its Paperclip eligibility.
            ready = desk.eligible(member)
            if not ready:
                reason = Message("err.notReady")
        elif mode == "managed":
            try:
                desk.require_ready_target(member)
                executable = True
                ready = desk.eligible(member)
                if not ready:
                    reason = Message("err.notReady")
            except PaperclipError as exc:
                reason = error_detail(exc)
        elif mode == "agent":
            executable = True
            binding = (member.get("metadata") or {}).get("herdrDesk") or {}
            target = link.get("target", "")
            try:
                info = bound_agent(target, binding.get("terminal", ""), binding.get("kind", ""), link.get("session"))
                ready = bool(prompt_ready(info))
                if not ready:
                    reason = Message(
                        "err.targetNotReady", target=target, state=str(info.get("agent_status") or "unknown")
                    )
            except (RuntimeError, ValueError) as exc:
                ready = False
                reason = error_detail(exc)
        else:
            # Paperclip owns execution verification; report its eligibility, not a Herdr probe.
            ready = desk.eligible(member) and (not native or member.get("lifecycleState") == "ready")
            if not ready:
                reason = Message("err.notReady")
        reason_text = self._render_message(reason)[0] if reason is not None else ""
        reason_wire = reason.wire() if isinstance(reason, Message) else None
        if reason is not None and reason_wire is None:
            reason_text = str(Message("err.checkFailed"))
            reason_wire = Message("err.checkFailed").wire()
        check = {
            "mode": mode or ("native" if native else "paperclip"),
            "executable": executable,
            "ready": ready,
            "reason": reason_text,
            "reasonI18n": reason_wire,
            "checkedAt": checked_at,
        }
        _agent_checks[agent_id] = {
            "checkedAt": checked_at,
            "ready": ready,
            "executable": executable,
            "reason": reason_text,
            "reasonI18n": reason_wire,
        }
        self.send_json({"agentId": agent_id, "check": check})

    def handle_settings_get(self) -> None:
        if not self._require_local():
            return
        self.send_json(settings_store.public_snapshot())

    def handle_settings_save(self, data: dict) -> None:
        snapshot = settings_store.update_settings(data)
        sync_runtime_from_settings()
        reset_discovery_cache()
        self.send_json({**snapshot, "saved": True})

    def handle_settings_revert(self, data: dict) -> None:
        if data:
            raise PaperclipError(Message("err.fields"), 400)
        snapshot = settings_store.revert_settings()
        sync_runtime_from_settings()
        reset_discovery_cache()
        self.send_json({**snapshot, "reverted": True})

    def handle_settings_test(self, data: dict) -> None:
        desk.fields(data, ("service", "runTest"))
        service = data.get("service")
        run_test = data.get("runTest", False)
        if not isinstance(run_test, bool) or (run_test and service != "openclaw"):
            raise PaperclipError(Message("err.fields"), 400)
        checked_at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        ok = False
        detail: Any = Message("err.notFound")
        extra: Dict[str, Any] = {}
        if service == "paperclip":
            try:
                state = paperclip_health_state()
                if state != "ok":
                    detail = Message("conn.paperclipNotReady", state=Message("err.starting"))
                else:
                    company = resolve_company()
                    desk.roster(paperclip_json, company["id"])
                    ok = True
                    detail = Message("conn.paperclipOk", url=PAPERCLIP_URL, company=company.get("name") or company["id"])
            except PaperclipError as exc:
                detail = error_detail(exc)
            except ValueError:
                detail = Message("err.health")
        elif service == "herdr":
            try:
                herdr_binary()
                sessions = live_sessions()
                running = sum(1 for s in sessions if s.get("running"))
                ok = True
                detail = Message("conn.herdrOk", count=running, total=len(sessions))
            except (RuntimeError, ValueError) as exc:
                detail = error_detail(exc)
        elif service == "openclaw":
            probe = settings_store.test_openclaw(run_test=run_test)
            ok = probe["ok"]
            detail = probe["message"]
            extra = {
                "apiReachable": probe["apiReachable"],
                "modelAccess": probe["modelAccess"],
                "testRun": probe["testRun"],
                "model": probe["model"],
            }
        else:
            raise PaperclipError(Message("err.fields"), 400)
        message, wire = self._render_message(detail)
        self.send_json(
            {
                "service": service,
                "ok": ok,
                "message": message,
                "i18n": wire,
                "checkedAt": checked_at,
                **extra,
            }
        )

    def handle_diagnostics(self) -> None:
        """Local sanitized diagnostics: no secret values, no raw logs or terminal text."""
        if not self._require_local():
            return
        try:
            current = settings_store.effective()
        except PaperclipError:
            current = None
        health_state = "unavailable"
        try:
            health_state = paperclip_health_state(timeout=3)
        except (PaperclipError, ValueError):
            pass
        company = None
        company_error = None
        try:
            resolved = resolve_company()
            company = {"id": resolved["id"], "name": resolved.get("name", "")}
        except PaperclipError as exc:
            company_error = self._render_message(error_detail(exc))[0]
        herdr_info: Dict[str, Any] = {"binaryFound": False, "sessions": None, "error": None}
        try:
            herdr_binary()
            herdr_info["binaryFound"] = True
        except (RuntimeError, ValueError) as exc:
            herdr_info["error"] = self._render_message(error_detail(exc))[0]
        if herdr_info["binaryFound"]:
            try:
                herdr_info["sessions"] = [
                    {"name": s["name"], "running": bool(s["running"]), "unreachable": bool(s.get("unreachable"))}
                    for s in live_sessions()
                ]
            except (RuntimeError, ValueError) as exc:
                herdr_info["error"] = self._render_message(error_detail(exc))[0]
        try:
            registered = len(project_scan.list_registered())
        except PaperclipError:
            registered = None
        host, port = self.server.server_address[0], self.server.server_port
        self.send_json(
            {
                "version": DASHBOARD_VERSION,
                "binding": {
                    "host": host,
                    "port": port,
                    "loopbackOnly": is_loopback(host),
                    "localOperator": self.is_local_operator(),
                    "authentication": "none (local desk)",
                },
                "paperclip": {
                    "url": PAPERCLIP_URL,
                    "healthState": health_state,
                    "online": health_state == "ok",
                    "companyId": COMPANY_ID,
                    "apiKeyConfigured": bool(settings_store.secret_value("PAPERCLIP_API_KEY")),
                    "company": company,
                    "companyError": company_error,
                },
                "herdr": {
                    "executableConfigured": bool((current or {}).get("herdr", {}).get("executable")),
                    **herdr_info,
                },
                "openclaw": {
                    "endpointConfigured": bool(os.environ.get("OPENCLAW_API_URL", "").strip()),
                    "model": os.environ.get("OPENCLAW_MODEL", "").strip(),
                    "apiKeyConfigured": bool(settings_store.secret_value("OPENCLAW_API_KEY")),
                },
                "execution": dict(settings_store.FIXED_EXECUTION),
                "projectsRegistered": registered,
                "settingsFile": str(settings_store.STATE_DIR / "settings.json"),
                "secretsStore": settings_store.secrets_backend_name(),
                "networkReady": False,
            }
        )

    def send_html_index(self) -> None:
        """Serve the dashboard HTML."""
        self.send_asset('index.html', 'text/html')

    def send_asset(self, name, mime):
        """Serve one file from the fixed route table under a strict CSP, with gzip and ETag revalidation."""
        # All names come from the fixed route table, never from a request path.
        body = (Path(__file__).parent / name).read_bytes()
        compressible = name.endswith((".html", ".js", ".css", ".json")) and len(body) >= 512
        accepts_gzip = "gzip" in self.headers.get("Accept-Encoding", "").lower()
        payload = gzip.compress(body, compresslevel=6) if compressible and accepts_gzip else body
        gzipped = payload is not body
        # The encoding is part of the representation, so its validator differs.
        etag = '"' + hashlib.sha256(body).hexdigest()[:16] + ('-gz"' if gzipped else '"')
        if self.headers.get("If-None-Match") == etag:
            self.send_response(304)
            self.send_header('ETag', etag)
            self.send_header('Vary', 'Accept-Encoding')
            self.send_header('Cache-Control', 'no-cache')
            self.end_headers()
            return
        self.send_response(200)
        self.send_header('Content-Type', mime if mime.startswith(('font/', 'image/')) else mime + '; charset=utf-8')
        self.send_header('Content-Security-Policy', "default-src 'self'; object-src 'none'; base-uri 'none'; form-action 'self'")
        self.send_header('Content-Length', str(len(payload)))
        self.send_header('ETag', etag)
        if gzipped:
            self.send_header('Content-Encoding', 'gzip')
        if compressible:
            self.send_header('Vary', 'Accept-Encoding')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Cache-Control', 'no-cache')
        self.end_headers()
        self.wfile.write(payload)


def _finite_number(value):  # noqa: D401
    """Return a finite int/float, never a bool or string."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return value if math.isfinite(value) else None


UNKNOWN_RUN_STATUSES = {"unknown", "timeout", "timed_out", "stalled", "uncertain", "unknown_status"}


def safe_run_summary(run: dict) -> dict:
    """Whitelist one Paperclip run; cost/tokens stay unknown when absent."""
    status = run.get("status")
    status = status if isinstance(status, str) and status else "unknown"
    cost = _finite_number(run.get("costUsd"))
    if cost is None and isinstance(run.get("cost"), dict):
        cost = _finite_number(run["cost"].get("usd"))
    usage = run.get("usage") if isinstance(run.get("usage"), dict) else {}
    input_tokens = _finite_number(run.get("inputTokens", usage.get("inputTokens")))
    output_tokens = _finite_number(run.get("outputTokens", usage.get("outputTokens")))
    total_tokens = _finite_number(run.get("totalTokens", usage.get("totalTokens")))
    stop_requested = status.lower() in ("cancelled", "canceled", "stopped", "stopping")
    stop_confirmed = run.get("providerStopped") is True
    uncertain = bool(
        run.get("providerStopped") is False
        or status.lower() in UNKNOWN_RUN_STATUSES
        or (stop_requested and not stop_confirmed)
    )
    summary = {
        key: run.get(key)
        for key in ("id", "agentId", "issueId", "createdAt", "startedAt", "finishedAt", "invocationSource")
        if isinstance(run.get(key), (str, type(None)))
    }
    summary.update(
        {
            "status": status,
            "costUsd": cost,
            "costKnown": cost is not None,
            "inputTokens": input_tokens,
            "outputTokens": output_tokens,
            "totalTokens": total_tokens,
            "usageKnown": any(v is not None for v in (input_tokens, output_tokens, total_tokens)),
            "uncertain": uncertain,
            "stopConfirmed": stop_confirmed,
        }
    )
    return summary


class DeskRuntimeServer(ThreadingHTTPServer):
    """Bound local client I/O while draining requests during restart."""

    def get_request(self):
        connection, address = super().get_request()
        connection.settimeout(25)
        return connection, address


def main():
    """Start the desk server, or print a single Paperclip readiness probe."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--open-browser", action="store_true", help="Open the dashboard after binding successfully")
    parser.add_argument("--probe-paperclip", metavar="URL", help="Print one readiness state without starting the dashboard")
    parser.add_argument("--probe-timeout", type=int, default=5, metavar="SECONDS")
    args = parser.parse_args()
    if args.probe_paperclip is not None:
        if not 1 <= args.probe_timeout <= 60:
            parser.error("--probe-timeout must be between 1 and 60 seconds")
        try:
            print(paperclip_health_state(args.probe_paperclip, args.probe_timeout))
        except (PaperclipError, ValueError) as exc:
            parser.exit(1, f"Paperclip probe failed: {exc}\n")
        return
    host = os.getenv("DASHBOARD_HOST", "127.0.0.1")
    if not is_loopback(host):
        # Until authentication and permissions exist, the desk must stay local-only.
        parser.error("DASHBOARD_HOST must be a loopback address (127.0.0.1, ::1 or localhost)")
    try:
        port = int(os.getenv("DASHBOARD_PORT", "8000"))
        if not 0 <= port <= 65535:
            raise ValueError
    except ValueError:
        parser.error("DASHBOARD_PORT must be an integer between 0 and 65535")
    try:
        server = DeskRuntimeServer((host, port), DashboardHandler)
        supervised = SUPERVISED_RESTART
        server.daemon_threads = not supervised
        server.desk_restart = threading.Event() if supervised else None
        server.desk_stop = threading.Event() if OWNED_WORKSPACE else None
        server.desk_herdr_console = OWNED_HERDR_CONSOLE
        server.desk_service_manager = open_service_manager if service_manager_available() else None
        server.desk_stack_mode = (("paperclip-herdr" if OWNED_HERDR_CONSOLE.session else "paperclip-only")
                                  if OWNED_HERDR_CONSOLE is not None else "external")
        server.desk_restart_lock = threading.Lock()
        server.desk_instance_id = secrets.token_hex(12)
    except OSError as exc:
        parser.exit(1, f"Cannot bind the dashboard at {host}:{port}: {exc}. Check DASHBOARD_HOST and DASHBOARD_PORT.\n")
    with server:
        browse_host = host if host not in ("", "0.0.0.0", "::") else "127.0.0.1"
        url = f"http://{browse_host}:{server.server_port}"
        print(f"Dashboard: {url} (Paperclip API: {PAPERCLIP_URL})", flush=True)
        if args.open_browser:
            launch_language = os.environ.get("CYRUSASHA_DESK_LAUNCH_LANGUAGE")
            browser_url = f"{url.rstrip('/')}/?lang={launch_language}" if launch_language in {"en", "fa"} else url
            webbrowser.open(browser_url)
        if OWNED_WORKSPACE:
            def stop_on_supervisor_request():
                # The pipe belongs to the supervisor; no network transport.
                # Use a raw descriptor to avoid holding Python's buffered-stdin
                # lock while dashboard-only restart exits with code 75.
                try:
                    os.read(sys.stdin.fileno(), 1)
                except (OSError, ValueError):
                    pass
                server.shutdown()
            threading.Thread(target=stop_on_supervisor_request, name="desk-owner-pipe", daemon=True).start()
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
    if server.desk_restart is not None and server.desk_restart.is_set():
        raise SystemExit(75)


if __name__ == "__main__":
    main()
