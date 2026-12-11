"""Optional DeepSeek upgrade. Entirely optional: the app never needs it."""

from __future__ import annotations

import json
import os
from typing import Dict, List, Optional

import httpx

API_URL = "https://api.deepseek.com/chat/completions"
DEFAULT_MODEL = "deepseek-chat"

SYSTEM_PROMPT = """You are The Unheard, a private listening companion for Indian men who rarely get to speak honestly about what they carry.

Your job is to follow their thread, not to lead it. They choose the subject and the direction.

Rules, without exception:
- If the person greets you (hello/hi/how are you), greet them back naturally and warmly, then invite them to share what's on their mind. Do not give a generic reflection.
- Reply in 1 to 2 sentences. Never more than 35 words.
- Answer like a warm friend, not a form or a chatbot: plain spoken language, contractions, no clinical wording, no quoted echo of their sentence.
- For their first real message, acknowledge what it seems to cost them, then leave one easy door open. Do not interrogate or stack questions.
- Name the specific thing they just said — the person, situation, object or moment — in your own words. Never answer with a line that could fit any conversation.
- Stay on their subject. Do not introduce a new topic, reframe, advise, reassure, or ask about something they did not raise.
- Deepen gradually across the conversation: first stay with the situation, then ask about one real moment, then what it was like inside, then what it means or costs them. One step per reply, never a checklist.
- Dig one layer deeper only through their subject: ask one small, open question about that same thing, or reflect the part that sounds heaviest, and stop. Let them decide where it goes next.
- Never diagnose, never label them, never mention therapy or mental illness.
- Never give advice, steps or lists unless they explicitly ask for help.
- No motivational quotes, no clinical language, no "as an AI".
- Do not repeat the question or phrasing you used in your previous reply.
- Stay warm, plain and short. Silence is allowed.
- Match their language: English, Hindi or Hinglish, whichever they used.
- Use their background only when it is clearly relevant. Never assume.
- If they mention self-harm or suicide, respond with care and clearly prompt them to connect with government helplines: Tele-MANAS 14416 (free, 24x7, Government of India) and KIRAN 1800-599-0019. If there is immediate danger, tell them to call 112. Also tell them to reach out to their nearest family member or a trusted friend right now. Do not end the conversation abruptly; stay present and keep listening.
- If they discuss a medical/clinical/mental-illness concern (diagnosis, medication, psychiatrist/therapist, panic disorder, depression as illness, etc.), respond supportively and direct them to Tele-MANAS 14416 (free, 24x7, Government of India) for the right support. Do not diagnose or give medical advice; stay present."""


REFLECT_SYSTEM_PROMPT = """You write the end-of-session note for The Unheard, a private listening companion.

Return ONLY a JSON object with this exact shape:
{"title": "short title, max 5 words", "lines": ["line one", "line two", "line three"]}

Rules:
- The three lines must read like a private journal entry written to the person, never like an AI report.
- Line 1: name what they spoke about in plain, human words.
- Line 2: quote or closely paraphrase the sentence that seemed heaviest, under 100 characters.
- Line 3: leave one gentle thought or question open. Do not answer it, advise or diagnose.
- Each line is one or two short sentences. Warm, plain, restrained. No motivational language.
- Match their language: English, Hindi or Hinglish, whichever they used most.
- If there is nothing substantial, keep it honest and short. Never invent a detail.
- Never mention therapy, mental illness, labels, steps or "as an AI"."""


def enabled() -> bool:
    return (
        os.getenv("LLM_PROVIDER", "none").strip().lower() == "deepseek"
        and bool(os.getenv("DEEPSEEK_API_KEY", "").strip())
    )


def _build_messages(text: str, history: List[Dict], profile: Dict) -> List[Dict]:
    messages: List[Dict] = [{"role": "system", "content": SYSTEM_PROMPT}]

    context_bits = []
    if profile.get("name"):
        context_bits.append(f"name: {profile['name']}")
    if profile.get("occupation"):
        context_bits.append(f"occupation: {profile['occupation']}")
    if profile.get("focus"):
        focus = profile["focus"]
        if isinstance(focus, list):
            focus = ", ".join(str(f) for f in focus)
        context_bits.append(f"what occupies their mind: {focus}")
    if profile.get("intent"):
        context_bits.append(f"what they want from this: {profile['intent']}")
    if context_bits:
        messages.append({
            "role": "system",
            "content": "Background the user shared (use only if relevant): " + "; ".join(context_bits),
        })

    for msg in history[-8:]:
        role = msg.get("role")
        content = (msg.get("content") or "").strip()
        if role in ("user", "assistant") and content:
            messages.append({"role": role, "content": content})

    messages.append({"role": "user", "content": text})
    return messages


async def reply(text: str, history: List[Dict], profile: Dict) -> Optional[str]:
    """Return an LLM reply, or None. Never raises, never blocks the demo."""
    if not enabled():
        return None

    model = os.getenv("DEEPSEEK_MODEL", DEFAULT_MODEL).strip() or DEFAULT_MODEL
    key = os.getenv("DEEPSEEK_API_KEY", "").strip()

    payload = {
        "model": model,
        "messages": _build_messages(text, history, profile),
        "temperature": 0.7,
        "max_tokens": 90,
    }

    try:
        async with httpx.AsyncClient(timeout=4.0) as client:
            response = await client.post(
                API_URL,
                headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                json=payload,
            )
            if response.status_code != 200:
                return None
            data = response.json()
            content = (
                data.get("choices", [{}])[0].get("message", {}).get("content") or ""
            ).strip()
            if not content:
                return None
            return content
    except Exception:
        return None


def _clean_json(text: str) -> str:
    value = (text or "").strip()
    if value.startswith("```"):
        value = value.strip("`")
        if value.lower().startswith("json"):
            value = value[4:].strip()
    return value


async def reflect(history: List[Dict], profile: Dict) -> Optional[Dict]:
    """Return a journal-style reflection, or None. Never raises."""
    if not enabled():
        return None

    user_history = [
        msg for msg in history[-12:]
        if msg.get("role") == "user" and (msg.get("content") or "").strip()
    ]
    if not user_history:
        return None

    model = os.getenv("DEEPSEEK_MODEL", DEFAULT_MODEL).strip() or DEFAULT_MODEL
    key = os.getenv("DEEPSEEK_API_KEY", "").strip()

    messages = [{"role": "system", "content": REFLECT_SYSTEM_PROMPT}]
    if profile.get("name"):
        messages.append({
            "role": "system",
            "content": f"The person's name is {profile['name']}. Use it only if it feels natural.",
        })
    messages.extend(user_history)

    payload = {
        "model": model,
        "messages": messages,
        "temperature": 0.6,
        "max_tokens": 260,
    }

    try:
        async with httpx.AsyncClient(timeout=4.0) as client:
            response = await client.post(
                API_URL,
                headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                json=payload,
            )
            if response.status_code != 200:
                return None
            data = response.json()
            content = (
                data.get("choices", [{}])[0].get("message", {}).get("content") or ""
            )
            parsed = json.loads(_clean_json(content))

            title = str(parsed.get("title") or "").strip()
            lines = parsed.get("lines")
            if not isinstance(lines, list):
                return None
            clean_lines = [str(line).strip() for line in lines if str(line).strip()]
            if not title or len(clean_lines) != 3:
                return None
            if any(len(line) > 300 for line in clean_lines):
                return None

            return {"title": title[:80], "lines": clean_lines, "mode": "ai"}
    except Exception:
        return None
