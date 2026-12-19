"""Run explicitly configured noninteractive Windows CLIs in a fresh Herdr terminal."""
import base64
import json
import os
import re
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path

from storage_root import MARKER, is_link, root_from_env

PROFILE_ID = re.compile(r"[a-z][a-z0-9_-]{0,39}\Z")
PANE = re.compile(r"[a-zA-Z0-9:._-]{1,100}\Z")
WRAPPER = Path(__file__).resolve()
BUDGET = 1680
OUTPUT_LIMIT = 65536


def managed_root():
    root = root_from_env()
    if not root or not (root / MARKER).is_file():
        raise ValueError("Managed Herdr requires a prepared Team Desk data folder.")
    for path in (root / "dashboard", root / "dashboard" / "herdr-runs"):
        if path.exists() and (is_link(path) or not path.is_dir()):
            raise ValueError("Managed Herdr needs a physical data folder.")
    return root / "dashboard"


def profiles():
    """Read local administrator profiles, never accept executable/argv from HTTP."""
    path = managed_root() / "herdr-profiles.json"
    if not path.exists():
        return {}
    if is_link(path) or not path.is_file() or path.stat().st_size > 32768:
        raise ValueError("Invalid local Herdr profile file.")
    result = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(result, dict) or len(result) > 30:
        raise ValueError("Invalid local Herdr profile catalog.")
    for key, entry in result.items():
        if not PROFILE_ID.fullmatch(key) or not isinstance(entry, dict) or set(entry) != {
            "label", "executable", "args", "cwd"
        }:
            raise ValueError("Invalid local Herdr profile entry.")
        label, args = entry["label"], entry["args"]
        if not isinstance(label, str) or not label.strip() or len(label) > 80 or any(
            ord(c) < 32 for c in label
        ) or not isinstance(args, list) or len(args) > 40 or not all(
            isinstance(arg, str) and len(arg) <= 1024 and "\0" not in arg for arg in args
        ):
            raise ValueError("Invalid local Herdr profile label or arguments.")
        for field in ("executable", "cwd"):
            value = entry[field]
            if not isinstance(value, str) or not Path(value).is_absolute() or Path(value).drive.startswith("\\\\"):
                raise ValueError("Herdr profiles require absolute local paths.")
        exe, cwd = Path(entry["executable"]), Path(entry["cwd"])
        if not exe.is_file() or not cwd.is_dir() or (os.name == "nt" and exe.suffix.casefold() != ".exe"):
            raise ValueError("Herdr profiles require an existing executable and working folder.")
    return result


def profile(profile_id):
    if os.name != "nt":
        raise ValueError("Managed Herdr launches currently require Windows.")
    if not isinstance(profile_id, str) or not PROFILE_ID.fullmatch(profile_id):
        raise ValueError("Invalid Herdr profile ID.")
    entry = profiles().get(profile_id)
    if not entry:
        raise ValueError("Herdr profile not found in the local profile catalog.")
    return entry


def minimal_env():
    allowed = {
        "PATH", "PATHEXT", "SYSTEMROOT", "WINDIR", "SYSTEMDRIVE", "COMSPEC", "USERPROFILE",
        "HOMEDRIVE", "HOMEPATH", "USERNAME", "USERDOMAIN", "APPDATA", "LOCALAPPDATA",
        "PROGRAMFILES", "PROGRAMFILES(X86)", "PROGRAMDATA", "TEMP", "TMP", "LANG", "TERM",
    }
    return {k: v for k, v in os.environ.items() if k.upper() in allowed}


def _stop(binary, session, env):
    for action in ("stop", "delete"):
        try:
            subprocess.run([binary, "session", action, session], env=env,
                           capture_output=True, stdin=subprocess.DEVNULL, timeout=10, check=False)
        except (OSError, subprocess.TimeoutExpired):
            pass


