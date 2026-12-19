"""Loopback checks for the browser-to-native storage UI (no native launch)."""
import json
import threading
import tempfile
from pathlib import Path
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from unittest.mock import patch

import app


class StorageBrowserBridgeTests(unittest.TestCase):
    def setUp(self):
        self.server = app.ThreadingHTTPServer(("127.0.0.1", 0), app.DashboardHandler)
        self.addCleanup(self.server.server_close)
        thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 5)
        self.addCleanup(self.server.shutdown)
        self.origin = f"http://127.0.0.1:{self.server.server_port}"

    def call(self, path, data=None, **headers):
        req = Request(self.origin + path, data=None if data is None else json.dumps(data).encode())
        if data is not None:
            req.add_header("Content-Type", "application/json")
        for key, value in headers.items():
            req.add_header(key, value)
        try:
            with urlopen(req, timeout=5) as res:
                return res.status, json.load(res)
        except HTTPError as err:
            with err:
                return err.code, json.load(err)

    def test_no_web_operation_or_path_selection(self):
        args = {"language": "fa"}
        post = "/api/storage/open-manager"
        with patch.object(app, "storage_manager_status", return_value={"available": True, "path": "X:/fixture"}), patch.object(
            app, "launch_storage_manager"
        ) as launch:
            self.assertEqual(self.call("/api/storage/status")[1]["path"], "X:/fixture")
            self.assertEqual(self.call("/api/storage/status", Host="outside.invalid")[0], 403)
            for headers in ({}, {"Origin": "https://outside.invalid"}, {"Origin": self.origin, "Sec-Fetch-Site": "same-site"}):
                self.assertEqual(self.call(post, args, **headers)[0], 403)
            self.assertEqual(self.call(post, {**args, "destination": "X:/unexpected"}, Origin=self.origin)[0], 400)
            self.assertEqual(self.call(post, {"language": "invalid"}, Origin=self.origin)[0], 400)
            launch.assert_not_called()
            self.assertEqual(self.call(post, args, Origin=self.origin), (200, {"opened": True}))
            launch.assert_called_once_with("fa")

    def test_transient_folder_never_launches_manager_for_saved_folder(self):
        with tempfile.TemporaryDirectory() as temp:
            fixture = Path(temp).resolve()
            running = fixture / "Transient"
            saved = fixture / "Saved"
            with patch.object(app, "_STORAGE_MANAGER_SUPPORTED", True), patch.object(
                app, "ENV_FILE", str(running / "dashboard" / ".env")
            ), patch.object(app.storage_manager, "saved_path", return_value=str(saved)), patch.object(
                app, "launch_storage_manager"
            ) as launch:
                self.assertEqual(self.call("/api/storage/status"), (200, {
                    "available": False, "path": str(running), "reason": "different-root",
                }))
                self.assertEqual(self.call("/api/storage/open-manager", {"language": "en"}, Origin=self.origin)[0], 409)
                launch.assert_not_called()
            with patch.object(app, "_STORAGE_MANAGER_SUPPORTED", True), patch.object(
                app, "ENV_FILE", str(running / "dashboard" / ".env")
            ), patch.object(app.storage_manager, "saved_path", return_value=str(running)):
                self.assertEqual(app.storage_manager_status(), {"available": True, "path": str(running)})
