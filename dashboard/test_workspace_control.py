import hashlib
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

script = Path(__file__).resolve().parents[1] / "scripts/workspace-control.py"
spec = importlib.util.spec_from_file_location("workspace_control", script)
control = importlib.util.module_from_spec(spec)
spec.loader.exec_module(control)


class WorkspaceControlTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.receipt = self.root / "dashboard/workspace-service/unclean.json"
        self.receipt.parent.mkdir(parents=True)
        self.receipt.write_text(json.dumps({"apiPort": 43100, "dbPort": 43101}), encoding="utf-8")
        self.runtime = {"workspaceId": hashlib.sha256(os.fsencode(os.path.normcase(self.root))).hexdigest(),
                        "instanceId": "one-instance", "stackMode": "paperclip-herdr", "stopAvailable": True}

    def test_only_selected_runtime_is_stopped_and_all_three_ports_checked(self):
        def responder(port, path, *, instance=None):
            self.assertEqual(port, 48100)
            if path == "/api/service/runtime":
                self.assertIsNone(instance)
                return self.runtime
            self.assertEqual(path, "/api/service/stop")
            self.assertEqual(instance, "one-instance")
            self.receipt.unlink()
            return {"stopping": True}

        with patch.object(control, "request", side_effect=responder), patch.object(
            control, "probe_local_ports", return_value=False
        ) as probe:
            self.assertEqual(control.stop(self.root, 48100, timeout=1), "paperclip-herdr")
            probe.assert_called_once_with({48100, 43100, 43101})

    def test_foreign_or_unmanaged_instance_does_not_receive_stop(self):
        for field, value in (("workspaceId", "another-workspace"), ("stopAvailable", False)):
            with self.subTest(field=field), patch.object(
                control, "request", return_value=self.runtime | {field: value}
            ) as req:
                with self.assertRaisesRegex(ValueError, "not verified"):
                    control.stop(self.root, 48100, timeout=1)
                req.assert_called_once_with(48100, "/api/service/runtime")
                self.assertTrue(self.receipt.is_file())

    def test_accepted_request_is_not_success_without_shutdown_receipt_clearance(self):
        with patch.object(control, "request", side_effect=(self.runtime, {"stopping": True})), patch.object(
            control, "probe_local_ports"
        ) as probe:
            with self.assertRaisesRegex(ValueError, "Shutdown could not be verified"):
                control.stop(self.root, 48100, timeout=.001)
            probe.assert_not_called()
