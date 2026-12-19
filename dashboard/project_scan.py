"""Bounded, read-only project discovery and the local project-to-folder mapping.

Discovery never runs, edits, installs or deletes anything. It only lists directory
entries up to fixed limits and checks file names that indicate a project. File
contents (.env, keys, logs, source, config) are never opened or returned.
Paperclip remains the owner of projects and tasks; this module only keeps the
local folder path that belongs to a Paperclip project.
"""

import hashlib
import json
import os
import stat
import tempfile
import time
import uuid
from collections import deque
from pathlib import Path
from urllib.parse import quote

from desk_text import Message
from paperclip_client import PaperclipError

MAX_DEPTH = 4
MAX_DIRS = 2000
MAX_RESULTS = 100
MAX_PATH = 500

MARKER_FILES = {
    ".git": True,
    "package.json": True,
    "pyproject.toml": True,
    "agents.md": False,  # AGENTS.md alone is not enough to call a folder a project
}
DOTNET_SUFFIXES = (".sln", ".csproj")

SKIP_DIRS = {
    "node_modules",
    ".git",
    ".hg",
    ".svn",
    ".venv",
    "venv",
    "env",
    "__pycache__",
    "dist",
    "build",
    "out",
    "bin",
    "obj",
    "target",
    ".next",
    ".nuxt",
    ".cache",
    "coverage",
    ".idea",
    ".vscode",
    "vendor",
    "site-packages",
}

from storage_root import dashboard_paths

STATE_DIR, _ = dashboard_paths()
REGISTRY_FILE = "projects.json"


def _reject(message, status=400):
    """Raise a desk error carrying localized copy and an HTTP status."""
    raise PaperclipError(message, status)


def _fields(value, allowed):
    """Refuse unknown payload keys."""
    if not isinstance(value, dict) or set(value) - set(allowed):
        _reject(Message("err.fields"))


def _text(value, key, limit, optional=False):
    """Validate one short single-line field."""
    if (
        not isinstance(value, str)
        or (not optional and not value.strip())
        or len(value) > limit
        or any(ord(ch) < 32 or ord(ch) == 127 for ch in value)
    ):
        _reject(Message(key, limit=limit))
    try:
        value.encode("utf-8")
    except UnicodeError:
        _reject(Message("err.unicode"))
    return value.strip()


def normalize_key(path):
    """Case-folded absolute key used to deduplicate paths and records."""
    return os.path.normcase(os.path.realpath(os.path.abspath(path)))


def _is_reparse_point(info):
    """True when lstat/stat metadata marks a Windows reparse point (junction, symlink, mount)."""
    flag = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)
    attrs = getattr(info, "st_file_attributes", 0)
    return bool(flag and attrs & flag)


def _is_link_path(path):
    """True for a symbolic link or a Windows junction/reparse point."""
    if not os.path.lexists(path):
        return False
    try:
        if os.path.islink(path):
            return True
        checker = getattr(os.path, "isjunction", None)
        if checker and checker(path):
            return True
        # Python 3.10/3.11 have no os.path.isjunction; the reparse attribute still catches junctions.
        return _is_reparse_point(os.lstat(path))
    except OSError:
        return True


def _entry_is_link(entry):
    """Do not follow symlinks or junctions while walking a folder."""
    try:
        if entry.is_symlink():
            return True
        checker = getattr(entry, "is_junction", None)
        if checker and checker():
            return True
        return _is_reparse_point(entry.stat(follow_symlinks=False))
    except OSError:
        return True


def validate_directory(value):
    """Validate a user-selected local folder without reading any file inside it."""
    if isinstance(value, os.PathLike):
        value = os.fspath(value)
    raw = _text(value, "err.scanPath", MAX_PATH).strip().strip('"')
    raw = os.path.expanduser(raw)
    if not os.path.isabs(raw):
        _reject(Message("err.scanAbsolute"))
    if _is_link_path(raw):
        _reject(Message("err.scanLink"))
    if not os.path.exists(raw):
        _reject(Message("err.scanMissing"))
    if not os.path.isdir(raw):
        _reject(Message("err.scanNotDir"))
    display = os.path.abspath(raw)
    if len(display) > 3:
        display = display.rstrip("\\/")
    return display, normalize_key(display)


