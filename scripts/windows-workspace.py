"""Owner for Windows Team Desk: separate from the interactive console lifetime."""
import argparse
import ctypes
from datetime import datetime, timezone
from ctypes import wintypes
import hashlib
import json
import msvcrt
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import time
from urllib.parse import urlsplit
import uuid

PROJECT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT / "dashboard"))
from storage_root import physical_location, is_link as _is_link, MARKER


def is_link(path):
    try:
        return _is_link(path)
    except FileNotFoundError:
        return False

NO_WINDOW = subprocess.CREATE_NO_WINDOW
DETACHED = subprocess.DETACHED_PROCESS
KERNEL = ctypes.WinDLL("kernel32", use_last_error=True)
KERNEL.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
KERNEL.OpenProcess.restype = wintypes.HANDLE
KERNEL.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
KERNEL.WaitForSingleObject.restype = wintypes.DWORD
KERNEL.CloseHandle.argtypes = (wintypes.HANDLE,)
ACTIVE = 258


def free_port(port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as v4, \
         socket.socket(socket.AF_INET6, socket.SOCK_STREAM) as v6:
        for sock in (v4, v6):
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        v6.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 1)
        try:
            v4.bind(("0.0.0.0", port))
            v6.bind(("::", port))
        except OSError as exc:
            raise RuntimeError(f"Port {port} is occupied or cannot be verified. No second instance will start.") from exc



def prior_owner_gone(pid):
    handle = KERNEL.OpenProcess(0x00100000, False, pid)
    if handle:
        KERNEL.CloseHandle(handle)
        return False
    return ctypes.get_last_error() == 87


def recover_interrupted(receipt, db, pgctl, ports, *, herdr, session_name):
    """Caller holds the workspace owner lock. Never remove a PostgreSQL lock."""
    refusal = "Previous shutdown is unverified. No service was started."
    data = json.loads(receipt.read_text(encoding="utf-8"))
    pid = data.get("supervisorPid")
    api = data.get("apiPort")
    database = data.get("dbPort")
    if (data.get("version") != 1 or type(pid) is not int or not 0 < pid <= 0xFFFFFFFF
            or any(type(p) is not int or not 1 <= p <= 65535 for p in (api, database))
            or not prior_owner_gone(pid)):
        raise RuntimeError(refusal)
    KERNEL.GetTickCount64.argtypes = ()
    KERNEL.GetTickCount64.restype = ctypes.c_ulonglong
    boot = time.time() - KERNEL.GetTickCount64() / 1000
    before_boot = receipt.stat().st_mtime < boot - 2
    previous_session = data.get("herdrSession")
    if previous_session is not None and previous_session != session_name:
        raise RuntimeError(refusal + " The prior Herdr session does not match this workspace.")
    if not before_boot and previous_session:
        if not herdr:
            raise RuntimeError(refusal + " Cannot verify the old Herdr session. Open with Herdr enabled.")
        env = {k: v for k, v in os.environ.items()
               if not k.upper().startswith(("PAPERCLIP_", "HERDR_SESSION", "OPENCLAW_", "DATABASE_URL"))}
        inventory = subprocess.run([herdr, "session", "list", "--json"], stdin=subprocess.DEVNULL,
                                   capture_output=True, timeout=8, env=env, cwd=PROJECT,
                                   creationflags=NO_WINDOW)
        if inventory.returncode:
            raise RuntimeError(refusal + " Herdr could not report its sessions.")
        sessions = json.loads(inventory.stdout).get("sessions")
        if not isinstance(sessions, list) or any(
                not isinstance(item, dict) or (item.get("name") == previous_session
                                               and item.get("running") is not False)
                for item in sessions):
            raise RuntimeError(refusal + " The old Herdr session is running or could not be verified.")
    if not (db / "PG_VERSION").is_file() or not pgctl.is_file():
        raise RuntimeError(refusal + " Cannot verify the original database.")
    pg_lock = db / "postmaster.pid"
    stale_lock = None
    if is_link(pg_lock):
        raise RuntimeError(refusal + " PostgreSQL has a linked lock file.")
    if pg_lock.exists():
        with pg_lock.open("rb") as file:
            stale_lock = file.read(8193)
        lines = stale_lock.decode("utf-8").splitlines()
        try:
            if len(stale_lock) > 8192:
                raise ValueError("oversized lock")
            pg_pid, pg_started, pg_port = int(lines[0]), int(lines[2]), int(lines[3])
            if (not 0 < pg_pid <= 0xFFFFFFFF or pg_started <= 0 or pg_port != database
                    or Path(lines[1]).resolve() != db.resolve() or not prior_owner_gone(pg_pid)):
                raise ValueError("lock owner or scope is not safe")
        except (IndexError, ValueError) as exc:
            raise RuntimeError(refusal + " The PostgreSQL lock file could not be verified.") from exc
    result = subprocess.run([str(pgctl), "status", "-D", str(db)], stdin=subprocess.DEVNULL,
                            capture_output=True, timeout=12, creationflags=NO_WINDOW)
    if result.returncode != 3:
        raise RuntimeError(refusal + " PostgreSQL was not confirmed offline.")
    for port in sorted(set(ports) | {api, database}):
        free_port(port)
    archive = receipt.with_name("interrupted-" + ("before-reboot-" if before_boot else "same-boot-") +
                                uuid.uuid4().hex + ".json")
    receipt.rename(archive)
    print("Verified interrupted workspace is offline; restarting with its existing data.", flush=True)
    # Do not alter postmaster.pid ourselves. Only postgres may claim its own lock.
    return stale_lock


