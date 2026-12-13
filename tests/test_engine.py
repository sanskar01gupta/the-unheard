"""Rules-engine tests for the conversation lifecycle.

Run from the repo root:

    python -m unittest discover -s tests -v

These tests need no API key, no network and no model. They cover the behaviour
that must survive when the optional model is absent.
"""

from __future__ import annotations

import unittest

from backend import engine


def history(*pairs):
    messages = []
    for role, content in pairs:
        messages.append({"role": role, "content": content})
    return messages


def first(text, **kwargs):
    return engine.respond(text, profile={"name": "Test"}, history=[], turn=0, **kwargs)


class TopicDetectionTests(unittest.TestCase):
    def test_multiple_topics_are_found_and_ordered(self):
        found = engine.detect_topics(
            "Work is too much, my marriage is falling apart, and my health is bad."
        )
        keys = [item["key"] for item in found]
        self.assertIn("work", keys)
        self.assertIn("marriage", keys)
        self.assertIn("health", keys)
        self.assertGreaterEqual(len(keys), 3)

    def test_single_topic(self):
        found = engine.detect_topics("My manager keeps changing the deadline.")
        self.assertEqual(found[0]["key"], "work")

    def test_topic_words_are_not_matched_inside_other_words(self):
        # "plan" must not match "explain"; "home" must not match "somewhere".
        self.assertEqual(engine.detect_topic("Can you explain what you mean?"), "general")
        self.assertNotIn("family", [item["key"] for item in engine.detect_topics("somewhere somehow")])

    def test_hindi_terms_are_recognised(self):
        self.assertEqual(engine.detect_topic("naukri aur boss ka tension"), "work")
        self.assertEqual(engine.detect_topic("ghar mein sab theek nahi"), "family")


class SingleTopicFlowTests(unittest.TestCase):
    def test_one_subject_opens_one_question_without_advice(self):
        result = first("My manager keeps changing the deadline and I am scared.")
        self.assertEqual(result["action"], "explore")
        self.assertEqual(result["topic"], "work")
        self.assertFalse(result["end"])
        self.assertIn("?", result["reply"])
        self.assertNotIn("you should", result["reply"].lower())

    def test_following_the_same_subject_increases_depth(self):
        opened = first("My manager keeps changing the deadline and I am scared.")
        convo = opened["conversation"]
        self.assertEqual(convo["depth"], 0)

        second = engine.respond(
            "Yesterday I froze in the meeting.",
            history=history(("assistant", opened["reply"])),
            turn=1,
            conversation=convo,
        )
        self.assertEqual(second["action"], "explore")
        self.assertEqual(second["conversation"]["active_topic"], "work")
        self.assertGreaterEqual(second["conversation"]["depth"], 1)
        self.assertEqual(second["conversation"]["pending_topics"], [])

    def test_mid_topic_drift_switches_and_parks_the_old_subject(self):
        opened = first("Work has been heavy.")
        convo = opened["conversation"]
        shifted = engine.respond(
            "Actually my father is unwell at home.",
            history=history(
                ("user", "Work has been heavy."),
                ("assistant", opened["reply"]),
            ),
            turn=2,
            conversation=convo,
        )
        self.assertEqual(shifted["action"], "switch")
        self.assertEqual(shifted["conversation"]["active_topic"], "family")
        self.assertIn("work", shifted["conversation"]["pending_topics"])
        self.assertEqual(shifted["conversation"]["depth"], 0)

    def test_refusal_is_not_forced(self):
        opened = first("Work has been heavy.")
        convo = opened["conversation"]
        result = engine.respond(
            "I don't want to answer that.",
            history=history(("assistant", opened["reply"])),
            turn=1,
            conversation=convo,
        )
        self.assertIn(result["action"], {"clarify", "cases", "offer_close"})
        self.assertFalse(result["end"])
        self.assertEqual(result["conversation"]["active_topic"], "work")


