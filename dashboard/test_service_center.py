"""Regression tests for the local, pre-authorized Herdr console."""

from http.client import HTTPConnection
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch

import app
from service_center import HerdrConsole


class FirstWorkspaceTests(unittest.TestCase):
    def test_first_workspace_is_local_owned_and_creation_sends_only_name(self):
        url = "http://127.0.0.1:19101"
        with patch.multiple(app, OWNED_PAPERCLIP_BASE=url, PAPERCLIP_URL=url, COMPANY_ID=""), patch.object(
            app, "paperclip_json", side_effect=[[], {"id":"first"}, [{"id":"first"}]]
        ) as api:
            self.assertTrue(app.can_create_first_workspace())
            self.assertEqual(app.create_first_workspace({"name":" My team ", "confirm":True}), {"created": True})
            self.assertEqual(api.call_args_list[1].kwargs,
                             {"method":"POST", "base_url":url, "data":{"name":"My team"}, "timeout":20})
            with self.assertRaises(app.PaperclipError) as duplicate:
                app.create_first_workspace({"name":"Second team", "confirm":True})
            self.assertEqual(duplicate.exception.status, 409)
            self.assertEqual(api.call_count, 3)

    def test_bad_payload_and_external_or_changed_service_cannot_create(self):
        local = "http://127.0.0.1:19101"
        with patch.multiple(app, OWNED_PAPERCLIP_BASE=local, PAPERCLIP_URL=local, COMPANY_ID=""), patch.object(
            app, "paperclip_json"
        ) as api:
            for payload in ({"name":"Team", "confirm":False}, {"name":"", "confirm":True},
                            {"name":"Team", "confirm":True, "adapter":"spawn"}):
                with self.assertRaises(app.PaperclipError) as bad:
                    app.create_first_workspace(payload)
                self.assertEqual(bad.exception.status, 400)
            with patch.object(app, "PAPERCLIP_URL", "https://example.invalid"):
                with self.assertRaises(app.PaperclipError) as external:
                    app.create_first_workspace({"name":"Team", "confirm":True})
                self.assertEqual(external.exception.status, 409)
            api.assert_not_called()


class HerdrConsoleTests(unittest.TestCase):
    def test_exact_launcher_no_secrets_no_duplicate(self):
        with tempfile.TemporaryDirectory() as folder:
            exe = Path(folder) / "herdr.exe"
            exe.touch()
            session = "team-desk-0123456789ab"
            console = HerdrConsole(str(exe), session, {
                "PATH": "kept", "PAPERCLIP_API_KEY": "synthetic",
                "DATABASE_URL": "synthetic", "OPENCLAW_API_KEY": "synthetic"
            })
            def payload(running, error=False):
                return Mock(stdout=json.dumps({"sessions": [
                    {"name": "other", "running": True},
                    {"name": session, "running": running, "connection_error": error},
                ]}))
            with patch("service_center.subprocess.run", side_effect=[
                payload(False), payload(True, True), payload(True)
            ]) as check, patch("service_center.subprocess.Popen") as launch, patch(
                "service_center.subprocess.CREATE_NEW_CONSOLE", 16, create=True
            ):
                launch.return_value.poll.return_value = None
                self.assertEqual(console.open(), "session-not-ready")
                self.assertEqual(console.open(), "session-not-ready")
                launch.assert_not_called()
                self.assertEqual(console.open(), "requested")
                self.assertEqual(console.open(), "already-open")
                launch.assert_called_once()
                self.assertEqual(check.call_args.args[0], [str(exe), "session", "list", "--json"])
                self.assertEqual(launch.call_args.args[0], [str(exe), "session", "attach", session])
                self.assertEqual(launch.call_args.kwargs["env"], {"PATH":"kept"})
                self.assertEqual(launch.call_args.kwargs["creationflags"], 16)

    def test_http_requires_local_same_origin_and_explicit_fixed_body(self):
        with app.DeskRuntimeServer(("127.0.0.1", 0), app.DashboardHandler) as server:
            console = Mock(configured=True)
            console.open.return_value = "requested"
            server.desk_herdr_console = console
            worker = threading.Thread(target=server.serve_forever, daemon=True)
            worker.start()
            host = f"127.0.0.1:{server.server_port}"
            origin = f"http://{host}"
            def request(method, path, body=None, **headers):
                connection = HTTPConnection(host, timeout=4)
                try:
                    if body is not None:
                        headers["Content-Type"] = "application/json"
                        body = json.dumps(body)
                    connection.request(method, path, body, headers)
                    response = connection.getresponse()
                    return response.status, json.loads(response.read())
                finally:
                    connection.close()
            route = "/api/service/herdr-console"
            try:
                self.assertTrue(request("GET", "/api/service/runtime")[1]["herdrConsoleAvailable"])
                self.assertEqual(request("POST", route, {"confirm": True})[0], 403)
                self.assertEqual(request("POST", route, {"confirm": True}, Origin="https://foreign.test")[0], 403)
                self.assertEqual(request("POST", route, {"confirm": True}, **{"Origin":origin,"Sec-Fetch-Site":"cross-site"})[0], 403)
                self.assertEqual(request("POST", route, {"confirm": True, "session":"another"}, Origin=origin)[0], 400)
                self.assertEqual(request("POST", route, {"confirm": "true"}, Origin=origin)[0], 400)
                console.open.assert_not_called()
                self.assertEqual(request("POST", route, {"confirm": True}, Origin=origin), (200, {"state":"requested"}))
                console.open.assert_called_once_with()
            finally:
                server.shutdown()
                worker.join(4)