def _markers_in(dir_path, entries):
    """Return recognized project markers in one directory (names only, no reads)."""
    found = []
    has_strong = False
    for entry in entries:
        try:
            if not entry.is_file(follow_symlinks=False):
                continue
        except OSError:
            continue
        name = entry.name
        lower = name.casefold()
        strong = MARKER_FILES.get(lower)
        if strong is None and lower.endswith(DOTNET_SUFFIXES):
            strong = True
        if strong is not None:
            found.append(name)
            if strong:
                has_strong = True
    # A .git directory is a marker too, but it is never entered.
    for entry in entries:
        if entry.name.casefold() == ".git":
            try:
                if entry.is_dir(follow_symlinks=False):
                    if ".git" not in found:
                        found.append(".git")
                    has_strong = True
            except OSError:
                pass
    return sorted(set(found), key=str.casefold), has_strong


def scan_stream(root, *, max_depth=MAX_DEPTH, max_dirs=MAX_DIRS, max_results=MAX_RESULTS, cancel=None):
    """Streaming, read-only, cancellable scan events: project, warning, done.

    Each folder is consumed entry by entry with os.scandir; entries are never
    collected and sorted first, so a huge folder can be cancelled quickly and
    results appear as soon as each folder finishes.
    """
    display_root, root_key = validate_directory(root)
    started = time.perf_counter()
    max_depth = max(0, min(int(max_depth), 8))
    max_dirs = max(1, min(int(max_dirs), 10000))
    max_results = max(1, min(int(max_results), 500))
    projects = []
    warnings = []
    seen_projects = set()
    seen_dirs = {root_key}
    scanned = 0
    truncated = False
    cancelled = False
    queue = deque([(display_root, 0)])
    while queue:
        if cancel is not None and cancel.is_set():
            cancelled = True
            break
        current, depth = queue.popleft()
        if scanned >= max_dirs:
            truncated = True
            break
        scanned += 1
        marker_names = []
        has_strong = False
        has_git = False
        try:
            iterator = os.scandir(current)
        except OSError as exc:
            reason = "denied" if isinstance(exc, PermissionError) else "unreadable"
            if len(warnings) < 50:
                warnings.append({"path": current, "reason": reason})
                yield {"type": "warning", "warning": warnings[-1]}
            continue
        with iterator as it:
            for entry in it:
                if cancel is not None and cancel.is_set():
                    cancelled = True
                    break
                try:
                    name = entry.name
                    lower = name.casefold()
                    if entry.is_file(follow_symlinks=False):
                        strong = MARKER_FILES.get(lower)
                        if strong is None and lower.endswith(DOTNET_SUFFIXES):
                            strong = True
                        if strong is not None:
                            marker_names.append(name)
                            if strong:
                                has_strong = True
                    elif entry.is_dir(follow_symlinks=False):
                        if lower == ".git":
                            has_git = True
                            has_strong = True
                        elif depth < max_depth and lower not in SKIP_DIRS:
                            if _entry_is_link(entry):
                                continue
                            child = entry.path
                            key = normalize_key(child)
                            if key in seen_dirs:
                                continue
                            seen_dirs.add(key)
                            queue.append((child, depth + 1))
                except OSError:
                    continue
        if cancelled:
            break
        markers = sorted(set(marker_names + ([".git"] if has_git else [])), key=str.casefold)
        if markers:
            if len(projects) < max_results:
                key = normalize_key(current)
                if key not in seen_projects:
                    seen_projects.add(key)
                    project = {
                        "path": current,
                        "name": os.path.basename(current.rstrip("\\/")) or current,
                        "markers": markers,
                        "status": "detected" if has_strong else "needs_review",
                    }
                    projects.append(project)
                    yield {"type": "project", "project": project}
            else:
                truncated = True
    elapsed = int((time.perf_counter() - started) * 1000)
    yield {
        "type": "done",
        "result": {
            "root": display_root,
            "projects": projects,
            "warnings": warnings[:50],
            "truncated": truncated,
            "cancelled": cancelled,
            "scannedDirs": scanned,
            "elapsedMs": elapsed,
            "limits": {"maxDepth": max_depth, "maxDirs": max_dirs, "maxResults": max_results},
        },
    }