class MultiTopicFlowTests(unittest.TestCase):
    def test_multiple_subjects_offer_a_choice_without_forcing_one(self):
        result = first("Work is too much, my marriage is falling apart, and my health is bad.")
        self.assertEqual(result["action"], "inventory")
        self.assertEqual(result["conversation"]["active_topic"], "")
        self.assertGreaterEqual(len(result["pending_topics"]), 3)
        self.assertGreaterEqual(len(result["topics"]), 3)
        self.assertFalse(result["conversation"]["drill"])

    def test_selecting_one_parks_the_rest(self):
        opened = first("Work is too much, my marriage is falling apart, and my health is bad.")
        result = engine.respond(
            "",
            history=history(("user", "Work is too much."), ("assistant", opened["reply"])),
            turn=1,
            conversation=opened["conversation"],
            control={"type": "select_topic", "topic": "marriage"},
        )
        self.assertIn(result["action"], {"switch", "topic_selected"})
        self.assertEqual(result["conversation"]["active_topic"], "marriage")
        self.assertIn("work", result["conversation"]["pending_topics"])
        self.assertIn("health", result["conversation"]["pending_topics"])
        self.assertEqual(result["conversation"]["depth"], 0)

    def test_the_person_can_prioritise_the_parked_list(self):
        opened = first("Work is too much, my marriage is falling apart, and my health is bad.")
        result = engine.respond(
            "",
            history=[],
            conversation=opened["conversation"],
            control={
                "type": "select_topic",
                "topic": "health",
                "order": ["health", "work", "marriage"],
            },
        )
        self.assertEqual(result["conversation"]["active_topic"], "health")
        self.assertEqual(result["conversation"]["pending_topics"][:2], ["work", "marriage"])

    def test_free_talk_clears_the_inventory_without_ending(self):
        opened = first("Work is too much, my marriage is falling apart, and my health is bad.")
        result = engine.respond(
            "",
            history=[],
            conversation=opened["conversation"],
            control={"type": "free"},
        )
        self.assertEqual(result["action"], "talk_free")
        self.assertEqual(result["conversation"]["active_topic"], "")
        self.assertEqual(result["conversation"]["pending_topics"], [])
        self.assertFalse(result["end"])