def parent_alive(handle):
    return KERNEL.WaitForSingleObject(handle, 0) == ACTIVE


def send_stop(proc):
    if proc and proc.poll() is None:
        try:
            proc.stdin.write(b"stop\n")
            proc.stdin.flush()
            proc.stdin.close()
        except OSError:
            pass


def wait_process(proc, seconds):
    if not proc:
        return None
    try:
        return proc.wait(timeout=seconds)
    except subprocess.TimeoutExpired:
        return None


def wait_ready(fn, parent, proc, timeout, name):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if proc.poll() is not None:
            raise RuntimeError(f"{name} exited during startup ({proc.returncode}). See its workspace log.")
        if not parent_alive(parent):
            raise InterruptedError("Launcher closed during startup.")
        if fn():
            return
        time.sleep(.25)
    raise RuntimeError(f"{name} did not become ready. See its workspace log.")


def scope(args):
    root = physical_location(args.root)
    if not (root / MARKER).is_file() or is_link(root / MARKER):
        raise RuntimeError("Choose a prepared Team Desk folder.")
    home = root / "paperclip"
    value = os.environ.get("PAPERCLIP_INSTANCE_ID", "").strip() or "default"
    if not re.fullmatch(r"[A-Za-z0-9_-]+", value):
        raise RuntimeError("Invalid Paperclip instance ID.")
    instance = home / "instances" / value
    config = instance / "config.json"
    db = instance / "db"
    if any(is_link(p) for p in (home, home / "instances", instance, config, db)):
        raise RuntimeError("Linked Paperclip data is not supported in managed mode.")
    raw = json.loads(config.read_text(encoding="utf-8-sig")) if config.is_file() else {}
    database = raw.get("database", {})
    if (database.get("mode", "embedded-postgres") != "embedded-postgres"
            or database.get("connectionString") or os.getenv("DATABASE_URL")):
        raise RuntimeError("Managed mode expects embedded PostgreSQL. Start external Paperclip separately and use -ExistingOnly.")
    if database.get("embeddedPostgresDataDir"):
        configured = Path(database["embeddedPostgresDataDir"])
        if not configured.is_absolute() or configured.resolve() != db.resolve():
            raise RuntimeError("Embedded PostgreSQL must live inside the selected Paperclip instance.")
    env_file = instance / ".env"
    for file in (env_file, PROJECT / ".env"):
        if is_link(file):
            raise RuntimeError("Linked Paperclip environment file is not supported.")
        if file.is_file() and re.search(r"(?m)^\s*(?:export\s+)?DATABASE_URL\s*=\s*\S",
                                         file.read_text(encoding="utf-8-sig")):
            raise RuntimeError("Managed mode does not open an external database from .env; use -ExistingOnly.")
    port = database.get("embeddedPostgresPort", 54329)
    if type(port) is not int or not 1 <= port <= 65535:
        raise RuntimeError("Invalid embedded PostgreSQL port.")
    if len({args.api_port, args.desk_port, port}) != 3:
        raise RuntimeError("Dashboard, Paperclip and PostgreSQL need distinct ports.")
    return root, home, instance, db, config, port


