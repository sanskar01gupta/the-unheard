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
5. **Reflection** — three honest lines about what was said, which you can keep or let go.

Kept reflections are stored locally in the browser. Nothing is uploaded.

---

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

The deterministic engine in `backend/engine.py` answers instead: topic detection
(work, relationships, family, money, loneliness, health, anger, self-worth), a
reflection line, and at most one gentle question every other turn. The response
includes `"mode": "rules"` so the app never pretends an LLM ran when it did not.

If a DeepSeek key *is* configured, `backend/llm.py` is tried first with a 4-second
timeout. Any failure falls back silently to the rule engine.

---

## Architecture

```
the-unheard/
├── backend/
│   ├── main.py      FastAPI app, static serving, /api endpoints
│   ├── engine.py    Deterministic, keyless conversation + reflection engine
│   ├── tts.py       Neural voice output (Edge free, Deepgram optional)
│   └── llm.py       Optional DeepSeek provider (never required)
├── static/
│   ├── index.html   All screens in one document
│   ├── css/         Design tokens + app styles
│   ├── js/          app.js (state), voice.js (speech), api.js, store.js
│   ├── icons/       PWA icons (192 / 512)
│   └── sw.js        offline shell (never caches conversations)
├── Dockerfile
├── docker-compose.yml
└── .env.example
```

| Endpoint | Purpose |
| --- | --- |
| `GET /api/health` | Status, version, whether the optional LLM and neural voice are active |
| `POST /api/respond` | Next reply from the companion |
| `POST /api/reflect` | Three-line reflection at the end of a session |
| `GET /api/tts` | Available neural voices for the profile label |
| `POST /api/tts` | Renders one reply as `audio/mpeg` (never stored) |

**Voice in:** browser `SpeechRecognition`. **Voice out:** neural TTS from the server.
Edge's `en-IN` and `hi-IN` voices are the free, keyless default, led by the warmer
`en-IN-NeerjaExpressiveNeural` for female. When `DEEPGRAM_API_KEY` is set, English
uses the more human Aura-2 voices (`aura-2-orion-en` / `aura-2-vesta-en`); Hindi always
stays on Edge. If both providers fail, the app falls back to the browser's own
`SpeechSynthesis`, so a reply is never silently lost. A text input fallback appears
automatically when speech recognition is unavailable or the microphone is blocked.

**Storage:** `localStorage` on the device. No database, no server-side history, no
stored audio. Reply text is sent to the voice provider only to render that one clip.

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
- The microphone is only active while the conversation screen is open.
- The app never claims to be therapy or a professional service.
- If a message suggests self-harm or immediate danger, the reply stops the normal flow
  and points to **Tele-MANAS 14416**, **KIRAN 1800-599-0019**, and **112** for
  immediate danger.

---

## Works with Wispr Flow

The text input accepts dictation from any system-level dictation tool, including
Wispr Flow — press the Flow hotkey and speak, and the words land in the input. In-app
voice uses the browser's own speech recognition so the prototype stays keyless and
free to run.

---

## License

MIT
