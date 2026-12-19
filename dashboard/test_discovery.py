"""Offline tests for read-only Herdr discovery: rules, cache, HTTP contract and ETag."""

import gzip
import json
import threading
import time
import unittest
from contextlib import ExitStack
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import agent_discovery as ad
import app
import herdr_worker
import team_desk
from desk_text import Message
from paperclip_client import PaperclipError
from test_apis import serving


def live_row(session, target, kind="agy", terminal="", status="idle", interactive_ready=True):
    return {
        "session": session,
        "target": target,
        "kind": kind,
        "terminal": terminal,
        "status": status,
        "interactive_ready": interactive_ready,
    }


def snapshot():
    return {
        "sessions": [{"name": "studio", "running": True}, {"name": "off", "running": False}],
        "targets": [
            live_row("studio", "agy-studio", "agy"),
            live_row("studio", "term-9", "mystery", terminal="term-9", status="running"),
        ],
        "errors": [],
        "discoveredAt": "2026-12-17T10:00:00Z",
    }


def roster():
    return {
        "company": {"id": "c1", "name": "Cyrus Asha Tech"},
        "agents": [
            {
                "id": "a1",
                "name": "Antigravity",
                "connection": {"mode": "agent", "session": "studio", "target": "agy-studio"},
            },
            {"id": "a2", "name": "Freebuff", "connection": {"mode": "manual"}},
        ],
    }


