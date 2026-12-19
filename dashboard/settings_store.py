"""Grouped local desk settings with a protected local secret store.

Non-secret settings live in dashboard/state/settings.json. Secret values
(Paperclip API key, OpenClaw API key) are stored encrypted with Windows DPAPI in
dashboard/state/secrets.dpapi (on other systems a user-only local file) and are
never returned by any API, included in settings JSON, written to diagnostics or
copied into exports. Legacy plaintext keys found in dashboard/.env are migrated
once into the protected store and removed from .env. A one-step revert restores
the previous settings and the previous encrypted secret snapshot; it never makes
another plaintext copy of a key.
"""

import ctypes
import json
import os
import stat
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

from desk_text import Message
from paperclip_client import PaperclipError, is_loopback

from storage_root import dashboard_paths

STATE_DIR, ENV_PATH = dashboard_paths()
SETTINGS_FILE = "settings.json"
BACKUP_FILE = "settings.bak.json"
SECRETS_FILE = "secrets.dpapi"
SECRETS_BACKUP_FILE = "secrets.bak.dpapi"
OLD_PLAINTEXT_BACKUP = ".secrets.bak"
MAX_RECENT = 8

SECRET_KEYS = {
    "paperclipApiKey": "PAPERCLIP_API_KEY",
    "openclawApiKey": "OPENCLAW_API_KEY",
}
ENV_DEFAULTS = {
    ("paperclip", "url"): ("PAPERCLIP_API_URL", "http://127.0.0.1:3100"),
    ("paperclip", "companyId"): ("PAPERCLIP_COMPANY_ID", ""),
    ("herdr", "executable"): ("HERDR_DESK_EXE", ""),
    ("openclaw", "endpoint"): ("OPENCLAW_API_URL", ""),
    ("openclaw", "model"): ("OPENCLAW_MODEL", ""),
}
FIXED_EXECUTION = {
    "confirmRelease": True,
    "scheduledRuns": False,
    "automaticRuns": False,
    "maxConcurrentRuns": 1,
}


def _reject(message, status=400):
    raise PaperclipError(message, status)


def _now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _settings_path():
    return STATE_DIR / SETTINGS_FILE


def _settings_backup_path():
    return STATE_DIR / BACKUP_FILE


def _secrets_path():
    return STATE_DIR / SECRETS_FILE


def _secrets_backup_path():
    return STATE_DIR / SECRETS_BACKUP_FILE


# --- Windows DPAPI protection -------------------------------------------------


class _DataBlob(ctypes.Structure):
    _fields_ = [("cbData", ctypes.c_uint32), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _dpapi_available():
    return os.name == "nt"


def _dpapi_call(protect, data):
    """Encrypt or decrypt bytes for the current Windows user with DPAPI."""
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    blob_p = ctypes.POINTER(_DataBlob)
    if protect:
        fn = crypt32.CryptProtectData
        fn.argtypes = [blob_p, ctypes.c_wchar_p, blob_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32, blob_p]
    else:
        fn = crypt32.CryptUnprotectData
        fn.argtypes = [blob_p, ctypes.c_void_p, blob_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32, blob_p]
    fn.restype = ctypes.c_int
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    buffer = ctypes.create_string_buffer(data, len(data))
    source = _DataBlob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char)))
    target = _DataBlob()
    label = "Cyrus Asha Tech Team Desk" if protect else None
    ok = fn(ctypes.byref(source), label, None, None, None, 0, ctypes.byref(target))
    if not ok:
        raise OSError("DPAPI protection failed")
    try:
        return ctypes.string_at(target.pbData, target.cbData)
    finally:
        kernel32.LocalFree(ctypes.cast(target.pbData, ctypes.c_void_p))


def _encode_store(values):
    """Return file bytes for a secret dict (DPAPI on Windows)."""
    payload = json.dumps(values, ensure_ascii=False).encode("utf-8")
    if _dpapi_available():
        return b"DPAPI1\n" + _dpapi_call(True, payload)
    return b"LOCAL1\n" + payload


