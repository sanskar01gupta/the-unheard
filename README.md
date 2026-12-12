# The Unheard

**A private, voice-first listening companion.**

The Unheard is building a private, voice-first space for men who find it difficult
to talk openly — helping them express and understand their thoughts through
empathetic listening, not unsolicited advice.

It is **not** a therapist, a chatbot, or a problem-solver. It listens, reflects back
what it heard, and helps the person articulate what they have not been able to say.

---

## The core flow

1. **Welcome** — sets the tone. No login, no signup.
2. **Onboarding** — 60 seconds. Name, occupation, what occupies your mind, and
   language preference. Every question is skippable.
3. **Home** — one dominant action: start a conversation. Personal notes and history
   live as tertiary links at the bottom.
4. **Conversation** — speak in English, Hindi or Hinglish. Live transcript, a short
   empathetic reply spoken back, and a gentle pause when you go quiet.
5. **Reflection** — one to four grounded observations, which you can keep or let go.

Kept reflections are stored locally in the browser. A saved reflection also keeps a
small topic context (active and parked subjects, depth and emotional tone) so it can
be continued later; the raw transcript is not saved. The transcript lives in memory
for the session and is sent with each turn to the local API so the companion can
follow the thread. The server does not store it.

### Conversation lifecycle

The lifecycle is deterministic and runs with no model:

- **One subject** opens with an acknowledgement and exactly one question.
- **Several subjects** are detected in the same message. A short, optional list lets
  the person reorder or choose one. Nothing is forced, and free speech is never
  interrupted by the list. The other subjects stay parked.
- **Silence** gets space first (`Take your time. There's no rush.`), then buttons for
  the life areas chosen during onboarding, with six broad starting points as a
  fallback. If the person selects one and stays quiet, the next question for that
  area appears with three non-leading angles. A `Next question` button moves the
  conversation forward without requiring an answer, and `Leave it here` is always
  the fourth choice and ends the session immediately.
- **A chosen angle** uses up to seven gentle `why` questions. Stopping is possible
  at every step, and a refusal or `I don't know` is never punished.
- **Endings** cover an explicit request, natural completion, silence after speaking,
  and unexplored subjects. Continuing is always allowed without restarting.
- **State** — active subject, parked subjects, depth, drill step, emotion, clarification
  need and close state — travels from the browser with every request. It is not stored
  on the server.

```
IDLE -> READY -> LISTENING -> PROCESSING -> RESPONDING -> LISTENING
                          \-> TOPIC_SELECTION -> LISTENING
                          \-> SILENCE_NUDGE -> LISTENING / TOPIC_SELECTION
                          \-> CLOSING -> REFLECTION -> COMPLETED
                          \-> ERROR (recoverable: local rules take over)
```

Every network reply is tagged with a token, so a slower earlier request cannot land on
top of a newer one. A new turn aborts the old request, and only one voice clip can play
at a time.

The optional DeepSeek upgrade can only rewrite an ordinary exploration reply. Topic
maps, drills, endings, safety replies and reflections are owned by the rules, so a
model can never override the structural flow or the helplines.

---

For a short, repeatable VC walkthrough, see [DEMO.md](DEMO.md).

## Run it

### With Docker (the submission path)

```bash
docker compose up --build
```

Open **http://localhost:8000**

No API keys, no `.env`, no setup. The app starts fully keyless by design.

### Without Docker

```bash
python -m venv .venv
.venv\Scripts\activate        # Windows
# source .venv/bin/activate   # macOS / Linux
pip install -r requirements.txt
uvicorn backend.main:app --host 0.0.0.0 --port 8000
```

### On Vercel (optional live link)

`pyproject.toml` points Vercel's native FastAPI preset at `backend.main:app`.
The Docker path is unchanged. No environment variables are needed.

```bash
npm i -g vercel
vercel login
vercel --prod --scope masa15
```

Vercel gives the app HTTPS, which the browser Web Speech API requires. Keep the
DeepSeek variables unset unless you deliberately want the optional upgrade. Add
`DEEPGRAM_API_KEY` in the project settings if you want the warm, more human Aura-2
voice for English; Edge Indian-English voices and browser speech work without it.

---

## Environment variables

**None are required.** The app is fully functional with zero configuration.

| Variable | Default | Purpose |
| --- | --- | --- |
| `LLM_PROVIDER` | `none` | Set to `deepseek` to enable the optional LLM upgrade |
| `DEEPSEEK_API_KEY` | empty | Only read when `LLM_PROVIDER=deepseek` |
| `DEEPSEEK_MODEL` | `deepseek-chat` | Model name for the optional provider |
| `TTS_PROVIDER` | `auto` | `auto`, `edge`, `deepgram` or `none` (browser speech only) |
| `DEEPGRAM_API_KEY` | empty | Prefers the warmer Deepgram Aura-2 English voice |
| `DEEPGRAM_TTS_MODEL` | gender default | Override the Deepgram voice model (`aura-2-orion-en` / `aura-2-vesta-en`) |
| `DEEPGRAM_TTS_SPEED` | `0.95` | Slightly slower, calmer Deepgram delivery |
| `EDGE_TTS_RATE` | `-6%` | Edge neural pacing |
| `EDGE_TTS_PITCH` | `-2Hz` | Edge neural warmth |

Set `TTS_PROVIDER=edge` to keep the Indian-English accent even when a Deepgram key
is present. Set `TTS_PROVIDER=deepgram` to require the Aura-2 voice.

Copy `.env.example` to `.env` only if you want the optional upgrades. The app starts
and works with no `.env` file present — that is a hard requirement, and it is tested.

### What happens with no key

