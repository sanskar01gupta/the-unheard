"""Neural voice output. Optional, never required.

Order of preference:
  1. Deepgram Aura-2     - only when DEEPGRAM_API_KEY is present (English).
  2. Edge neural voices  - free, no key, natural Indian English and Hindi.
  3. Browser speech      - handled by the frontend when this module returns None.

Nothing is written to disk. The reply text is passed to the provider only for the
few seconds it takes to render, and the audio is returned straight to the browser.
"""

from __future__ import annotations

import asyncio
import logging
import os
import re
import time
from typing import Any, Dict, Optional, Tuple

_LOGGER = logging.getLogger("unheard.tts")

DEFAULT_EDGE_RATE = "-6%"
DEFAULT_EDGE_PITCH = "-2Hz"
DEFAULT_DEEPGRAM_SPEED = "0.95"
PROVIDER_TIMEOUT = 6.0
DEEPGRAM_TIMEOUT = 6.0
MAX_TEXT = 700
_DEEPGRAM_CLIENT = None

EDGE_VOICES: Dict[str, Dict[str, Tuple[str, str]]] = {
    "en": {
        "male": ("en-IN-PrabhatNeural", "Prabhat - en-IN"),
        "female": ("en-IN-NeerjaExpressiveNeural", "Neerja Expressive - en-IN"),
    },
    "hi": {
        "male": ("hi-IN-MadhurNeural", "Madhur - hi-IN"),
        "female": ("hi-IN-SwaraNeural", "Swara - hi-IN"),
    },
}

DEEPGRAM_VOICES: Dict[str, Dict[str, Tuple[str, str]]] = {
    "en": {
        "male": ("aura-2-orion-en", "Orion - English"),
        "female": ("aura-2-vesta-en", "Vesta - English"),
    },
}


def _clean_text(text: str) -> str:
    value = " ".join((text or "").split())
    if len(value) <= MAX_TEXT:
        return value
    cut = value[:MAX_TEXT]
    # Prefer a clean sentence boundary over a sliced word.
    for mark in (". ", "? ", "! ", "। "):
        index = cut.rfind(mark)
        if index >= MAX_TEXT * 0.55:
            return cut[: index + 1].strip()
    return cut.strip()


def _family(text: str) -> str:
    # Devanagari needs a Hindi voice. Romanised Hinglish is read with the
    # Indian-English voice, which handles it more naturally than hi-IN TTS.
    if re.search(r"[\u0900-\u097F]", text or ""):
        return "hi"
    return "en"


def _gender(value: Optional[str]) -> str:
    return "female" if (value or "").strip().lower() == "female" else "male"


def _edge_available() -> bool:
    try:
        import edge_tts  # noqa: F401

        return True
    except Exception:
        return False


def _providers() -> list[str]:
    choice = os.getenv("TTS_PROVIDER", "auto").strip().lower()
    if choice in ("none", "off", "browser", "false", "0"):
        return []
    if choice in ("edge", "deepgram"):
        return [choice]

    order: list[str] = []
    # A configured Deepgram key means the more human Aura-2 voice is available.
    # Without a key, Edge is the free default and still speaks Hindi.
    if os.getenv("DEEPGRAM_API_KEY", "").strip():
        order.append("deepgram")
    if _edge_available():
        order.append("edge")
    return order


async def _edge(text: str, family: str, gender: str) -> Optional[Dict[str, Any]]:
    import edge_tts

    voice_id, label = EDGE_VOICES.get(family, EDGE_VOICES["en"])[gender]
    options: Dict[str, Any] = {}
    rate = os.getenv("EDGE_TTS_RATE", DEFAULT_EDGE_RATE).strip()
    pitch = os.getenv("EDGE_TTS_PITCH", DEFAULT_EDGE_PITCH).strip()
    if rate:
        options["rate"] = rate
    if pitch:
        options["pitch"] = pitch

    communicate = edge_tts.Communicate(text, voice_id, **options)
    audio = bytearray()
    async for chunk in communicate.stream():
        if chunk.get("type") == "audio" and chunk.get("data"):
            audio.extend(chunk["data"])

    if not audio:
        return None
    return {"audio": bytes(audio), "media_type": "audio/mpeg", "voice": label}


def _get_deepgram_client():
    """One pooled client keeps TLS setup out of every reply.

    A fresh connection per sentence was occasionally slower than the 3.5s
    timeout, which made one reply fall back to Edge while the next one used
    Deepgram. Reusing the connection keeps the voice stable across a session.
    """
    global _DEEPGRAM_CLIENT
    import httpx

    if _DEEPGRAM_CLIENT is None or _DEEPGRAM_CLIENT.is_closed:
        _DEEPGRAM_CLIENT = httpx.AsyncClient(
            timeout=PROVIDER_TIMEOUT,
            limits=httpx.Limits(max_keepalive_connections=4, max_connections=8),
        )
    return _DEEPGRAM_CLIENT