def _decode_store(data):
    """Decode file bytes into a secret dict; damaged data yields no secrets."""
    if not data:
        return {}
    try:
        if data.startswith(b"DPAPI1\n"):
            raw = _decode_with_dpapi(data[7:])
        elif data.startswith(b"LOCAL1\n"):
            raw = data[7:]
        else:
            raw = data
        value = json.loads(raw.decode("utf-8"))
    except (OSError, ValueError, UnicodeError):
        return {}
    if not isinstance(value, dict):
        return {}
    return {
        name: item
        for name, item in value.items()
        if name in SECRET_KEYS.values() and isinstance(item, str) and item.strip()
    }


def _decode_with_dpapi(blob):
    if not _dpapi_available():
        raise OSError("DPAPI unavailable")
    return _dpapi_call(False, blob)


def _load_secrets():
    path = _secrets_path()
    if not path.is_file():
        return {}
    try:
        data = path.read_bytes()
    except OSError:
        return {}
    return _decode_store(data)


def _save_secrets(values):
    path = _secrets_path()
    cleaned = {
        k: v.strip()
        for k, v in (values or {}).items()
        if k in SECRET_KEYS.values() and isinstance(v, str) and v.strip()
    }
    if not cleaned:
        if path.exists():
            try:
                path.unlink()
            except OSError:
                pass
        return
    _atomic_write_bytes(path, _encode_store(cleaned), private=True)


def _valid_http_url(value, limit=400):
    if not isinstance(value, str) or len(value) > limit or not value.strip():
        return False
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in value):
        return False
    try:
        parsed = urlparse(value.strip())
    except ValueError:
        return False
    return (
        parsed.scheme in ("http", "https")
        and bool(parsed.hostname)
        and parsed.username is None
        and parsed.password is None
        and not parsed.query
        and not parsed.fragment
    )


def _single_line(value, limit):
    if (
        not isinstance(value, str)
        or len(value) > limit
        or any(ord(ch) < 32 or ord(ch) == 127 for ch in value)
    ):
        return False
    try:
        value.encode("utf-8")
    except UnicodeError:
        return False
    return True


def _defaults():
    result = {"paths": {"scanRoots": [], "recent": []}, "paperclip": {}, "herdr": {}, "openclaw": {}}
    for (group, key), (env_name, fallback) in ENV_DEFAULTS.items():
        result[group][key] = os.environ.get(env_name, fallback) or fallback
    return result


def _merge(raw):
    base = _defaults()
    if not isinstance(raw, dict):
        return base
    paths = raw.get("paths")
    if isinstance(paths, dict):
        if isinstance(paths.get("scanRoots"), list):
            base["paths"]["scanRoots"] = [
                p for p in paths["scanRoots"] if isinstance(p, str) and p.strip()
            ][:10]
        if isinstance(paths.get("recent"), list):
            base["paths"]["recent"] = [
                p for p in paths["recent"] if isinstance(p, str) and p.strip()
            ][:MAX_RECENT]
    for group in ("paperclip", "herdr", "openclaw"):
        values = raw.get(group)
        if isinstance(values, dict):
            for key in base[group]:
                if isinstance(values.get(key), str):
                    base[group][key] = values[key]
    # Execution policy is fixed for this local version and never read from the file.
    return base


