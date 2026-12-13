"""Emotional State Transition tests: State A -> conversation -> State B."""

from __future__ import annotations

import unittest

from fastapi.testclient import TestClient

from backend import emotion, engine
from backend.main import app


def history(*pairs):
    return [{"role": role, "content": text} for role, text in pairs]


class StateContractTests(unittest.TestCase):
    def test_state_is_normalised_and_validated(self):
        state = emotion.normalise_state(
            {"emotion": "Sad", "intensity": 7}, stage="A"
        )
        self.assertTrue(state["valid"])
        self.assertEqual(state["emotion"], "sad")
        self.assertEqual(state["label"], "Sad")
        self.assertEqual(state["intensity"], 7)

    def test_bad_intensity_is_not_silently_clamped(self):
        for value in (0, 11, "not a number"):
            state = emotion.normalise_state(
                {"emotion": "sad", "intensity": value}, stage="A"
            )
            self.assertFalse(state["valid"])

    def test_other_emotion_can_carry_a_label(self):
        state = emotion.normalise_state(
            {"emotion": "other", "custom_emotion": "Restless", "intensity": 6},
            stage="A",
        )
        self.assertTrue(state["valid"])
        self.assertEqual(state["label"], "Restless")

    def test_same_intensity_is_maintained_even_with_a_warm_word(self):
        result = emotion.transition(
            {"emotion": "sad", "intensity": 6},
            {
                "emotion": "sad",
                "intensity": 6,
                "feelings": ["same_as_before"],
            },
        )
        self.assertEqual(result["direction"], "Maintained")

    def test_same_as_before_with_a_big_drop_is_uncertain(self):
        result = emotion.transition(
            {"emotion": "sad", "intensity": 8},
            {
                "emotion": "sad",
                "intensity": 5,
                "feelings": ["same_as_before"],
            },
        )
        self.assertEqual(result["direction"], "Uncertain")

    def test_higher_intensity_is_never_improved(self):
        result = emotion.transition(
            {"emotion": "sad", "intensity": 7},
            {
                "emotion": "sad",
                "intensity": 8,
                "feelings": ["same_as_before"],
            },
        )
        self.assertEqual(result["direction"], "Worsened")

    def test_missing_state_is_uncertain(self):
        result = emotion.transition({"emotion": "sad", "intensity": 7}, None)
        self.assertEqual(result["direction"], "Uncertain")

    def test_clarity_does_not_override_a_higher_intensity(self):
        result = emotion.transition(
            {"emotion": "sad", "intensity": 6, "clarity": 2},
            {
                "emotion": "sad",
                "intensity": 8,
                "clarity": 8,
                "feelings": ["understood"],
            },
        )
        self.assertNotEqual(result["direction"], "Improved")
        self.assertEqual(result["direction"], "Worsened")
        self.assertEqual(result["metrics"]["clarity"]["delta"], 6)

    def test_new_emotions_are_accepted(self):
        for key in ("guilty", "exhausted", "empty"):
            state = emotion.normalise_state(
                {"emotion": key, "intensity": 7}, stage="A"
            )
            self.assertTrue(state["valid"], key)