The deterministic engine in `backend/engine.py` answers instead: multi-topic
detection (work, relationships, fatherhood, family, friendship, money, studies,
loneliness, health, anger, self-worth, the future), parked subjects, per-subject
depth, the seven-question drill, endings and a grounded reflection. The response
includes `"mode": "rules"` so the app never pretends an LLM ran when it did not.

If a DeepSeek key *is* configured, `backend/llm.py` can upgrade a normal exploration
reply with a 4-second timeout. Any failure falls back silently to the rule engine.
Safety replies, topic inventories, drills, choices and endings are never sent to the
model.

---

## Architecture

```
the-unheard/
├── backend/
│   ├── main.py      FastAPI app, static serving, /api endpoints
│   ├── engine.py    Deterministic, keyless conversation + reflection engine
│   ├── emotion.py   State A/State B validation and conservative transition rules
│   ├── tts.py       Neural voice output (Edge free, Deepgram optional)
│   └── llm.py       Optional DeepSeek provider (never required)
├── static/
│   ├── index.html   All screens in one document
│   ├── css/         Design tokens + app styles
│   ├── js/          app.js (state), voice.js (speech), api.js, store.js
│   ├── icons/       PWA icons (192 / 512)
│   └── sw.js        offline shell (never caches conversations)
├── tests/           keyless engine, API and offline-fallback tests
├── Dockerfile
├── docker-compose.yml
└── .env.example
```

| Endpoint | Purpose |
| --- | --- |
| `GET /api/health` | Status, version, whether the optional LLM and neural voice are active |
| `GET /api/emotion/options` | State A/State B prompts, emotions, intensity range and felt-change options |
| `POST /api/emotion/start` | Validates and returns State A |
| `POST /api/emotion/end` | Validates State B and returns the conservative transition |
| `POST /api/respond` | Next reply from the companion; accepts ephemeral conversation state and control actions |
| `POST /api/reflect` | One to four grounded observations, optional State A/B before-and-after data |
| `GET /api/tts` | Available neural voices for the profile label |
| `POST /api/tts` | Renders one reply as `audio/mpeg` (never stored) |

### Emotional state transition (backend contract)

The hackathon capability is implemented in the backend without changing the current
UI. The browser can collect State A and State B later and send them to these endpoints.

- State A: one of `sad`, `frustrated`, `anxious`, `lonely`, `overwhelmed`, `confused`,
  `other`, plus intensity `1-10`.
- State B: the same emotion/intensity fields plus optional `lighter`, `calmer`,
  `more_hopeful`, `understood`, `same_as_before`.
- Transition: `Improved`, `Maintained`, `Worsened` or `Uncertain`. The rules never
  call a higher final intensity improved, and `same_as_before` cannot become success.
- `/api/reflect` accepts `state_a` and `state_b` and adds `emotional_transition` and
  a grounded `before_after` object with:
  - `what_i_heard`
  - `what_might_be_underneath`
  - `what_you_understand_now`

The state is still browser-held and stateless on the server. No conversation or
emotional score is persisted.

**Voice in:** browser `SpeechRecognition`. **Voice out:** neural TTS from the server.
Edge's `en-IN` and `hi-IN` voices are the free, keyless default, led by the warmer
`en-IN-NeerjaExpressiveNeural` for female. When `DEEPGRAM_API_KEY` is set, English
uses the more human Aura-2 voices (`aura-2-orion-en` / `aura-2-vesta-en`); Hindi always
stays on Edge. The first neural provider that works is locked per language for the
session, and Deepgram reuses one pooled connection, so a slow moment cannot silently
change the voice on the next sentence. If both providers fail, the app falls back to
the browser's own `SpeechSynthesis`, so a reply is never silently lost. A text input
fallback appears automatically when speech recognition is unavailable or the
microphone is blocked.

**Storage:** the transcript lives in browser memory for the session. Saved reflections
(and notes, history, a compact continuation context and an optional PIN) live in
`localStorage` on the device. There is no database and no server-side conversation
history. The server receives the current request, builds a reply and returns it; it
keeps no copy. When neural voice is used, the reply text is sent to Edge or Deepgram
only to render that one clip. No raw audio is recorded or stored by the app. The
browser's own speech recognition may send audio to its speech service — that part
belongs to the browser, not to The Unheard.

**Tests:** the lifecycle, safety and API contracts run without a key or network:

```bash
python -m unittest discover -s tests -v
node --experimental-default-type=module tests/test_fallback.mjs
```

---

## Known limits (honest list)

- Speech recognition needs **Chrome or Edge on desktop, or Chrome on Android**.
  Firefox does not support it. iOS works in Safari only.
- It requires `localhost` or HTTPS. It will not work over a plain LAN IP.
- Transcription is best-effort for Hinglish code-switching.
- Reflections are stored per browser, not synced across devices.
- The rule engine is deterministic by design — it reflects, it does not reason.

---

## Privacy and safety

- No account, no analytics, no server-side storage of conversations.
- The transcript is kept in memory during the session. Only reflections the person
  chooses to keep are written to this browser's `localStorage`; they can be deleted
  from the profile screen at any time.
- The microphone is only active while the conversation screen is open. The app does
  not record or retain raw audio. Browser speech recognition may send audio to the
  browser vendor's speech service, which the app does not control.
- The app never claims to be therapy or a professional service, and it does not
  diagnose or give medical advice.
- If a message suggests self-harm or immediate danger, the reply stops the normal flow
  and points to **Tele-MANAS 14416**, **KIRAN 1800-599-0019**, and **112** for
  immediate danger. Disclosures of violence or abuse get a non-blaming reply and the
  same helplines, without asking for details.

---

## Works with Wispr Flow

The text input accepts dictation from any system-level dictation tool, including
Wispr Flow — press the Flow hotkey and speak, and the words land in the input. In-app
voice uses the browser's own speech recognition so the prototype stays keyless and
free to run.

---

## License

MIT