def scan(root, *, max_depth=MAX_DEPTH, max_dirs=MAX_DIRS, max_results=MAX_RESULTS, cancel=None):
    """Read-only bounded scan of one folder or a parent of several projects."""
    result = None
    for event in scan_stream(
        root, max_depth=max_depth, max_dirs=max_dirs, max_results=max_results, cancel=cancel
    ):
        if event["type"] == "done":
            result = event["result"]
    result["projects"].sort(key=lambda p: (p["status"] != "detected", p["path"].casefold()))
    return result


# --- local project registry (paths only; no tasks, no secrets) ----------------


def _registry_path():
    """Path of the local path mapping file, computed per call for tests."""
    return STATE_DIR / REGISTRY_FILE


def load_registry():
    """Load the local project-folder mapping; corrupt files are not overwritten."""
    path = _registry_path()
    if not path.is_file():
        return {"version": 1, "projects": []}
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        _reject(Message("err.registry"), 500)
    if not isinstance(data, dict) or not isinstance(data.get("projects"), list):
        _reject(Message("err.registry"), 500)
    rows = []
    for row in data["projects"]:
        if isinstance(row, dict) and isinstance(row.get("id"), str) and isinstance(row.get("path"), str):
            if isinstance(row.get("companyId"), str) and isinstance(row.get("paperclipProjectId"), str):
                rows.append({**row, "pathKey": normalize_key(row["path"])})
    return {"version": 1, "projects": rows}


def _save_registry(data):
    """Atomically write the local mapping file."""
    path = _registry_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    body = json.dumps({"version": 1, "projects": data["projects"]}, ensure_ascii=False, indent=2)
    handle = tempfile.NamedTemporaryFile(
        "w", encoding="utf-8", dir=str(path.parent), delete=False, prefix=".projects-", suffix=".tmp"
    )
    try:
        handle.write(body)
        handle.close()
        os.replace(handle.name, path)
    finally:
        if not handle.closed:
            handle.close()
        if os.path.exists(handle.name):
            try:
                os.unlink(handle.name)
            except OSError:
                pass


def public_record(record):
    """Return one registry row without internal lookup keys."""
    return {
        "id": record["id"],
        "companyId": record["companyId"],
        "paperclipProjectId": record["paperclipProjectId"],
        "paperclipProjectName": record.get("paperclipProjectName", ""),
        "name": record.get("name", ""),
        "path": record["path"],
        "markers": record.get("markers", []),
        "createdAt": record.get("createdAt", ""),
        "updatedAt": record.get("updatedAt", ""),
    }


def list_registered(company=None):
    """List local project mappings, optionally for one company."""
    rows = load_registry()["projects"]
    if company:
        rows = [r for r in rows if r.get("companyId") == company]
    return [public_record(r) for r in rows]


def project_summary(project):
    """Whitelisted Paperclip project fields for the desk."""
    if not isinstance(project, dict):
        return None
    return {
        key: project[key]
        for key in ("id", "name", "status", "leadAgentId", "urlKey", "description")
        if key in project and isinstance(project.get(key), (str, type(None)))
    }


def fetch_projects(api, company):
    """Read Paperclip projects for the company; defensive summarisation."""
    rows = api("/api/companies/" + quote(company, safe="") + "/projects")
    if not isinstance(rows, list):
        _reject(Message("err.list"), 502)
    return [p for p in (project_summary(r) for r in rows) if p and isinstance(p.get("id"), str)]


def _now():
    import time

    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _quick_markers(path):
    """Markers for one folder using a single bounded listing."""
    try:
        with os.scandir(path) as it:
            entries = list(it)
    except OSError:
        return []
    markers, _ = _markers_in(path, entries)
    return markers