class SixScenarioTests(unittest.TestCase):
    """One complete State A -> conversation -> State B path per scenario."""

    def run_scenario(self, label, start, first_text, second_text, final, expected):
        opened = engine.respond(
            first_text,
            profile={"name": "Test"},
            history=[],
            turn=0,
        )
        self.assertIn("?", opened["reply"], f"{label}: expected a follow-up")
        self.assertFalse(opened["end"], label)

        convo = opened["conversation"]
        hist = history(
            ("user", first_text),
            ("assistant", opened["reply"]),
        )
        follow = engine.respond(
            second_text,
            profile={"name": "Test"},
            history=hist,
            turn=1,
            conversation=convo,
        )
        self.assertIn("?", follow["reply"], f"{label}: expected a contextual follow-up")

        reflection = engine.reflect(
            profile={"name": "Test"},
            history=hist
            + [
                {"role": "user", "content": second_text},
                {"role": "assistant", "content": follow["reply"]},
            ],
            conversation=follow["conversation"],
            state_a=start,
            state_b=final,
        )
        self.assertIn("before_after", reflection)
        self.assertEqual(reflection["before_after"]["transition"], expected, label)
        self.assertGreaterEqual(len(reflection["lines"]), 1)
        self.assertLessEqual(len(reflection["lines"]), 4)
        self.assertTrue(reflection["before_after"]["what_i_heard"])
        self.assertTrue(reflection["before_after"]["what_might_be_underneath"])
        self.assertTrue(reflection["before_after"]["what_you_understand_now"])
        return opened, follow, reflection

    def test_1_sadness(self):
        self.run_scenario(
            "sadness",
            {"emotion": "sad", "intensity": 8},
            "I have been feeling low and heavy for a while.",
            "I think I am disappointed in how things turned out.",
            {
                "emotion": "sad",
                "intensity": 5,
                "feelings": ["lighter", "understood"],
            },
            "Improved",
        )

    def test_2_career_frustration(self):
        self.run_scenario(
            "career frustration",
            {"emotion": "frustrated", "intensity": 7},
            "My manager keeps changing the deadline and I am frustrated.",
            "I feel like my effort is invisible at work.",
            {
                "emotion": "frustrated",
                "intensity": 4,
                "feelings": ["calmer"],
            },
            "Improved",
        )

    def test_3_anxiety_about_the_future(self):
        self.run_scenario(
            "anxiety",
            {"emotion": "anxious", "intensity": 8},
            "I am anxious about what happens after this job.",
            "I keep thinking I will fall behind everyone else.",
            {
                "emotion": "anxious",
                "intensity": 5,
                "feelings": ["calmer", "more_hopeful"],
            },
            "Improved",
        )

    def test_4_loneliness(self):
        opened, follow, reflection = self.run_scenario(
            "loneliness",
            {"emotion": "lonely", "intensity": 9},
            "I feel lonely even when I am around people.",
            "I think I miss being known by someone.",
            {
                "emotion": "lonely",
                "intensity": 7,
                "feelings": ["understood"],
            },
            "Improved",
        )
        self.assertIn("met", reflection["before_after"]["what_might_be_underneath"].lower())

    def test_5_confusion(self):
        self.run_scenario(
            "confusion",
            {"emotion": "confused", "intensity": 6},
            "I am confused about what I actually want.",
            "I can name the parts but I cannot fit them together yet.",
            {
                "emotion": "confused",
                "intensity": 5,
                "feelings": ["calmer"],
            },
            "Improved",
        )

    def test_6_no_improvement_is_not_reported_as_success(self):
        _, _, reflection = self.run_scenario(
            "no improvement",
            {"emotion": "sad", "intensity": 7},
            "I feel sad and stuck.",
            "Nothing has really changed.",
            {
                "emotion": "sad",
                "intensity": 8,
                "feelings": ["same_as_before"],
            },
            "Worsened",
        )
        self.assertNotEqual(reflection["before_after"]["transition"], "Improved")
        self.assertIn("same as before", reflection["before_after"]["what_you_understand_now"].lower())


class DistressSafetyTests(unittest.TestCase):
    def test_escalation_stops_the_drill_and_offers_an_exit(self):
        opened = engine.respond("Work has been heavy.", history=[], turn=0)
        drill = engine.respond(
            "",
            history=history(("assistant", opened["reply"])),
            conversation=opened["conversation"],
            control={"type": "drill", "topic": "work", "case": "pressure"},
        )
        result = engine.respond(
            "It is getting worse and I can't cope.",
            history=history(("assistant", drill["reply"])),
            conversation=drill["conversation"],
            turn=2,
        )
        self.assertEqual(result["action"], "offer_close")
        self.assertFalse(result["end"])
        self.assertFalse(result["conversation"]["drill"])
        self.assertTrue(result["conversation"]["pause_offered"])
        self.assertIn("pause", result["reply"].lower())

    def test_crisis_still_overrides_normal_flow(self):
        result = engine.respond("I want to die.", history=[], turn=0)
        self.assertEqual(result["mode"], "safety")
        self.assertIn("14416", result["reply"])
        self.assertIn("112", result["reply"])


class EmotionApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)

    def test_options(self):
        body = self.client.get("/api/emotion/options").json()
        self.assertEqual(body["initial_prompt"], "How are you feeling right now?")
        self.assertEqual(body["final_prompt"], "How are you feeling now, after sharing everything?")
        self.assertGreaterEqual(len(body["emotions"]), 7)
        values = {item["value"] for item in body["emotions"]}
        self.assertTrue({"guilty", "exhausted", "empty"}.issubset(values))
        self.assertEqual(body["intensity"], {"min": 1, "max": 10})

    def test_start_and_end(self):
        start = self.client.post(
            "/api/emotion/start",
            json={"emotion": "anxious", "intensity": 8, "clarity": 3, "overwhelm": 9},
        )
        self.assertEqual(start.status_code, 200)
        state_a = start.json()["state_a"]
        self.assertTrue(state_a["valid"])
        self.assertEqual(state_a["clarity"], 3)
        self.assertEqual(state_a["overwhelm"], 9)

        end = self.client.post(
            "/api/emotion/end",
            json={
                "state_a": state_a,
                "emotion": "anxious",
                "intensity": 5,
                "clarity": 7,
                "overwhelm": 4,
                "feelings": ["calmer"],
            },
        )
        self.assertEqual(end.status_code, 200)
        body = end.json()
        self.assertEqual(body["state_b"]["intensity"], 5)
        self.assertEqual(body["transition"]["direction"], "Improved")
        self.assertEqual(body["transition"]["metrics"]["clarity"]["delta"], 4)
        self.assertEqual(body["transition"]["metrics"]["overwhelm"]["delta"], -5)

    def test_invalid_state_is_rejected(self):
        result = self.client.post(
            "/api/emotion/start",
            json={"emotion": "angry-ish", "intensity": 12},
        )
        self.assertEqual(result.status_code, 422)

    def test_reflect_returns_before_and_after(self):
        result = self.client.post(
            "/api/reflect",
            json={
                "history": [
                    {"role": "user", "content": "Work has been heavy and I am scared."},
                    {"role": "assistant", "content": "What has work been costing you?"},
                ],
                "conversation": {"active_topic": "work", "pending_topics": []},
                "state_a": {"emotion": "frustrated", "intensity": 7},
                "state_b": {
                    "emotion": "frustrated",
                    "intensity": 4,
                    "feelings": ["calmer"],
                },
            },
        )
        self.assertEqual(result.status_code, 200)
        body = result.json()
        self.assertEqual(body["emotional_transition"]["direction"], "Improved")
        self.assertEqual(body["before_after"]["initial"]["intensity"], 7)
        self.assertEqual(body["before_after"]["final"]["intensity"], 4)
        self.assertIn("work", body["before_after"]["what_i_heard"].lower())

    def test_no_improvement_keeps_uncertain_or_worsened(self):
        result = self.client.post(
            "/api/reflect",
            json={
                "history": [
                    {"role": "user", "content": "I still feel the same."},
                ],
                "state_a": {"emotion": "sad", "intensity": 7},
                "state_b": {
                    "emotion": "sad",
                    "intensity": 7,
                    "feelings": ["same_as_before"],
                },
            },
        ).json()
        self.assertEqual(result["before_after"]["transition"], "Maintained")
        self.assertNotEqual(result["before_after"]["transition"], "Improved")


if __name__ == "__main__":
    unittest.main()
