import json, os, subprocess, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import storage_root as s

class StorageTests(unittest.TestCase):
    def test_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp).resolve()
            root = base / "chosen path"
            with patch.dict(os.environ, {s.VAR: str(root)}):
                self.assertEqual(s.dashboard_paths()[0], root / "dashboard/state")
            for p in (s.REPO / "private", "relative/path"):
                with self.assertRaises(ValueError): s.location(p)
            (base / ".git").mkdir()
            with self.assertRaises(ValueError): s.location(root)

    def test_migrate_backup_restore(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp).resolve()
            legacy, dash = base/"legacy", base/"old-desk"
            inst = legacy/"instances/default"
            (inst/"db").mkdir(parents=True)
            (inst/"data").mkdir()
            (inst/"db/pg_notify").mkdir()
            (inst/"data/empty-folder").mkdir()
            (inst/"data/attachment").write_bytes(b"fixture attachment")
            (inst/"db/content").write_bytes(b"fixture database")
            (inst/".env").write_text("PAPERCLIP_AGENT_JWT_SECRET=fixture-only")
            (inst/"config.json").write_text(json.dumps({"database": {"mode":"embedded-postgres", "embeddedPostgresDataDir":str(inst/"db")}}))
            (dash/"state").mkdir(parents=True)
            (dash/"state/settings.json").write_text("{}")
            (dash/"state/secrets.dpapi").write_bytes(b"fixture envelope")
            (dash/".env").write_text("PAPERCLIP_API_URL=http://localhost:3100\nPAPERCLIP_API_KEY=omit-this-value\n")
            root=base/"chosen path"
            with patch.object(s,"DASHBOARD",dash): s.setup(root,legacy)
            self.assertTrue((inst/"db/content").exists())
            self.assertTrue((root/"dashboard/state/secrets.dpapi").exists())
            (root/"work/draft.txt").write_text("draft")
            snap=root/"backups/snapshot"
            (root/"work/empty-folder").mkdir()
            s.backup(root,snap)
            manifest=json.loads((snap/s.MANIFEST).read_text(encoding="utf-8"))
            self.assertEqual(manifest["version"], 2)
            self.assertIn("paperclip/instances/default/db/pg_notify", manifest["directories"])
            self.assertIn("work/empty-folder", manifest["directories"])
            out=base/"after reinstall"
            s.restore(snap,out)
            new=out/"paperclip/instances/default"
            self.assertEqual(json.loads((new/"config.json").read_text())["database"]["embeddedPostgresDataDir"],str(new/"db"))
            self.assertEqual((new/"db/content").read_bytes(),b"fixture database")
            self.assertEqual((new/"data/attachment").read_bytes(),b"fixture attachment")
            self.assertTrue((new/"data/empty-folder").is_dir())
            self.assertTrue((new/"db/pg_notify").is_dir())
            self.assertTrue((out/"work/empty-folder").is_dir())
            (snap/"work/empty-folder").rmdir()
            with self.assertRaisesRegex(ValueError, "directory layout"):
                s.restore(snap,base/"missing empty directory")
            self.assertFalse((base/"missing empty directory").exists())
            (snap/"work/empty-folder").mkdir()
            self.assertEqual((out/"work/draft.txt").read_text(),"draft")
            self.assertTrue((new/".env").is_file())
            self.assertFalse((out/"dashboard/state/secrets.dpapi").exists())
            self.assertNotIn("omit-this-value",(out/"dashboard/.env").read_text())
            with self.assertRaises(ValueError): s.restore(snap,out)
            (snap/"work/draft.txt").write_text("tamper")
            with self.assertRaises(ValueError): s.restore(snap,base/"bad restore")
            self.assertFalse((base/"bad restore").exists())

    def test_active_and_external_database_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/"paperclip"
            inst=root/"instances/default"
            (inst/"db").mkdir(parents=True)
            (inst/"db/PG_VERSION").write_text("18")
            cfg=inst/"config.json"
            cfg.write_text(json.dumps({"database":{"mode":"embedded-postgres"}}))
            exe=Path(tmp)/"pg_ctl.exe"
            exe.touch()
            for code in (0,4):
                with patch.object(s.subprocess,"run",return_value=s.subprocess.CompletedProcess([],code)):
                    with self.assertRaises(ValueError): s.ensure_postgres_off(root,exe)
            cfg.write_text(json.dumps({"database":{"mode":"postgres"}}))
            with self.assertRaises(ValueError): s.ensure_postgres_off(root,exe)

    def test_discovery_returns_only_nearby_prepared_embedded_copies(self):
        with tempfile.TemporaryDirectory() as tmp:
            parent = Path(tmp).resolve()
            root = parent / "configured folder"
            def prepare(folder, missing=None, wrong_path=False):
                s.setup(folder)
                inst = folder / "paperclip/instances/default"
                db = inst / "db"
                db.mkdir(parents=True)
                (db / "PG_VERSION").write_text("18")
                (inst / "config.json").write_text(json.dumps({"database": {
                    "mode": "embedded-postgres",
                    "embeddedPostgresDataDir": str(root / "db" if wrong_path else db)
                }}))
                for name in s.PG_REQUIRED_DIRECTORIES:
                    if name != missing:
                        (db / name).mkdir(parents=True, exist_ok=True)
            prepare(root, missing="pg_notify")
            sibling, child = parent / "copy with spaces", root / "nested copy"
            prepare(sibling)
            prepare(child)
            prepare(parent / "incomplete", missing="pg_notify")
            prepare(parent / "points elsewhere", wrong_path=True)
            s.setup(parent / "fresh")
            snap = parent / "exported snapshot"
            prepare(snap)
            (snap / s.MANIFEST).write_text("{}")
            elsewhere = parent / "unrelated" / "deeper"
            prepare(elsewhere)
            result = subprocess.run([sys.executable, "-B", s.__file__, "discover-recovery",
                                     str(root)], capture_output=True, check=True)
            self.assertCountEqual(json.loads(result.stdout), [str(sibling), str(child)])
            self.assertFalse((root / "paperclip/instances/default/db/pg_notify").exists())

    def test_open_recovery_never_prepares_or_repairs(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp).resolve()
            missing = base / "new folder"
            def cli(action, root):
                return subprocess.run(
                    [sys.executable, "-B", s.__file__, action, str(root)], capture_output=True)
            self.assertEqual(cli("open", missing).returncode, 1)
            self.assertFalse(missing.exists())
            root = base / "prepared data"
            s.setup(root)
            database = root / "paperclip/instances/default/db"
            database.mkdir(parents=True)
            (database / "PG_VERSION").write_text("18")
            self.assertEqual(cli("setup", root).returncode, 78)
            self.assertEqual(cli("open", root).returncode, 78)
            self.assertEqual({p.name for p in database.iterdir()}, {"PG_VERSION"})
            for name in s.PG_REQUIRED_DIRECTORIES:
                (database / name).mkdir(parents=True, exist_ok=True)
            self.assertEqual(cli("open", root).returncode, 0)

    def test_legacy_snapshot_without_pg_notify_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp).resolve()
            root = base/"active"
            s.setup(root)
            instance = root/"paperclip/instances/default"
            database = instance/"db"
            database.mkdir(parents=True)
            for item in s.PG_REQUIRED_DIRECTORIES:
                (database/item).mkdir(parents=True, exist_ok=True)
            (database/"PG_VERSION").write_text("18")
            (instance/"config.json").write_text(json.dumps({"database":{
                "mode":"embedded-postgres", "embeddedPostgresDataDir":str(database)
            }}))
            snap = base/"backup"
            with patch.object(s, "ensure_postgres_off"):
                s.backup(root, snap)
            manifest_path = snap/s.MANIFEST
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            manifest["version"] = 1
            del manifest["directories"]
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
            notify = snap/"paperclip/instances/default/db/pg_notify"
            notify.rmdir()
            destination = base/"new"
            with self.assertRaisesRegex(ValueError, "incomplete: pg_notify"):
                s.restore(snap,destination)
            self.assertFalse(destination.exists())
            notify.mkdir()
            s.restore(snap,destination)
            restored_notify = destination/"paperclip/instances/default/db/pg_notify"
            self.assertTrue(restored_notify.is_dir())
            restored_notify.rmdir()
            with self.assertRaisesRegex(s.IncompletePostgresLayout, "incomplete: pg_notify"):
                s.setup(destination)
            restored_notify.mkdir()
            s.setup(destination)
