"""Cooperative local-only control for a verified Team Desk workspace."""
import argparse
import hashlib
import http.client
import json
import os
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "dashboard"))
from storage_root import is_link, physical_location
from storage_manager import probe_local_ports


def request(port, path, *, instance=None):
    with_headers = {}
    body = None
    method = "GET"
    if instance is not None:
        method, body = "POST", '{"confirm":true}'
        with_headers = {"Origin": f"http://127.0.0.1:{port}", "Sec-Fetch-Site": "same-origin",
                        "Content-Type": "application/json", "X-Team-Desk-Instance": instance}
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=4)
    try:
        conn.request(method, path, body, with_headers)
        response = conn.getresponse()
        data = response.read(8193)
        if response.status != (200 if method == "GET" else 202) or len(data) > 8192:
            raise ValueError("The dashboard did not accept the managed service request.")
        return json.loads(data)
    finally:
        conn.close()


def stop(root, port, *, timeout=140):
    root = physical_location(root)
    if not 1 <= port <= 65535:
        raise ValueError("Invalid dashboard port.")
    identity = hashlib.sha256(os.fsencode(os.path.normcase(root))).hexdigest()
    state = request(port, "/api/service/runtime")
    mode = state.get("stackMode")
    instance = state.get("instanceId")
    if (state.get("workspaceId") != identity or state.get("stopAvailable") is not True
            or not isinstance(instance, str) or not instance or len(instance) > 120
            or mode not in {"paperclip-only", "paperclip-herdr"}):
        raise ValueError("This dashboard is not verified as the managed workspace for the selected folder.")
    receipt = root / "dashboard" / "workspace-service" / "unclean.json"
    if any(is_link(p) for p in (receipt, receipt.parent, receipt.parent.parent)) or not receipt.is_file():
        raise ValueError("No safe shutdown receipt exists for this workspace.")
    data = json.loads(receipt.read_text(encoding="utf-8"))
    ports = {port, data.get("apiPort"), data.get("dbPort")}
    if len(ports) != 3 or any(type(p) is not int or not 1 <= p <= 65535 for p in ports):
        raise ValueError("The recorded workspace ports are not valid.")
    if request(port, "/api/service/stop", instance=instance).get("stopping") is not True:
        raise ValueError("The dashboard did not confirm the shutdown request.")
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if not receipt.exists() and not probe_local_ports(ports):
            return mode
        time.sleep(.4)
    raise ValueError("Shutdown could not be verified. No second instance was started.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root")
    parser.add_argument("port", type=int)
    args = parser.parse_args()
    try:
        print(stop(args.root, args.port))
    except (OSError, ValueError, http.client.HTTPException) as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(1)
