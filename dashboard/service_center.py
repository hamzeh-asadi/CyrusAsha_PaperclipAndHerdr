"""Open the verified Team Desk Herdr console; never accept a command from HTTP."""

import json
import os
from pathlib import Path
import re
import subprocess
import threading


class HerdrConsole:
    def __init__(self, executable, session, env):
        self.executable = Path(executable or "")
        self.session = session or ""
        self.env = {k: v for k, v in env.items() if k.upper() in {
            "APPDATA", "LOCALAPPDATA", "PATH", "PATHEXT", "SYSTEMROOT", "WINDIR",
            "USERPROFILE", "USERNAME", "USERDOMAIN", "TEMP", "TMP", "COMSPEC",
            "HOME", "HOMEDRIVE", "HOMEPATH", "PROGRAMFILES", "PROGRAMFILES(X86)",
            "HERDR_CONFIG_PATH", "HERDR_SESSION_ROOT",
        }}
        self.client = None
        self.lock = threading.Lock()

    @property
    def configured(self):
        return bool(re.fullmatch(r"team-desk-[a-f0-9]{12}", self.session)
                    and self.executable.is_absolute()
                    and self.executable.name.lower() == "herdr.exe"
                    and self.executable.is_file())

    def open(self):
        with self.lock:
            if not self.configured:
                return "unavailable"
            if self.client is not None and self.client.poll() is None:
                return "already-open"
            try:
                found = subprocess.run(
                    [str(self.executable), "session", "list", "--json"],
                    env=self.env, stdin=subprocess.DEVNULL, capture_output=True,
                    encoding="utf-8-sig", timeout=5, check=True,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                rows = json.loads(found.stdout).get("sessions")
                if not isinstance(rows, list) or not any(
                    isinstance(row, dict) and row.get("name") == self.session
                    and row.get("running") is True and not row.get("connection_error")
                    for row in rows
                ):
                    return "session-not-ready"
                self.client = subprocess.Popen(
                    [str(self.executable), "session", "attach", self.session],
                    cwd=str(Path.home()), env=self.env,
                    creationflags=subprocess.CREATE_NEW_CONSOLE)
            except (OSError, ValueError, AttributeError, subprocess.SubprocessError):
                return "launch-failed"
            return "requested"