def effective():
    """Internal effective settings (non-secret only). Never send this directly."""
    path = _settings_path()
    if path.is_file():
        try:
            data = json.loads(path.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            data = None
        return _merge(data)
    return _defaults()


def _env_lines():
    path = ENV_PATH
    if not path.is_file():
        return []
    try:
        return path.read_text(encoding="utf-8-sig").splitlines()
    except OSError:
        return []


def _env_value(key):
    value = None
    for raw in _env_lines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, _, rest = line.partition("=")
        if name.strip() == key:
            value = rest.strip().strip('"').strip("'")
    return value


def _atomic_write(path, text, private=False):
    _atomic_write_bytes(path, text.encode("utf-8"), private=private)


def _atomic_write_bytes(path, body, private=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    handle = tempfile.NamedTemporaryFile(
        "wb", dir=str(path.parent), delete=False, prefix="." + path.name + "-", suffix=".tmp"
    )
    try:
        handle.write(body)
        handle.close()
        if private and os.name != "nt":
            try:
                os.chmod(handle.name, stat.S_IRUSR | stat.S_IWUSR)
            except OSError:
                pass
        os.replace(handle.name, path)
    finally:
        if not handle.closed:
            handle.close()
        if os.path.exists(handle.name):
            try:
                os.unlink(handle.name)
            except OSError:
                pass


def _write_env_without_secrets(lines):
    """Rewrite the local .env without any plaintext secret lines."""
    body = "\n".join(lines).rstrip("\n")
    _atomic_write(ENV_PATH, body + ("\n" if body else ""), private=True)


def migrate_legacy_secrets():
    """Move plaintext keys from dashboard/.env into the protected secret store.

    Idempotent: an already migrated store is only synced to the process
    environment. The plaintext .env lines and the old plaintext backup are
    removed so no extra copy of a key remains.
    """
    lines = _env_lines()
    found = {}
    remaining = []
    removed = False
    for raw in lines:
        stripped = raw.strip()
        if stripped and not stripped.startswith("#") and "=" in stripped:
            name, _, rest = stripped.partition("=")
            name = name.strip()
            if name in SECRET_KEYS.values():
                value = rest.strip().strip('"').strip("'")
                if value:
                    found[name] = value
                removed = True
                continue
        remaining.append(raw)
    secrets = _load_secrets()
    changed = False
    for name, value in found.items():
        if name not in secrets:
            secrets[name] = value
            changed = True
    if changed:
        _save_secrets(secrets)
    if removed:
        _write_env_without_secrets(remaining)
    old_backup = STATE_DIR / OLD_PLAINTEXT_BACKUP
    if old_backup.exists():
        try:
            old_backup.unlink()
        except OSError:
            pass
    for name in SECRET_KEYS.values():
        if secrets.get(name):
            os.environ[name] = secrets[name]
        else:
            # A key that was only in .env is now in the store; do not keep stale env.
            pass
    return secrets


def secret_value(env_name):
    """Read one secret from the protected store, with process env as fallback."""
    if env_name in SECRET_KEYS.values():
        value = _load_secrets().get(env_name)
        if value:
            return value
    return (os.environ.get(env_name) or "").strip()


def _secret_configured(env_name):
    return bool(secret_value(env_name))


def public_snapshot():
    """Client-safe settings snapshot. Secret values never appear here."""
    migrate_legacy_secrets()
    current = effective()
    return {
        "groups": {
            "paths": {
                "scanRoots": current["paths"]["scanRoots"],
                "recent": current["paths"]["recent"],
            },
            "paperclip": {
                "url": current["paperclip"]["url"],
                "companyId": current["paperclip"]["companyId"],
                "apiKeyConfigured": _secret_configured("PAPERCLIP_API_KEY"),
            },
            "herdr": {"executable": current["herdr"]["executable"]},
            "openclaw": {
                "endpoint": current["openclaw"]["endpoint"],
                "model": current["openclaw"]["model"],
                "apiKeyConfigured": _secret_configured("OPENCLAW_API_KEY"),
            },
            "execution": dict(FIXED_EXECUTION),
        },
        "updatedAt": _updated_at(),
    }


def _updated_at():
    path = _settings_path()
    try:
        return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(path.stat().st_mtime))
    except OSError:
        return ""


def _backup():
    """Keep one previous settings + encrypted secret snapshot for an explicit revert."""
    state = STATE_DIR
    state.mkdir(parents=True, exist_ok=True)
    current = _settings_path()
    backup = _settings_backup_path()
    if current.is_file():
        shutil_copy(current, backup)
    else:
        # An empty snapshot means "no settings file"; revert removes the file.
        _atomic_write_bytes(backup, b"")
    secret_file = _secrets_path()
    secret_backup = _secrets_backup_path()
    if secret_file.is_file():
        shutil_copy(secret_file, secret_backup)
    else:
        _atomic_write_bytes(secret_backup, b"")


def shutil_copy(source, target):
    """Copy bytes atomically without importing shutil for a one-liner."""
    _atomic_write_bytes(target, source.read_bytes(), private=True)


def record_recent_path(path):
    """Remember one valid scan root locally (non-secret, Git-ignored)."""
    if not isinstance(path, str) or not path.strip() or len(path) > 500:
        return effective()["paths"]["recent"]
    value = os.path.abspath(os.path.expanduser(path.strip()))
    current = effective()
    key = os.path.normcase(value)
    recent = [p for p in current["paths"].get("recent", []) if os.path.normcase(p) != key]
    recent.insert(0, value)
    recent = recent[:MAX_RECENT]
    current["paths"]["recent"] = recent
    stored = {k: current[k] for k in ("paths", "paperclip", "herdr", "openclaw")}
    _atomic_write(_settings_path(), json.dumps(stored, ensure_ascii=False, indent=2))
    return recent


def update_settings(payload):
    """Validate and save grouped non-secret settings; secrets go only to protected store."""
    if not isinstance(payload, dict) or set(payload) - {"paths", "paperclip", "herdr", "openclaw", "execution"}:
        _reject(Message("err.fields"))
    migrate_legacy_secrets()
    current = effective()
    secret_updates = {}
    if "paths" in payload:
        group = payload["paths"]
        if not isinstance(group, dict) or set(group) - {"scanRoots"}:
            _reject(Message("err.fields"))
        roots = group.get("scanRoots")
        if not isinstance(roots, list) or len(roots) > 10:
            _reject(Message("err.scanRoots"))
        cleaned, seen = [], set()
        for item in roots:
            if not isinstance(item, str) or not item.strip() or len(item) > 500:
                _reject(Message("err.scanRoots"))
            if any(ord(ch) < 32 or ord(ch) == 127 for ch in item):
                _reject(Message("err.scanRoots"))
            path = os.path.abspath(os.path.expanduser(item.strip()))
            if not os.path.isabs(item.strip()) or not os.path.isdir(path):
                _reject(Message("err.scanRoots"))
            key = os.path.normcase(os.path.realpath(path))
            if key not in seen:
                seen.add(key)
                cleaned.append(path)
        current["paths"]["scanRoots"] = cleaned
    if "paperclip" in payload:
        group = payload["paperclip"]
        if not isinstance(group, dict) or set(group) - {"url", "companyId", "apiKey", "clearApiKey"}:
            _reject(Message("err.fields"))
        if "url" in group:
            if not _valid_http_url(group["url"], 300):
                _reject(Message("err.url"))
            current["paperclip"]["url"] = group["url"].strip().rstrip("/")
        if "companyId" in group:
            value = group["companyId"]
            if not isinstance(value, str) or len(value) > 100 or not all(
                ch.isalnum() or ch in "._:-" for ch in value.strip()
            ):
                _reject(Message("err.fieldText", field=Message("field.companyId"), limit=100))
            current["paperclip"]["companyId"] = value.strip()
        if "clearApiKey" in group and not isinstance(group["clearApiKey"], bool):
            _reject(Message("err.fields"))
        if group.get("apiKey") and group.get("clearApiKey"):
            _reject(Message("err.fields"))
        if "apiKey" in group and group["apiKey"] not in ("", None):
            if not _single_line(group["apiKey"], 500) or not group["apiKey"].strip():
                _reject(Message("err.secretFormat"))
            secret_updates["PAPERCLIP_API_KEY"] = group["apiKey"].strip()
        elif group.get("clearApiKey"):
            secret_updates["PAPERCLIP_API_KEY"] = None
    if "herdr" in payload:
        group = payload["herdr"]
        if not isinstance(group, dict) or set(group) - {"executable"}:
            _reject(Message("err.fields"))
        if "executable" in group:
            value = group["executable"]
            if value == "":
                current["herdr"]["executable"] = ""
            else:
                if (
                    not isinstance(value, str)
                    or len(value) > 500
                    or not _single_line(value, 500)
                    or not os.path.isabs(value.strip())
                ):
                    _reject(Message("err.herdrExe"))
                candidate = Path(value.strip())
                expected = ("herdr.exe",) if os.name == "nt" else ("herdr", "herdr.exe")
                if candidate.name.casefold() not in expected or not candidate.is_file():
                    _reject(Message("err.herdrExe"))
                current["herdr"]["executable"] = str(candidate)
    if "openclaw" in payload:
        group = payload["openclaw"]
        if not isinstance(group, dict) or set(group) - {"endpoint", "model", "apiKey", "clearApiKey"}:
            _reject(Message("err.fields"))
        if "endpoint" in group:
            value = group["endpoint"]
            if value == "":
                current["openclaw"]["endpoint"] = ""
            elif not _valid_http_url(value):
                _reject(Message("err.endpoint"))
            else:
                current["openclaw"]["endpoint"] = value.strip().rstrip("/")
        if "model" in group:
            value = group["model"]
            if not isinstance(value, str) or len(value) > 120 or not _single_line(value, 120):
                _reject(Message("err.fieldText", field=Message("field.model"), limit=120))
            current["openclaw"]["model"] = value.strip()
        if "clearApiKey" in group and not isinstance(group["clearApiKey"], bool):
            _reject(Message("err.fields"))
        if group.get("apiKey") and group.get("clearApiKey"):
            _reject(Message("err.fields"))
        if "apiKey" in group and group["apiKey"] not in ("", None):
            if not _single_line(group["apiKey"], 500) or not group["apiKey"].strip():
                _reject(Message("err.secretFormat"))
            secret_updates["OPENCLAW_API_KEY"] = group["apiKey"].strip()
        elif group.get("clearApiKey"):
            secret_updates["OPENCLAW_API_KEY"] = None
    if "execution" in payload:
        group = payload["execution"]
        if not isinstance(group, dict) or set(group) - set(FIXED_EXECUTION):
            _reject(Message("err.fields"))
        if group.get("scheduledRuns") is True or group.get("automaticRuns") is True:
            _reject(Message("err.noScheduler"), 409)
        if group.get("confirmRelease") is False:
            _reject(Message("err.confirmRequired"), 409)
        for key in ("scheduledRuns", "automaticRuns"):
            if key in group and group[key] is not False:
                _reject(Message("err.fields"))
        if "confirmRelease" in group and group["confirmRelease"] is not True:
            _reject(Message("err.fields"))
    _backup()
    stored = {k: current[k] for k in ("paths", "paperclip", "herdr", "openclaw")}
    _atomic_write(_settings_path(), json.dumps(stored, ensure_ascii=False, indent=2))
    if secret_updates:
        secrets = _load_secrets()
        for env_name, value in secret_updates.items():
            if value:
                secrets[env_name] = value
                os.environ[env_name] = value
            else:
                secrets.pop(env_name, None)
                os.environ.pop(env_name, None)
        _save_secrets(secrets)
    return public_snapshot()


def revert_settings():
    """Restore the previous settings snapshot and encrypted secret snapshot."""
    backup = _settings_backup_path()
    secret_backup = _secrets_backup_path()
    if not backup.is_file() and not secret_backup.is_file():
        _reject(Message("err.noBackup"), 409)
    if backup.is_file():
        text = backup.read_text(encoding="utf-8-sig")
        if text.strip():
            _atomic_write(_settings_path(), text)
        elif _settings_path().exists():
            _settings_path().unlink()
    if secret_backup.is_file():
        data = secret_backup.read_bytes()
        for key in SECRET_KEYS.values():
            os.environ.pop(key, None)
        if data:
            restored = _decode_store(data)
            _atomic_write_bytes(_secrets_path(), data, private=True)
            for key, value in restored.items():
                os.environ[key] = value
        elif _secrets_path().exists():
            _secrets_path().unlink()
    for path in (backup, secret_backup):
        if path.exists():
            path.unlink()
    return public_snapshot()


# --- OpenClaw probe -----------------------------------------------------------

NO_REDIRECT_OPENER = None


def _opener_for(parsed):
    class _NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            return None

    if is_loopback(parsed.hostname or ""):
        return urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())
    return urllib.request.build_opener(_NoRedirect())