import os
import socket
import subprocess
import sys
import time


@unittest.skipUnless(os.name == "nt", "managed dashboard pipe is Windows-only")
class WindowsProcessRestartTests(unittest.TestCase):
    def test_restart_exits_75_while_owner_pipe_stays_open(self):
        for _ in range(2):
            with tempfile.TemporaryDirectory() as tmp, socket.socket() as reservation:
                root = Path(tmp)
                (root / "dashboard").mkdir()
                with open(root / ".team-desk-storage.json", "w", encoding="utf-8") as marker:
                    json.dump({"version":1}, marker)
                reservation.bind(("127.0.0.1", 0))
                port = reservation.getsockname()[1]
                reservation.close()
                env = {k:v for k,v in os.environ.items() if not k.upper().startswith(
                    ("PAPERCLIP_", "HERDR_", "OPENCLAW_", "DATABASE_URL", "DASHBOARD_", "CYRUSASHA_DESK_")
                )}
                env.update(CYRUSASHA_DESK_SUPERVISED_RESTART="1", CYRUSASHA_DESK_OWNED_WORKSPACE="1",
                           CYRUSASHA_DESK_DATA_ROOT=tmp, DASHBOARD_PORT=str(port), PAPERCLIP_API_URL="http://127.0.0.1:1")
                app_path = Path(__file__).with_name("app.py").resolve()
                with subprocess.Popen([sys.executable, "-B", str(app_path)], cwd=root, env=env,
                                      stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                      creationflags=subprocess.CREATE_NO_WINDOW) as worker:
                    def get(method, path, payload=None):
                        with_connection = HTTPConnection("127.0.0.1", port, timeout=1)
                        try:
                            headers = {"Origin":f"http://127.0.0.1:{port}","Content-Type":"application/json"}
                            with_connection.request(method, path, payload, headers)
                            response = with_connection.getresponse()
                            return response.status, response.read()
                        finally:
                            with_connection.close()
                    try:
                        end = time.monotonic()+7
                        while time.monotonic() < end and worker.poll() is None:
                            try:
                                status, _ = get("GET","/api/service/runtime")
                                if status == 200:
                                    break
                            except OSError:
                                time.sleep(.05)
                        else:
                            self.fail("isolated dashboard did not bind")
                        self.assertEqual(get("POST","/api/service/restart",'{"confirm":true}')[0],202)
                        self.assertEqual(worker.wait(timeout=8),75)
                        self.assertNotIn(b"Fatal Python error", worker.stdout.read())
                        self.assertFalse(worker.stdin.closed)
                    finally:
                        if worker.poll() is None:
                            worker.kill()


class OptionalRuntimeTests(unittest.TestCase):
    def test_native_never_needs_herdr(self):
        from paperclip_client import PaperclipError
        import team_desk
        with patch("team_desk.bound_agent") as target:
            for kind in ("codex_local", "paperclip_runner", "openclaw_gateway"):
                team_desk.require_ready_target({"adapterType":kind,"lifecycleState":"ready"})
                with self.assertRaises(PaperclipError) as raised:
                    team_desk.require_ready_target({"adapterType":kind,"lifecycleState":"verifying"})
                self.assertEqual(raised.exception.status,409)
            target.assert_not_called()

    def test_manager_only_delegates_valid_local_confirmation(self):
        with app.DeskRuntimeServer(("127.0.0.1", 0), app.DashboardHandler) as server:
            native = Mock(return_value="requested")
            server.desk_service_manager = native
            th = threading.Thread(target=server.serve_forever, daemon=True)
            th.start()
            host=f"127.0.0.1:{server.server_port}"
            origin="http://"+host
            def send(value, source):
                c=HTTPConnection(host,timeout=4)
                try:
                    c.request("POST","/api/service/open-manager",json.dumps(value),{
                        "Origin":source,"Content-Type":"application/json"})
                    resp=c.getresponse()
                    return resp.status,json.loads(resp.read())
                finally:
                    c.close()
            try:
                base=dict(language="fa",confirm=True)
                self.assertEqual(send(base,"https://unrelated.test")[0],403)
                self.assertEqual(send(dict(base,command="rejected"),origin)[0],400)
                self.assertEqual(send(dict(base,confirm=False),origin)[0],400)
                self.assertEqual(send(dict(base,language="unsupported"),origin)[0],400)
                native.assert_not_called()
                self.assertEqual(send(base,origin),(200,{"state":"requested"}))
                native.assert_called_once_with("fa")
            finally:
                server.shutdown()
                th.join(4)
