import json
import os
import socket
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import storage_manager as manager
import storage_root as storage


class StorageManagerTests(unittest.TestCase):
    def test_languages_have_same_controls(self):
        self.assertEqual(manager.TEXT["fa"].keys(), manager.TEXT["en"].keys())

    def test_timeout_is_idle_only_when_exclusive_probe_succeeds(self):
        with patch.object(manager.socket, "create_connection", side_effect=TimeoutError), patch.object(
            manager, "windows_port_available", side_effect=(True, True)
        ) as available:
            self.assertFalse(manager.probe_local_ports({8812}))
            self.assertEqual(available.call_count, 2)
        with patch.object(manager.socket, "create_connection", side_effect=TimeoutError), patch.object(
            manager, "windows_port_available", side_effect=(True, False)
        ):
            self.assertTrue(manager.probe_local_ports({8812}))

    @unittest.skipUnless(os.name == "nt", "Windows exclusive TCP bind")
    def test_exclusive_probe_does_not_allow_an_existing_listener(self):
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            port = listener.getsockname()[1]
            listener.listen()
            self.assertFalse(manager.windows_port_available("127.0.0.1", port))
        self.assertTrue(manager.windows_port_available("127.0.0.1", port))

    def test_running_guard_refuses_before_file_work(self):
        with patch.object(storage, "setup") as setup, self.assertRaises(manager.CloseApplications):
            manager.perform("move", None, "invalid", current=None, pg_ctl=None, guard=lambda: True)
        setup.assert_not_called()

    def test_guard_rechecks_before_activation(self):
        guard = Mock(side_effect=(False, True))
        activate = Mock()
        with tempfile.TemporaryDirectory() as temp, self.assertRaises(manager.CloseApplications):
            manager.perform("move", None, Path(temp) / "new folder", current=None, pg_ctl=None,
                            guard=guard, activate=activate)
        activate.assert_not_called()

    def test_failed_target_does_not_remember_location(self):
        activate = Mock()
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / "not empty"
            target.mkdir()
            (target / "keep").write_text("original")
            with self.assertRaises(ValueError):
                manager.perform("move", None, target, current=None, pg_ctl=None,
                                guard=lambda: False, activate=activate)
            self.assertEqual((target / "keep").read_text(), "original")
        activate.assert_not_called()

    def test_optional_backup_restore_preserves_current_root(self):
        activate = Mock()
        with tempfile.TemporaryDirectory() as temp:
            current, backup, restored = [Path(temp).resolve() / n for n in ("Active", "Backup", "Restored")]
            storage.setup(current)
            draft = current / "work" / "outline.txt"
            draft.write_bytes(b"synthetic draft")
            manager.perform("backup", current, backup, current=current, pg_ctl=None,
                            guard=lambda: False, activate=activate)
            activate.assert_not_called()
            self.assertIn("work/outline.txt", json.loads((backup / storage.MANIFEST).read_text())["files"])
            manager.perform("restore", backup, restored, current=current, pg_ctl=None,
                            guard=lambda: False, activate=activate)
            activate.assert_called_once_with(restored)
            self.assertEqual((restored / "work" / "outline.txt").read_bytes(), draft.read_bytes())

    def test_activation_failure_retains_copy(self):
        activate = Mock(side_effect=PermissionError("synthetic"))
        with tempfile.TemporaryDirectory() as temp:
            destination = Path(temp) / "new folder"
            with self.assertRaises(manager.ActivationFailed):
                manager.perform("move", None, destination, current=None, pg_ctl=None,
                                guard=lambda: False, activate=activate)
            self.assertTrue((destination / storage.MARKER).is_file())

    def test_original_paths_get_physical_validation(self):
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / "synthetic junction"
            activate = Mock()
            with patch.object(storage, "physical_location", side_effect=ValueError("junction")) as physical:
                self.assertIsNone(manager.active_root(target))
                with self.assertRaisesRegex(ValueError, "junction"):
                    manager.perform("move", None, target, current=None, pg_ctl=None,
                                    guard=lambda: False, activate=activate)
                self.assertEqual([call.args[0] for call in physical.call_args_list], [target, target])
                activate.assert_not_called()

    @unittest.skipUnless(os.name == "nt", "Windows only")
    def test_running_dashboard_pid_is_detected(self):
        process = manager.DashboardProcess(os.getpid())
        try:
            self.assertTrue(process.running())
        finally:
            process.close()


if __name__ == "__main__":
    unittest.main()
