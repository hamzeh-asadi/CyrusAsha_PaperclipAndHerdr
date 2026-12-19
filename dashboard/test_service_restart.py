"""Isolated service recovery and bundled Herdr discovery regression tests."""
import hashlib
import json
import os
import threading
import tempfile
import unittest
from http.client import HTTPConnection
from pathlib import Path
from unittest.mock import patch

import app
import herdr_worker


class RuntimeRestartTests(unittest.TestCase):
    def test_only_supervised_local_confirmed_restart(self):
        for supervised in (False, True):
            with self.subTest(supervised=supervised), app.DeskRuntimeServer(
                ("127.0.0.1", 0), app.DashboardHandler
            ) as server:
                server.desk_restart = threading.Event() if supervised else None
                server.desk_restart_lock = threading.Lock()
                server.desk_instance_id = "test-instance"
                th = threading.Thread(target=server.serve_forever)
                th.start()
                host = f"127.0.0.1:{server.server_port}"
                origin = f"http://{host}"

                def invoke(path, *, method="GET", headers=None, data=None):
                    connection = HTTPConnection(host, timeout=4)
                    try:
                        connection.request(method, path, body=data, headers=headers or {})
                        response = connection.getresponse()
                        return response.status, json.loads(response.read())
                    finally:
                        connection.close()

                try:
                    self.assertEqual(invoke("/api/service/runtime"),
                                     (200, {"restartAvailable": supervised, "instanceId": "test-instance"}))
                    self.assertEqual(invoke("/api/service/runtime", headers={"Host": "not-local.test"})[0], 403)
                    path = "/api/service/restart"
                    def submit(value, extra=None):
                        return invoke(path, method="POST", headers={"Content-Type": "application/json", **(extra or {})},
                                      data=json.dumps({"confirm": value}))
                    self.assertEqual(submit(True)[0], 403)
                    self.assertEqual(submit(True, {"Origin": "https://not-local.test"})[0], 403)
                    self.assertEqual(submit(True, {"Origin": origin, "Sec-Fetch-Site": "cross-site"})[0], 403)
                    if supervised:
                        self.assertEqual(submit("true", {"Origin": origin})[0], 400)
                        self.assertFalse(server.desk_restart.is_set())
                        self.assertEqual(submit(True, {"Origin": origin}), (202, {"restarting": True}))
                        self.assertTrue(server.desk_restart.is_set())
                        th.join(timeout=4)
                        self.assertFalse(th.is_alive())
                    else:
                        self.assertEqual(submit(True, {"Origin": origin})[0], 409)
                        self.assertTrue(th.is_alive())
                finally:
                    if th.is_alive():
                        server.shutdown()
                    th.join(timeout=4)

    def test_workspace_stop_requires_owned_runtime_local_origin_and_confirmation(self):
        for owned in (False, True):
            with self.subTest(owned=owned), app.DeskRuntimeServer(
                ("127.0.0.1", 0), app.DashboardHandler
            ) as server:
                server.desk_stop = threading.Event() if owned else None
                server.desk_restart = threading.Event()
                server.desk_restart_lock = threading.Lock()
                th = threading.Thread(target=server.serve_forever)
                th.start()
                host = f"127.0.0.1:{server.server_port}"
                def stop(origin, confirm):
                    conn = HTTPConnection(host, timeout=4)
                    try:
                        conn.request("POST", "/api/service/stop", json.dumps({"confirm": confirm}),
                                     {"Content-Type": "application/json", "Origin": origin})
                        reply = conn.getresponse()
                        return reply.status, json.loads(reply.read())
                    finally:
                        conn.close()
                try:
                    self.assertEqual(stop("https://foreign.test", True)[0], 403)
                    if owned:
                        self.assertEqual(stop(f"http://{host}", False)[0], 400)
                        self.assertEqual(stop(f"http://{host}", True), (202, {"stopping": True}))
                        self.assertTrue(server.desk_stop.is_set())
                        self.assertFalse(server.desk_restart.is_set())
                        th.join(timeout=4)
                        self.assertFalse(th.is_alive())
                    else:
                        self.assertEqual(stop(f"http://{host}", True)[0], 409)
                        self.assertTrue(th.is_alive())
                finally:
                    if th.is_alive():
                        server.shutdown()
                    th.join(timeout=4)

    @unittest.skipUnless(os.name == "nt", "Bundled Herdr is a Windows runtime")
    def test_bundled_herdr_requires_valid_receipt_and_unchanged_files(self):
        filenames = ("herdr.exe", "conpty/conpty.dll", "conpty/herdr-conpty.json",
                     "conpty/x64/OpenConsole.exe", "conpty/arm64/OpenConsole.exe")
        with tempfile.TemporaryDirectory() as d, patch.dict(
                os.environ, {"CYRUSASHA_DESK_DATA_ROOT": d, "HERDR_DESK_EXE": "", "LOCALAPPDATA": d}), patch.object(
                herdr_worker.shutil, "which", return_value=None):
            root = Path(d)
            (root / ".team-desk-storage.json").write_text("{}")
            bundle = root / "tools" / "herdr" / "0.9.5"
            hashes = {}
            for name in filenames:
                f = bundle / name
                f.parent.mkdir(parents=True, exist_ok=True)
                f.write_text(name)
                hashes[name] = hashlib.sha256(f.read_bytes()).hexdigest()
            with self.assertRaises(RuntimeError):
                herdr_worker.herdr_binary()
            (bundle / ".team-desk-herdr.json").write_text(json.dumps({
                "archiveSha256": "d2c6c9c971c43a0bfdde8c692a9a1a7a45c3e4807cd01ae45662b4734fac1cbf",
                "files": hashes,
            }))
            self.assertEqual(Path(herdr_worker.herdr_binary()), (bundle / "herdr.exe").resolve())
            (bundle / "conpty/conpty.dll").write_text("modified")
            with self.assertRaises(RuntimeError):
                herdr_worker.herdr_binary()