def worker(args):
    parent = KERNEL.OpenProcess(0x00100000, False, args.parent)
    if not parent:
        raise RuntimeError("Cannot verify launcher process. Nothing was started.")
    try:
        return managed(args, parent)
    finally:
        KERNEL.CloseHandle(parent)


def managed(args, parent):
    root, home, instance, db, config, db_port = scope(args)
    if not parent_alive(parent):
        return 130
    # Scope to canonical data root; a copied tree gets a different OS lock.
    support = root / "dashboard"
    state = support / "workspace-service"
    if is_link(support) or is_link(state):
        raise RuntimeError("Managed workspace state cannot use a junction or symlink.")
    state.mkdir(exist_ok=True)
    lockpath = state / "owner.lock"
    receipt = state / "unclean.json"
    if any(is_link(p) for p in (lockpath, receipt)):
        raise RuntimeError("Linked managed state is not supported.")
    with open(lockpath, "a+b") as lock:
        lock.seek(0)
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as exc:
            raise RuntimeError("This data folder already has a managed workspace running.") from exc
        pgctl = PROJECT / "node_modules/@embedded-postgres/windows-x64/native/bin/pg_ctl.exe"
        name = "team-desk-" + hashlib.sha256(os.fsencode(os.path.normcase(root))).hexdigest()[:12]
        stale_lock = None
        if receipt.exists():
            stale_lock = recover_interrupted(receipt, db, pgctl, (args.api_port, args.desk_port, db_port),
                                             herdr=args.herdr, session_name=name)
        pg_lock = db / "postmaster.pid"
        def stopped(verified_lock=None):
            if is_link(pg_lock):
                raise RuntimeError("A linked PostgreSQL lock will not be used.")
            if pg_lock.exists():
                with pg_lock.open("rb") as lock_file:
                    if verified_lock is None or lock_file.read(8193) != verified_lock:
                        raise RuntimeError("The selected database has an unverified lock; it was not removed.")
            for port in (args.api_port, args.desk_port, db_port):
                free_port(port)
        stopped(stale_lock)
        receipt.write_text(json.dumps({"version": 1, "supervisorPid": os.getpid(),
                                       "apiPort": args.api_port, "dbPort": db_port,
                                       "herdrSession": name if args.herdr else None}), encoding="utf-8")
        run = state / ("run-" + uuid.uuid4().hex)
        run.mkdir()
        print(f"Workspace logs: {run}", flush=True)
        env = os.environ.copy()
        env.update(PAPERCLIP_HOME=str(home), PAPERCLIP_CONFIG=str(config),
                   PORT=str(args.api_port), PAPERCLIP_OPEN_ON_LISTEN="false",
                   HEARTBEAT_SCHEDULER_ENABLED=os.environ.get("HEARTBEAT_SCHEDULER_ENABLED", "false"))
        # Never pass Node options or Paperclip provider secrets to Herdr.
        herdr_env = {k: v for k, v in os.environ.items()
                     if not k.upper().startswith(("PAPERCLIP_", "HERDR_SESSION", "OPENCLAW_", "DATABASE_URL"))}
        paperclip = dashboard = herdr = None
        pg_started = False
        pg_identity = None
        pghelper = PROJECT / "scripts/owned-postgres.mjs"
        def check_command(command, label, timeout=55):
            with (run / (label + ".log")).open("ab") as log:
                rc = subprocess.run(command, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                                    cwd=PROJECT, env=env, creationflags=NO_WINDOW, timeout=timeout).returncode
            if rc:
                raise RuntimeError(f"{label} failed (exit {rc}); see its workspace log.")
        def read_pg_identity():
            lines = pg_lock.read_text(encoding="utf-8").splitlines()
            if len(lines) < 4 or Path(lines[1]).resolve() != db.resolve() or int(lines[3]) != db_port:
                raise RuntimeError("PostgreSQL identity does not match this workspace's directory and port.")
            pid, started = int(lines[0]), int(lines[2])
            if pid <= 0 or started <= 0:
                raise RuntimeError("Invalid PostgreSQL identity.")
            return pid, started
        def default_config():
            value = {
                "$meta": {"version": 1, "source": "onboard", "updatedAt": datetime.now(timezone.utc).isoformat()},
                "database": {"mode": "embedded-postgres", "embeddedPostgresDataDir": str(db),
                             "embeddedPostgresPort": db_port, "backup": {"enabled": True, "dir": str(instance / "backups")}},
                "server": {"deploymentMode": "local_trusted", "exposure": "private", "bind": "loopback",
                           "host": "127.0.0.1", "port": args.api_port, "serveUi": True},
                "auth": {"baseUrlMode": "auto"},
                "logging": {"mode": "file", "logDir": str(instance / "logs")},
                "storage": {"provider": "local_disk", "localDisk": {"baseDir": str(instance / "data" / "storage")}},
                "secrets": {"provider": "local_encrypted",
                            "localEncrypted": {"keyFilePath": str(instance / "secrets" / "master.key")}},
            }
            instance.mkdir(parents=True, exist_ok=True)
            with config.open("x", encoding="utf-8") as descriptor:
                json.dump(value, descriptor, indent=2)
        def start(command, label, child_env, pipe=True):
            with (run / (label + ".log")).open("ab") as log:
                return subprocess.Popen(command, env=child_env, cwd=PROJECT,
                                        stdin=subprocess.PIPE if pipe else subprocess.DEVNULL,
                                        stdout=log, stderr=subprocess.STDOUT, creationflags=NO_WINDOW)
        def herdr_command(*parts):
            return subprocess.run([args.herdr, *parts], env=herdr_env, cwd=PROJECT,
                                  capture_output=True, timeout=8, creationflags=NO_WINDOW)
        def listed():
            result = herdr_command("session", "list", "--json")
            if result.returncode:
                raise RuntimeError("Cannot verify the local Herdr session inventory.")
            doc = json.loads(result.stdout)
            return next((s for s in doc["sessions"] if s.get("name") == name and s.get("running") is True), None)
        def healthy():
            try:
                info = json.loads((instance / "runtime-info.json").read_text(encoding="utf-8-sig"))
                if info.get("pid") != paperclip.pid:
                    return False
                if info.get("port") != args.api_port:
                    raise RuntimeError("Paperclip chose another port; the owned instance will be stopped.")
                if read_pg_identity() != pg_identity:
                    raise RuntimeError("Embedded PostgreSQL ownership changed during startup.")
            except (ValueError, OSError):
                return False
            probe = subprocess.run([sys.executable, "-B", str(PROJECT / "dashboard/app.py"),
                                    "--probe-paperclip", args.url, "--probe-timeout", "2"],
                                   env=env, capture_output=True, timeout=7, creationflags=NO_WINDOW)
            return probe.returncode == 0 and probe.stdout.strip() == b"ok"
        code = 1
        try:
            if args.herdr and listed():
                raise RuntimeError("This workspace's Herdr session is already running. No services were started.")
            if not config.is_file():
                default_config()
            if not pgctl.is_file():
                raise RuntimeError("The pinned PostgreSQL runtime is missing.")
            print("Starting PostgreSQL on its configured port...", flush=True)
            if not (db / "PG_VERSION").is_file():
                if db.exists() and any(db.iterdir()):
                    raise RuntimeError("The uninitialized PostgreSQL folder is not empty; nothing will be overwritten.")
                check_command([args.node, str(pghelper), "init", str(db), str(db_port)], "postgres-init", 100)
            if not parent_alive(parent):
                raise InterruptedError("Launcher closed before PostgreSQL startup.")
            free_port(db_port)
            started_at = int(time.time())
            check_command([str(pgctl), "start", "-D", str(db), "-l", str(run / "postgres-server.log"),
                           "-o", f"-p {db_port} -h 127.0.0.1", "-w", "-t", "40"], "postgres-start")
            pg_identity = read_pg_identity()
            if abs(pg_identity[1] - started_at) > 45:
                raise RuntimeError("PostgreSQL start time does not match the launch.")
            pg_started = True
            check_command([args.node, str(pghelper), "ensure-db", str(db), str(db_port)], "postgres-identity")
            print("Starting Paperclip against the owned PostgreSQL instance...", flush=True)
            env.update(DATABASE_URL=f"postgres://paperclip:paperclip@127.0.0.1:{db_port}/paperclip")
            paperclip = start([args.node, str(PROJECT / "scripts/owned-paperclip.mjs"), "run", "--repair",
                               "--config", str(config)], "paperclip", env)
            wait_ready(healthy, parent, paperclip, args.timeout, "Paperclip")
            if args.herdr:
                print("Starting the workspace's Herdr session (no agent is launched)...", flush=True)
                herdr = start([args.herdr, "--session", name, "server"], "herdr", herdr_env, pipe=False)
                wait_ready(listed, parent, herdr, 25, "Herdr")
                print(f"Herdr session ready: {name}. Open it through setup-dashboard.cmd -OpenHerdr.", flush=True)
            env.update(CYRUSASHA_DESK_SUPERVISED_RESTART="1", CYRUSASHA_DESK_OWNED_WORKSPACE="1",
                       CYRUSASHA_DESK_DATA_ROOT=str(root), DASHBOARD_HOST="127.0.0.1",
                       CYRUSASHA_DESK_WORKSPACE_ID=workspace_id(root),
                       HERDR_SESSION=name if args.herdr else "",
                       DASHBOARD_PORT=str(args.desk_port), PAPERCLIP_API_URL=args.url)
            if args.remember:
                import winreg
                with winreg.CreateKey(winreg.HKEY_CURRENT_USER, "Environment") as key:
                    winreg.SetValueEx(key, "CYRUSASHA_DESK_DATA_ROOT", 0, winreg.REG_SZ, str(root))
            rapid = 0
            while parent_alive(parent):
                print(f"Starting dashboard: http://127.0.0.1:{args.desk_port}", flush=True)
                began = time.monotonic()
                dashboard = start([sys.executable, "-B", str(PROJECT / "dashboard/app.py")] +
                                  (["--open-browser"] if args.browser else []), "dashboard",
                                  {k: v for k, v in env.items() if k.upper() != "DATABASE_URL"})
                while parent_alive(parent) and all(p is None or p.poll() is None for p in (dashboard, paperclip, herdr)):
                    time.sleep(.2)
                if not parent_alive(parent):
                    code = 130
                    break
                if paperclip.poll() is not None or (herdr and herdr.poll() is not None):
                    raise RuntimeError("A managed service exited unexpectedly. Stopping the workspace.")
                code = dashboard.poll()
                if code != 75:
                    break
                rapid = rapid + 1 if time.monotonic() - began < 30 else 0
                if rapid > 2:
                    raise RuntimeError("Dashboard restarted too many times.")
                args.browser = False
        except InterruptedError:
            code = 130
        except (RuntimeError, OSError, ValueError, subprocess.SubprocessError) as exc:
            print(f"[ERROR] {exc}", flush=True)
        finally:
            print("Stopping the owned workspace...", flush=True)
            send_stop(dashboard)
            if dashboard and wait_process(dashboard, 12) is None:
                dashboard.kill()  # only the owned, non-database dashboard
                wait_process(dashboard, 4)
            if herdr and herdr.poll() is None:
                try:
                    herdr_command("--session", name, "server", "stop")
                except (OSError, subprocess.SubprocessError):
                    pass
            herdr_clean = herdr is None or wait_process(herdr, 12) is not None
            send_stop(paperclip)
            paperclip_clean = paperclip is None or wait_process(paperclip, 65) is not None
            try:
                if not herdr_clean or not paperclip_clean:
                    raise RuntimeError("An owned service did not acknowledge shutdown.")
                if pg_started:
                    if read_pg_identity() != pg_identity:
                        raise RuntimeError("PostgreSQL identity changed; refusing to stop an unknown owner.")
                    check_command([args.node, str(pghelper), "check-dir", str(db), str(db_port)], "postgres-stop-identity")
                    if read_pg_identity() != pg_identity:
                        raise RuntimeError("PostgreSQL identity changed before stop.")
                    check_command([str(pgctl), "stop", "-D", str(db), "-m", "fast", "-w", "-t", "40"],
                                  "postgres-stop")
                stopped()
                receipt.unlink()
                print("Verified: owned services stopped and ports are free.", flush=True)
            except (OSError, RuntimeError) as exc:
                print(f"[ERROR] Shutdown not verified: {exc} Startup remains blocked for this workspace.", flush=True)
                code = 1
        return code



