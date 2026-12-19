"""Opt-in HTTPS, read-only mobile view for a local Team Desk.

Only fixed loopback routes are consulted. No browser-supplied path, credentials,
headers, or parameters are forwarded to the local dashboard.
"""
from __future__ import annotations

import argparse
import base64
import binascii
import getpass
import hmac
import html
import ipaddress
import json
import re
import ssl
import sys
import threading
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PRIVATE = tuple(map(ipaddress.ip_network, ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")))
MAX_JSON = 2_000_000
STATUSES = {
    "backlog": ("Backlog", "صف انتظار"), "todo": ("Ready", "آماده"),
    "in_progress": ("In progress", "در حال انجام"), "in_review": ("In review", "در حال بازبینی"),
    "blocked": ("Blocked", "متوقف"), "done": ("Done", "انجام شده"), "cancelled": ("Cancelled", "لغو شده"),
}


def private_scope(bind: str, cidr: str):
    address, network = ipaddress.ip_address(bind), ipaddress.ip_network(cidr, strict=True)
    if not any(address in private and network.subnet_of(private) for private in PRIVATE) or address not in network:
        raise ValueError("Bind IP and LAN CIDR must belong to the same private IPv4 subnet.")
    if network.prefixlen < 16:
        raise ValueError("Select a single LAN subnet (/16 or narrower).")
    return address, network


def board_snapshot(port):
    def local_json(path):
        conn = HTTPConnection("127.0.0.1", port, timeout=8)
        try:
            conn.request("GET", path, headers={"Accept": "application/json"})
            response = conn.getresponse()
            if response.status != 200:
                raise ValueError("Team Desk is not ready.")
            payload = response.read(MAX_JSON + 1)
            if len(payload) > MAX_JSON:
                raise ValueError("Team Desk response exceeded the mobile limit.")
            return json.loads(payload)
        finally:
            conn.close()

    team = local_json("/api/agents")
    work = local_json("/api/tickets?status=backlog,todo,in_progress,in_review,blocked,done,cancelled")
    return team, work


def render(team, work, fa):
    def safe(value, limit=160):
        return html.escape(str(value or "")[:limit], quote=True)

    def label(en, persian):
        return persian if fa else en

    title = label("Team Desk · Mobile board", "میز کار تیم · نمای موبایل")
    company = safe((team.get("company") or {}).get("name"))
    agents = {str(a.get("id")): safe(a.get("name"), 100) for a in team.get("agents", []) if isinstance(a, dict)}
    cards = []
    for ticket in work.get("tickets", [])[:250]:
        if not isinstance(ticket, dict):
            continue
        status = str(ticket.get("status") or "")
        status_label = safe(STATUSES.get(status, ("Unknown", "نامشخص"))[int(fa)])
        owner = agents.get(str(ticket.get("assigneeAgentId"))) or label("Unassigned", "بدون مسئول")
        cards.append(f'<li><small>{safe(ticket.get("identifier"), 50)} · {status_label}</small>'
                     f'<strong>{safe(ticket.get("title"))}</strong><span>{owner}</span></li>')
    if not cards:
        cards.append('<li>' + label("No tickets to display.", "وظیفه‌ای برای نمایش نیست.") + '</li>')
    switch = '<a href="/">English</a>' if fa else '<a href="/fa">فارسی</a>'
    return f"""<!doctype html><html lang="{label('en','fa')}" dir="{label('ltr','rtl')}"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{title}</title>
<style>
:root{{color-scheme:light dark;--bg:#edf1f9;--panel:#fff;--fg:#17213d;--sub:#445675;--line:#cbd7eb;--link:#123c9f}}
@media(prefers-color-scheme:dark){{:root{{--bg:#101827;--panel:#18253a;--fg:#eff4ff;--sub:#b0c4e3;--line:#3f5371;--link:#a6c9ff}}}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--fg);font:1rem/1.6 system-ui,sans-serif}}
main{{width:min(100%,62rem);margin:auto;padding:clamp(1rem,4vw,2.75rem)}}header{{display:flex;gap:1rem;justify-content:space-between;align-items:start}}
h1{{font-size:clamp(1.35rem,5vw,2.15rem);margin:0}}p{{color:var(--sub)}}a{{color:var(--link);display:inline-grid;align-items:center;min-height:44px;padding:0 .6rem}}a:focus-visible{{outline:2px solid currentColor}}
ul{{list-style:none;padding:0;display:grid;gap:.75rem;grid-template-columns:repeat(auto-fit,minmax(min(100%,17rem),1fr))}}
li{{background:var(--panel);border:1px solid var(--line);border-radius:1rem;padding:1rem;display:grid;gap:.2rem;overflow-wrap:anywhere}}
small,span{{color:var(--sub)}}strong{{unicode-bidi:plaintext}}
</style><main><header><h1>{title}</h1>{switch}</header><p>{company}</p>
<p>{label('Read-only · Installation and execution stay on the host.', 'فقط مشاهده · نصب و اجرا روی رایانهٔ میزبان می‌ماند.')}</p>
<ul>{"".join(cards)}</ul><a href="{label('/','/fa')}">{label('Refresh','تازه‌سازی')}</a></main></html>""".encode()


class MobileHandler(BaseHTTPRequestHandler):
    def setup(self):
        self.request.settimeout(12)
        super().setup()

    def log_message(self, *_args):
        pass  # Never log authentication headers or private ticket data.

    def reply(self, status, body=b"", challenge=False):
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "private, no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        if challenge:
            self.send_header("WWW-Authenticate", 'Basic realm="Team Desk Mobile", charset="UTF-8"')
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        settings = self.server
        hosts = self.headers.get_all("Host") or []
        if (ipaddress.ip_address(self.client_address[0]) not in settings.lan
                or [host.lower() for host in hosts] != [settings.expected_host.lower()]):
            return self.reply(403)
        header = self.headers.get_all("Authorization") or []
        try:
            if len(header) != 1 or len(header[0]) > 1024 or not header[0].startswith("Basic "):
                return self.reply(401, challenge=True)
            supplied = base64.b64decode(header[0][6:], validate=True)
        except (ValueError, binascii.Error):
            return self.reply(401, challenge=True)
        if not hmac.compare_digest(supplied, settings.credential):
            return self.reply(401, challenge=True)
        if self.path not in ("/", "/fa"):
            return self.reply(404)
        if not settings.board_slots.acquire(blocking=False):
            return self.reply(503, b"Team Desk is busy.")
        try:
            team, work = board_snapshot(settings.desk_port)
            body = render(team, work, self.path == "/fa")
        except (OSError, ValueError, AttributeError, TypeError):
            return self.reply(503, b"Local Team Desk is temporarily unavailable.")
        finally:
            settings.board_slots.release()
        return self.reply(200, body)

    def do_POST(self):
        return self.reply(405)


def configure(args, password):
    address, network = private_scope(args.bind, args.lan)
    if not re.fullmatch(r"[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*", args.host):
        raise ValueError("Use the certificate hostname or private IP, without a port.")
    if not 16 <= len(password) <= 150 or not 1 <= args.port <= 65535 or not 1 <= args.desk_port <= 65535:
        raise ValueError("Use a password of 16–150 characters and valid port numbers.")
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_cert_chain(args.cert, args.key)
    return str(address), network, context


class MobileServer(ThreadingHTTPServer):
    daemon_threads = True

    def verify_request(self, request, address):
        return ipaddress.ip_address(address[0]) in self.lan

    def process_request(self, request, address):
        if not self.connection_slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, address)
        except BaseException:
            self.connection_slots.release()
            raise

    def process_request_thread(self, request, address):
        request.settimeout(5)
        try:
            try:
                wrapped = self.tls_context.wrap_socket(request, server_side=True)
            except OSError:
                request.close()
                return
            super().process_request_thread(wrapped, address)
        finally:
            self.connection_slots.release()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bind", required=True, help="Windows private IPv4 address")
    parser.add_argument("--lan", required=True, help="Allowed LAN CIDR, e.g. 192.168.1.0/24")
    parser.add_argument("--host", required=True, help="Hostname listed on the TLS certificate")
    parser.add_argument("--cert", required=True, help="TLS certificate chain PEM file")
    parser.add_argument("--key", required=True, help="TLS private key PEM file")
    parser.add_argument("--port", type=int, default=8443)
    parser.add_argument("--desk-port", type=int, default=8000)
    args = parser.parse_args()
    if not sys.stdin.isatty():
        parser.error("Run in an interactive terminal to enter a password without echo.")
    try:
        password = getpass.getpass("Password for user 'desk' (at least 16 characters): ")
        if password != getpass.getpass("Repeat password: "):
            parser.error("Passwords do not match.")
        address, network, tls = configure(args, password)
        with MobileServer((address, args.port), MobileHandler) as server:
            server.lan = network
            server.expected_host = args.host if args.port == 443 else f"{args.host}:{args.port}"
            server.credential = ("desk:" + password).encode()
            server.desk_port = args.desk_port
            server.tls_context = tls
            server.board_slots = threading.BoundedSemaphore(4)
            server.connection_slots = threading.BoundedSemaphore(12)
            print(f"https://{server.expected_host}/ · subnet {network}", flush=True)
            server.serve_forever()
    except (ValueError, OSError) as exc:
        parser.exit(1, f"Cannot start mobile view: {exc}\n")
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
