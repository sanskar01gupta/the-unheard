# THE UNHEARD - Pitch Deck Content

## Slide 1 - Cover
THE UNHEARD
A private, voice-first listening companion.
"Some things are easier to say when nobody is judging."
Wispr Flow x Scaler - Build for Bharat, Round 2
Prototype by sanskar01gupta

## Slide 2 - Problem
Who has the problem
Indian men in their 25s to 40s carry work pressure, family strain and distance from the people closest to them. Many have no place to say the real thing out loud.

What happens today
- They type it into a notes app and delete it.
- They scroll instead of speaking.
- They reach for advice before they have been heard.
- Existing tools ask them to track, score or optimise themselves.

The gap
Listening is missing. Not coaching, not diagnosis, not a dashboard. Just a calm place to speak and be heard.

## Slide 3 - Solution
THE UNHEARD is a listening companion, not an AI chatbot and not therapy.

Philosophy
"We don't tell you what to think. We help you think by listening."

Core flow
1. Welcome - no account, no signup.
2. Onboarding - name, occupation, what is on your mind, language. Four questions, all skippable.
3. Just Listen - speak in English, Hindi or Hinglish. Live transcript, short empathetic reply spoken back, gentle silence.
4. Reflection - three honest journal lines at the end of the session.
5. Keep or let go - reflections and thoughts stay in the browser.

The product has one primary action: the microphone. Everything else is quiet and optional.

## Slide 4 - Who it is for and how many
Primary user
Indian men, 25-45, smartphone-first, in metro and tier-1 cities. Working professionals, business owners, students and people between jobs. Comfortable in English or Hinglish.

Beachhead
Roughly 50-60 million men in this age band and city profile. We start here because the need is daily and the language fit is strong.

Expansion
Hundreds of millions of smartphone-using men in India. Hindi and regional language support widens this substantially.

Why now
Voice input is cheap and familiar. Hinglish is normal online. Conversations about men's emotional health are becoming less stigmatised.

We are not chasing everyone. We are starting with one group whose need is quiet, repeated and unmet.

## Slide 5 - What was built
Six working screens, mobile-first at 375-430 px:
- Welcome: emotional opening, purpose understood in five seconds.
- Onboarding: one question at a time, selectable chips, voice input for the name, skip option.
- Home: one dominant microphone action. Personal notes and history sit as tertiary links at the bottom.
- Just Listen: large audio-reactive waveform, live transcript, replay and stop controls, silence hint, error state with text fallback and retry.
- Reflection: a journal-style note with three options: save, add to thoughts, or finish without saving.
- Thoughts, History and Profile: saved notes, kept conversations, language, privacy, data deletion and app installation.

Infrastructure: FastAPI, vanilla JavaScript, localStorage, PWA manifest, icons and offline shell. Docker Compose starts the whole thing on port 8000.

## Slide 6 - Dependencies and fallback
Nothing here requires a secret key to start.

| Dependency | Used for | If it fails or gets costly |
| --- | --- | --- |
| Browser Web Speech API | Speech to text, keyless | Text input appears automatically |
| Browser SpeechSynthesis | Speaking replies | Mute, replay and stop controls |
| DeepSeek API (optional) | Warmer replies and reflections | 4 second timeout, silent fallback to the built-in rule engine |
| Rule engine in backend/engine.py | Topic detection, reflections, crisis handling | Runs offline, no network call, no cost |
| localStorage | Thoughts and kept reflections | Session still works for that visit |
| Docker / uvicorn | Hosting | python -m uvicorn backend.main:app works directly |

Judge mode starts with no .env and no keys. /api/health reports llm: false. Every reply still works and is marked mode: rules.

## Slide 7 - Trust and safety
- No account, no analytics, no server-side conversation storage.
- The microphone is active only while the conversation screen is open.
- Reflections and thoughts live only in the device browser.
- The app never claims to be therapy or a professional service.
- If a message suggests self-harm or immediate danger, the normal flow stops and the reply points to Tele-MANAS 14416, KIRAN 1800-599-0019, and 112.
- Works with Wispr Flow dictation into any text field, while in-app voice stays keyless.

## Slide 8 - Launch plan and submission
Launch plan
- First 30 days: 50 one-to-one conversations with men in the target group; campus and workplace wellness pilots; target 1,000 installs.
- Months 1-3: WhatsApp share cards, PWA install flow, Hindi and Hinglish refinements; target 10,000 installs.
- Months 3-6: employer wellness licensing and regional language expansion; target 100,000 installs.
- Metrics that matter: conversations started, seven-day return rate, reflections kept, and whether people say they felt heard.

What is submitted
- Public GitHub repo with Docker Compose, one-command start on port 8000.
- 3 minute demo video on YouTube.
- This text-based pitch deck PDF.
- Optional live link if hosting is ready.

The full version will add multi-language models, spaced repetition of saved thoughts and a proper onboarding journey with consent and crisis escalation.