async def _reset_deepgram_client() -> None:
    """Drop a stale keep-alive connection before the one retry."""
    global _DEEPGRAM_CLIENT
    client = _DEEPGRAM_CLIENT
    _DEEPGRAM_CLIENT = None
    if client is None or client.is_closed:
        return
    try:
        await client.aclose()
    except Exception:
        pass


async def _deepgram(text: str, gender: str) -> Optional[Dict[str, Any]]:
    key = os.getenv("DEEPGRAM_API_KEY", "").strip()
    if not key:
        return None

    voice_id, label = DEEPGRAM_VOICES["en"][gender]
    override = os.getenv("DEEPGRAM_TTS_MODEL", "").strip()
    if override:
        voice_id = override

    params: Dict[str, Any] = {"model": voice_id}
    speed = os.getenv("DEEPGRAM_TTS_SPEED", DEFAULT_DEEPGRAM_SPEED).strip()
    if speed:
        params["speed"] = speed

    client = _get_deepgram_client()
    response = await client.post(
        "https://api.deepgram.com/v1/speak",
        params=params,
        headers={
            "Authorization": f"Token {key}",
            "Content-Type": "application/json",
        },
        json={"text": text},
        timeout=DEEPGRAM_TIMEOUT,
    )

    if response.status_code != 200 or not response.content:
        _LOGGER.warning(
            "deepgram returned status=%s bytes=%s",
            response.status_code,
            len(response.content or b""),
        )
        return None
    media_type = response.headers.get("content-type", "").split(";")[0].strip()
    if not media_type.startswith("audio/"):
        return None
    resolved = media_type.split("/")[-1] or "mpeg"
    return {
        "audio": response.content,
        "media_type": media_type,
        "voice": label if not override else f"{override} - Deepgram",
        "format": resolved,
    }


async def synthesize(
    text: str,
    lang: Optional[str] = None,
    gender: Optional[str] = None,
    preferred: Optional[str] = None,
) -> Optional[Tuple[bytes, str, str, str]]:
    """Return (audio, media_type, provider, voice_label) or None.

    ``preferred`` comes from the browser after the first successful reply. It
    keeps one session on one voice instead of silently changing provider between
    sentences. If it is absent, the normal auto order applies.
    """
    clean = _clean_text(text)
    if not clean:
        return None

    family = _family(clean)
    want = _gender(gender)

    available = _providers()
    choice = (preferred or "").strip().lower()
    if choice not in ("deepgram", "edge"):
        choice = ""
    # Hindi must always use Edge. A stale English preference cannot override it.
    if choice == "deepgram" and family != "en":
        choice = ""
    if choice and choice not in available:
        choice = ""

    order = [choice] if choice else available
    for provider in order:
        # Deepgram's English voices would mispronounce Devanagari.
        if provider == "deepgram" and family != "en":
            continue

        # A Deepgram timeout used to flip a single sentence to Edge. One retry
        # over the pooled connection keeps the voice steady without a long wait.
        attempts = 2 if provider == "deepgram" else 1
        result = None
        for attempt in range(attempts):
            if attempt:
                # A stale keep-alive socket fails almost instantly. Reset it and
                # retry on a fresh connection. A real timeout is not retried,
                # because that would push the reply past the browser's budget.
                await _reset_deepgram_client()
                await asyncio.sleep(0.15)

            started = time.monotonic()
            try:
                if provider == "edge":
                    result = await asyncio.wait_for(
                        _edge(clean, family, want), timeout=PROVIDER_TIMEOUT
                    )
                else:
                    result = await asyncio.wait_for(
                        _deepgram(clean, want), timeout=DEEPGRAM_TIMEOUT
                    )
            except Exception as exc:
                _LOGGER.warning(
                    "tts %s attempt %s failed: %s: %s",
                    provider,
                    attempt + 1,
                    type(exc).__name__,
                    str(exc)[:180],
                )
                result = None

            if result and result.get("audio"):
                return (
                    result["audio"],
                    result.get("media_type", "audio/mpeg"),
                    provider,
                    result.get("voice", ""),
                )

            # Only a fast failure (stale socket, DNS blip) gets a second try.
            if time.monotonic() - started > 1.8:
                break

    return None


def info() -> Dict[str, Any]:
    """Which neural voices are available right now, for the profile label."""
    providers = _providers()
    voices: Dict[str, Any] = {"en": None, "hi": None}

    # The first provider in the order supplies English; Hindi always needs Edge.
    for provider in providers:
        if provider == "edge":
            if voices["en"] is None:
                voices["en"] = {
                    "provider": "edge",
                    "male": EDGE_VOICES["en"]["male"][1],
                    "female": EDGE_VOICES["en"]["female"][1],
                }
            voices["hi"] = {
                "provider": "edge",
                "male": EDGE_VOICES["hi"]["male"][1],
                "female": EDGE_VOICES["hi"]["female"][1],
            }
        elif provider == "deepgram" and voices["en"] is None:
            voices["en"] = {
                "provider": "deepgram",
                "male": DEEPGRAM_VOICES["en"]["male"][1],
                "female": DEEPGRAM_VOICES["en"]["female"][1],
            }

    return {"providers": providers, "voices": voices}
