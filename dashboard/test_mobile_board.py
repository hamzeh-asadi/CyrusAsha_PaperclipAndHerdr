import base64
import ipaddress
import threading
import unittest
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from unittest.mock import patch

import mobile_board as mobile


class MobileTests(unittest.TestCase):
    def test_private_scope(self):
        addr, cidr = mobile.private_scope("192.168.1.23", "192.168.1.0/24")
        self.assertIn(addr, cidr)
        for bind, lan in (("0.0.0.0", "0.0.0.0/0"), ("8.8.8.8", "8.8.8.0/24"),
                          ("192.168.1.23", "192.168.2.0/24"), ("10.0.0.2", "10.0.0.0/8")):
            with self.subTest(bind=bind, lan=lan), self.assertRaises(ValueError):
                mobile.private_scope(bind, lan)

    def test_allowlist_and_privacy(self):
        upstream = (
            {"company": {"name": "Test"}, "agents": [{"id": "a", "name": "Runner", "apiKey": "SECRET"}]},
            {"tickets": [{"identifier": "X-1", "title": "<script>alert(1)</script>",
                          "status": "todo", "description": "PRIVATE", "assigneeAgentId": "a"}]},
        )
        with ThreadingHTTPServer(("127.0.0.1", 0), mobile.MobileHandler) as server:
            server.lan = ipaddress.ip_network("127.0.0.0/8")  # unit-test socket only
            server.expected_host = "desk.test"
            server.credential = b"desk:synthetic-correct"
            server.desk_port = 8000
            server.board_slots = threading.BoundedSemaphore(4)
            thread = threading.Thread(target=server.serve_forever)
            thread.start()

            def fetch(path="/", *, host="desk.test", auth=None, method="GET"):
                headers = {"Host": host}
                if auth:
                    headers["Authorization"] = "Basic " + base64.b64encode(auth).decode()
                c = HTTPConnection("127.0.0.1", server.server_port, timeout=2)
                try:
                    c.request(method, path, headers=headers)
                    res = c.getresponse()
                    return res.status, res.read().decode(), res.getheader("Cache-Control")
                finally:
                    c.close()

            try:
                with patch.object(mobile, "board_snapshot", return_value=upstream) as snapshot:
                    self.assertEqual(fetch()[0], 401)
                    self.assertEqual(fetch(auth=b"desk:wrong")[0], 401)
                    self.assertEqual(fetch(host="external.test", auth=server.credential)[0], 403)
                    self.assertEqual(fetch("/api/agents", auth=server.credential)[0], 404)
                    self.assertEqual(fetch("/?path=/api/settings", auth=server.credential)[0], 404)
                    self.assertEqual(fetch("/api/team/manage", auth=server.credential, method="POST")[0], 405)
                    snapshot.assert_not_called()
                    status, body, cache = fetch("/fa", auth=server.credential)
                    self.assertEqual(status, 200)
                    self.assertIn("no-store", cache)
                    self.assertIn('lang="fa" dir="rtl"', body)
                    self.assertIn("&lt;script&gt;", body)
                    self.assertIn("Runner", body)
                    for forbidden in ("SECRET", "PRIVATE", "<script>"):
                        self.assertNotIn(forbidden, body)
                    eng = fetch(auth=server.credential)
                    self.assertIn('lang="en" dir="ltr"', eng[1])
                    self.assertEqual(snapshot.call_count, 2)
            finally:
                server.shutdown()
                thread.join()


    def test_https_to_loopback_board(self):
        import json
        import os
        import shutil
        import ssl
        import subprocess
        import tempfile
        from http.client import HTTPSConnection
        from http.server import BaseHTTPRequestHandler
        from pathlib import Path

        openssl = shutil.which("openssl")
        if not openssl and os.name == "nt":
            candidate = Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "Git/usr/bin/openssl.exe"
            if candidate.is_file():
                openssl = str(candidate)
        if not openssl:
            self.skipTest("OpenSSL unavailable for ephemeral TLS fixture")
        paths = []

        class StubDesk(BaseHTTPRequestHandler):
            def log_message(self, *_args):
                pass

            def do_GET(self):
                paths.append((self.path, self.headers.get("Authorization")))
                data = ({"company": {"name": "HTTPS fixture"}, "agents": []}
                        if self.path == "/api/agents" else {"tickets": [{"title": "E2E marker"}]})
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps(data).encode())

        with tempfile.TemporaryDirectory() as tmp:
            cert, key = str(Path(tmp) / "cert.pem"), str(Path(tmp) / "key.pem")
            subprocess.run([openssl, "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
                            "-subj", "/CN=localhost", "-addext", "subjectAltName=DNS:localhost",
                            "-keyout", key, "-out", cert], check=True, capture_output=True, timeout=15)
            with ThreadingHTTPServer(("127.0.0.1", 0), StubDesk) as upstream, mobile.MobileServer(
                ("127.0.0.1", 0), mobile.MobileHandler
            ) as server:
                server.lan = ipaddress.ip_network("127.0.0.0/8")
                server.expected_host = f"localhost:{server.server_port}"
                server.credential = b"desk:synthetic-correct"
                server.desk_port = upstream.server_port
                server.board_slots = threading.BoundedSemaphore(4)
                server.connection_slots = threading.BoundedSemaphore(12)
                server.tls_context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
                server.tls_context.minimum_version = ssl.TLSVersion.TLSv1_2
                server.tls_context.load_cert_chain(cert, key)
                running = [threading.Thread(target=s.serve_forever) for s in (upstream, server)]
                for t in running:
                    t.start()
                try:
                    conn = HTTPSConnection("localhost", server.server_port, timeout=5,
                                           context=ssl.create_default_context(cafile=cert))
                    try:
                        conn.request("GET", "/", headers={"Authorization": "Basic " +
                                     base64.b64encode(server.credential).decode()})
                        res = conn.getresponse()
                        self.assertEqual(res.status, 200)
                        self.assertIn(b"E2E marker", res.read())
                    finally:
                        conn.close()
                    self.assertEqual(len(paths), 2)
                    self.assertEqual(paths[0], ("/api/agents", None))
                    self.assertTrue(paths[1][0].startswith("/api/tickets?status="))
                    self.assertIsNone(paths[1][1])
                finally:
                    for s in (server, upstream):
                        s.shutdown()
                    for t in running:
                        t.join()


if __name__ == "__main__":
    unittest.main()
