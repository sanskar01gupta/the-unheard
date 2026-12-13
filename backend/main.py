"""The Unheard — FastAPI app.

One core flow: welcome -> onboarding -> voice conversation -> reflection.
Runs with zero API keys. Serves the app at "/" on port 8000.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import emotion, engine, llm, tts

BASE_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = BASE_DIR / "static"

# Optional local .env. Everything still runs with no file and no keys.
try:
    from dotenv import load_dotenv

    load_dotenv(BASE_DIR / ".env")
except Exception:
    pass

app = FastAPI(title="The Unheard", version="1.0.0", docs_url=None, redoc_url=None)

if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


class Profile(BaseModel):
    name: Optional[str] = None
    occupation: Optional[str] = None
    focus: Optional[Any] = None
    language: Optional[str] = None
    intent: Optional[str] = None


class Message(BaseModel):
    role: str
    content: str


class RespondRequest(BaseModel):
    text: str = Field(default="", max_length=4000)
    profile: Optional[Profile] = None
    history: List[Message] = Field(default_factory=list)
    turn: int = 0
    # Ephemeral, browser-held state. The server never stores it.
    conversation: Optional[Dict[str, Any]] = None
    control: Optional[Dict[str, Any]] = None


class ReflectRequest(BaseModel):
    profile: Optional[Profile] = None
    history: List[Message] = Field(default_factory=list)
    conversation: Optional[Dict[str, Any]] = None
    # Self-reported, browser-held snapshots. No database.
    state_a: Optional[Dict[str, Any]] = None
    state_b: Optional[Dict[str, Any]] = None


class EmotionStartRequest(BaseModel):
    emotion: str
    intensity: int
    clarity: Optional[int] = None
    overwhelm: Optional[int] = None
    custom_emotion: Optional[str] = None


class EmotionEndRequest(BaseModel):
    state_a: Dict[str, Any]
    emotion: str
    intensity: int
    clarity: Optional[int] = None
    overwhelm: Optional[int] = None
    custom_emotion: Optional[str] = None
    feelings: List[str] = Field(default_factory=list)


class TTSRequest(BaseModel):
    text: str = Field(default="", max_length=1200)
    lang: Optional[str] = None
    gender: Optional[str] = "male"
    provider: Optional[str] = None


def _dump(model: BaseModel) -> Dict[str, Any]:
    """Work with Pydantic 2 (model_dump) and older Pydantic 1 (.dict)."""
    dumper = getattr(model, "model_dump", None)
    if callable(dumper):
        return dumper()
    return model.dict()  # type: ignore[attr-defined]


@app.get("/api/health")
async def health() -> Dict[str, Any]:
    return {
        "status": "ok",
        "app": "the-unheard",
        "version": "1.0.0",
        "llm": llm.enabled(),
        "tts": tts.info()["providers"],
        "engine": "rules+optional-llm",
    }


@app.get("/api/emotion/options")
async def emotion_options() -> Dict[str, Any]:
    """The small, fixed contract the capture UI can render later."""
    return emotion.options()


@app.post("/api/emotion/start")
async def emotion_start(payload: EmotionStartRequest) -> Dict[str, Any]:
    state = emotion.normalise_state(
        {
            "emotion": payload.emotion,
            "intensity": payload.intensity,
            "clarity": payload.clarity,
            "overwhelm": payload.overwhelm,
            "custom_emotion": payload.custom_emotion,
        },
        stage="A",
    )
    if not state["valid"]:
        return JSONResponse(
            status_code=422,
            content={
                "error": "invalid_state_a",
                "state": state,
                "message": "Choose one of the listed emotions and a 1-10 intensity.",
            },
        )
    return {
        "state_a": state,
        "prompt": emotion.INITIAL_PROMPT,
        "intensity": {"min": 1, "max": 10},
        "emotions": [{"value": key, "label": label} for key, label in emotion.EMOTIONS],
    }


@app.post("/api/emotion/end")
async def emotion_end(payload: EmotionEndRequest) -> Dict[str, Any]:
    state_a = emotion.normalise_state(payload.state_a, stage="A")
    state_b = emotion.normalise_state(
        {
            "emotion": payload.emotion,
            "intensity": payload.intensity,
            "clarity": payload.clarity,
            "overwhelm": payload.overwhelm,
            "custom_emotion": payload.custom_emotion,
            "feelings": payload.feelings,
        },
        stage="B",
    )
    if not state_a["valid"] or not state_b["valid"]:
        return JSONResponse(
            status_code=422,
            content={
                "error": "invalid_state_b",
                "state_a": state_a,
                "state_b": state_b,
                "message": "Both the initial state and a valid final state are needed.",
            },
        )

    return {
        "state_a": state_a,
        "state_b": state_b,
        "transition": emotion.transition(state_a, state_b),
        "prompt": emotion.FINAL_PROMPT,
        "feelings": [
            {"value": key, "label": label} for key, label in emotion.FEELINGS
        ],
    }


@app.get("/api/tts")
async def tts_info() -> Dict[str, Any]:
    return tts.info()


@app.post("/api/tts")
async def tts_speak(payload: TTSRequest):
    result = await tts.synthesize(
        payload.text,
        payload.lang,
        payload.gender,
        preferred=payload.provider,
    )
    if not result:
        # The browser falls back to its own speech engine.
        return JSONResponse(
            status_code=503,
            content={"error": "tts_unavailable"},
            headers={"Cache-Control": "no-store"},
        )

    audio, media_type, provider, voice = result
    return Response(
        content=audio,
        media_type=media_type,
        headers={
            "Cache-Control": "no-store",
            "X-TTS-Provider": provider,
            "X-TTS-Voice": voice,
        },
    )


@app.post("/api/respond")
async def respond(payload: RespondRequest) -> Dict[str, Any]:
    profile = _dump(payload.profile) if payload.profile else {}
    history = [_dump(m) for m in payload.history]

    result = engine.respond(
        text=payload.text,
        profile=profile,
        history=history,
        turn=payload.turn,
        conversation=payload.conversation,
        control=payload.control,
    )

    # Safety always wins: never hand a crisis message to the LLM. Topic maps,
    # drills, endings and choices are also deterministic, so they never spend a
    # model call or get rewritten by one.
    allow_llm = bool(result.pop("llm_allowed", False))
    if result.get("mode") == "safety" or not allow_llm:
        return result

    upgraded = await llm.reply(
        payload.text,
        history,
        profile,
        conversation=result.get("conversation"),
    )
    if upgraded:
        result["reply"] = upgraded
        result["mode"] = "ai"

    return result


@app.post("/api/reflect")
async def reflect(payload: ReflectRequest) -> Dict[str, Any]:
    profile = _dump(payload.profile) if payload.profile else {}
    history = [_dump(m) for m in payload.history]

    # Safety is rules-based: a model must never replace the helplines.
    safety = engine.safety_reflection(history)
    if safety:
        return safety

    grounded = engine.reflect(
        profile=profile,
        history=history,
        conversation=payload.conversation,
        state_a=payload.state_a,
        state_b=payload.state_b,
    )

    upgraded = await llm.reflect(history, profile, conversation=payload.conversation)
    if upgraded:
        # The model writes prose, never the state comparison. Keep the grounded
        # before/after contract attached to its note.
        upgraded["emotional_transition"] = grounded.get("emotional_transition")
        upgraded["before_after"] = grounded.get("before_after")
        return upgraded

    return grounded


@app.get("/")
async def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/manifest.webmanifest")
async def manifest() -> FileResponse:
    return FileResponse(STATIC_DIR / "manifest.webmanifest", media_type="application/manifest+json")


@app.get("/sw.js")
async def service_worker() -> FileResponse:
    return FileResponse(
        STATIC_DIR / "sw.js",
        media_type="application/javascript",
        headers={"Cache-Control": "no-cache"},
    )