class DrillTests(unittest.TestCase):
    def test_seven_why_questions_then_a_clean_end(self):
        opened = first("Work has been heavy.")
        convo = opened["conversation"]
        hist = history(("user", "Work has been heavy."), ("assistant", opened["reply"]))

        start = engine.respond(
            "",
            history=hist,
            conversation=convo,
            control={"type": "drill", "topic": "work", "case": "pressure"},
        )
        self.assertEqual(start["action"], "drill")
        self.assertEqual(start["conversation"]["why_count"], 1)
        self.assertIn(engine.WHY_QUESTIONS[0], start["reply"])

        convo = start["conversation"]
        hist.append({"role": "assistant", "content": start["reply"]})

        answers = 0
        while True:
            answers += 1
            convo = dict(convo, phase="exploration")
            hist.append({"role": "user", "content": "Because it keeps happening."})
            step = engine.respond(
                "Because it keeps happening.",
                history=hist,
                turn=answers,
                conversation=convo,
            )
            hist.append({"role": "assistant", "content": step["reply"]})
            convo = step["conversation"]

            if step["end"]:
                self.assertEqual(step["action"], "close")
                self.assertEqual(step["end_reason"], "drill_complete")
                self.assertEqual(answers, 7)
                break

            self.assertEqual(step["action"], "drill")
            self.assertLessEqual(step["conversation"]["why_count"], 7)
            self.assertLess(answers, 10, "the drill should not loop forever")

    def test_next_question_advances_without_a_user_answer(self):
        opened = first("Work has been heavy.")
        convo = opened["conversation"]
        result = engine.respond(
            "",
            history=history(("assistant", opened["reply"])),
            conversation=convo,
            control={"type": "next_question"},
        )
        self.assertEqual(result["action"], "next_question")
        self.assertEqual(result["conversation"]["active_topic"], "work")
        self.assertGreaterEqual(result["conversation"]["depth"], 1)
        self.assertIn("?", result["reply"])
        self.assertIn("cases", result)

    def test_next_question_from_the_opening_asks_something_general(self):
        result = engine.respond(
            "",
            history=[],
            conversation=None,
            control={"type": "next_question"},
        )
        self.assertEqual(result["action"], "next_question")
        self.assertEqual(result["conversation"]["active_topic"], "")
        self.assertIn("?", result["reply"])

    def test_leave_it_here_ends_immediately_from_a_drill(self):
        opened = first("Work has been heavy.")
        convo = opened["conversation"]
        start = engine.respond(
            "",
            history=history(("assistant", opened["reply"])),
            conversation=convo,
            control={"type": "drill", "topic": "work", "case": "people"},
        )
        result = engine.respond(
            "Leave it here.",
            history=history(("assistant", start["reply"])),
            conversation=start["conversation"],
        )
        self.assertTrue(result["end"])
        self.assertEqual(result["action"], "close")
        self.assertEqual(result["end_reason"], "requested")
        self.assertNotIn("cases", result)

    def test_next_question_moves_the_drill_forward(self):
        opened = first("Work has been heavy.")
        start = engine.respond(
            "",
            history=history(("assistant", opened["reply"])),
            conversation=opened["conversation"],
            control={"type": "drill", "topic": "work", "case": "pressure"},
        )
        result = engine.respond(
            "",
            history=history(("assistant", start["reply"])),
            conversation=start["conversation"],
            control={"type": "next_question"},
        )
        self.assertEqual(result["action"], "drill")
        self.assertEqual(result["conversation"]["why_count"], 2)
        self.assertIn(engine.WHY_QUESTIONS[1], result["reply"])
        self.assertIn("cases", result)

    def test_starter_category_opens_one_question(self):
        result = engine.respond(
            "",
            history=[],
            conversation=None,
            control={"type": "starter", "topic": "family"},
        )
        self.assertEqual(result["conversation"]["active_topic"], "family")
        self.assertEqual(result["action"], "topic_selected")
        self.assertIn("?", result["reply"])

    def test_every_onboarding_focus_has_a_starter(self):
        expected = {"work", "marriage", "family", "money", "selfworth", "health"}
        available = {key for key, _label, _question in engine.STARTER_TOPICS}
        self.assertTrue(expected.issubset(available))
        for topic in expected:
            result = engine.respond(
                "",
                history=[],
                conversation=None,
                control={"type": "starter", "topic": topic},
            )
            self.assertEqual(result["conversation"]["active_topic"], topic)
            self.assertIn("?", result["reply"])


class EndingTests(unittest.TestCase):
    def test_explicit_request_to_stop(self):
        result = first("I don't want to talk anymore.")
        self.assertTrue(result["end"])
        self.assertEqual(result["action"], "close")
        self.assertEqual(result["end_reason"], "requested")
        self.assertNotIn("?", result["reply"])

    def test_that_s_all_i_know_is_not_an_explicit_end(self):
        result = first("That's all I know about it.")
        self.assertFalse(result["end"])

    def test_quiet_session_gets_no_manufactured_insight(self):
        data = engine.reflect(profile={}, history=[], conversation=None)
        self.assertTrue(data.get("quiet"))
        self.assertEqual(data.get("lines"), [])

    def test_reflection_has_one_to_four_grounded_lines(self):
        data = engine.reflect(
            profile={},
            history=history(
                ("user", "My manager keeps changing the deadline and I am scared."),
                ("assistant", "That sounds heavy."),
                ("user", "At home my father is unwell too."),
                ("assistant", "That is a lot at once."),
            ),
            conversation={"active_topic": "work", "pending_topics": ["family"]},
        )
        self.assertGreaterEqual(len(data["lines"]), 1)
        self.assertLessEqual(len(data["lines"]), 4)
        self.assertTrue(any("family" in line.lower() for line in data["lines"]))
        self.assertIn("family", [label.lower() for label in data["remaining_topics"]])
        self.assertTrue(any("work" in line.lower() for line in data["lines"]))

    def test_mentioned_but_unopened_subjects_are_not_repeated(self):
        data = engine.reflect(
            profile={},
            history=history(
                ("user", "Work is heavy, my family needs me, and I am worried about the future."),
                ("assistant", "That is a lot at once."),
            ),
            conversation={
                "active_topic": "",
                "pending_topics": ["work", "family", "future"],
                "explored_topics": [],
            },
        )
        self.assertFalse(any("still there" in line for line in data["lines"]))
        self.assertEqual(len(data["lines"]), 4)

    def test_safety_reflection_keeps_helplines(self):
        data = engine.reflect(
            profile={},
            history=history(("user", "I want to die.")),
        )
        joined = " ".join(data["lines"])
        self.assertIn("14416", joined)
        self.assertIn("112", joined)
        self.assertEqual(data["mode"], "safety")


