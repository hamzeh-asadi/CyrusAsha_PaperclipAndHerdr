"""Commercial desk tests: folder discovery, settings, registration and workflow resilience."""

import json
import os
import tempfile
import threading
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import app
import project_scan
import settings_store
import team_desk as desk
from paperclip_client import PaperclipError
from test_apis import serving
from test_team_desk import Board


def make_project(folder, *names, git=True):
    """Create a folder with the given marker files (names only)."""
    path = Path(folder)
    path.mkdir(parents=True, exist_ok=True)
    if git:
        (path / ".git").mkdir(exist_ok=True)
    for name in names:
        (path / name).write_text("marker", encoding="utf-8")
    return str(path)


def http_json(url, path, data=None, method=None, headers=None):
    body = None if data is None else json.dumps(data).encode("utf-8")
    request = Request(
        url + path,
        data=body,
        method=method or ("POST" if body is not None else "GET"),
        headers={"Content-Type": "application/json", **(headers or {})} if body is not None else (headers or {}),
    )
    return request


class ScanTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def test_persian_path_with_spaces_and_nested_projects(self):
        outer = Path(make_project(self.root / "مادر نمونه"))
        fa_project = make_project(outer / "پروژه من", "package.json", "AGENTS.md")
        nested = make_project(Path(fa_project) / "sub" / "backend", "pyproject.toml", git=False)
        make_project(outer / "dotnet app", "App.sln", "App.csproj", git=False)
        make_project(outer / "docs only", "AGENTS.md", git=False)
        make_project(outer / "ignored" / "node_modules" / "pkg", "package.json")
        make_project(outer / "ignored" / "build", "package.json")

        # Scanning reads directory names only: any attempt to open a project file fails.
        with patch("builtins.open", side_effect=AssertionError("scan must not open files")):
            result = project_scan.scan(str(outer))

        by_path = {p["path"]: p for p in result["projects"]}
        self.assertEqual(by_path[fa_project]["status"], "detected")
        self.assertIn(".git", by_path[fa_project]["markers"])
        self.assertIn("package.json", by_path[fa_project]["markers"])
        self.assertEqual(by_path[nested]["status"], "detected")
        dotnet = make_project(outer / "dotnet app", git=False)
        self.assertEqual(by_path[dotnet]["status"], "detected")
        docs = make_project(outer / "docs only", git=False)
        self.assertEqual(by_path[docs]["status"], "needs_review")
        self.assertFalse(any("node_modules" in p or "build" in p for p in by_path))
        self.assertFalse(result["truncated"])
        self.assertFalse(result["cancelled"])
        self.assertTrue(all(p["reason"] if "reason" in p else True for p in result["warnings"]))
        self.assertEqual(by_path[fa_project]["name"], "پروژه من")

    def test_roots_on_two_drives_when_available(self):
        seen = []
        for letter in ("C", "D"):
            base = f"{letter}:\\"
            if not os.path.isdir(base):
                continue
            try:
                folder = tempfile.mkdtemp(prefix="cyrus-scan-", dir=base)
            except OSError:
                continue
            try:
                make_project(Path(folder) / "sample app", "package.json")
                result = project_scan.scan(folder)
                self.assertEqual(len(result["projects"]), 1)
                seen.append(letter)
            finally:
                import shutil

                shutil.rmtree(folder, ignore_errors=True)
        if not seen:
            self.skipTest("no writable drive root for scan test")

    def test_junction_or_symlink_is_not_followed_and_rejected_as_root(self):
        external = make_project(self.root / "external" / "secret-project", "package.json")
        root = Path(make_project(self.root / "parent", git=False))
        link = root / "linked"
        created = False
        if os.name == "nt":
            import subprocess

            done = subprocess.run(
                ["cmd", "/c", "mklink", "/J", str(link), external],
                capture_output=True,
                text=True,
            )
            created = done.returncode == 0 and link.exists()
        if not created:
            try:
                os.symlink(external, link, target_is_directory=True)
                created = True
            except (OSError, NotImplementedError):
                created = False
        if not created:
            self.skipTest("cannot create a junction or symlink here")
        with self.assertRaises(PaperclipError) as exc:
            project_scan.validate_directory(str(link))
        self.assertEqual(exc.exception.args[0].key, "err.scanLink")
        result = project_scan.scan(str(root))
        self.assertFalse(any(p["path"].endswith("secret-project") for p in result["projects"]))
        self.assertFalse(any("linked" in p["path"] for p in result["projects"]))

    def test_reparse_fallback_without_python_junction_helper(self):
        external = make_project(self.root / "external2" / "secret-project", "package.json")
        root = Path(make_project(self.root / "parent2", git=False))
        link = root / "linked"
        created = False
        if os.name == "nt":
            import subprocess

            done = subprocess.run(
                ["cmd", "/c", "mklink", "/J", str(link), external],
                capture_output=True,
                text=True,
            )
            created = done.returncode == 0 and link.exists()
        if not created:
            try:
                os.symlink(external, link, target_is_directory=True)
                created = True
            except (OSError, NotImplementedError):
                created = False
        if not created:
            self.skipTest("cannot create a junction or symlink here")

        class Entry:
            def __init__(self, path):
                self.path = path

            def is_symlink(self):
                return False

            def stat(self, follow_symlinks=True):
                return os.lstat(self.path)

        with patch.object(project_scan.os.path, "isjunction", None, create=True):
            self.assertTrue(project_scan._is_link_path(str(link)))
        if os.name == "nt":
            self.assertTrue(project_scan._entry_is_link(Entry(str(link))))
        result = project_scan.scan(str(root))
        self.assertFalse(any("linked" in p["path"] for p in result["projects"]))

    def test_invalid_roots_are_rejected_without_listing(self):
        for value, key in [
            ("relative/folder", "err.scanAbsolute"),
            (str(self.root / "missing"), "err.scanMissing"),
            ("", "err.scanPath"),
        ]:
            with self.subTest(value=value):
                with self.assertRaises(PaperclipError) as exc:
                    project_scan.scan(value)
                self.assertEqual(exc.exception.args[0].key, key)
        file_path = self.root / "file.txt"
        file_path.write_text("x", encoding="utf-8")
        with self.assertRaises(PaperclipError) as exc:
            project_scan.scan(str(file_path))
        self.assertEqual(exc.exception.args[0].key, "err.scanNotDir")

    def test_cancel_and_reject_preview_write_nothing(self):
        parent = make_project(self.root / "parent", git=False)
        make_project(Path(parent) / "one", "package.json")
        project_scan.STATE_DIR = self.root / "state"
        self.addCleanup(lambda: setattr(project_scan, "STATE_DIR", Path(__file__).resolve().parent / "state"))
        event = threading.Event()
        event.set()
        result = project_scan.scan(parent, cancel=event)
        self.assertTrue(result["cancelled"])
        self.assertEqual(result["projects"], [])
        self.assertEqual(project_scan.list_registered(), [])
        self.assertFalse((self.root / "state").exists())

    def test_limits_cap_results_and_report_truncation(self):
        parent = Path(make_project(self.root / "many", git=False))
        for i in range(4):
            make_project(parent / f"p{i}", "package.json")
        result = project_scan.scan(parent, max_results=2, max_dirs=3)
        self.assertLessEqual(len(result["projects"]), 2)
        self.assertTrue(result["truncated"])

    def test_stream_emits_projects_and_stops_between_entries_on_cancel(self):
        parent = make_project(self.root / "stream-parent", git=False)
        make_project(Path(parent) / "one", "package.json")
        make_project(Path(parent) / "two", "pyproject.toml")
        event = threading.Event()
        events = project_scan.scan_stream(parent, cancel=event)
        first = next(events)
        self.assertIn(first["type"], ("project", "warning"))
        event.set()
        rest = list(events)
        done = next(item for item in rest if item["type"] == "done")["result"]
        self.assertTrue(done["cancelled"])
        self.assertIn("elapsedMs", done)


