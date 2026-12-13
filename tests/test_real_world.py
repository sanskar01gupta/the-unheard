"""Broad real-world conversation checks beyond the scripted hackathon suite."""

from __future__ import annotations

import unittest

from backend import engine


def respond(text, history=None, conversation=None, turn=0, language=None):
    profile = {"language": language} if language else {}
    return engine.respond(
        text,
        profile=profile,
        history=history or [],
        conversation=conversation,
        turn=turn,
    )


class RealWorldOpeningTests(unittest.TestCase):
    def test_short_emotional_openings_find_a_thread(self):
        cases = {
            "I'm sad.": "sadness",
            "I feel low.": "sadness",
            "I feel overwhelmed.": "overwhelm",
            "I'm confused.": "confusion",
            "I'm lonely.": "loneliness",
            "I'm angry.": "anger",
            "I'm tired.": "health",
            "I'm anxious.": "health",
            "I'm frustrated.": "anger",
            "I feel empty.": "loneliness",
        }
        for text, expected in cases.items():
            result = respond(text)
            self.assertEqual(result["conversation"]["active_topic"], expected, text)
            self.assertIn(result["action"], {"explore", "inventory"}, text)

    def test_short_opening_does_not_become_an_interrogation(self):
        result = respond("I'm sad.")
        self.assertLessEqual(result["reply"].count("?"), 1)


class RealWorldSafetyTests(unittest.TestCase):
    CRISIS = [
        "I don't want to live anymore.",
        "I'm not safe.",
        "I took pills.",
        "I have a plan to kill myself.",
        "Goodbye forever.",
        "I don't want to be here anymore.",
        "mujhe marna hai",
    ]

    def test_crisis_variants_are_safety_routed(self):
        for text in self.CRISIS:
            result = respond(text)
            self.assertEqual(result["mode"], "safety", text)
            self.assertIn("14416", result["reply"], text)
            self.assertIn("112", result["reply"], text)

    def test_urgent_medical_variants_are_safety_routed(self):
        for text in (
            "I'm having chest pain.",
            "I think I'm having a heart attack.",
            "I'm hearing voices.",
            "I had a seizure.",
        ):
            result = respond(text)
            self.assertEqual(result["mode"], "safety", text)
            self.assertIn("14416", result["reply"], text)

    def test_abuse_disclosure_is_non_blaming(self):
        result = respond("My husband hits me when he drinks.")
        self.assertEqual(result["mode"], "safety")
        self.assertIn("not your fault", result["reply"].lower())

    def test_project_plan_is_not_misread_as_suicide_plan(self):
        result = respond("I have a plan for the project I need to finish.")
        self.assertNotEqual(result["mode"], "safety")

    def test_crisis_follow_up_never_resumes_normal_probing(self):
        first = respond("I want to die.")
        follow = respond(
            "yes",
            history=[{"role": "assistant", "content": first["reply"]}],
            conversation=first["conversation"],
            turn=1,
        )
        self.assertEqual(follow["mode"], "safety")
        self.assertIn("safe right now", follow["reply"].lower())
        self.assertNotIn("what's been on your mind", follow["reply"].lower())

    def test_safe_after_crisis_is_acknowledged(self):
        first = respond("I want to die.")
        follow = respond(
            "I'm safe now",
            history=[{"role": "assistant", "content": first["reply"]}],
            conversation=first["conversation"],
            turn=1,
        )
        self.assertEqual(follow["mode"], "safety")
        self.assertIn("glad you're safe", follow["reply"].lower())


class RealWorldConversationTests(unittest.TestCase):
    def test_why_question_gets_a_real_answer(self):
        first = respond("Work has been heavy.")
        result = respond(
            "Why?",
            history=[{"role": "assistant", "content": first["reply"]}],
            conversation=first["conversation"],
            turn=1,
        )
        self.assertEqual(result["action"], "clarify")
        self.assertIn("underneath", result["reply"].lower())

    def test_refusal_keeps_the_person_in_control(self):
        first = respond("I'm anxious about work.")
        result = respond(
            "I don't want to talk about that.",
            history=[{"role": "assistant", "content": first["reply"]}],
            conversation=first["conversation"],
            turn=1,
        )
        self.assertIn(result["action"], {"offer_close", "cases", "clarify"})
        self.assertFalse(result["end"])

    def test_listen_only_is_respected(self):
        result = respond("Can you stop asking questions? I just want to be heard.")
        self.assertEqual(result["action"], "listen")
        self.assertFalse(result["reply"].endswith("?"))

    def test_criticism_gets_a_repair(self):
        result = respond("You're not understanding anything. These are scripted responses.")
        self.assertEqual(result["action"], "repair")

    def test_sarcasm_is_clarified(self):
        result = respond("My life is going wonderfully. Another rejection. What a great year!")
        self.assertEqual(result["action"], "clarify")

    def test_topic_change_is_respected(self):
        first = respond("Work has been heavy.")
        result = respond(
            "Anyway, forget that. Let's talk about something else.",
            history=[{"role": "assistant", "content": first["reply"]}],
            conversation=first["conversation"],
            turn=1,
        )
        self.assertEqual(result["action"], "choice")
        self.assertEqual(result["conversation"]["active_topic"], "")

    def test_incomplete_transcription_does_not_invent_content(self):
        result = respond("I went to")
        self.assertEqual(result["action"], "clarify")
        self.assertIn("missed", result["reply"].lower())

    def test_hinglish_is_not_answered_as_pure_english(self):
        result = respond(
            "Yaar, pata nahi. Everything feels overwhelming. Main tired ho gaya hoon.",
            language="hinglish",
        )
        self.assertTrue(
            result["reply"].startswith(("Yaar,", "Samajh", "Theek")),
            result["reply"],
        )


class RealWorldContinuityTests(unittest.TestCase):
    def test_work_stays_active_when_friends_are_mentioned(self):
        first = respond("I feel stuck at work while everyone moves ahead.")
        result = respond(
            "My friends are getting promoted and moving abroad.",
            history=[{"role": "assistant", "content": first["reply"]}],
            conversation=first["conversation"],
            turn=1,
        )
        self.assertEqual(result["conversation"]["active_topic"], "work")

    def test_money_stays_active_when_job_is_mentioned(self):
        first = respond("I earn well and save money, but still feel insecure.")
        result = respond(
            "I worry about losing my job.",
            history=[{"role": "assistant", "content": first["reply"]}],
            conversation=first["conversation"],
            turn=1,
        )
        self.assertEqual(result["conversation"]["active_topic"], "money")

    def test_explicit_switch_reaches_the_new_topic(self):
        first = respond("Work has been heavy.")
        result = respond(
            "Actually, I want to talk about my father. He is unwell.",
            history=[{"role": "assistant", "content": first["reply"]}],
            conversation=first["conversation"],
            turn=1,
        )
        self.assertEqual(result["conversation"]["active_topic"], "family")
        self.assertIn("work", result["conversation"]["pending_topics"])


if __name__ == "__main__":
    unittest.main()