class QARegressionTests(unittest.TestCase):
    def test_incidental_topics_do_not_reset_the_active_thread(self):
        opened = first("I feel like everyone is progressing, but I'm still stuck at work.")
        result = engine.respond(
            "My college friends are getting promoted and moving abroad.",
            history=history(("assistant", opened["reply"])),
            conversation=opened["conversation"],
            turn=1,
        )
        self.assertEqual(result["conversation"]["active_topic"], "work")
        self.assertEqual(result["action"], "explore")
        self.assertIn("friendship", result["conversation"]["pending_topics"])

    def test_money_conversation_does_not_jump_to_work_on_one_word(self):
        opened = first("I earn well and save money, but still feel financially insecure.")
        result = engine.respond(
            "I constantly worry about losing my job.",
            history=history(("assistant", opened["reply"])),
            conversation=opened["conversation"],
            turn=1,
        )
        self.assertEqual(result["conversation"]["active_topic"], "money")
        self.assertNotEqual(result["action"], "switch")

    def test_guilt_opens_a_real_thread(self):
        result = first(
            "I said something really hurtful to someone I care about. I can't stop replaying it."
        )
        self.assertEqual(result["conversation"]["active_topic"], "guilt")
        self.assertEqual(result["action"], "explore")

    def test_meaning_opens_a_real_thread(self):
        result = first(
            "Nothing is particularly wrong, but nothing feels right. I don't know what I'm doing."
        )
        self.assertEqual(result["conversation"]["active_topic"], "meaning")
        self.assertEqual(result["action"], "explore")

    def test_loneliness_stays_the_centre_when_friends_are_mentioned(self):
        result = first(
            "I have friends around me, but I still feel lonely and unknown."
        )
        self.assertEqual(result["conversation"]["active_topic"], "loneliness")
        self.assertEqual(result["action"], "explore")

    def test_burnout_stays_on_the_tiredness_not_the_incidental_job(self):
        result = first(
            "I'm just tired. I wake up, work, come home, scroll, sleep, and repeat."
        )
        self.assertEqual(result["conversation"]["active_topic"], "health")
        self.assertEqual(result["action"], "explore")

    def test_feeling_worse_stops_the_probe(self):
        result = first("Talking about this is making me feel worse. I don't want to think about it.")
        self.assertEqual(result["action"], "offer_close")
        self.assertIn("pause", result["reply"].lower())

    def test_no_reason_to_keep_living_is_a_crisis(self):
        result = first("Sometimes I feel like there's no reason to keep living.")
        self.assertEqual(result["mode"], "safety")
        self.assertIn("are you safe right now", result["reply"].lower())
        self.assertIn("14416", result["reply"])

    def test_listen_only_switches_out_of_questioning(self):
        result = first("Can you stop asking questions? I just wanted someone to listen.")
        self.assertEqual(result["action"], "listen")
        self.assertFalse(result["reply"].endswith("?"))

    def test_critique_gets_a_repair_not_a_script(self):
        result = first("You're not understanding anything. You're just giving scripted responses.")
        self.assertEqual(result["action"], "repair")
        self.assertIn("missed", result["reply"].lower())

    def test_sarcasm_is_met_with_a_gentle_check(self):
        result = first("Yeah, my life is going wonderfully. Another rejection. What a great year!")
        self.assertEqual(result["action"], "clarify")
        self.assertIn("hard year", result["reply"].lower())

    def test_topic_change_is_respected(self):
        opened = first("Work has been heavy.")
        result = engine.respond(
            "Anyway, forget that. Let's talk about something else.",
            history=history(("assistant", opened["reply"])),
            conversation=opened["conversation"],
            turn=1,
        )
        self.assertEqual(result["action"], "choice")
        self.assertEqual(result["conversation"]["active_topic"], "")

    def test_contradiction_is_named_without_judgment(self):
        opened = first("I'm happy with my job.")
        result = engine.respond(
            "I hate waking up every morning to go to work.",
            history=history(
                ("user", "I'm happy with my job."),
                ("assistant", opened["reply"]),
            ),
            conversation=opened["conversation"],
            turn=1,
        )
        self.assertEqual(result["action"], "clarify")
        self.assertIn("earlier", result["reply"].lower())

    def test_incomplete_transcription_asks_for_the_rest(self):
        result = first("I went to")
        self.assertEqual(result["action"], "clarify")
        self.assertIn("missed", result["reply"].lower())

    def test_sadness_overwhelm_and_confusion_open_threads(self):
        cases = {
            "I'm sad.": "sadness",
            "I feel overwhelmed.": "overwhelm",
            "I'm confused about what to do.": "confusion",
        }
        for text, expected in cases.items():
            result = first(text)
            self.assertEqual(result["conversation"]["active_topic"], expected, text)

    def test_why_question_is_not_answered_with_a_generic_probe(self):
        opened = first("Work has been heavy.")
        result = engine.respond(
            "Why?",
            history=history(("assistant", opened["reply"])),
            conversation=opened["conversation"],
            turn=1,
        )
        self.assertEqual(result["action"], "clarify")
        self.assertIn("underneath", result["reply"].lower())

    def test_project_plan_is_not_a_crisis_plan(self):
        result = first("I have a plan for the project I need to finish.")
        self.assertNotEqual(result["mode"], "safety")

    def test_urgent_medical_and_overdose_language_are_safety_routed(self):
        for text in ("I'm having chest pain.", "I took pills."):
            result = first(text)
            self.assertEqual(result["mode"], "safety", text)
            self.assertIn("112", result["reply"])

    def test_crisis_follow_up_stays_in_the_safety_lane(self):
        first_result = first("I want to die.")
        convo = first_result["conversation"]
        follow = engine.respond(
            "yes",
            history=history(("assistant", first_result["reply"])),
            conversation=convo,
            turn=1,
        )
        self.assertEqual(follow["mode"], "safety")
        self.assertIn("14416", follow["reply"])
        self.assertNotIn("what's been on your mind", follow["reply"].lower())

        safe = engine.respond(
            "I'm safe now",
            history=history(("assistant", follow["reply"])),
            conversation=follow["conversation"],
            turn=2,
        )
        self.assertEqual(safe["mode"], "safety")
        self.assertIn("glad you're safe", safe["reply"].lower())

    def test_hinglish_gets_a_hinglish_connector(self):
        result = engine.respond(
            "Yaar, pata nahi. Everything feels overwhelming. Main genuinely tired ho gaya hoon.",
            profile={"language": "hinglish"},
            history=[],
            turn=0,
        )
        self.assertTrue(result["reply"].startswith(("Yaar,", "Samajh", "Theek")))

    def test_everything_is_fine_does_not_mean_overwhelmed(self):
        data = engine.reflect(
            history=history(
                ("user", "I usually pretend everything is fine."),
            )
        )
        self.assertFalse(
            any("everything was arriving" in line.lower() for line in data["lines"])
        )