class DiscoveryRuleTests(unittest.TestCase):
    def test_readiness_mirrors_prompt_ready(self):
        self.assertEqual(ad.readiness({"status": "blocked"}), "blocked")
        self.assertEqual(ad.readiness({"status": "idle"}), "ready")
        self.assertEqual(ad.readiness({"status": "done", "interactive_ready": None}), "ready")
        self.assertEqual(ad.readiness({"status": "idle", "interactive_ready": False}), "onboarding")
        self.assertEqual(ad.readiness({"status": "running"}), "busy")
        self.assertEqual(ad.readiness({"status": "working", "interactive_ready": False}), "busy")
        self.assertEqual(ad.readiness({"status": "weird"}), "unknown")
        self.assertEqual(ad.readiness(None), "unknown")

    def test_adapter_hint_maps_known_kinds_and_falls_back_to_process(self):
        self.assertEqual(ad.adapter_for_kind("agy"), {"adapterType": "process", "adapterKnown": True})
        self.assertEqual(ad.adapter_for_kind("Claude-Code"), {"adapterType": "process", "adapterKnown": True})
        self.assertEqual(ad.adapter_for_kind("Hermes"), {"adapterType": "hermes_local", "adapterKnown": True})
        self.assertEqual(ad.adapter_for_kind("hermes-gateway"), {"adapterType": "hermes_local", "adapterKnown": True})
        self.assertEqual(ad.adapter_for_kind("mystery"), {"adapterType": "process", "adapterKnown": False})
        self.assertEqual(ad.adapter_for_kind(""), {"adapterType": "process", "adapterKnown": False})

    def test_identity_and_name_normalization(self):
        self.assertEqual(ad.normalize_key("  DeepAI  Code "), "deepai-code")
        self.assertEqual(ad.name_candidates("Antigravity Worker"), {"antigravity-worker", "antigravity"})
        self.assertEqual(ad.name_candidates(""), set())
        self.assertEqual(ad.identity("studio", {"target": "term-9", "terminal": "t2"}), "studio:t2")
        self.assertEqual(ad.identity("studio", {"target": "term-9", "terminal": ""}), "studio:term-9")

    def test_enrich_targets_skips_invalid_rows_and_adds_fields(self):
        rows = ad.enrich_targets(
            [
                live_row("studio", "agy-studio", "agy"),
                {"session": "studio"},
                {"target": "orphan"},
                "not-a-dict",
            ]
        )
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(row["session"], "studio")
        self.assertEqual(row["identity"], "studio:agy-studio")
        self.assertEqual(row["readiness"], "ready")
        self.assertEqual(row["adapterType"], "process")
        self.assertTrue(row["adapterKnown"])

    def test_legacy_preview_states(self):
        members = [
            {"id": "a1", "name": "Antigravity"},
            {"id": "a2", "name": "Freebuff"},
            {"id": "a3", "name": "Qwen"},
            {"id": "shared", "name": "Shared"},
        ]
        live = ad.enrich_targets(
            [
                live_row("studio", "agy-studio"),
                live_row("studio", "qwen", status="running"),
                live_row("s1", "shared"),
                live_row("s2", "shared"),
            ]
        )
        rows = {
            r["key"]: r
            for r in ad.legacy_preview(
                members,
                live,
                {
                    "antigravity": "agy-studio",
                    "qwen": "qwen",
                    "freebuff": "gone",
                    "ghost": "agy-studio",
                    "shared": "shared",
                },
            )
        }
        self.assertEqual(rows["antigravity"]["state"], "ready")
        self.assertEqual(rows["antigravity"]["identity"], "studio:agy-studio")
        self.assertEqual(rows["qwen"]["state"], "matched")
        self.assertEqual(rows["qwen"]["readiness"], "busy")
        self.assertEqual(rows["freebuff"]["state"], "missing")
        self.assertEqual(rows["ghost"]["state"], "no_member")
        self.assertIsNone(rows["ghost"]["memberId"])
        self.assertEqual(rows["shared"]["state"], "ambiguous")

    def test_overview_binding_states_unbound_and_counts(self):
        members = [
            {"id": "ok", "name": "OK", "connection": {"mode": "agent", "session": "studio", "target": "agy-studio"}},
            {"id": "stopped", "name": "Stopped", "connection": {"mode": "agent", "session": "off", "target": "x"}},
            {"id": "unknown", "name": "Unknown", "connection": {"mode": "agent", "session": "ghost", "target": "x"}},
            {"id": "missing", "name": "Missing", "connection": {"mode": "agent", "session": "studio", "target": "gone"}},
            {"id": "legacy", "name": "Legacy", "connection": {"mode": "agent", "target": "agy-studio"}},
            {"id": "manual", "name": "Manual", "connection": {"mode": "manual"}},
            {"id": "native", "name": "Native"},
        ]
        sessions = [{"name": "studio", "running": True}, {"name": "off", "running": False}]
        targets = [
            live_row("studio", "agy-studio"),
            live_row("studio", "term-9", "codex", terminal="t9", status="running"),
            live_row("studio", "term-10", "codex", terminal="t10", status="idle", interactive_ready=False),
        ]
        result = ad.overview(members, sessions, targets)
        states = {b["agentId"]: b["state"] for b in result["bindings"]}
        self.assertEqual(
            states,
            {
                "ok": "ok",
                "stopped": "session_stopped",
                "unknown": "session_unknown",
                "missing": "missing",
                "legacy": "ok",
            },
        )
        # The unscoped legacy binding claims the unique target, so only term-9/term-10 stay unbound.
        self.assertEqual([u["target"] for u in result["unbound"]], ["term-9", "term-10"])
        self.assertEqual(
            result["counts"],
            {
                "sessions": 2,
                "runningSessions": 1,
                "targets": 3,
                "readyTargets": 1,
                "linked": 5,
                "boundOk": 2,
                "broken": 3,
                "unbound": 2,
                "manual": 1,
                "legacy": 0,
                "legacyMatched": 0,
            },
        )
        readiness = {row["target"]: row["readiness"] for row in result["targets"]}
        self.assertEqual(readiness, {"agy-studio": "ready", "term-9": "busy", "term-10": "onboarding"})

    def test_unscoped_binding_refuses_ambiguous_target(self):
        members = [{"id": "m", "name": "M", "connection": {"mode": "agent", "target": "shared"}}]
        targets = [live_row("s1", "shared"), live_row("s2", "shared")]
        result = ad.overview(members, [{"name": "s1", "running": True}, {"name": "s2", "running": True}], targets)
        self.assertEqual(result["bindings"][0]["state"], "ambiguous")
        self.assertEqual(result["counts"]["unbound"], 2)
        self.assertEqual(result["counts"]["broken"], 1)

    def test_fingerprint_and_enrichment_fields(self):
        self.assertEqual(
            ad.fingerprint({"kind": "Claude"}),
            {
                "kind": "claude",
                "adapterType": "process",
                "adapterKnown": True,
                "detection": "native",
                "markerFallback": True,
            },
        )
        self.assertEqual(ad.fingerprint({"kind": "qwen"})["adapterType"], "process")
        self.assertTrue(ad.fingerprint({"kind": "qwen"})["adapterKnown"])
        self.assertEqual(
            ad.fingerprint({"kind": "hermes"}),
            {
                "kind": "hermes",
                "adapterType": "hermes_local",
                "adapterKnown": True,
                "detection": "native",
                "markerFallback": True,
            },
        )
        unknown = ad.fingerprint({"kind": "brand-new-cli"})
        self.assertEqual((unknown["adapterType"], unknown["adapterKnown"], unknown["detection"]), ("process", False, "fallback"))
        rows = ad.enrich_targets([live_row("studio", "t1", "brand-new-cli")])
        self.assertEqual(
            (rows[0]["adapterKnown"], rows[0]["detection"], rows[0]["markerFallback"]),
            (False, "fallback", True),
        )

    def test_stalled_cause_precedence(self):
        self.assertEqual(ad.stalled_cause(live_row("s", "t"), binding_state="missing"), "target_missing")
        self.assertEqual(ad.stalled_cause(live_row("s", "t"), binding_state="session_stopped"), "target_missing")
        self.assertEqual(ad.stalled_cause(live_row("s", "t"), binding_state="ambiguous"), "target_missing")
        self.assertEqual(ad.stalled_cause(live_row("s", "t", status="blocked")), "blocked")
        self.assertEqual(
            ad.stalled_cause(live_row("s", "t", status="idle", interactive_ready=False)), "onboarding"
        )
        self.assertEqual(ad.stalled_cause(live_row("s", "t", "mystery")), "unknown_kind")
        self.assertEqual(ad.stalled_cause(live_row("s", "t", "agy"), marker_seen=False), "marker_missing")
        self.assertEqual(ad.stalled_cause(live_row("s", "t", "agy"), marker_seen=True), "unknown")
        self.assertEqual(ad.stalled_cause(None, marker_seen=False), "marker_missing")
        self.assertEqual(ad.stalled_cause(None), "unknown")
        self.assertTrue(set(ad.STALL_CAUSES) >= {"blocked", "onboarding", "unknown_kind", "marker_missing"})

    def test_legacy_preview_includes_target_details_for_migration(self):
        members = [{"id": "a1", "name": "Antigravity"}]
        live = ad.enrich_targets([live_row("studio", "agy-studio", "agy")])
        row = ad.legacy_preview(members, live, {"antigravity": "agy-studio"})[0]
        self.assertEqual(
            (row["session"], row["target"], row["terminal"], row["kind"], row["identity"], row["state"]),
            ("studio", "agy-studio", "", "agy", "studio:agy-studio", "ready"),
        )


