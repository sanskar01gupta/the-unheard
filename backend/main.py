"""The Unheard — FastAPI app.

One core flow: welcome -> onboarding -> voice conversation -> reflection.
Runs with zero API keys. Serves the app at "/" on port 8000.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import engine, llm

BASE_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = BASE_DIR / "static"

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


class ReflectRequest(BaseModel):
    profile: Optional[Profile] = None
    history: List[Message] = Field(default_factory=list)


@app.get("/api/health")
async def health() -> Dict[str, Any]:
    return {
        "status": "ok",
        "app": "the-unheard",
        "version": "1.0.0",
        "llm": llm.enabled(),
        "engine": "rules+optional-llm",
    }


@app.post("/api/respond")
async def respond(payload: RespondRequest) -> Dict[str, Any]:
    profile = payload.profile.dict() if payload.profile else {}
    history = [m.dict() for m in payload.history]

    result = engine.respond(
        text=payload.text,
        profile=profile,
        history=history,
        turn=payload.turn,
    )

    # Safety always wins: never hand a crisis message to the LLM.
    if result.get("mode") == "safety":
        return result

    upgraded = await llm.reply(payload.text, history, profile)
    if upgraded:
        result["reply"] = upgraded
        result["mode"] = "ai"

    return result


@app.post("/api/reflect")
async def reflect(payload: ReflectRequest) -> Dict[str, Any]:
    profile = payload.profile.dict() if payload.profile else {}
    history = [m.dict() for m in payload.history]

    upgraded = await llm.reflect(history, profile)
    if upgraded:
        return upgraded

    return engine.reflect(profile=profile, history=history)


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
