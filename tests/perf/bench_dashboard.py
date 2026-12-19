#!/usr/bin/env python3
"""Offline benchmarks for the desk: cached discovery, single-flight, gzip and project scan.

Run from anywhere:
    python tests/perf/bench_dashboard.py [--json]

Every benchmark uses a fixed local fixture (no real Paperclip, Herdr or user folders)
and exits non-zero when a threshold fails.
"""

import argparse
import json
import math
import statistics
import sys
import tempfile
import threading
import time
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "dashboard"))

import app  # noqa: E402
import project_scan  # noqa: E402
from test_apis import serving  # noqa: E402

THRESHOLDS = {
    "discovery_cached_p95_ms": 300.0,
    "single_flight_calls": 1,
    "scan_ms": 5000.0,
}


def snapshot():
    targets = []
    for session in ("studio", "lab"):
        for index in range(4):
            targets.append(
                {
                    "session": session,
                    "target": f"agent-{session}-{index}",
                    "kind": "agy" if index % 2 else "codex",
                    "terminal": f"term-{session}-{index}",
                    "status": "idle" if index % 3 else "running",
                    "interactive_ready": True,
                }
            )
    return {
        "sessions": [{"name": "studio", "running": True}, {"name": "lab", "running": True}],
        "targets": targets,
        "errors": [],
        "discoveredAt": "2026-12-17T10:00:00Z",
    }


def roster():
    agents = []
    for index in range(6):
        if index < 2:
            link = {"mode": "agent", "session": "studio", "target": f"agent-studio-{index}"}
        elif index < 4:
            link = {"mode": "manual"}
        else:
            link = None
        record = {"id": f"member-{index}", "name": f"Member {index}"}
        if link:
            record["connection"] = link
        agents.append(record)
    return {"company": {"id": "c1", "name": "Bench"}, "agents": agents}


def percentile(values, pct):
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, math.ceil(pct / 100 * len(ordered)) - 1))
    return ordered[index]


def timed_get(url, headers=None):
    started = time.perf_counter()
    with urlopen(Request(url, headers=headers or {}), timeout=5) as response:
        body = response.read()
        return (time.perf_counter() - started) * 1000.0, len(body), response.headers, body


def bench_discovery(base, collect):
    app.reset_discovery_cache()
    timed_get(base + "/api/herdr/discovery")
    before = collect.call_count
    samples = []
    for _ in range(40):
        ms, _, _, _ = timed_get(base + "/api/herdr/discovery")
        samples.append(ms)
    return {
        "requests": len(samples),
        "discovery_cached_p95_ms": round(percentile(samples, 95), 2),
        "discovery_cached_median_ms": round(statistics.median(samples), 2),
        "collect_calls_after_warm": collect.call_count - before,
    }


def bench_single_flight():
    app.reset_discovery_cache()
    calls = []

    def slow():
        calls.append(1)
        time.sleep(0.2)
        return snapshot()

    results = []
    with patch.object(app, "collect_herdr_discovery", side_effect=slow):
        threads = [threading.Thread(target=lambda: results.append(app.herdr_discovery())) for _ in range(6)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
    return {"readers": len(results), "single_flight_calls": len(calls)}


def bench_gzip(base):
    out = {}
    for asset in ("/desk.js", "/desk.css", "/strings.json"):
        _, raw_size, _, _ = timed_get(base + asset)
        _, gz_size, headers, packed = timed_get(base + asset, {"Accept-Encoding": "gzip"})
        out[asset] = {
            "raw_bytes": raw_size,
            "gzip_bytes": gz_size,
            "ratio": round(gz_size / raw_size, 3) if raw_size else 1.0,
            "content_encoding": headers.get("Content-Encoding") or "identity",
        }
    return out


def make_tree(base, breadth=5, depth=3):
    created = 0

    def grow(path, level):
        nonlocal created
        if level > depth:
            return
        for index in range(breadth):
            child = path / f"dir-{level}-{index}"
            child.mkdir(exist_ok=True)
            created += 1
            if index == 0 and level == depth:
                (child / "AGENTS.md").write_text("# sample\n", encoding="utf-8")
                (child / "package.json").write_text("{}\n", encoding="utf-8")
                (child / ".git").mkdir(exist_ok=True)
            grow(child, level + 1)

    grow(base, 1)
    return created


def bench_scan():
    with tempfile.TemporaryDirectory(prefix="desk-bench-") as tmp:
        root = Path(tmp)
        dirs = make_tree(root)
        started = time.perf_counter()
        result = project_scan.scan(str(root))
        elapsed = (time.perf_counter() - started) * 1000.0
    return {
        "generated_dirs": dirs,
        "scan_ms": round(elapsed, 2),
        "scanned_dirs": result.get("scannedDirs"),
        "projects_found": len(result.get("projects") or []),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="print the full JSON report only")
    args = parser.parse_args()
    app.reset_discovery_cache()
    with ExitStack() as stack:
        server = stack.enter_context(serving(app.DashboardHandler))
        base = f"http://127.0.0.1:{server.server_port}"
        collect = stack.enter_context(patch.object(app, "collect_herdr_discovery", side_effect=lambda: snapshot()))
        stack.enter_context(patch.object(app, "list_agents_from_paperclip", side_effect=lambda: roster()))
        stack.enter_context(patch.object(app, "HERDR_AGENT_MAP", ""))
        report = {
            "discovery": bench_discovery(base, collect),
            "single_flight": bench_single_flight(),
            "gzip": bench_gzip(base),
        }
    report["scan"] = bench_scan()
    failures = []
    if report["discovery"]["discovery_cached_p95_ms"] >= THRESHOLDS["discovery_cached_p95_ms"]:
        failures.append("cached discovery p95 above threshold")
    if report["discovery"]["collect_calls_after_warm"] != 0:
        failures.append("cached discovery re-ran Herdr")
    if report["single_flight"]["single_flight_calls"] != THRESHOLDS["single_flight_calls"]:
        failures.append("concurrent readers did not share one Herdr call")
    if any(item["gzip_bytes"] >= item["raw_bytes"] for item in report["gzip"].values()):
        failures.append("gzip did not shrink an asset")
    if report["scan"]["scan_ms"] >= THRESHOLDS["scan_ms"]:
        failures.append("project scan above threshold")
    report["thresholds"] = THRESHOLDS
    report["ok"] = not failures
    report["failures"] = failures
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(
            "discovery cached p95={discovery_cached_p95_ms}ms median={discovery_cached_median_ms}ms "
            "re-runs={collect_calls_after_warm}".format(**report["discovery"])
        )
        print(
            "single-flight readers={readers} herdr_calls={single_flight_calls}".format(
                **report["single_flight"]
            )
        )
        for asset, item in report["gzip"].items():
            print(f"gzip {asset}: {item['raw_bytes']} -> {item['gzip_bytes']} bytes ({item['ratio']})")
        print(
            "scan dirs={generated_dirs} scanned={scanned_dirs} projects={projects_found} ms={scan_ms}".format(
                **report["scan"]
            )
        )
        print("OK" if report["ok"] else "FAILED: " + "; ".join(failures))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
