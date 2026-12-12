# VC demo guide

A short, repeatable run of The Unheard. It works with zero API keys. Use
`feature/dev`, not the old production build.

## 10 minutes before

1. Start the local app:
   ```powershell
   cd "C:\Users\SANSKAR GUPTA\the-unheard-feature"
   python -m uvicorn backend.main:app --host 127.0.0.1 --port 8001
   ```
2. Open `http://127.0.0.1:8001` in **Chrome or Edge** for desktop voice.
3. For a clean onboarding, use a Guest/Incognito window, or open
   **Profile -> Delete everything**.
4. Keep the text fallback in mind. If the room is noisy or microphone permission
   is refused, the demo still works by typing.
5. Do one private rehearsal of the 3-minute sequence below.
6. Optional voice note: if `.env` has `DEEPGRAM_API_KEY`, English uses the warmer
   Aura-2 voice; otherwise Edge is the keyless default. Hindi always uses Edge.

Health check:

```powershell
Invoke-RestMethod http://127.0.0.1:8001/api/health
```

Expected: `status: ok`, `engine: rules+optional-llm`. `llm: false` is fine.

## 3-minute demo sequence

### 1. Welcome and onboarding (20 seconds)

Open the app, tap **Let's get started**, and answer only the first question.
You can skip the rest. The point is that the person is in control.

### 2. A real multi-topic opening (45 seconds)

Tap **Start a conversation** and say or type:

> Work has been stressful, I haven't been spending enough time with my family,
> and I am also worried about my future.

The companion should acknowledge all three, then show an optional inline list:
**Family**, **The future**, **Work**. Nothing is blocked and no topic is chosen
for the person.

Point out:

- the list is optional
- the arrows reorder it
- **Start here** opens one topic
- **I'd rather keep talking freely** keeps the conversation open

### 3. Choose one and go deeper (45 seconds)

Tap **Start here** on **Work**, then type:

> My manager keeps changing the deadline and I'm scared I'll mess up.

The companion stays with work, reflects the cost, and asks one question.
Mention that **Family** and **The future** are still parked and can be returned to
from **Other things on your mind**.

### 4. The seven-why drill (45 seconds)

Wait for the three optional angles, or say something brief and pause. Pick
**The pressure itself**. The companion asks **Question 1 of 7** and continues
only as the person answers.

Point out:

- one question at a time
- **Leave it here** stays visible for the whole drill
- the person can stop without a penalty

Tap **Leave it here** when you want to end the demo quickly.

### 5. Reflection (15 seconds)

The reflection shows 1-4 grounded observations, not a report. Save or dismiss it.
If the session was silent, it shows zero insights and a quiet note instead.

## If something goes wrong

| Situation | What to do |
| --- | --- |
| Microphone permission denied | Type in the box. The same conversation engine runs. |
| Wrong topic detected | Keep speaking freely, or use **Other things on your mind**. |
| Neural voice slow or blocked | The app falls back to browser speech; typed replies still work. |
| API unreachable | The local rules in `fallback.js` keep the conversation and safety replies working. |
| Need a fresh start | **Profile -> Delete everything**, or use a new Incognito window. |
| Demonstration is running long | Say **Leave it here** or use the end control. |

## Device notes

- **Desktop:** Chrome or Edge. Voice recognition works on `localhost` / `127.0.0.1`.
- **Android:** Chrome. Voice recognition needs HTTPS, so use a tunnel or a deployed
  HTTPS URL for a physical phone demo.
- **iPhone:** Safari. Voice recognition needs HTTPS; test once on the actual phone
  before presenting.
- A plain LAN IP over HTTP will **not** get microphone permission. This is a browser
  rule, not an app bug. For a phone demo, expose the local server over HTTPS:
  ```powershell
  npx localtunnel --port 8001
  # or: cloudflared tunnel --url http://127.0.0.1:8001
  ```
  Open the HTTPS URL it prints on the phone, accept the mic prompt, and rehearse once.
- The mobile layout, onboarding, multi-topic list, controls, and reflection were
  tested in a mobile-sized Chromium viewport and should also be checked once in
  iPhone Safari on the day.

## What to emphasise to VCs

- It is not a chatbot and it does not give advice.
- One question at a time, with the person choosing the direction.
- Multi-topic thinking is handled without turning the conversation into a form.
- Silence is treated as thinking, not failure.
- Every subject is preserved; nothing is lost when the person changes direction.
- The safety path is deterministic and never model-dependent.
- No raw audio is retained by the app, and the server stores no conversations.