class FakeProjectsApi:
    def __init__(self):
        self.projects = []
        self.posts = []
        self.by_key = {}
        self.fail_get = None

    def __call__(self, path, method="GET", *, data=None):
        if method == "GET":
            if self.fail_get:
                raise self.fail_get
            if path == "/api/companies/c1/projects":
                return list(self.projects)
            raise AssertionError((method, path))
        if path == "/api/companies/c1/projects":
            self.posts.append(json.loads(json.dumps(data)))
            key = data["idempotencyKey"]
            if key not in self.by_key:
                row = {"id": f"p{len(self.projects) + 1}", "name": data["name"], "status": "in_progress"}
                self.projects.append(row)
                self.by_key[key] = row["id"]
            return next(p for p in self.projects if p["id"] == self.by_key[key])
        raise AssertionError((method, path))


class RegistryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.old_state = project_scan.STATE_DIR
        self.addCleanup(lambda: setattr(project_scan, "STATE_DIR", self.old_state))
        project_scan.STATE_DIR = self.root / "state"
        self.api = FakeProjectsApi()
        self.folder = make_project(self.root / "پروژه من", "package.json", "AGENTS.md")
        (Path(self.folder) / ".env").write_text("SECRET_TOKEN=demo-secret-value", encoding="utf-8")

    def test_register_create_is_idempotent_and_never_reads_or_sends_file_content(self):
        payload = {"companyId": "c1", "path": self.folder, "name": "پروژه من", "createNew": True}
        first = project_scan.register_project(self.api, "c1", payload)
        self.assertFalse(first["existing"])
        self.assertTrue(first["paperclipCreated"])
        self.assertEqual(first["project"]["paperclipProjectName"], "پروژه من")
        second = project_scan.register_project(self.api, "c1", payload)
        self.assertTrue(second["existing"])
        self.assertEqual(len(self.api.posts), 1)
        self.assertEqual(len(project_scan.list_registered()), 1)
        registry_text = (project_scan.STATE_DIR / "projects.json").read_text(encoding="utf-8")
        self.assertNotIn("demo-secret-value", json.dumps(self.api.posts))
        self.assertNotIn("demo-secret-value", registry_text)
        self.assertNotIn("pathKey", first["project"])
        self.assertEqual(first["project"]["markers"], [".git", "AGENTS.md", "package.json"])

    def test_register_records_no_tasks_and_keeps_only_path_mapping(self):
        project_scan.register_project(self.api, "c1", {"companyId": "c1", "path": self.folder})
        data = json.loads((project_scan.STATE_DIR / "projects.json").read_text(encoding="utf-8"))
        row = data["projects"][0]
        self.assertEqual(
            set(row),
            {"id", "companyId", "paperclipProjectId", "paperclipProjectName", "name", "path", "pathKey", "markers", "createdAt", "updatedAt"},
        )

    def test_existing_board_project_reuse_and_explicit_link(self):
        self.api.projects.append({"id": "p-existing", "name": "Proj", "status": "in_progress"})
        result = project_scan.register_project(
            self.api, "c1", {"companyId": "c1", "path": self.folder, "name": "Proj"}
        )
        self.assertFalse(result["paperclipCreated"])
        self.assertEqual(result["project"]["paperclipProjectId"], "p-existing")
        other = make_project(self.root / "second", "package.json", git=False)
        with self.assertRaises(PaperclipError) as exc:
            project_scan.register_project(
                self.api, "c1", {"companyId": "c1", "path": other, "name": "X", "paperclipProjectId": "p-existing"}
            )
        self.assertEqual(exc.exception.args[0].key, "err.projectBound")
        self.assertEqual(exc.exception.status, 409)

    def test_board_failure_does_not_register(self):
        self.api.fail_get = PaperclipError("down", 503)
        with self.assertRaises(PaperclipError) as exc:
            project_scan.register_project(self.api, "c1", {"companyId": "c1", "path": self.folder})
        self.assertEqual(exc.exception.status, 502)
        self.assertEqual(exc.exception.args[0].key, "err.projectList")
        self.assertEqual(project_scan.list_registered(), [])
        self.assertFalse((project_scan.STATE_DIR / "projects.json").exists())

    def test_relocate_fixes_path_without_deleting_project(self):
        first = project_scan.register_project(self.api, "c1", {"companyId": "c1", "path": self.folder})["project"]
        posts_before = len(self.api.posts)
        moved = make_project(self.root / "پروژه منتقل‌شده", "package.json")
        result = project_scan.relocate_project(
            {"companyId": "c1", "id": first["id"], "path": moved}, "c1"
        )
        self.assertEqual(result["project"]["path"], moved)
        self.assertEqual(result["project"]["paperclipProjectId"], first["paperclipProjectId"])
        self.assertEqual(len(project_scan.list_registered()), 1)
        self.assertEqual(len(self.api.posts), posts_before)

    def test_reject_unknown_payload_and_unsafe_name(self):
        with self.assertRaises(PaperclipError):
            project_scan.register_project(self.api, "c1", {"companyId": "c1", "path": self.folder, "extra": 1})
        with self.assertRaises(PaperclipError):
            project_scan.register_project(
                self.api, "c1", {"companyId": "c1", "path": self.folder, "name": "line\nbreak"}
            )
        self.assertEqual(project_scan.list_registered(), [])


class SettingsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.old_state, self.old_env = settings_store.STATE_DIR, settings_store.ENV_PATH
        self.addCleanup(lambda: (setattr(settings_store, "STATE_DIR", self.old_state), setattr(settings_store, "ENV_PATH", self.old_env)))
        settings_store.STATE_DIR = root / "state"
        settings_store.ENV_PATH = root / ".env"
        env = {
            "PAPERCLIP_API_URL": "",
            "PAPERCLIP_COMPANY_ID": "",
            "PAPERCLIP_API_KEY": "",
            "HERDR_DESK_EXE": "",
            "OPENCLAW_API_URL": "",
            "OPENCLAW_MODEL": "",
            "OPENCLAW_API_KEY": "",
        }
        self.env_patch = patch.dict(os.environ, env)
        self.env_patch.start()
        self.addCleanup(self.env_patch.stop)

    def test_groups_and_secret_never_in_snapshot_or_export(self):
        settings = settings_store.public_snapshot()
        for group in ("paths", "paperclip", "herdr", "openclaw", "execution"):
            self.assertIn(group, settings["groups"])
        self.assertFalse(settings["groups"]["execution"]["scheduledRuns"])
        self.assertFalse(settings["groups"]["execution"]["automaticRuns"])
        self.assertTrue(settings["groups"]["execution"]["confirmRelease"])
        secret = "sk-test-SECRET-98765"
        saved = settings_store.update_settings({"paperclip": {"apiKey": secret, "url": "http://localhost:3100"}})
        self.assertNotIn(secret, json.dumps(saved))
        self.assertTrue(saved["groups"]["paperclip"]["apiKeyConfigured"])
        settings_text = (settings_store.STATE_DIR / "settings.json").read_text(encoding="utf-8")
        self.assertNotIn(secret, settings_text)
        self.assertNotIn("apiKey", json.loads(settings_text)["paperclip"])
        env_text = settings_store.ENV_PATH.read_text(encoding="utf-8") if settings_store.ENV_PATH.exists() else ""
        self.assertNotIn(secret, env_text)
        store = (settings_store.STATE_DIR / "secrets.dpapi").read_bytes()
        self.assertNotIn(secret.encode("utf-8"), store)
        self.assertEqual(settings_store.secret_value("PAPERCLIP_API_KEY"), secret)
        self.assertEqual(os.environ["PAPERCLIP_API_KEY"], secret)

    def test_legacy_plaintext_env_key_is_migrated_and_never_copied_by_revert(self):
        fake = "sk-fake-legacy-001122"
        settings_store.ENV_PATH.write_text(
            f"# keep this comment\nPAPERCLIP_API_KEY={fake}\nOPENCLAW_API_KEY=sk-fake-openclaw-3344\n",
            encoding="utf-8",
        )
        os.environ["PAPERCLIP_API_KEY"] = fake
        settings_store.migrate_legacy_secrets()
        env_text = settings_store.ENV_PATH.read_text(encoding="utf-8")
        self.assertNotIn(fake, env_text)
        self.assertNotIn("sk-fake-openclaw-3344", env_text)
        self.assertIn("# keep this comment", env_text)
        self.assertEqual(settings_store.secret_value("PAPERCLIP_API_KEY"), fake)
        self.assertEqual(settings_store.secret_value("OPENCLAW_API_KEY"), "sk-fake-openclaw-3344")
        store = (settings_store.STATE_DIR / "secrets.dpapi").read_bytes()
        self.assertNotIn(fake.encode(), store)
        # Save another change and revert; no plaintext copy appears anywhere.
        settings_store.update_settings({"paperclip": {"url": "http://127.0.0.1:3111"}})
        settings_store.update_settings({"paperclip": {"url": "http://127.0.0.1:3222"}})
        settings_store.revert_settings()
        for path in settings_store.STATE_DIR.rglob("*"):
            if path.is_file():
                self.assertNotIn(fake.encode(), path.read_bytes(), str(path))
        if settings_store.ENV_PATH.exists():
            self.assertNotIn(fake, settings_store.ENV_PATH.read_text(encoding="utf-8"))
        self.assertEqual(settings_store.secret_value("PAPERCLIP_API_KEY"), fake)
        self.assertFalse((settings_store.STATE_DIR / ".secrets.bak").exists())

    def test_revert_restores_previous_settings_and_removes_new_secret(self):
        settings_store.update_settings({"paperclip": {"url": "http://127.0.0.1:3111"}})
        settings_store.update_settings({"paperclip": {"url": "http://127.0.0.1:3222", "apiKey": "sk-second-secret"}})
        self.assertEqual(settings_store.public_snapshot()["groups"]["paperclip"]["url"], "http://127.0.0.1:3222")
        restored = settings_store.revert_settings()
        self.assertEqual(restored["groups"]["paperclip"]["url"], "http://127.0.0.1:3111")
        self.assertFalse(restored["groups"]["paperclip"]["apiKeyConfigured"])
        self.assertNotIn("sk-second-secret", settings_store.ENV_PATH.read_text(encoding="utf-8") if settings_store.ENV_PATH.exists() else "")
        self.assertNotIn("PAPERCLIP_API_KEY", os.environ)
        for path in settings_store.STATE_DIR.rglob("*"):
            if path.is_file():
                self.assertNotIn(b"sk-second-secret", path.read_bytes(), str(path))
        with self.assertRaises(PaperclipError) as exc:
            settings_store.revert_settings()
        self.assertEqual(exc.exception.args[0].key, "err.noBackup")

    def test_single_save_can_revert_to_defaults(self):
        settings_store.update_settings({"paperclip": {"url": "http://127.0.0.1:3111"}})
        restored = settings_store.revert_settings()
        self.assertEqual(restored["groups"]["paperclip"]["url"], "http://127.0.0.1:3100")
        self.assertFalse((settings_store.STATE_DIR / "settings.json").exists())

    def test_clear_key_removes_line(self):
        settings_store.update_settings({"openclaw": {"apiKey": "sk-openclaw-secret"}})
        self.assertEqual(settings_store.secret_value("OPENCLAW_API_KEY"), "sk-openclaw-secret")
        self.assertNotIn("sk-openclaw-secret", settings_store.ENV_PATH.read_text(encoding="utf-8") if settings_store.ENV_PATH.exists() else "")
        cleared = settings_store.update_settings({"openclaw": {"clearApiKey": True}})
        self.assertFalse(cleared["groups"]["openclaw"]["apiKeyConfigured"])
        self.assertEqual(settings_store.secret_value("OPENCLAW_API_KEY"), "")
        self.assertNotIn("OPENCLAW_API_KEY", os.environ)

    def test_validation_rejects_scheduler_bad_paths_and_endpoints(self):
        folder = Path(self.temp.name) / "scan root"
        folder.mkdir()
        saved = settings_store.update_settings({"paths": {"scanRoots": [str(folder), str(folder)]}})
        self.assertEqual(saved["groups"]["paths"]["scanRoots"], [str(folder)])
        for payload, key, status in [
            ({"execution": {"scheduledRuns": True}}, "err.noScheduler", 409),
            ({"execution": {"automaticRuns": True}}, "err.noScheduler", 409),
            ({"execution": {"confirmRelease": False}}, "err.confirmRequired", 409),
            ({"paths": {"scanRoots": [str(Path(self.temp.name) / "missing")]}}, "err.scanRoots", 400),
            ({"openclaw": {"endpoint": "http://user:pass@host"}}, "err.endpoint", 400),
            ({"paperclip": {"url": "javascript:alert(1)"}}, "err.url", 400),
            ({"paperclip": {"apiKey": "line1\nline2"}}, "err.secretFormat", 400),
            ({"herdr": {"executable": "herdr.exe"}}, "err.herdrExe", 400),
        ]:
            with self.subTest(payload=payload):
                with self.assertRaises(PaperclipError) as exc:
                    settings_store.update_settings(payload)
                self.assertEqual(exc.exception.args[0].key, key)
                self.assertEqual(exc.exception.status, status)

    def test_openclaw_probe_reports_three_states_and_models_alone_is_not_ready(self):
        settings_store.update_settings(
            {
                "openclaw": {
                    "endpoint": "http://127.0.0.1:18789",
                    "model": "fast-model",
                    "apiKey": "sk-probe-secret",
                }
            }
        )
        calls = []

        def fake_request(url, *, method="GET", body=None, key="", timeout=5):
            calls.append((url, method, body, key))
            if url.endswith("/v1/models"):
                return 200, {"data": [{"id": "fast-model"}, {"id": "other"}]}, None
            if url.endswith("/v1/chat/completions"):
                return 200, {"id": "chat-1", "choices": [{"message": {"content": "OK"}}]}, None
            return 404, None, "http"

        with patch.object(settings_store, "_openclaw_request", side_effect=fake_request):
            probe = settings_store.test_openclaw(run_test=False)
            self.assertTrue(probe["apiReachable"])
            self.assertTrue(probe["modelAccess"])
            self.assertIsNone(probe["testRun"])
            self.assertFalse(probe["ok"])
            self.assertEqual(probe["message"].key, "conn.openclawModelOkNoRun")
            self.assertEqual(calls[0][0], "http://127.0.0.1:18789/v1/models")
            self.assertEqual(calls[0][3], "sk-probe-secret")
            verified = settings_store.test_openclaw(run_test=True)
            self.assertTrue(verified["ok"])
            self.assertTrue(verified["testRun"])
            self.assertEqual(verified["message"].key, "conn.openclawVerified")
            self.assertEqual(calls[-1][1], "POST")
            self.assertEqual(calls[-1][2]["model"], "fast-model")

        with patch.object(
            settings_store, "_openclaw_request", return_value=(200, {"data": [{"id": "other"}]}, None)
        ):
            denied = settings_store.test_openclaw(run_test=True)
            self.assertTrue(denied["apiReachable"])
            self.assertFalse(denied["modelAccess"])
            self.assertFalse(denied["testRun"])
            self.assertFalse(denied["ok"])
            self.assertEqual(denied["message"].key, "conn.openclawModelDenied")

        with patch.object(settings_store, "_openclaw_request", return_value=(401, None, "http")):
            unauthorized = settings_store.test_openclaw()
            self.assertTrue(unauthorized["apiReachable"])
            self.assertFalse(unauthorized["modelAccess"])
            self.assertFalse(unauthorized["ok"])
            self.assertEqual(unauthorized["message"].key, "conn.openclawAuth")
            self.assertNotIn("sk-probe-secret", unauthorized["message"].render("en"))

        with patch.object(settings_store, "_openclaw_request", return_value=(None, None, "unreachable")):
            unreachable = settings_store.test_openclaw()
            self.assertFalse(unreachable["apiReachable"])
            self.assertFalse(unreachable["ok"])
            self.assertEqual(unreachable["message"].key, "conn.openclawUnreachable")