def workspace_id(root):
    return hashlib.sha256(os.fsencode(os.path.normcase(root))).hexdigest()


def launch(args):
    state = physical_location(args.root) / "dashboard"
    if is_link(state):
        raise RuntimeError("Linked dashboard state is not supported.")
    logpath = state / ("workspace-launch-" + uuid.uuid4().hex + ".log")
    command = [sys.executable, "-B", __file__, *sys.argv[1:], "--parent", str(os.getpid())]
    # No console attachment: this monitor can finish a graceful teardown when the CMD window closes.
    with open(logpath, "xb", buffering=0) as out:
        proc = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=out, stderr=out,
                                creationflags=DETACHED, cwd=PROJECT)
    with open(logpath, encoding="utf-8", errors="replace") as log:
        while proc.poll() is None:
            print(log.read(), end="", flush=True)
            time.sleep(.25)
        print(log.read(), end="", flush=True)
    return proc.returncode


def main():
    parser = argparse.ArgumentParser()
    for name in ("root", "node", "url"):
        parser.add_argument("--" + name, required=True)
    for name in ("api-port", "desk-port", "timeout", "parent"):
        parser.add_argument("--" + name, type=int, required=name != "parent")
    parser.add_argument("--herdr")
    parser.add_argument("--remember", action="store_true")
    parser.add_argument("--browser", action="store_true")
    args = parser.parse_args()
    if urlsplit(args.url).hostname not in ("127.0.0.1", "localhost"):
        parser.error("Managed Paperclip requires a local loopback URL.")
    try:
        return worker(args) if args.parent else launch(args)
    except KeyboardInterrupt:
        return 130
    except (RuntimeError, OSError, ValueError, subprocess.SubprocessError) as exc:
        print(f"[ERROR] {exc}", flush=True)
        return 1


if __name__ == "__main__":
    sys.exit(main())