def _openclaw_request(url, *, method="GET", body=None, key="", timeout=5):
    """One bounded JSON request; returns (status, parsed-or-None, error-kind)."""
    parsed = urlparse(url)
    headers = {"Accept": "application/json"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    data = None
    if body is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, headers=headers, method=method, data=data)
    opener = _opener_for(parsed)
    try:
        with opener.open(req, timeout=timeout) as response:
            raw = response.read(65536)
            try:
                parsed_body = json.loads(raw.decode("utf-8")) if raw else {}
            except (ValueError, UnicodeError):
                parsed_body = None
            return response.status, parsed_body, None
    except urllib.error.HTTPError as exc:
        code = exc.code
        try:
            raw = exc.read(4096)
            parsed_body = json.loads(raw.decode("utf-8")) if raw else None
        except (OSError, ValueError, UnicodeError):
            parsed_body = None
        exc.close()
        return code, parsed_body, "http"
    except (urllib.error.URLError, OSError, ValueError):
        return None, None, "unreachable"


def _model_ids(body):
    rows = None
    if isinstance(body, dict):
        rows = body.get("data") if isinstance(body.get("data"), list) else body.get("models")
    if not isinstance(rows, list):
        return []
    ids = []
    for row in rows:
        if isinstance(row, dict):
            value = row.get("id") or row.get("name")
            if isinstance(value, str) and value.strip():
                ids.append(value.strip())
        elif isinstance(row, str) and row.strip():
            ids.append(row.strip())
    return ids