def run_managed(profile_id, task):
    """Start Herdr on demand and accept success only from the local supervisor."""
    from herdr_worker import cli_text, herdr, herdr_binary

    entry = profile(profile_id)
    binary = herdr_binary()
    parent = managed_root() / "herdr-runs"
    parent.mkdir(exist_ok=True)
    run = parent / uuid.uuid4().hex
    run.mkdir()
    session = "desk-managed-" + run.name[:24]
    env = minimal_env()
    system_root = Path(env.get("SystemRoot", env.get("SYSTEMROOT", r"C:\Windows")))
    pwsh = system_root / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    if not pwsh.is_file():
        raise RuntimeError("Windows PowerShell is unavailable.")
    (run / "job.json").write_text(json.dumps({"profile": entry, "input": task}), encoding="utf-8")
    process = None
    try:
        process = subprocess.Popen(
            [binary, "--session=" + session, "server"], env=env, stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        for _ in range(30):
            try:
                herdr("workspace", "list", session=session, timeout=2)
                break
            except RuntimeError:
                if process.poll() is not None:
                    raise RuntimeError("Herdr server stopped during startup.") from None
                time.sleep(.25)
        else:
            raise RuntimeError("Herdr server is not responding.")
        workspace = herdr("workspace", "create", "--cwd", str(run), "--label", "Team Desk run",
                          "--no-focus", session=session)
        pane = workspace.get("root_pane") or {}
        pane_id = pane.get("pane_id")
        if not isinstance(pane_id, str) or not PANE.fullmatch(pane_id) or not pane.get("terminal_id"):
            raise RuntimeError("Herdr did not create a confirmed terminal.")
        def quote(value):
            return "'" + str(value).replace("'", "''") + "'"
        # No issue text, board ID, credentials or configurable shell code on argv.
        # The fixed supervisor and its private job directory are opaque to the CLI.
        code = f"& {quote(sys.executable)} -E -s {quote(WRAPPER)} --run-job {quote(run)}"
        encoded = base64.b64encode(code.encode("utf-16-le")).decode("ascii")
        cli_text("pane", "run", pane_id, str(pwsh), "-NoLogo", "-NoProfile", "-NonInteractive",
              "-EncodedCommand", encoded, session=session)
        deadline = time.monotonic() + BUDGET + 20
        while time.monotonic() < deadline:
            result_file = run / "result.json"
            if result_file.is_file():
                if json.loads(result_file.read_text(encoding="utf-8")) != {"exitCode": 0}:
                    raise RuntimeError(f"Managed Herdr program failed. Local run: {run.name}.")
                return run.name
            if process.poll() is not None:
                raise RuntimeError("Managed Herdr server exited before the result.")
            time.sleep(.5)
        raise RuntimeError("Managed Herdr produced no verified result; work was left open.")
    finally:
        if process is not None:
            _stop(binary, session, env)
            if process.poll() is None:
                process.terminate()
        (run / "job.json").unlink(missing_ok=True)


def _run_job(run):
    """Fixed supervisor; pass task as UTF-8 stdin and retain at most 64 KiB."""
    exit_code = None
    job_path = run / "job.json"
    job = json.loads(job_path.read_text(encoding="utf-8"))
    job_path.unlink()
    entry = job["profile"]
    try:
        with (run / "output.txt").open("wb") as output:
            child = subprocess.Popen([entry["executable"], *entry["args"]], cwd=entry["cwd"],
                                     env=minimal_env(), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.STDOUT)
            try:
                input_written = threading.Event()

                def send_input():
                    try:
                        with child.stdin:
                            child.stdin.write(job["input"].encode("utf-8"))
                        input_written.set()
                    except OSError:
                        pass

                def drain():
                    remaining = OUTPUT_LIMIT
                    try:
                        for chunk in iter(lambda: child.stdout.read(8192), b""):
                            if remaining:
                                written = min(remaining, len(chunk))
                                output.write(chunk[:written])
                                remaining -= written
                    except (ValueError, OSError):
                        return

                reader = threading.Thread(target=drain, daemon=True)
                writer = threading.Thread(target=send_input, daemon=True)
                reader.start()
                writer.start()
                try:
                    exit_code = child.wait(timeout=BUDGET)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait()
                writer.join(timeout=3)
                reader.join(timeout=3)
                if reader.is_alive() or not input_written.is_set():
                    exit_code = None
            finally:
                # The supervisor exits after writing the result. Its daemon reader
                # must not hold up a result when a rogue descendant keeps a pipe open.
                if child.poll() is None:
                    child.kill()
    finally:
        temp = run / "result.tmp"
        temp.write_text(json.dumps({"exitCode": exit_code}), encoding="utf-8")
        temp.replace(run / "result.json")


if __name__ == "__main__" and len(sys.argv) == 3 and sys.argv[1] == "--run-job":
    _run_job(Path(sys.argv[2]))
