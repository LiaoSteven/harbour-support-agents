import importlib
import json
import os
import tempfile
import unittest
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient


def events(response):
    return [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]


class SupportAPI(unittest.TestCase):
    def setUp(self):
        self.path = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.dict("os.environ", {
            "SUPPORT_DATA_DIR": self.path, "SUPPORT_DEMO": "1", "SUPPORT_REDIS_URL": "",
            "SUPPORT_LLM_MODEL": "", "SUPPORT_TOOL_TIMEOUT": "8",
        }))
        self.factory = importlib.import_module("support_agents.api").create_app

    def run_case(self, client, message, session=None, user="alice"):
        token = client.post("/api/login", json={"user": user, "password": f"{user}-demo"}).json()["token"]
        response = client.post(
            "/api/runs", headers={"Authorization": f"Bearer {token}"},
            json={"message": message, "session_id": str(session or uuid4())},
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertIn("text/event-stream", response.headers["content-type"])
        return events(response)

    def test_two_specialists_return_verified_receipts_over_sse(self):
        with TestClient(self.factory()) as client:
            trace = self.run_case(client, "Where is order HBR-1042 and what is the refund policy?")
        self.assertEqual({event["node"] for event in trace if event["type"] == "receipt"}, {"orders", "policy"})
        self.assertEqual(trace[-1]["type"], "done")
        self.assertIn("Dispatched", trace[-1]["answer"])
        self.assertIn("14 calendar days", trace[-1]["answer"])

    def test_session_memory_does_not_override_explicit_references_or_cross_accounts(self):
        session = uuid4()
        with TestClient(self.factory()) as client:
            self.assertIn("HBR-1048", self.run_case(client, "Where is order HBR-1048?", session)[-1]["answer"])
            self.assertIn("HBR-1042", self.run_case(client, "我的訂單HBR-1042到哪裡了？", session)[-1]["answer"])
            self.assertIn("HBR-1042", self.run_case(client, "Where is it?", session)[-1]["answer"])
            self.assertIn("Provide an order reference", self.run_case(client, "Where is order HBR-10480?", session)[-1]["answer"])
            self.assertIn("Provide an order reference", self.run_case(client, "Where is it?", session, "bob")[-1]["answer"])
            denied = self.run_case(client, "Where is order HBR-2099?", session)[-1]
            missing = self.run_case(client, "Where is order HBR-9999?", session)[-1]
            self.assertEqual(denied["answer"], missing["answer"])
            self.assertNotIn("Delivered", denied["answer"])

    def test_mcp_timeout_marks_handoff_and_writes_audit(self):
        with patch.dict("os.environ", {"SUPPORT_TOOL_TIMEOUT": "0.01"}), TestClient(self.factory()) as client:
            trace = self.run_case(client, "Where is order HBR-1042 and what is the refund policy?")
        terminal = trace[-1]
        self.assertEqual(terminal["status"], "degraded")
        self.assertTrue(terminal["handoff"])
        from pathlib import Path
        audit = (Path(self.path) / "audit.jsonl").read_text(encoding="utf-8")
        self.assertIn(terminal["run_id"], audit)
        self.assertNotIn("HBR-1042", audit)

    def test_redis_memory_survives_new_app_instances(self):
        url = os.getenv("SUPPORT_TEST_REDIS_URL")
        if not url:
            self.skipTest("Set SUPPORT_TEST_REDIS_URL to exercise Redis.")
        session = uuid4()
        with patch.dict("os.environ", {"SUPPORT_REDIS_URL": url}):
            with TestClient(self.factory()) as client:
                self.run_case(client, "Where is order HBR-1042?", session)
            with TestClient(self.factory()) as client:
                result = self.run_case(client, "Where is it?", session)
                self.assertIn("HBR-1042", result[-1]["answer"])
                self.assertEqual(client.get("/api/config").json()["memory"], "redis")