def register_project(api, company, payload):
    """Register a chosen local folder under the right Paperclip project.

    Re-running with the same folder returns the existing record. A folder is never
    overwritten, deleted or executed. No file content and no secret is sent.
    """
    _fields(payload, ("companyId", "path", "name", "paperclipProjectId", "createNew"))
    display_path, path_key = validate_directory(payload.get("path"))
    name = _text(payload.get("name") or os.path.basename(display_path.rstrip("\\/")) or display_path,
                 "err.projectName", 120)
    target_id = payload.get("paperclipProjectId") or ""
    if target_id and not isinstance(target_id, str):
        _reject(Message("err.fields"))
    if target_id:
        target_id = _text(target_id, "err.projectName", 100)
    create_new = payload.get("createNew", False)
    if not isinstance(create_new, bool):
        _reject(Message("err.fields"))
    registry = load_registry()
    for row in registry["projects"]:
        if row.get("companyId") == company and row["pathKey"] == path_key:
            return {"project": public_record(row), "existing": True, "paperclipCreated": False}
    if target_id:
        for row in registry["projects"]:
            if (
                row.get("companyId") == company
                and row.get("paperclipProjectId") == target_id
                and row["pathKey"] != path_key
            ):
                _reject(Message("err.projectBound"), 409)
    try:
        board_projects = fetch_projects(api, company)
    except PaperclipError as exc:
        if isinstance(exc.args[0] if exc.args else None, Message) and exc.status in (401, 403, 503, 502):
            raise
        _reject(Message("err.projectList"), 502)
    chosen = None
    created = False
    if target_id:
        chosen = next((p for p in board_projects if p.get("id") == target_id), None)
        if not chosen:
            _reject(Message("err.projectMissing"), 409)
    else:
        chosen = next((p for p in board_projects if (p.get("name") or "").strip().casefold() == name.casefold()), None)
        if chosen is None:
            key = "desk-project:" + hashlib.sha256((company + "|" + path_key).encode("utf-8")).hexdigest()[:32]
            created_row = api(
                "/api/companies/" + quote(company, safe="") + "/projects",
                "POST",
                data={
                    "name": name,
                    "description": "Local workspace project registered by Team Desk.",
                    "status": "in_progress",
                    "idempotencyKey": key,
                },
            )
            chosen = project_summary(created_row)
            if not chosen or not isinstance(chosen.get("id"), str) or not chosen["id"]:
                _reject(Message("err.projectCreate"), 502)
            created = True
    now = _now()
    record = {
        "id": uuid.uuid4().hex[:16],
        "companyId": company,
        "paperclipProjectId": chosen["id"],
        "paperclipProjectName": chosen.get("name") or name,
        "name": name,
        "path": display_path,
        "pathKey": path_key,
        "markers": _quick_markers(display_path),
        "createdAt": now,
        "updatedAt": now,
    }
    registry["projects"].append(record)
    _save_registry(registry)
    return {"project": public_record(record), "existing": False, "paperclipCreated": created, "paperclipProject": chosen}


def relocate_project(payload, company):
    """Point an existing local record at a moved folder, keeping its Paperclip project."""
    _fields(payload, ("companyId", "id", "path"))
    record_id = _text(payload.get("id"), "err.projectName", 64)
    display_path, path_key = validate_directory(payload.get("path"))
    registry = load_registry()
    row = next((r for r in registry["projects"] if r["id"] == record_id and r.get("companyId") == company), None)
    if not row:
        _reject(Message("err.projectMissing"), 404)
    for other in registry["projects"]:
        if other is row:
            continue
        if other.get("companyId") == company and other["pathKey"] == path_key:
            _reject(Message("err.pathTaken"), 409)
    row["path"] = display_path
    row["pathKey"] = path_key
    row["markers"] = _quick_markers(display_path)
    row["updatedAt"] = _now()
    _save_registry(registry)
    return {"project": public_record(row), "relocated": True}
