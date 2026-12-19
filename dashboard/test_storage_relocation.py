import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import storage_root as storage


class RelocationTests(unittest.TestCase):
    def setUp(self):
        self.cleanup = tempfile.TemporaryDirectory(prefix="teamdesk relocation ")
        self.addCleanup(self.cleanup.cleanup)
        self.root = Path(self.cleanup.name).resolve()
        self.old = self.root / "Original data"
        self.new = self.root / "Destination with spaces"
        storage.setup(self.old)
        self.fixtures = {
            "dashboard/state/settings.json": b"{}",
            "dashboard/.env": b"EXAMPLE=fake",
            "dashboard/state/secrets.dpapi": b"fake-machine-bound",
            "work/draft.txt": b"draft",
            "work/cache/my-file": b"a real user file",
            "backups/existing/archive": b"old backup",
            "paperclip/instances/default/storage/attachment": b"a",
            "paperclip/instances/default/db/fake-data": b"db",
        }
        self.db = Path("paperclip/instances/default/db")
        self.config = self.db.parent / "config.json"
        for name, payload in self.fixtures.items():
            path = self.old / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(payload)
        (self.old / self.config).write_text(json.dumps({"database": {
            "mode": "embedded-postgres", "embeddedPostgresDataDir": str(self.old / self.db)
        }}), encoding="utf-8")

    def test_copy_complete_rebase_and_keep_original(self):
        (self.old / self.db / "postmaster.pid").write_text("stale fixture", encoding="utf-8")
        (self.old / self.db.parent / "runtime-info.json").write_text("{}", encoding="utf-8")
        (self.old / "work" / "empty").mkdir()
        storage.relocate(self.old, self.new)
        for name, payload in self.fixtures.items():
            self.assertEqual((self.old / name).read_bytes(), payload)
            self.assertEqual((self.new / name).read_bytes(), payload)
        self.assertTrue((self.new / "work" / "empty").is_dir())
        self.assertFalse((self.new / self.db / "postmaster.pid").exists())
        self.assertFalse((self.new / self.db.parent / "runtime-info.json").exists())
        for root in (self.old, self.new):
            config = json.loads((root / self.config).read_text())
            self.assertEqual(Path(config["database"]["embeddedPostgresDataDir"]), root / self.db)

    def test_occupied_and_nested_paths_fail(self):
        self.new.mkdir()
        original = self.new / "keep"
        original.write_text("keep", encoding="utf-8")
        with self.assertRaises(ValueError):
            storage.relocate(self.old, self.new)
        self.assertEqual(original.read_text(encoding="utf-8"), "keep")
        with self.assertRaises(ValueError):
            storage.relocate(self.old, self.old / "nested")
        self.assertFalse((self.old / "nested").exists())

    def test_offline_guard_prevents_mutation(self):
        with patch.object(storage, "ensure_postgres_off", side_effect=ValueError("running")):
            with self.assertRaisesRegex(ValueError, "running"):
                storage.relocate(self.old, self.new)
        self.assertFalse(self.new.exists())

    def test_bad_saved_root_and_links_fail_closed(self):
        with self.assertRaisesRegex(ValueError, "missing"):
            storage.relocate(self.root / "missing", self.new)
        linked = self.root / "link"
        try:
            linked.symlink_to(self.old, target_is_directory=True)
        except OSError:
            if os.name != "nt":
                raise
            env = os.environ | {"DESK_TEST_LINK": str(linked), "DESK_TEST_TARGET": str(self.old)}
            subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                            "New-Item -ItemType Junction -Path $env:DESK_TEST_LINK "
                            "-Target $env:DESK_TEST_TARGET -ErrorAction Stop | Out-Null"],
                           env=env, check=True, capture_output=True, timeout=15)
        with self.assertRaisesRegex(ValueError, "physical"):
            storage.relocate(linked, self.new)
        with self.assertRaisesRegex(ValueError, "physical"):
            storage.relocate(self.old, linked / "nested")
        self.assertFalse(self.new.exists())


    def test_detect_copy_changes_and_do_not_activate(self):
        real_copy = shutil.copy2
        chosen = self.old / "work/draft.txt"

        def simulate_external_writer(source, dest):
            result = real_copy(source, dest)
            if source == chosen:
                source.write_bytes(b"external writer")
            return result

        with patch.object(storage.shutil, "copy2", side_effect=simulate_external_writer):
            with self.assertRaisesRegex(ValueError, "Data changed"):
                storage.relocate(self.old, self.new)
        self.assertFalse(self.new.exists())

    @unittest.skipUnless(os.name == "nt", "Windows launcher only")
    def test_real_launcher_uses_managed_source_not_legacy(self):
        launcher = storage.REPO / "setup-dashboard.ps1"

        def run(source, destination):
            env = os.environ | {
                "CYRUSASHA_DESK_DATA_ROOT": str(source),
                "PAPERCLIP_HOME": str(self.root / "legacy-is-not-the-source"),
                "PYTHONDONTWRITEBYTECODE": "1",
            }
            return subprocess.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass",
                                   "-File", str(launcher), "-NoRememberDataRoot", "-PythonExe",
                                   sys.executable, "-StorageAction", "Migrate", "-DataRoot",
                                   str(destination)], env=env, capture_output=True,
                                  timeout=30, text=True, errors="replace")

        result = run(self.old, self.new)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        for name, payload in self.fixtures.items():
            self.assertEqual((self.new / name).read_bytes(), payload)
        bad = self.root / "Not installed"
        missing = run(bad, self.root / "Should not exist")
        self.assertNotEqual(missing.returncode, 0)
        self.assertFalse((self.root / "Should not exist").exists())

    @unittest.skipUnless(os.name == "nt", "Windows launcher only")
    def test_real_launcher_restore_refuses_busy_local_services(self):
        launcher = storage.REPO / "setup-dashboard.ps1"
        backup = self.root / "Offline snapshot"
        storage.backup(self.old, backup)
        active = os.environ | {"CYRUSASHA_DESK_DATA_ROOT": str(self.old), "PYTHONDONTWRITEBYTECODE": "1"}
        for key in ("DASHBOARD_PORT", "PAPERCLIP_API_URL"):
            with self.subTest(service=key), socket.socket() as listener:
                listener.bind(("127.0.0.1", 0))
                listener.listen(5)
                port = listener.getsockname()[1]
                value = port if key == "DASHBOARD_PORT" else f"http://127.0.0.1:{port}"
                (self.old / "dashboard/.env").write_text(f"{key}={value}\n", encoding="utf-8")
                output = subprocess.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass",
                                         "-File", str(launcher), "-NoRememberDataRoot", "-PythonExe", sys.executable,
                                         "-StorageAction", "Restore", "-DataRoot", str(self.new), "-BackupPath", str(backup)],
                                        env=active, capture_output=True, timeout=30, text=True, errors="replace")
                self.assertNotEqual(output.returncode, 0)
                self.assertIn("Close Team Desk and Paperclip before restoring", output.stdout)
                self.assertFalse(self.new.exists())
