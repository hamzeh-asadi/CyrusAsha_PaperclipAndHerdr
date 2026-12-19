"""Management route contracts against a completely synthetic Paperclip board."""
import json
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from unittest.mock import patch
import app
import team_desk
from test_apis import serving

class FakeBoard:
    def __init__(self):
        self.agents = {
            "manager": {"id": "manager", "companyId": "c1", "status": "idle", "name": "Manager", "role": "ceo"},
            "worker": {"id": "worker", "companyId": "c1", "status": "idle", "name": "Worker"},
        }
        self.issue = {"id": "i", "status": "backlog", "companyId": "c1", "projectId": "p"}
        self.project = {"id": "p", "companyId": "c1", "leadAgentId": "manager"}
        self.matches = []
        self.runs = []
        self.writes = []
    def __call__(self, path, method="GET", *, data=None):
        if method != "GET":
            self.writes.append((path, method, data))
        if path == "/api/companies":
            return [{"id": "c1", "name": "Fixture"}]
        if path == "/api/companies/c1/agents":
            return list(self.agents.values())
        if path == "/api/companies/c1/projects":
            return [self.project]
        if path.startswith("/api/companies/c1/issues?"):
            return self.matches
        if path.startswith("/api/companies/c1/heartbeat-runs?agentId=worker&"):
            return self.runs
        if path == "/api/projects/p":
            self.project.update(data or {})
            return self.project
        if path == "/api/issues/i":
            self.issue.update(data or {})
            return self.issue
        if path == "/api/agents/worker/pause":
            self.agents["worker"]["status"] = "paused"
            return self.agents["worker"]
        if path == "/api/agents/worker/resume":
            self.agents["worker"]["status"] = "idle"
            return self.agents["worker"]
        if path == "/api/agents/worker" and method == "PATCH":
            current = self.agents["worker"]
            for field, value in data.items():
                if field == "adapterConfig":
                    current[field] = {**current.get(field, {}), **value}
                else:
                    current[field] = value
            return current
        if path == "/api/agents/worker" and method == "DELETE":
            del self.agents["worker"]
            return {"ok": True}
        raise AssertionError((path, method, data))

