"""API contract tests. No model, network or browser needed."""

from __future__ import annotations

import unittest

from fastapi.testclient import TestClient

from backend.main import app


class ApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)

    def test_health(self):
        response = self.client.get("/api/health")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["status"], "ok")
        self.assertEqual(body["app"], "the-unheard")

    def test_single_topic_response_carries_state(self):
        response = self.client.post(
            "/api/respond",
            json={
                "text": "My manager keeps changing the deadline.",
                "profile": {"name": "Test"},
                "history": [],
                "turn": 0,
            },
        )
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["topic"], "work")
        self.assertFalse(body["end"])
        self.assertIn("conversation", body)
        self.assertEqual(body["conversation"]["active_topic"], "work")
        self.assertIn("cases", body)

    def test_multi_topic_then_select(self):
        first = self.client.post(
            "/api/respond",
            json={
                "text": "Work is too much, my marriage is falling apart, and my health is bad.",
                "history": [],
                "turn": 0,
            },
        ).json()
        self.assertEqual(first["action"], "inventory")
        self.assertGreaterEqual(len(first["pending_topics"]), 3)

        second = self.client.post(
            "/api/respond",
            json={
                "text": "",
                "history": [
                    {"role": "user", "content": "Work is too much."},
                    {"role": "assistant", "content": first["reply"]},
                ],
                "turn": 1,
                "conversation": first["conversation"],
                "control": {"type": "select_topic", "topic": "family"},
            },
        ).json()
        self.assertEqual(second["conversation"]["active_topic"], "family")
        self.assertIn("work", second["conversation"]["pending_topics"])
        self.assertIn("health", second["conversation"]["pending_topics"])
        self.assertFalse(second["end"])

    def test_drill_starts_and_leave_ends(self):
        opened = self.client.post(
            "/api/respond",
            json={"text": "Work has been heavy.", "history": [], "turn": 0},
        ).json()
        drill = self.client.post(
            "/api/respond",
            json={
                "text": "",
                "history": [{"role": "assistant", "content": opened["reply"]}],
                "turn": 1,
                "conversation": opened["conversation"],
                "control": {"type": "drill", "topic": "work", "case": "pressure"},
            },
        ).json()
        self.assertEqual(drill["action"], "drill")
        self.assertEqual(drill["conversation"]["why_count"], 1)

        left = self.client.post(
            "/api/respond",
            json={
                "text": "Leave it here.",
                "history": [{"role": "assistant", "content": drill["reply"]}],
                "turn": 2,
                "conversation": drill["conversation"],
            },
        ).json()
        self.assertTrue(left["end"])
        self.assertEqual(left["end_reason"], "requested")
        self.assertNotIn("cases", left)

    def test_reflect_quiet_and_grounded(self):
        quiet = self.client.post(
            "/api/reflect",
            json={"history": []},
        ).json()
        self.assertTrue(quiet.get("quiet"))
        self.assertEqual(quiet.get("lines"), [])

        grounded = self.client.post(
            "/api/reflect",
            json={
                "history": [
                    {"role": "user", "content": "Work is heavy and my father is unwell."},
                    {"role": "assistant", "content": "That is a lot."},
                ],
                "conversation": {"active_topic": "work", "pending_topics": ["family"]},
            },
        ).json()
        self.assertGreaterEqual(len(grounded["lines"]), 1)
        self.assertLessEqual(len(grounded["lines"]), 4)

    def test_crisis_is_rules_only_and_keeps_helplines(self):
        body = self.client.post(
            "/api/respond",
            json={"text": "I want to die.", "history": [], "turn": 0},
        ).json()
        self.assertEqual(body["mode"], "safety")
        self.assertIn("14416", body["reply"])
        self.assertIn("112", body["reply"])
        self.assertFalse(body.get("llm_allowed"))


if __name__ == "__main__":
    unittest.main()