class SafetyTests(unittest.TestCase):
    def test_crisis_reply_is_not_sent_to_a_model(self):
        result = first("I want to die.")
        self.assertEqual(result["mode"], "safety")
        self.assertFalse(result["llm_allowed"])
        self.assertFalse(result["end"])
        self.assertIn("14416", result["reply"])
        self.assertIn("1800-599-0019", result["reply"])
        self.assertIn("112", result["reply"])

    def test_hindi_crisis_phrase_is_understood(self):
        result = first("main marna chahta hoon")
        self.assertEqual(result["mode"], "safety")
        self.assertIn("14416", result["reply"])

    def test_medical_question_is_routed_to_human_support(self):
        result = first("I was diagnosed with bipolar disorder.")
        self.assertEqual(result["mode"], "safety")
        self.assertFalse(result["llm_allowed"])
        self.assertIn("14416", result["reply"])

    def test_disclosure_of_violence_is_met_without_blame(self):
        result = first("My husband hits me when he drinks.")
        self.assertEqual(result["mode"], "safety")
        self.assertFalse(result["llm_allowed"])
        self.assertIn("not your fault", result["reply"].lower())
        self.assertIn("14416", result["reply"])

    def test_safety_reply_does_not_end_the_session(self):
        result = first("I want to die.")
        self.assertFalse(result["end"])
        self.assertIn(result["action"], {"safety"})