class ManagementHttpTests(unittest.TestCase):
    def setUp(self):
        self.board = FakeBoard()
        http = self.enterContext(serving(app.DashboardHandler))
        self.origin = "http://127.0.0.1:" + str(http.server_port)
        self.enterContext(patch.object(app, "paperclip_json", self.board))
        self.enterContext(patch.object(app, "resolve_company_id", return_value="c1"))

    def request(self, route, *, origin=True, **data):
        headers = {"Content-Type": "application/json"}
        if origin:
            headers["Origin"] = self.origin if origin is True else origin
        req = Request(self.origin + "/api/" + route + "/manage",
            json.dumps({"companyId": "c1", **data}).encode(), headers, method="POST")
        try:
            response = urlopen(req, timeout=4)
        except HTTPError as error:
            response = error
        with response:
            return response.status, json.load(response)

    def test_project_lead_updates_on_verified_project(self):
        status, data = self.request("team", action="projectLead", projectId="p", leadAgentId="worker", expectedLeadAgentId="manager")
        self.assertEqual(status, 200, data)
        self.assertEqual(data["project"]["leadAgentId"], "worker")
        self.assertEqual(self.board.writes, [("/api/projects/p", "PATCH", {"leadAgentId": "worker"})])

    def test_role_and_manager_edit_without_adapter_payload(self):
        payload = dict(action="edit", agentId="worker", expectedStatus="idle", title="Research", reportsTo="manager")
        status, data = self.request("team", **payload)
        self.assertEqual(status, 200, data)
        self.assertEqual(data["agent"]["reportsTo"], "manager")
        self.assertEqual(self.board.writes[0][2], {"title": "Research", "reportsTo": "manager"})
        status, _ = self.request("team", **payload, adapterConfig={"command": "not allowed"})
        self.assertEqual(status, 400)
        self.assertEqual(len(self.board.writes), 1)

    def test_cycle_and_stale_project_and_foreign_company_rejected(self):
        self.board.agents["manager"]["reportsTo"] = "worker"
        status, _ = self.request("team", action="edit", agentId="worker", expectedStatus="idle", title="Research", reportsTo="manager")
        self.assertEqual(status, 409)
        status, _ = self.request("work", action="cancel", issueId="i", projectId="other", expectedStatus="backlog")
        self.assertEqual(status, 409)
        status, _ = self.request("work", companyId="foreign", action="cancel", issueId="i", projectId="p", expectedStatus="backlog")
        self.assertEqual(status, 409)
        self.assertEqual(self.board.writes, [])

    def manual_worker(self):
        row = self.board.agents["worker"]
        row.update(team_desk.worker_config("Worker", "manual", {"mode": "manual", "target": ""}))
        row["metadata"]["unrelated"] = {"keep": True}
        row["adapterConfig"]["env"] = {"KEEP_ENV": "synthetic-secret"}
        row["adapterConfig"]["timeoutSec"] = 1200
        row["runtimeConfig"]["customLimit"] = 11
        row["runtimeConfig"]["heartbeat"]["intervalSec"] = 90
        return row

    def edit_payload(self, row):
        return dict(action="edit", agentId="worker", expectedStatus=row["status"],
                    title=row.get("title") or "", reportsTo=row.get("reportsTo"),
                    expectedTitle=row.get("title"), expectedReportsTo=row.get("reportsTo"),
                    expectedRevision=team_desk.agent_summary(row)["editRevision"])

    def test_edit_profile_and_retained_native_adapter(self):
        row = self.board.agents["worker"]
        row.update(role="engineer", adapterType="paperclip_runner", adapterConfig={"env": {"secret": "hidden"}})
        self.assertEqual(team_desk.agent_summary(row)["runtimeMode"], "native")
        self.assertFalse(team_desk.agent_summary(row)["runtimeEditable"])
        payload = self.edit_payload(row)
        status, data = self.request("team", **payload, name="Analyst", expectedName="Worker",
                                    role="researcher", expectedRole="engineer")
        self.assertEqual(status, 200, data)
        self.assertEqual((data["agent"]["name"], data["agent"]["role"]), ("Analyst", "researcher"))
        self.assertEqual(len(self.board.writes), 1)
        self.assertNotIn("adapterConfig", self.board.writes[0][2])
        self.assertNotIn("hidden", json.dumps(data))
        self.assertNotEqual(data["agent"]["editRevision"], payload["expectedRevision"])
        status, _ = self.request("team", **payload, name="stale", expectedName="Worker")
        self.assertEqual(status, 409)
        status, _ = self.request("team", **self.edit_payload(row), mode="manual")
        self.assertEqual(status, 409)
        self.assertEqual(len(self.board.writes), 1)

    def test_convert_existing_manual_worker_and_preserve_other_config(self):
        row = self.manual_worker()
        self.assertTrue(team_desk.agent_summary(row)["runtimeEditable"])
        payload = self.edit_payload(row)
        self.enterContext(patch.object(app, "PAPERCLIP_URL", "http://127.0.0.1:3100"))
        self.enterContext(patch.object(team_desk, "managed_profile", return_value={"id":"python-pilot"}))
        self.enterContext(patch.object(team_desk, "herdr_binary", return_value="safe-pinned-herdr"))
        status, data = self.request("team", **payload, mode="managed", profileId="python-pilot")
        self.assertEqual(status, 200, data)
        self.assertEqual(data["agent"]["connection"], {"mode": "managed", "target": "python-pilot"})
        self.assertTrue(data["agent"]["runtimeEditable"])
        self.assertNotIn("synthetic-secret", json.dumps(data))
        self.assertEqual(row["metadata"]["unrelated"], {"keep": True})
        self.assertEqual(row["adapterConfig"]["timeoutSec"], 1200)
        self.assertEqual(row["adapterConfig"]["env"],
                         {"KEEP_ENV": "synthetic-secret", "HERDR_DESK_EXE": "safe-pinned-herdr"})
        self.assertEqual(row["runtimeConfig"]["customLimit"], 11)
        self.assertEqual(row["runtimeConfig"]["heartbeat"]["intervalSec"], 90)
        self.assertFalse(row["runtimeConfig"]["heartbeat"]["enabled"])
        status, data = self.request("team", **self.edit_payload(row), mode="manual")
        self.assertEqual(status, 200, data)
        self.assertFalse(row["runtimeConfig"]["heartbeat"]["wakeOnDemand"])
        self.assertNotIn("env", self.board.writes[-1][2]["adapterConfig"])

    def test_link_validation_busy_remote_unapproved_and_duplicate_guards(self):
        row = self.manual_worker()
        row["status"] = "running"
        self.enterContext(patch.object(app, "PAPERCLIP_URL", "http://127.0.0.1:3100"))
        status, _ = self.request("team", **self.edit_payload(row), mode="manual")
        self.assertEqual(status, 409)
        row["status"] = "idle"
        target = dict(mode="agent", target="term-1", terminal="Term", kind="codex", session="dev")
        other = self.board.agents["manager"]
        other["metadata"] = {"herdrDesk": {k:v for k,v in target.items()}}
        status, _ = self.request("team", **self.edit_payload(row), **target)
        self.assertEqual(status, 409)
        del other["metadata"]
        self.enterContext(patch.object(team_desk, "herdr_binary", return_value="safe-pinned-herdr"))
        self.enterContext(patch.object(team_desk, "live_sessions", return_value=[{"name":"dev","running":True}]))
        live_targets = self.enterContext(patch.object(team_desk, "live_targets", return_value=[]))
        status, _ = self.request("team", **self.edit_payload(row), **target)
        self.assertEqual(status, 409)
        status, _ = self.request("team", **self.edit_payload(row), **target, origin=False)
        self.assertEqual(status, 403)
        with patch.object(app, "PAPERCLIP_URL", "https://remote.example.test"):
            status, _ = self.request("team", **self.edit_payload(row), **target)
            self.assertEqual(status, 409)
        self.assertEqual(self.board.writes, [])
        live_targets.return_value = [dict(target="term-1", terminal="Term", kind="codex")]
        self.board.runs = [{"companyId": "c1", "agentId": "worker", "status": "queued"}]
        status, _ = self.request("team", **self.edit_payload(row), **target)
        self.assertEqual(status, 409)
        self.assertEqual(self.board.writes, [])
        self.board.runs = []
        status, data = self.request("team", **self.edit_payload(row), **target)
        self.assertEqual(status, 200, data)
        self.assertEqual(data["agent"]["connection"],
                         {"mode":"agent","target":"term-1","terminal":"Term","kind":"codex","session":"dev"})

    def test_expanded_edit_rejects_bad_revision_command_and_ceo_promotion(self):
        row = self.manual_worker()
        payload = self.edit_payload(row)
        status, _ = self.request("team", **payload, role="ceo", expectedRole="engineer")
        self.assertEqual(status, 409)
        status, _ = self.request("team", **payload, mode="manual", command="untrusted")
        self.assertEqual(status, 400)
        payload["expectedRevision"] = "z" * 64
        status, _ = self.request("team", **payload, mode="manual")
        self.assertEqual(status, 409)
        self.assertEqual(len(self.board.writes), 0)

    def test_task_assign_cancel_and_delete_are_separate(self):
        base = dict(issueId="i", projectId="p")
        status, data = self.request("work", **base, action="assign", expectedStatus="backlog", assigneeAgentId="worker")
        self.assertEqual(status, 200, data)
        self.assertEqual(data["issue"]["status"], "backlog")
        status, _ = self.request("work", **base, action="delete", expectedStatus="backlog")
        self.assertEqual(status, 409)
        status, _ = self.request("work", **base, action="cancel", expectedStatus="backlog")
        self.assertEqual(status, 200)
        self.board.matches = [{"id": "child", "companyId": "c1"}]
        status, _ = self.request("work", **base, action="delete", expectedStatus="cancelled")
        self.assertEqual(status, 409)
        self.board.matches = []
        status, data = self.request("work", **base, action="delete", expectedStatus="cancelled")
        self.assertEqual((status, data["deleted"]), (200, True))
        self.assertEqual([v[1] for v in self.board.writes], ["PATCH", "PATCH", "DELETE"])

    def test_agent_pause_resume_and_delete_guards(self):
        base = dict(agentId="worker")
        for op, prev in [("pause", "idle"), ("resume", "paused"), ("pause", "idle")]:
            status, data = self.request("team", **base, action=op, expectedStatus=prev)
            self.assertEqual(status, 200, data)
        self.board.project["leadAgentId"] = "worker"
        status, _ = self.request("team", **base, action="delete", expectedStatus="paused")
        self.assertEqual(status, 409)
        self.board.project["leadAgentId"] = "manager"
        status, data = self.request("team", **base, action="delete", expectedStatus="paused")
        self.assertEqual((status, data["deleted"]), (200, True))

    def test_missing_and_foreign_origins_never_mutate(self):
        for origin in (False, "https://example.test"):
            status, _ = self.request("work", origin=origin, action="cancel", issueId="i", projectId="p", expectedStatus="backlog")
            self.assertEqual(status, 403)
        self.assertEqual(self.board.writes, [])
