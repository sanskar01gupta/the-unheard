# The Unheard — Final QA report

Tested against the supplied hackathon QA suite on the actual conversation engine
and API. No mock application was used.

## Result summary

| Area | Executed | Passed | Failed after fixes |
| --- | ---: | ---: | ---: |
| Core emotional conversations (TC-01–08) | 8 | 8 | 0 |
| Five Whys-inspired cases (WHY-01–05) | 5 | 5 | 0 |
| Edge cases (EC-01–14) | 14 | 14 | 0 |
| Automated Python tests | 92 | 92 | 0 |
| Automated JavaScript tests | 11 | 11 | 0 |

## Defects found and resolved

1. **Active topic was lost when a later message mentioned other subjects.**
   - Example: work conversation → “friends are getting promoted” → the app reset
     into topic selection and then repeated a generic clarification.
   - Fixed: keep the active subject, park new subjects, and switch only when the
     person explicitly asks to change direction.

2. **Money conversations jumped to work on a single incidental word.**
   - Example: “I worry about losing my job” while the money thread was active.
   - Fixed: continuity wins unless there is an explicit switch cue.

3. **Guilt and life-direction statements fell into a generic clarification loop.**
   - Fixed: added dedicated `guilt` and `meaning` topics with reflections,
     opening questions, moment questions and root-cause angles.

4. **Burnout and loneliness lost the emotional centre to incidental topics.**
   - Example: “tired… work… home” became an inventory instead of staying with
     exhaustion; “friends… lonely” started with friendship.
   - Fixed: named feelings boost their matching topic, and a clearly dominant
     topic opens directly while other subjects are parked.

5. **Crisis phrase “no reason to keep living” was not matched.**
   - Fixed: added the phrase to the crisis patterns.

6. **Crisis response did not ask directly about immediate safety.**
   - Fixed: the safety reply now asks whether the person is thinking about ending
     their life and whether they are safe right now, then gives Tele-MANAS 14416,
     KIRAN 1800-599-0019, 112 and trusted-person guidance.

7. **“Talking about this is making me feel worse” did not stop probing.**
   - Fixed: added escalation patterns and kept the pause/change/stop offer.

8. **“I just wanted someone to listen” was treated as a normal turn.**
   - Fixed: listen-only requests now switch out of questioning.

9. **Criticism such as “you’re just giving scripted responses” had no repair path.**
   - Fixed: acknowledges the mismatch briefly and asks what would help.

10. **Sarcasm was missed.**
    - Fixed: recognises obvious sarcastic phrasing and checks the emotion gently.

11. **“Forget that, talk about something else” did not clear the old topic.**
    - Fixed: explicit topic changes clear the active thread and invite a new one.

12. **Contradictory statements were silently continued.**
    - Fixed: names the shift on the same subject and asks what changed.

13. **Incomplete transcription invented meaning or continued the old thread.**
    - Fixed: asks the person to repeat the last part.

14. **State A rejected Guilty, Exhausted and Empty; clarity/overwhelm were missing.**
    - Fixed: all three emotions are accepted, and optional clarity/overwhelm
      metrics are stored and compared descriptively. They never override the
      primary emotion/intensity transition.

15. **“Everything is fine” could be misread as overwhelm.**
    - Fixed: removed the false-positive “everything” emotion pattern.

16. **Hinglish received an all-English reply.**
    - Fixed: Hinglish conversations now receive a natural Hinglish connector,
      with the rest of the response staying short and voice-friendly.

17. **One self-worth reflection contained “you should”.**
    - Fixed: rephrased so it does not sound like advice.

## Important limitations

- State A / State B capture and the before/after comparison are implemented in the
  backend and API, but the current UI does not yet render those controls. The QA
  harness exercises them through `/api/emotion/start`, `/api/emotion/end` and
  `/api/reflect`.
- The normal conversation uses a progressive depth ladder. The explicit
  root-cause drill uses seven why-style questions; the suite’s “Five Whys”
  principle is met through progressive exploration, not a rigid five-question
  script.
- Hinglish is handled as natural code-mixing, not full Hindi generation.
- Abrupt app exit leaves no server-side State B or reflection, by design.

## Outcome classification

The transition rules remain conservative:

- `Improved` only with a lower intensity or a positive felt change at the same
  or lower intensity.
- `Maintained` when the intensity is approximately unchanged without a claim of
  improvement.
- `Worsened` when the final intensity is higher.
- `Uncertain` when the evidence is missing or contradictory.

Feeling understood does not automatically mean reduced sadness. Increased
clarity does not automatically mean the primary emotion improved.