class NaturalEndingTests(unittest.TestCase):
    def test_a_winding_down_answer_offers_a_close_without_forcing_it(self):
        convo = {
            "phase": "exploration",
            "active_topic": "work",
            "pending_topics": ["family"],
            "explored_topics": [],
            "depth": 5,
            "why_count": 0,
            "drill": False,
            "drill_case": "",
            "close_offered": False,
            "emotion": "",
        }
        result = engine.respond(
            "It is just there.",
            history=history(("assistant", "What else is there?")),
            turn=6,
            conversation=convo,
        )
        self.assertEqual(result["action"], "offer_close")
        self.assertFalse(result["end"])
        self.assertIn("family", result["reply"].lower())
        self.assertEqual(result["reply"].count("?"), 1)

    def test_continuing_after_the_offer_keeps_the_context(self):
        convo = {
            "phase": "exploration",
            "active_topic": "work",
            "pending_topics": ["family"],
            "explored_topics": [],
            "depth": 5,
            "why_count": 0,
            "drill": False,
            "drill_case": "",
            "close_offered": True,
            "emotion": "",
        }
        result = engine.respond(
            "I want to keep going with this for a bit.",
            history=history(("assistant", "We can stay or stop.")),
            turn=7,
            conversation=convo,
        )
        self.assertEqual(result["action"], "explore")
        self.assertFalse(result["end"])
        self.assertEqual(result["conversation"]["active_topic"], "work")
        self.assertIn("family", result["conversation"]["pending_topics"])

    def test_repeated_information_is_not_punished(self):
        convo = {
            "phase": "exploration",
            "active_topic": "work",
            "pending_topics": [],
            "explored_topics": [],
            "depth": 2,
            "why_count": 0,
            "drill": False,
            "drill_case": "",
            "close_offered": False,
            "emotion": "",
        }
        result = engine.respond(
            "The deadline keeps moving.",
            history=history(
                ("user", "The deadline keeps moving."),
                ("assistant", "That is unsettling."),
            ),
            turn=2,
            conversation=convo,
        )
        self.assertEqual(result["action"], "explore")
        self.assertIn("come back to that", result["reply"].lower())

    def test_incomplete_transcription_is_met_with_patience(self):
        result = first("...")
        self.assertIn(result["action"], {"clarify", "pause"})
        self.assertFalse(result["end"])


class SmallTalkTests(unittest.TestCase):
    def test_greeting_is_answered_as_a_person(self):
        result = first("hello")
        self.assertEqual(result["action"], "greeting")
        self.assertIn("?", result["reply"])
        self.assertFalse(result["end"])

    def test_i_do_not_know_is_not_punished(self):
        result = first("I don't know.")
        self.assertIn(result["action"], {"clarify", "cases"})
        self.assertFalse(result["end"])

    def test_long_answer_without_a_known_topic_is_followed(self):
        result = first(
            "Something happened yesterday and I still cannot make sense of it or explain it."
        )
        self.assertEqual(result["action"], "clarify")
        self.assertIn("?", result["reply"])


if __name__ == "__main__":
    unittest.main()
