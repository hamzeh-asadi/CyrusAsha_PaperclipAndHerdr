"""Managed Herdr safety and optional real Windows smoke; no live Paperclip required."""
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from managed_herdr import minimal_env, profiles
from team_desk import worker_config


class ManagedHerdr(unittest.TestCase):
    def test_profile_command_and_secrets_stay_local(self):
        config = worker_config("Synthetic", "managed", {"mode": "managed", "target": "sample"}, "herdr")
        self.assertEqual(config["adapterType"], "process")
        self.assertEqual(config["adapterConfig"]["args"][-2:], ["managed", "sample"])
        self.assertTrue(config["runtimeConfig"]["heartbeat"]["wakeOnDemand"])
        with patch.dict(os.environ, {"PAPERCLIP_API_KEY": "fake", "ANTHROPIC_API_KEY": "fake", "PATH": "here"}):
            self.assertEqual(minimal_env()["PATH"], "here")
            self.assertFalse(any("API_KEY" in key for key in minimal_env()))

    def test_reject_relative_executable_or_unknown_fields(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / ".team-desk-storage.json").write_text("{}")
            dashboard = root / "dashboard"
            dashboard.mkdir()
            path = dashboard / "herdr-profiles.json"
            valid = {"label": "CLI", "executable": sys.executable, "args": [], "cwd": str(root)}
            with patch.dict(os.environ, {"CYRUSASHA_DESK_DATA_ROOT": str(root)}):
                self.assertEqual(profiles(), {})
                for invalid in ({**valid, "executable": "shell.exe"}, {**valid, "env": {}}):
                    path.write_text(json.dumps({"cli": invalid}))
                    with self.assertRaises(ValueError):
                        profiles()
                path.write_text(json.dumps({"cli": valid}))
                self.assertEqual(profiles()["cli"], valid)

    @unittest.skipUnless(os.name == "nt" and os.getenv("TEAM_DESK_TEST_HERDR_EXE"),
                         "set TEAM_DESK_TEST_HERDR_EXE to exercise real Windows Herdr")
    def test_real_process_worker_with_fake_paperclip(self):
        trace = []
        auth = []
        issue = {"id": "i", "companyId": "c", "assigneeAgentId": "a", "status": "todo",
                 "identifier": "TEST-1", "title": "گزارش", "description": "synthetic canary"}

        class Board(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def serve(self):
                trace.append((self.command, self.path))
                auth.append(self.headers.get("Authorization") == "Bearer synthetic")
                if self.path == "/api/heartbeat-runs/run1":
                    row = {"id": "run1", "companyId": "c", "agentId": "a", "issueId": "i"}
                elif (self.command, self.path) == ("GET", "/api/issues/i"):
                    row = issue
                elif self.path == "/api/issues/i/checkout":
                    row = dict(issue, status="in_progress", checkoutRunId="run1")
                elif self.path == "/api/issues/i/interactions":
                    row = {"id": "review", "status": "pending"}
                elif (self.command, self.path) == ("PATCH", "/api/issues/i"):
                    row = {"status": "in_review"}
                else:
                    self.send_error(404)
                    return
                body = json.dumps(row).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            do_GET = do_POST = do_PATCH = serve

        with tempfile.TemporaryDirectory(prefix="desk-managed-smoke-") as temp:
            root = Path(temp)
            (root / ".team-desk-storage.json").write_text("{}")
            dashboard = root / "dashboard"
            dashboard.mkdir()
            cli_script = root / "canary.py"
            cli_script.write_text(
                "import sys, os\n"
                "assert not any(k.startswith('PAPERCLIP_') for k in os.environ)\n"
                "msg = sys.stdin.buffer.read().decode('utf8')\n"
                "assert 'synthetic canary' in msg and '\\u06af\\u0632\\u0627\\u0631\\u0634' in msg\n"
                "sys.stdout.buffer.write(b'canary passed\\n')\n"
            )
            (dashboard / "herdr-profiles.json").write_text(json.dumps({
                "canary": {"label": "Canary", "executable": sys.executable,
                           "args": [str(cli_script)], "cwd": str(root)}
            }))
            with ThreadingHTTPServer(("127.0.0.1", 0), Board) as server:
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                try:
                    env = {**os.environ, "CYRUSASHA_DESK_DATA_ROOT": str(root),
                           "PAPERCLIP_COMPANY_ID": "c", "PAPERCLIP_AGENT_ID": "a",
                           "PAPERCLIP_RUN_ID": "run1", "PAPERCLIP_API_KEY": "synthetic",
                           "PAPERCLIP_API_URL": "http://127.0.0.1:" + str(server.server_port)}
                    config = worker_config("Canary", "managed", {"mode": "managed", "target": "canary"},
                                           os.environ["TEAM_DESK_TEST_HERDR_EXE"])["adapterConfig"]
                    result = subprocess.run([config["command"], *config["args"]],
                                            cwd=config["cwd"], env={**env, **config["env"]},
                                            capture_output=True, text=True, timeout=60)
                finally:
                    server.shutdown()
                    thread.join(timeout=5)
            self.assertEqual(result.returncode, 0, result.stderr[:500])
            self.assertTrue(all(auth))
            self.assertEqual(trace, [("GET", "/api/heartbeat-runs/run1"), ("GET", "/api/issues/i"),
                                     ("POST", "/api/issues/i/checkout"), ("POST", "/api/issues/i/interactions"),
                                     ("PATCH", "/api/issues/i")])
            run_dir, = (dashboard / "herdr-runs").iterdir()
            self.assertEqual((run_dir / "output.txt").read_text().strip(), "canary passed")
            self.assertFalse((run_dir / "stdin.tmp").exists() or (run_dir / "job.json").exists())


if __name__ == "__main__":
    unittest.main()