class MigrationTests(unittest.TestCase):
    class Api:
        def __init__(self, rows):
            self.rows = rows
            self.calls = []

        def __call__(self, path, method="GET", *, data=None):
            self.calls.append((method, path, data))
            if method == "GET" and path == "/api/companies/c1/agents":
                return self.rows
            if method == "PATCH" and path.startswith("/api/agents/"):
                return {**self.rows[0], **data}
            raise AssertionError((method, path))

    payload = {
        "companyId": "c1",
        "agentId": "legacy-1",
        "session": "studio",
        "target": "agy-studio",
        "terminal": "",
        "kind": "agy",
    }

    def legacy_row(self):
        return {
            "id": "legacy-1",
            "name": "Legacy One",
            "companyId": "c1",
            "status": "idle",
            "metadata": {"keep": "me"},
        }

    def migrate(self, api, payload=None, legacy_map=None, live_rows=None):
        with (
            patch.object(team_desk, "herdr_binary", return_value="C:/Herdr/bin/herdr.exe"),
            patch.object(team_desk, "live_sessions", return_value=[{"name": "studio", "running": True}]),
            patch.object(
                team_desk,
                "live_targets",
                return_value=live_rows
                if live_rows is not None
                else [{"target": "agy-studio", "terminal": "", "kind": "agy", "status": "idle"}],
            ) as live,
        ):
            result = team_desk.migrate_legacy(
                api,
                "c1",
                self.payload if payload is None else payload,
                legacy_map={"legacy-1": "agy-studio"} if legacy_map is None else legacy_map,
            )
        return result, live

    def test_migrate_patches_member_with_explicit_link_and_worker_config(self):
        api = self.Api([self.legacy_row()])
        result, live = self.migrate(api)
        live.assert_called_once_with("studio")
        self.assertTrue(result["migrated"])
        self.assertEqual(result["previousLegacyTarget"], "agy-studio")
        self.assertEqual(
            result["agent"]["connection"],
            {"mode": "agent", "target": "agy-studio", "session": "studio", "terminal": "", "kind": "agy"},
        )
        patches = [call for call in api.calls if call[0] == "PATCH"]
        self.assertEqual(len(patches), 1)
        method, path, data = patches[0]
        self.assertEqual(path, "/api/agents/legacy-1")
        self.assertEqual(data["adapterType"], "process")
        self.assertEqual(
            data["adapterConfig"]["args"],
            ["-E", "-s", str(team_desk.WORKER), "agent", "agy-studio", "", "agy", "studio"],
        )
        self.assertEqual(data["adapterConfig"]["env"], {"HERDR_DESK_EXE": "C:/Herdr/bin/herdr.exe"})
        self.assertEqual(data["metadata"]["keep"], "me")
        self.assertEqual(
            data["metadata"]["herdrDesk"],
            {"mode": "agent", "target": "agy-studio", "session": "studio", "terminal": "", "kind": "agy"},
        )

    def assertRejected(self, rows, payload, legacy_map, key, status=409, live_rows=None):
        api = self.Api(rows)
        with self.assertRaises(PaperclipError) as cm:
            self.migrate(api, payload, legacy_map, live_rows)
        self.assertEqual((cm.exception.status, cm.exception.args[0].key), (status, key))
        self.assertFalse(any(call[0] == "PATCH" for call in api.calls))

    def test_migrate_rejections(self):
        linked = self.legacy_row()
        linked["metadata"] = {"herdrDesk": {"mode": "agent", "target": "agy-studio", "session": "studio"}}
        self.assertRejected([linked], None, {}, "err.alreadyLinked")
        self.assertRejected([self.legacy_row()], None, {}, "err.notLegacy")
        self.assertRejected([self.legacy_row()], None, {"legacy-1": "other"}, "err.legacyChanged")
        self.assertRejected(
            [self.legacy_row()],
            None,
            None,
            "err.staleTarget",
            live_rows=[{"target": "agy-studio", "terminal": "", "kind": "codex", "status": "idle"}],
        )
        self.assertRejected(
            [self.legacy_row()],
            {**self.payload, "agentId": "nope"},
            {"legacy-1": "agy-studio"},
            "err.agent",
            status=404,
        )
        self.assertRejected(
            [self.legacy_row()],
            {**self.payload, "extra": "x"},
            None,
            "err.fields",
            status=400,
        )
        self.assertRejected(
            [self.legacy_row()],
            {**self.payload, "session": "../bad"},
            None,
            "err.sessionName",
            status=400,
        )

    def test_roster_flags_legacy_bridge_members(self):
        rows = [
            {"id": "legacy-1", "name": "Legacy One", "status": "idle"},
            {
                "id": "linked-1",
                "name": "Linked One",
                "status": "idle",
                "metadata": {"herdrDesk": {"mode": "agent", "target": "agy-studio", "session": "studio"}},
            },
            {"id": "other", "name": "Other", "status": "idle"},
        ]
        with (
            patch.object(app, "resolve_company", return_value={"id": "c1", "name": "Co"}),
            patch.object(app.desk, "roster", return_value=rows),
            patch.object(app, "HERDR_AGENT_MAP", "legacy-1=agy-studio,linked-1=agy-studio"),
        ):
            members = {m["id"]: m for m in app.list_agents_from_paperclip()["agents"]}
        self.assertTrue(members["legacy-1"]["legacyBridge"])
        self.assertTrue(members["legacy-1"]["hasOutputMapping"])
        self.assertNotIn("legacyBridge", members["linked-1"])
        self.assertNotIn("legacyBridge", members["other"])


class DiscoveryHttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with ExitStack() as stack:
            dashboard = stack.enter_context(serving(app.DashboardHandler))
            cls.base = f"http://127.0.0.1:{dashboard.server_port}"
            cls.addClassCleanup(stack.pop_all().close)

    def setUp(self):
        app.reset_discovery_cache()

    def tearDown(self):
        app.reset_discovery_cache()

    def request(self, path, headers=None):
        try:
            response = urlopen(Request(self.base + path, headers=headers or {}), timeout=5)
        except HTTPError as exc:
            response = exc
        with response:
            raw = response.read()
            data = json.loads(raw) if raw else None
            return response.status, data, response.headers

    def post(self, path, payload, headers=None):
        request = Request(
            self.base + path,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json", "Origin": self.base, **(headers or {})},
            method="POST",
        )
        try:
            response = urlopen(request, timeout=5)
        except HTTPError as exc:
            response = exc
        with response:
            raw = response.read()
            data = json.loads(raw) if raw else None
            return response.status, data, response.headers

    def test_discovery_is_local_cached_and_refreshable(self):
        with (
            patch.object(app, "collect_herdr_discovery", return_value=snapshot()) as collect,
            patch.object(app, "list_agents_from_paperclip", return_value=roster()),
            patch.object(app, "HERDR_AGENT_MAP", ""),
        ):
            self.assertEqual(
                self.request("/api/herdr/discovery", headers={"Host": "remote.example"})[0], 403
            )
            collect.assert_not_called()
            status, data, _ = self.request("/api/herdr/discovery")
            self.assertEqual(status, 200)
            self.assertFalse(data["cached"])
            self.assertTrue(data["paperclip_online"])
            self.assertEqual(data["company"]["id"], "c1")
            self.assertIsNone(data["paperclipError"])
            self.assertEqual(data["discoveredAt"], "2026-12-17T10:00:00Z")
            row = next(r for r in data["targets"] if r["target"] == "agy-studio")
            self.assertEqual(
                (row["identity"], row["readiness"], row["adapterType"], row["adapterKnown"]),
                ("studio:agy-studio", "ready", "process", True),
            )
            unknown = next(r for r in data["targets"] if r["target"] == "term-9")
            self.assertEqual(
                (unknown["identity"], unknown["readiness"], unknown["adapterKnown"]),
                ("studio:term-9", "busy", False),
            )
            self.assertEqual([b["agentId"] for b in data["bindings"]], ["a1"])
            self.assertEqual(data["bindings"][0]["state"], "ok")
            self.assertEqual([u["target"] for u in data["unbound"]], ["term-9"])
            self.assertEqual(
                data["counts"],
                {
                    "sessions": 2,
                    "runningSessions": 1,
                    "targets": 2,
                    "readyTargets": 1,
                    "linked": 1,
                    "boundOk": 1,
                    "broken": 0,
                    "unbound": 1,
                    "manual": 1,
                    "legacy": 0,
                    "legacyMatched": 0,
                },
            )
            status, again, _ = self.request("/api/herdr/discovery")
            self.assertEqual((status, again["cached"]), (200, True))
            self.assertEqual(collect.call_count, 1)
            status, fresh, _ = self.request("/api/herdr/discovery?refresh=1")
            self.assertEqual((status, fresh["cached"], collect.call_count), (200, False, 2))

    def test_discovery_localizes_session_errors_and_herdr_failure(self):
        broken = snapshot()
        broken["errors"] = [{"session": "studio", "detail": Message("err.herdrList")}]
        with (
            patch.object(app, "collect_herdr_discovery", return_value=broken),
            patch.object(app, "list_agents_from_paperclip", return_value=roster()),
            patch.object(app, "HERDR_AGENT_MAP", ""),
        ):
            status, data, _ = self.request("/api/herdr/discovery", headers={"Accept-Language": "en"})
            self.assertEqual(status, 200)
            self.assertEqual(data["errors"][0]["session"], "studio")
            self.assertEqual(data["errors"][0]["i18n"]["key"], "err.herdrList")
            self.assertTrue(data["errors"][0]["error"])
        app.reset_discovery_cache()
        with (
            patch.object(app, "collect_herdr_discovery", side_effect=RuntimeError(Message("err.sessionList"))),
            patch.object(app, "list_agents_from_paperclip", return_value=roster()),
        ):
            status, data, _ = self.request("/api/herdr/discovery", headers={"Accept-Language": "en"})
            self.assertEqual(status, 503)
            self.assertEqual(data["i18n"]["key"], "err.sessionList")
            self.assertTrue(data["error"])
            self.assertNotIn("Traceback", json.dumps(data))

    def test_discovery_still_lists_targets_when_paperclip_is_offline(self):
        with (
            patch.object(app, "collect_herdr_discovery", return_value=snapshot()),
            patch.object(
                app, "list_agents_from_paperclip", side_effect=PaperclipError(Message("err.unreachable"))
            ),
            patch.object(app, "HERDR_AGENT_MAP", ""),
        ):
            status, data, _ = self.request("/api/herdr/discovery", headers={"Accept-Language": "en"})
            self.assertEqual(status, 200)
            self.assertFalse(data["paperclip_online"])
            self.assertEqual(data["paperclipError"]["i18n"]["key"], "err.unreachable")
            self.assertIsNone(data["company"])
            self.assertEqual(len(data["targets"]), 2)
            self.assertEqual(data["counts"]["unbound"], 2)
            self.assertEqual(data["bindings"], [])

    def test_concurrent_readers_share_one_herdr_call(self):
        calls = []

        def slow():
            calls.append(1)
            time.sleep(0.15)
            return snapshot()

        results = []

        def read():
            results.append(app.herdr_discovery())

        with patch.object(app, "collect_herdr_discovery", side_effect=slow):
            threads = [threading.Thread(target=read) for _ in range(3)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
        self.assertEqual(len(calls), 1)
        self.assertEqual({r[0]["discoveredAt"] for r in results}, {"2026-12-17T10:00:00Z"})
        self.assertEqual(sorted(r[1] for r in results), [False, True, True])

    def test_live_targets_keeps_interactive_ready_flag(self):
        agents = {
            "agents": [
                {
                    "name": "agy-studio",
                    "agent": "agy",
                    "agent_status": "idle",
                    "interactive_ready": False,
                    "terminal_id": "t1",
                },
                {"name": "legacy", "agent": "codex", "agent_status": "idle", "terminal_id": "t2"},
            ]
        }
        with patch.object(herdr_worker, "herdr", return_value=agents):
            rows = herdr_worker.live_targets("studio")
        self.assertEqual([r["interactive_ready"] for r in rows], [False, None])

    def test_migrate_legacy_route_is_local_and_passes_the_map(self):
        payload = {
            "companyId": "c1",
            "agentId": "legacy-1",
            "session": "studio",
            "target": "agy-studio",
            "terminal": "",
            "kind": "agy",
        }
        with (
            patch.object(app, "resolve_company_id", return_value="c1"),
            patch.object(
                app.desk,
                "migrate_legacy",
                return_value={"migrated": True, "agent": {"id": "legacy-1", "name": "Legacy One"}},
            ) as migrate,
            patch.object(app, "HERDR_AGENT_MAP", "legacy-1=agy-studio"),
        ):
            self.assertEqual(
                self.post(
                    "/api/herdr/migrate-legacy",
                    payload,
                    headers={"Host": "remote.example", "Origin": "http://remote.example"},
                )[0],
                403,
            )
            self.assertEqual(
                self.post(
                    "/api/herdr/migrate-legacy", payload, headers={"Origin": "https://other.example"}
                )[0],
                403,
            )
            migrate.assert_not_called()
            status, data, _ = self.post("/api/herdr/migrate-legacy", payload)
            self.assertEqual((status, data["migrated"]), (200, True))
            args, kwargs = migrate.call_args
            self.assertEqual((args[1], args[2]["agentId"]), ("c1", "legacy-1"))
            self.assertEqual(kwargs["legacy_map"], {"legacy-1": "agy-studio"})
            status, data, _ = self.post("/api/herdr/migrate-legacy", {**payload, "companyId": "other"})
            self.assertEqual((status, data["i18n"]["key"]), (409, "err.companyChanged"))
            self.assertEqual(migrate.call_count, 1)

    def test_static_assets_revalidate_with_etag(self):
        with urlopen(self.base + "/desk.js", timeout=5) as response:
            etag = response.headers.get("ETag")
            self.assertTrue(etag and etag.startswith('"') and etag.endswith('"'))
            self.assertTrue(response.read())
        with self.assertRaises(HTTPError) as cm:
            urlopen(Request(self.base + "/desk.js", headers={"If-None-Match": etag}), timeout=5)
        self.assertEqual(cm.exception.code, 304)
        self.assertEqual(cm.exception.headers.get("ETag"), etag)
        cm.exception.close()

    def test_static_assets_support_gzip_with_distinct_etag(self):
        with urlopen(self.base + "/desk.js", timeout=5) as response:
            identity = response.read()
            identity_etag = response.headers.get("ETag")
            self.assertIsNone(response.headers.get("Content-Encoding"))
            self.assertEqual(response.headers.get("Vary"), "Accept-Encoding")
        with urlopen(
            Request(self.base + "/desk.js", headers={"Accept-Encoding": "gzip"}), timeout=5
        ) as response:
            self.assertEqual(response.headers.get("Content-Encoding"), "gzip")
            self.assertEqual(response.headers.get("Vary"), "Accept-Encoding")
            gz_etag = response.headers.get("ETag")
            self.assertNotEqual(gz_etag, identity_etag)
            packed = response.read()
        self.assertLess(len(packed), len(identity))
        self.assertEqual(gzip.decompress(packed), identity)
        with self.assertRaises(HTTPError) as cm:
            urlopen(
                Request(
                    self.base + "/desk.js",
                    headers={"Accept-Encoding": "gzip", "If-None-Match": gz_etag},
                ),
                timeout=5,
            )
        self.assertEqual(cm.exception.code, 304)
        self.assertEqual(cm.exception.headers.get("ETag"), gz_etag)
        cm.exception.close()