class WorkflowBoard(Board):
    """Board that also serves the project, health and run routes."""

    def __init__(self):
        super().__init__()
        self.project_rows = []
        self.project_posts = []
        self.project_keys = {}
        self.runs = []
        self.agents_route = "/api/companies/c1/agents"

    def __call__(self, path, method="GET", *, data=None, **kwargs):
        if path == "/api/health":
            return {"status": "ok"}
        if path == "/api/companies":
            return [{"id": self.company, "name": "test"}]
        if path == "/api/companies/c1":
            return {"id": "c1", "name": "test", "issuePrefix": "TST"}
        if path == "/api/companies/c1/projects" and method == "GET":
            return list(self.project_rows)
        if path == "/api/companies/c1/projects" and method == "POST":
            self.writes.append((method, path, json.loads(json.dumps(data))))
            self.project_posts.append(json.loads(json.dumps(data)))
            key = data["idempotencyKey"]
            if key not in self.project_keys:
                row = {"id": f"p{len(self.project_rows) + 1}", "name": data["name"], "status": "in_progress"}
                self.project_rows.append(row)
                self.project_keys[key] = row["id"]
            return next(p for p in self.project_rows if p["id"] == self.project_keys[key])
        if path.startswith("/api/companies/c1/heartbeat-runs"):
            return self.runs
        if path == "/api/companies/c1/agents":
            return self.members
        return super().__call__(path, method, data=data)


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.old_state = project_scan.STATE_DIR
        self.addCleanup(lambda: setattr(project_scan, "STATE_DIR", self.old_state))
        project_scan.STATE_DIR = self.root / "state"
        self.board = WorkflowBoard()
        self.inventory = patch.object(
            desk, "live_sessions", return_value=[{"name": "studio", "running": True}]
        )
        self.inventory.start()
        self.addCleanup(self.inventory.stop)

    def test_plan_project_is_company_scoped_and_replay_never_duplicates(self):
        self.board.project_rows = [{"id": "p-c1", "name": "Project", "status": "in_progress"}]
        self.board.members.append(
            {"id": "worker", "name": "Worker", "status": "idle", "companyId": "c1"}
        )
        base = {
            "companyId": "c1",
            "requestId": str(uuid.uuid4()),
            "title": "کار پروژه‌ای",
            "steps": [{"title": "زیرکار", "assigneeAgentId": "worker"}],
        }
        # Missing project or a project of another company is rejected before any write.
        with self.assertRaises(PaperclipError) as exc:
            desk.save_plan(self.board, "c1", base)
        self.assertEqual(exc.exception.args[0].key, "err.projectRequired")
        with self.assertRaises(PaperclipError) as exc:
            desk.save_plan(self.board, "c1", dict(base, projectId="p-other-company"))
        self.assertEqual(exc.exception.args[0].key, "err.projectMissing")
        self.assertEqual(self.board.writes, [])
        # Parent and children are created with the project in the create call itself.
        first = desk.save_plan(self.board, "c1", dict(base, projectId="p-c1"))
        self.assertEqual(first["parent"]["projectId"], "p-c1")
        self.assertTrue(all(c["projectId"] == "p-c1" for c in first["children"]))
        posts = [d for m, p, d in self.board.writes if m == "POST"]
        self.assertEqual(len(posts), 2)
        self.assertTrue(all(d.get("projectId") == "p-c1" for d in posts))
        self.assertFalse(any(m == "PATCH" for m, _, _ in self.board.writes))
        # A double click or a lost response replays the same requestId without duplicates.
        issues_before = len(self.board.issues)
        second = desk.save_plan(self.board, "c1", dict(base, projectId="p-c1"))
        self.assertEqual(second["parent"]["id"], first["parent"]["id"])
        self.assertEqual(len(self.board.issues), issues_before)
        self.assertEqual(
            [c["id"] for c in second["children"]], [c["id"] for c in first["children"]]
        )
        self.assertTrue(all(m == "POST" for m, _, _ in self.board.writes))
        # Existing parent inherits its project; a different project is refused.
        split = dict(base, requestId=str(uuid.uuid4()), parentId=first["parent"]["id"], title="")
        with self.assertRaises(PaperclipError) as exc:
            desk.save_plan(self.board, "c1", dict(split, projectId="p-other-company"))
        self.assertEqual(exc.exception.args[0].key, "err.projectMissing")
        inherited = desk.save_plan(self.board, "c1", split)
        self.assertEqual(inherited["children"][0]["projectId"], "p-c1")

    def test_full_manual_workflow_with_registration_review_and_double_release(self):
        folder = make_project(self.root / "مشتری آزمایشی", "package.json", "AGENTS.md")
        fatal = patch.object(desk, "live_targets", side_effect=AssertionError("manual must not call Herdr"))
        registered = project_scan.register_project(
            self.board, "c1", {"companyId": "c1", "path": folder, "name": "مشتری آزمایشی"}
        )
        with fatal:
            enrolled = desk.enroll(self.board, "c1", {"companyId": "c1", "name": "دستی", "mode": "manual"})
            self.assertEqual(len(self.board.project_posts), 1)
            self.assertRegex(registered["project"]["paperclipProjectId"], r"^p\d+$")
            self.assertNotIn(Path(folder).name, json.dumps(self.board.project_posts[0]))
            agent = enrolled["agent"]["id"]
            self.board.members[-1]["status"] = "idle"
            plan = desk.save_plan(
                self.board,
                "c1",
                {
                    "companyId": "c1",
                    "requestId": str(uuid.uuid4()),
                    "projectId": self.board.project_rows[0]["id"],
                    "title": "ساخت صفحه اصلی",
                    "steps": [{"title": "پیاده‌سازی", "assigneeAgentId": agent}],
                },
            )
            issue = plan["children"][0]
            self.assertEqual(issue["status"], "backlog")
            release = {"companyId": "c1", "issueId": issue["id"], "assigneeAgentId": agent, "action": "release"}
            self.assertEqual(desk.advance(self.board, "c1", release)["issue"]["status"], "in_progress")
            with self.assertRaises(PaperclipError) as exc:
                desk.advance(self.board, "c1", release)
            self.assertEqual(exc.exception.args[0].key, "err.transition")
            review = dict(release, action="review")
            self.assertEqual(desk.advance(self.board, "c1", review)["issue"]["status"], "in_review")
            # A second click on the same action never re-sends a transition or starts a run.
            with self.assertRaises(PaperclipError):
                desk.advance(self.board, "c1", review)
            self.assertEqual(self.board.issues[issue["id"]]["status"], "in_review")
            self.assertFalse(any("heartbeat/invoke" in p for _, p, _ in self.board.writes))

    def test_paperclip_down_and_timeout_are_not_reported_as_success(self):
        # Server unreachable returns available:false; invalid scan paths stay 400.
        with (
            serving(app.DashboardHandler) as server,
            patch.object(app, "COMPANY_ID", "c1"),
            patch.object(app, "paperclip_json", side_effect=PaperclipError("down", 503)),
        ):
            url = f"http://127.0.0.1:{server.server_port}"
            with urlopen(http_json(url, "/api/runs"), timeout=5) as response:
                data = json.load(response)
            self.assertEqual(data, {"runs": [], "available": False})
            with self.assertRaises(HTTPError) as exc:
                urlopen(http_json(url, "/api/projects/discover", {"root": str(self.root / "missing")}), timeout=5)
            self.assertEqual(exc.exception.code, 400)
            exc.exception.close()

    def test_run_summary_keeps_unknown_cost_and_uncertain_status(self):
        summary = app.safe_run_summary(
            {
                "id": "run-1",
                "agentId": "a1",
                "status": "running",
                "createdAt": "2026-01-01T00:00:00Z",
                "providerStopped": False,
                "costUsd": "not-a-number",
                "inputTokens": 10,
            }
        )
        self.assertFalse(summary["costKnown"])
        self.assertIsNone(summary["costUsd"])
        self.assertTrue(summary["usageKnown"])
        self.assertTrue(summary["uncertain"])
        self.assertEqual(summary["inputTokens"], 10)
        unknown = app.safe_run_summary({"id": "run-2", "status": "timeout"})
        self.assertTrue(unknown["uncertain"])
        self.assertFalse(unknown["costKnown"])
        self.assertFalse(unknown["usageKnown"])
        no_stop = app.safe_run_summary({"id": "run-3", "status": "succeeded", "providerStopped": False})
        self.assertTrue(no_stop["uncertain"])

    def test_stop_is_successful_only_when_adapter_confirmed(self):
        unconfirmed = app.safe_run_summary({"id": "r1", "status": "cancelled"})
        self.assertFalse(unconfirmed["stopConfirmed"])
        self.assertTrue(unconfirmed["uncertain"])
        confirmed = app.safe_run_summary({"id": "r2", "status": "cancelled", "providerStopped": True})
        self.assertTrue(confirmed["stopConfirmed"])
        self.assertFalse(confirmed["uncertain"])

    def test_agent_check_manual_claims_no_execution_and_run_http_safe(self):
        self.board.members = [
            {
                "id": "m1",
                "name": "Manual worker",
                "status": "idle",
                "companyId": "c1",
                "metadata": {"herdrDesk": {"mode": "manual", "target": ""}},
                "adapterConfig": {"env": {"SECRET": "do-not-leak"}},
            }
        ]
        self.board.runs = [
            {
                "id": "run-9",
                "agentId": "m1",
                "status": "running",
                "providerStopped": False,
                "costUsd": "bad",
                "usage": {"inputTokens": "x"},
                "secret": "do-not-leak",
            }
        ]
        fatal = patch.object(app, "herdr_binary", side_effect=AssertionError("manual check must not inspect Herdr"))
        with (
            serving(app.DashboardHandler) as server,
            patch.object(app, "COMPANY_ID", "c1"),
            patch.object(app, "paperclip_json", self.board),
            fatal,
        ):
            url = f"http://127.0.0.1:{server.server_port}"
            with urlopen(http_json(url, "/api/agents/m1/check", {}), timeout=5) as response:
                check = json.load(response)["check"]
            self.assertFalse(check["executable"])
            self.assertTrue(check["ready"])
            self.assertEqual(check["mode"], "manual")
            with urlopen(http_json(url, "/api/runs"), timeout=5) as response:
                text = response.read().decode("utf-8")
            runs = json.loads(text)["runs"]
            self.assertNotIn("do-not-leak", text)
            self.assertTrue(runs[0]["uncertain"])
            self.assertFalse(runs[0]["costKnown"])
            self.assertFalse(runs[0]["usageKnown"])


class HttpDeskTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.old_scan, self.old_state, self.old_env = (
            project_scan.STATE_DIR,
            settings_store.STATE_DIR,
            settings_store.ENV_PATH,
        )
        self.addCleanup(
            lambda: (
                setattr(project_scan, "STATE_DIR", self.old_scan),
                setattr(settings_store, "STATE_DIR", self.old_state),
                setattr(settings_store, "ENV_PATH", self.old_env),
            )
        )
        project_scan.STATE_DIR = self.root / "state"
        settings_store.STATE_DIR = self.root / "state"
        settings_store.ENV_PATH = self.root / ".env"
        env = {
            "PAPERCLIP_API_URL": "",
            "PAPERCLIP_COMPANY_ID": "",
            "PAPERCLIP_API_KEY": "",
            "HERDR_DESK_EXE": "",
            "OPENCLAW_API_URL": "",
            "OPENCLAW_MODEL": "",
            "OPENCLAW_API_KEY": "",
        }
        self.env_patch = patch.dict(os.environ, env)
        self.env_patch.start()
        self.addCleanup(self.env_patch.stop)

    def test_discover_register_list_and_relocate_over_http(self):
        board = WorkflowBoard()
        project = make_project(self.root / "پروژه فارسی", "package.json")
        with (
            serving(app.DashboardHandler) as server,
            patch.object(app, "COMPANY_ID", "c1"),
            patch.object(app, "PAPERCLIP_URL", "http://localhost:3100"),
            patch.object(app, "PAPERCLIP_API_KEY", ""),
            patch.object(app, "paperclip_json", board),
        ):
            url = f"http://127.0.0.1:{server.server_port}"
            listing = json.load(urlopen(http_json(url, "/api/projects"), timeout=5))
            self.assertTrue(listing["paperclip_online"])
            scan = json.load(
                urlopen(http_json(url, "/api/projects/discover", {"root": str(project), "scanId": "scan-12345678"}), timeout=5)
            )
            self.assertEqual(scan["projects"][0]["path"], project)
            self.assertEqual(scan["scanId"], "scan-12345678")
            cancelled = json.load(
                urlopen(http_json(url, "/api/projects/discover/cancel", {"scanId": "scan-12345678"}), timeout=5)
            )
            self.assertFalse(cancelled["cancelled"])
            self.assertEqual(project_scan.list_registered(), [])
            body = {"companyId": "c1", "path": project, "name": "پروژه فارسی", "createNew": True}
            created = json.load(urlopen(http_json(url, "/api/projects/register", body), timeout=5))
            self.assertFalse(created["existing"])
            again = json.load(urlopen(http_json(url, "/api/projects/register", body), timeout=5))
            self.assertTrue(again["existing"])
            self.assertEqual(len(board.project_posts), 1)
            moved = make_project(self.root / "پروژه جابه‌جا", "package.json")
            relocated = json.load(
                urlopen(
                    http_json(
                        url,
                        "/api/projects/relocate",
                        {"companyId": "c1", "id": created["project"]["id"], "path": moved},
                    ),
                    timeout=5,
                )
            )
            self.assertEqual(relocated["project"]["path"], moved)
            listing = json.load(urlopen(http_json(url, "/api/projects"), timeout=5))
            self.assertEqual(listing["projects"][0]["paperclipProjectState"], "linked")

    def test_settings_and_diagnostics_never_return_or_persist_secret_in_json(self):
        board = WorkflowBoard()
        secret = "sk-http-SECRET-445566"
        with (
            serving(app.DashboardHandler) as server,
            patch.object(app, "COMPANY_ID", "c1"),
            patch.object(app, "PAPERCLIP_URL", "http://localhost:3100"),
            patch.object(app, "PAPERCLIP_API_KEY", ""),
            patch.object(app, "paperclip_json", board),
        ):
            url = f"http://127.0.0.1:{server.server_port}"
            initial = json.load(urlopen(http_json(url, "/api/settings"), timeout=5))
            self.assertEqual(initial["groups"]["paperclip"]["url"], "http://127.0.0.1:3100")
            saved = json.load(
                urlopen(
                    http_json(
                        url,
                        "/api/settings",
                        {"paperclip": {"url": "http://localhost:3100", "apiKey": secret}},
                    ),
                    timeout=5,
                )
            )
            self.assertTrue(saved["saved"])
            self.assertNotIn(secret, json.dumps(saved))
            diag = urlopen(http_json(url, "/api/diagnostics"), timeout=5)
            diag_text = diag.read().decode("utf-8")
            self.assertNotIn(secret, diag_text)
            diag_data = json.loads(diag_text)
            self.assertTrue(diag_data["binding"]["loopbackOnly"])
            self.assertTrue(diag_data["openclaw"] is not None)
            self.assertEqual(diag_data["execution"]["scheduledRuns"], False)
            self.assertNotIn(secret, (self.root / ".env").read_text(encoding="utf-8") if (self.root / ".env").exists() else "")
            self.assertNotIn(secret, (self.root / "state" / "settings.json").read_text(encoding="utf-8"))
            self.assertTrue((self.root / "state" / "secrets.dpapi").is_file())
            self.assertNotIn(secret.encode(), (self.root / "state" / "secrets.dpapi").read_bytes())
            test = json.load(urlopen(http_json(url, "/api/settings/test", {"service": "paperclip"}), timeout=5))
            self.assertTrue(test["ok"])
            self.assertNotIn(secret, json.dumps(test))
            reverted = json.load(urlopen(http_json(url, "/api/settings/revert", {}), timeout=5))
            self.assertTrue(reverted["reverted"])
            self.assertFalse(reverted["groups"]["paperclip"]["apiKeyConfigured"])
            self.assertFalse((self.root / ".env").exists())
            self.assertFalse((self.root / "state" / "secrets.dpapi").exists())
            for bad in [{"service": "other"}, {"service": "paperclip", "extra": 1}]:
                with self.assertRaises(HTTPError) as exc:
                    urlopen(http_json(url, "/api/settings/test", bad), timeout=5)
                self.assertEqual(exc.exception.code, 400)
                exc.exception.close()
            with self.assertRaises(HTTPError) as exc:
                urlopen(http_json(url, "/api/settings", {"execution": {"scheduledRuns": True}}), timeout=5)
            self.assertEqual(exc.exception.code, 409)
            exc.exception.close()
            cross = Request(
                url + "/api/settings",
                method="POST",
                data=json.dumps({}).encode(),
                headers={"Content-Type": "application/json", "Sec-Fetch-Site": "cross-site"},
            )
            with self.assertRaises(HTTPError) as exc:
                urlopen(cross, timeout=5)
            self.assertEqual(exc.exception.code, 403)
            exc.exception.close()


    def test_stream_discover_recent_paths_pick_folder_and_openclaw_states_over_http(self):
        board = WorkflowBoard()
        folder = make_project(self.root / "stream reg", "package.json")
        env = {"PAPERCLIP_API_URL": "", "PAPERCLIP_COMPANY_ID": "", "PAPERCLIP_API_KEY": ""}
        with (
            serving(app.DashboardHandler) as server,
            patch.object(app, "COMPANY_ID", "c1"),
            patch.object(app, "PAPERCLIP_URL", "http://localhost:3100"),
            patch.object(app, "PAPERCLIP_API_KEY", ""),
            patch.object(app, "paperclip_json", board),
            patch.dict(os.environ, env),
        ):
            url = f"http://127.0.0.1:{server.server_port}"
            request = Request(
                url + "/api/projects/discover",
                data=json.dumps({"root": folder, "scanId": "stream-scan-1", "stream": True}).encode(),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urlopen(request, timeout=10) as response:
                self.assertEqual(response.headers.get_content_type(), "application/x-ndjson")
                events = [json.loads(line) for line in response.read().decode().splitlines() if line.strip()]
            types = [item["type"] for item in events]
            self.assertIn("project", types)
            self.assertEqual(types[-1], "done")
            done = events[-1]["result"]
            self.assertEqual(done["projects"][0]["path"], folder)
            self.assertIn(folder, done["recent"])
            settings = json.load(urlopen(http_json(url, "/api/settings"), timeout=5))
            self.assertIn(folder, settings["groups"]["paths"]["recent"])
            with patch.object(app, "pick_local_folder", return_value={"path": folder, "cancelled": False}):
                picked = json.load(
                    urlopen(http_json(url, "/api/projects/pick-folder", {"initial": ""}), timeout=5)
                )
            self.assertEqual(picked["path"], folder)
            with patch.object(app, "pick_local_folder", return_value={"error": "unavailable"}):
                with self.assertRaises(HTTPError) as exc:
                    urlopen(http_json(url, "/api/projects/pick-folder", {"initial": ""}), timeout=5)
                self.assertEqual(exc.exception.code, 503)
                exc.exception.close()
            probe = {
                "ok": False,
                "apiReachable": True,
                "modelAccess": True,
                "testRun": None,
                "model": "fast-model",
                "message": __import__("desk_text").Message("conn.openclawModelOkNoRun", model="fast-model"),
            }
            with patch.object(settings_store, "test_openclaw", return_value=probe):
                result = json.load(
                    urlopen(http_json(url, "/api/settings/test", {"service": "openclaw"}), timeout=5)
                )
            self.assertFalse(result["ok"])
            self.assertTrue(result["apiReachable"])
            self.assertTrue(result["modelAccess"])
            self.assertIsNone(result["testRun"])
            with self.assertRaises(HTTPError) as exc:
                urlopen(http_json(url, "/api/settings/test", {"service": "paperclip", "runTest": True}), timeout=5)
            self.assertEqual(exc.exception.code, 400)
            exc.exception.close()

    def test_non_loopback_host_is_refused(self):
        import contextlib
        import io
        import sys

        with (
            patch.dict(os.environ, {"DASHBOARD_HOST": "0.0.0.0"}),
            patch.object(sys, "argv", ["app.py"]),
            contextlib.redirect_stderr(io.StringIO()),
        ):
            with self.assertRaises(SystemExit):
                app.main()


if __name__ == "__main__":
    unittest.main()