def _model_matches(configured, ids):
    wanted = configured.strip().casefold()
    tail = wanted.split("/")[-1]
    for item in ids:
        value = item.casefold()
        if value == wanted or value.split("/")[-1] == tail:
            return True
    return False


def test_openclaw(run_test=False):
    """Probe OpenClaw honestly in three separate states.

    Returns a dict with apiReachable (HTTP answered), modelAccess (configured
    model present in /v1/models) and testRun (an explicit completion request was
    verified). ``ok`` is True only when all three are True. /v1/models alone is
    never reported as ready.
    """
    current = effective()["openclaw"]
    endpoint = current["endpoint"].strip()
    model = current["model"].strip()
    key = secret_value("OPENCLAW_API_KEY")
    result = {
        "ok": False,
        "apiReachable": False,
        "modelAccess": None,
        "testRun": None,
        "model": model,
        "apiKeyConfigured": bool(key),
        "message": Message("conn.notConfigured"),
    }
    if not endpoint:
        return result
    if not _valid_http_url(endpoint):
        result["message"] = Message("err.endpoint")
        return result

    status, body, kind = _openclaw_request(endpoint.rstrip("/") + "/v1/models", key=key, timeout=5)
    if kind == "unreachable" or status is None:
        result["message"] = Message("conn.openclawUnreachable")
        return result
    result["apiReachable"] = True
    if status in (401, 403):
        result["modelAccess"] = False
        result["testRun"] = False if run_test else None
        result["message"] = Message("conn.openclawAuth", status=str(status))
        return result
    if status >= 400 or body is None:
        result["message"] = Message("conn.openclawHttp", status=str(status or "?"))
        if run_test:
            result["testRun"] = False
        return result
    ids = _model_ids(body)
    if not model:
        result["modelAccess"] = None
        result["message"] = Message("conn.openclawModelMissing")
    elif ids and not _model_matches(model, ids):
        result["modelAccess"] = False
        result["message"] = Message("conn.openclawModelDenied", model=model)
    elif not ids:
        result["modelAccess"] = None
        result["message"] = Message("conn.openclawModelsEmpty")
    else:
        result["modelAccess"] = True

    if run_test:
        if result["modelAccess"] is not True:
            result["testRun"] = False
            return result
        status, body, kind = _openclaw_request(
            endpoint.rstrip("/") + "/v1/chat/completions",
            method="POST",
            body={
                "model": model,
                "messages": [{"role": "user", "content": "Reply with OK."}],
                "max_tokens": 1,
                "stream": False,
            },
            key=key,
            timeout=20,
        )
        verified = False
        if kind is None and status is not None and 200 <= status < 300 and isinstance(body, dict):
            verified = bool(body.get("choices")) or isinstance(body.get("id"), str)
        result["testRun"] = verified
        if verified:
            result["ok"] = True
            result["message"] = Message("conn.openclawVerified", model=model)
        else:
            if status in (401, 403):
                result["message"] = Message("conn.openclawAuth", status=str(status))
            elif status is None:
                result["message"] = Message("conn.openclawUnreachable")
            elif status >= 400:
                result["message"] = Message("conn.openclawHttp", status=str(status))
            else:
                result["message"] = Message("conn.openclawRunBad", model=model)
        return result

    # Without an explicit verified run, /v1/models is never reported as ready.
    result["ok"] = False
    if result["modelAccess"] is True:
        result["message"] = Message("conn.openclawModelOkNoRun", model=model)
    return result


def secrets_backend_name():
    """Human-readable name of the local secret protection in use."""
    if _dpapi_available():
        return "Windows DPAPI secrets (current Windows user)"
    return "local user-only secrets file (data folder)"
