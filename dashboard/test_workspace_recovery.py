import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch

if os.name == "nt":
    script = Path(__file__).resolve().parents[1] / "scripts/windows-workspace.py"
    spec = importlib.util.spec_from_file_location("windows_workspace", script)
    workspace = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(workspace)


@unittest.skipUnless(os.name == "nt", "Windows managed workspace")
class InterruptedWorkspaceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.receipt = self.base / "unclean.json"
        self.session = "team-desk-test"
        self.data = {"version": 1, "supervisorPid": 1234,
                     "apiPort": 43200, "dbPort": 43201, "herdrSession": None}
        self.receipt.write_text(json.dumps(self.data), encoding="utf-8")
        self.db = self.base / "db"
        self.db.mkdir()
        (self.db / "PG_VERSION").write_bytes(b"17")
        self.pgctl = self.base / "pg_ctl.exe"
        self.pgctl.touch()
        self.enterContext(patch.object(workspace, "KERNEL")).GetTickCount64.return_value = 60_000
        self.owner = self.enterContext(patch.object(workspace, "prior_owner_gone", return_value=True))
        self.runner = self.enterContext(patch.object(workspace.subprocess, "run"))
        self.runner.return_value = subprocess.CompletedProcess([], 3)
        self.port = self.enterContext(patch.object(workspace, "free_port"))

    def recover(self, herdr=None):
        return workspace.recover_interrupted(self.receipt, self.db, self.pgctl, (43200, 48000, 43201),
                                      herdr=herdr, session_name=self.session)

    def mark_herdr(self, name=None):
        self.data["herdrSession"] = name or self.session
        self.receipt.write_text(json.dumps(self.data), encoding="utf-8")

    def test_same_boot_archives_marker_and_keeps_database(self):
        original = self.receipt.read_bytes()
        self.recover()
        archived, = self.base.glob("interrupted-same-boot-*.json")
        self.assertEqual(archived.read_bytes(), original)
        self.assertEqual((self.db / "PG_VERSION").read_bytes(), b"17")
        self.assertFalse(self.receipt.exists())
        self.assertEqual([c.args[0] for c in self.port.call_args_list], [43200, 43201, 48000])

    def test_marker_from_before_reboot_remains_supported(self):
        self.mark_herdr()
        earlier = time.time() - 3600
        os.utime(self.receipt, (earlier, earlier))
        self.recover()
        self.assertEqual(len(list(self.base.glob("interrupted-before-reboot-*.json"))), 1)

    def test_offline_herdr_session_allows_recovery(self):
        self.mark_herdr()
        response = json.dumps({"sessions": [{"name": self.session, "running": False}]}).encode()
        self.runner.side_effect = [subprocess.CompletedProcess([], 0, stdout=response),
                                   subprocess.CompletedProcess([], 3)]
        self.recover("herdr.exe")
        self.assertFalse(self.receipt.exists())

    def test_running_or_unverifiable_herdr_cannot_be_replaced(self):
        self.mark_herdr()
        for mark in (True, None):
            with self.subTest(mark=mark):
                response = json.dumps({"sessions": [{"name": self.session, "running": mark}]}).encode()
                self.runner.return_value = subprocess.CompletedProcess([], 0, stdout=response)
                with self.assertRaisesRegex(RuntimeError, "Herdr session"):
                    self.recover("herdr.exe")
        with self.assertRaisesRegex(RuntimeError, "Cannot verify the old Herdr"):
            self.recover()
        self.assertTrue(self.receipt.exists())

    def test_running_owner_blocks_recovery(self):
        self.owner.return_value = False
        with self.assertRaisesRegex(RuntimeError, "unverified"):
            self.recover()
        self.runner.assert_not_called()
        self.assertTrue(self.receipt.exists())

    def test_postgres_lock_blocks_recovery_without_modification(self):
        pg_lock = self.db / "postmaster.pid"
        pg_lock.write_bytes(b"fixture")
        with self.assertRaisesRegex(RuntimeError, "lock file"):
            self.recover()
        self.assertEqual(pg_lock.read_bytes(), b"fixture")
        self.assertTrue(self.receipt.exists())

    def test_verified_stale_pg_lock_is_left_for_postgres_to_recover(self):
        lock = self.db / "postmaster.pid"
        raw = (f"9525\n{self.db}\n1000\n43201\n").encode()
        lock.write_bytes(raw)
        self.assertEqual(self.recover(), raw)
        self.assertEqual(lock.read_bytes(), raw)
        self.assertFalse(self.receipt.exists())

    def test_live_pg_lock_is_not_accepted_even_with_prior_supervisor_gone(self):
        lock = self.db / "postmaster.pid"
        lock.write_text(f"9525\n{self.db}\n1000\n43201\n", encoding="utf-8")
        self.owner.side_effect = [True, False]
        with self.assertRaisesRegex(RuntimeError, "PostgreSQL lock file"):
            self.recover()
        self.runner.assert_not_called()
        self.assertTrue(self.receipt.exists())

    def test_busy_port_and_unknown_database_block_recovery(self):
        self.runner.return_value = subprocess.CompletedProcess([], 4)
        with self.assertRaisesRegex(RuntimeError, "not confirmed offline"):
            self.recover()
        self.runner.return_value = subprocess.CompletedProcess([], 3)
        self.port.side_effect = RuntimeError("occupied")
        with self.assertRaisesRegex(RuntimeError, "occupied"):
            self.recover()
        self.assertTrue(self.receipt.exists())
