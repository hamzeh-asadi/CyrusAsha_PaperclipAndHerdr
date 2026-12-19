"""Offline unit tests for scripts/paperclip_pm.py."""

import io
import json
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "dashboard"))

import paperclip_pm as pm  # noqa: E402


class PaperclipPmTests(unittest.TestCase):
    def setUp(self):
        self.company = {"id": "c1", "name": "Cyrus Asha Technology", "issuePrefix": "CYR"}
        self.agents = [
            {"id": "a-agy", "name": "Antigravity", "urlKey": "antigravity", "role": "ceo", "status": "idle", "companyId": "c1"},
            {"id": "a-qw", "name": "QwenWork", "urlKey": "qwenwork", "role": "engineer", "status": "idle", "companyId": "c1", "reportsTo": "a-agy", "metadata": {"herdrDesk": {"mode": "manual", "target": ""}}},
            {"id": "a-da", "name": "DeepAI Code", "urlKey": "deepai-code", "role": "engineer", "status": "idle", "companyId": "c1", "reportsTo": "a-agy", "metadata": {"herdrDesk": {"mode": "manual", "target": ""}}},
        ]
        self.projects = [
            {"id": "p1", "name": "Cyrus Asha Technology", "urlKey": "cyrus-asha-technology", "status": "in_progress", "leadAgentId": "a-agy"},
        ]
        self.issues = [
            {"id": "i1", "identifier": "CYR-21", "title": "Test task", "status": "backlog", "assigneeAgentId": "a-qw", "companyId": "c1", "statusVersion": 1, "description": "Do X"},
        ]
        self.writes = []

    def fake_api(self, path, method="GET", *, data=None):
        if method != "GET":
            self.writes.append((method, path, data))
        if path == "/api/companies/c1/primary-agent/me":
            return {"primaryAgentId": "a-agy"}
        if path == "/api/companies/c1/projects":
            return self.projects
        if path == "/api/companies/c1/agents":
            return self.agents
        if path == "/api/companies/c1/issues" and method == "GET":
            return self.issues
        if path == "/api/companies/c1/issues" and method == "POST":
            new_id = f"i{len(self.issues) + 1}"
            row = {**data, "id": new_id, "identifier": f"CYR-{20 + len(self.issues) + 1}", "companyId": "c1", "statusVersion": 1}
            self.issues.append(row)
            return row
        if path.startswith("/api/issues/") and method == "GET":
            iid = path.split("/")[3]
            return next(i for i in self.issues if i["id"] == iid)
        if path.startswith("/api/issues/") and method == "PATCH":
            iid = path.split("/")[3]
            row = next(i for i in self.issues if i["id"] == iid)
            row.update(data)
            return row
        raise AssertionError((method, path, data))

    def run_cli(self, argv):
        buf = io.StringIO()
        with (
            patch.object(pm.app, "resolve_company", return_value=self.company),
            patch.object(pm.app, "resolve_company_id", return_value="c1"),
            patch.object(pm.app, "paperclip_json", side_effect=self.fake_api),
            patch.object(pm.app, "company_collection", side_effect=lambda col: self.issues if col == "issues" else []),
            patch.object(sys, "argv", ["paperclip_pm.py", *argv]),
            redirect_stdout(buf),
        ):
            pm.main()
        return buf.getvalue()

    def test_status_json_shows_antigravity_and_team(self):
        out = json.loads(self.run_cli(["status", "--json"]))
        self.assertEqual(out["primaryAgentId"], "a-agy")
        self.assertEqual([a["name"] for a in out["agents"]], ["Antigravity", "QwenWork", "DeepAI Code"])

    def test_plan_resolves_agent_names_and_links_project(self):
        out = self.run_cli([
            "plan",
            "--title", "Build UI",
            "--step", "Code component::QwenWork::Create widget",
            "--step", "Review logic::DeepAI Code",
        ])
        self.assertIn("Plan saved under CYR-22", out)
        self.assertEqual(self.issues[-2]["assigneeAgentId"], "a-qw")
        self.assertEqual(self.issues[-1]["assigneeAgentId"], "a-da")
        posts = [d for m, p, d in self.writes if m == "POST" and p == "/api/companies/c1/issues"]
        self.assertEqual(len(posts), 3)
        self.assertTrue(all(d.get("projectId") == "p1" for d in posts))
        self.assertFalse(any(m == "PATCH" for m, _, _ in self.writes))

    def test_release_manual_prints_work_sheet(self):
        out = self.run_cli(["release", "--issue", "CYR-21"])
        self.assertIn("status=in_progress", out)
        self.assertIn("=== WORK SHEET", out)
        self.assertIn("Owner:  QwenWork", out)


if __name__ == "__main__":
    unittest.main()
