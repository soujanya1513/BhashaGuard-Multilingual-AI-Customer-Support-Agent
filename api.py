"""HTTP API.

Run offline with no API key:  BACKEND=baseline uvicorn bhashadesk.api:app
Run with Claude:              BACKEND=anthropic ANTHROPIC_API_KEY=... uvicorn bhashadesk.api:app
"""
from __future__ import annotations

import os
import tempfile
from collections import OrderedDict

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field

from .agent import Agent
from .llm import make_backend
from .models import Session

MAX_SESSIONS = 1000
MAX_MESSAGE_CHARS = 2000

app = FastAPI(title="BhashaDesk", version="0.1.0")
_sessions: "OrderedDict[str, Session]" = OrderedDict()
_agent: Agent | None = None


def get_agent() -> Agent:
    global _agent
    if _agent is None:
        _agent = Agent(make_backend(os.getenv("BACKEND", "baseline"), os.getenv("BHASHADESK_MODEL")))
    return _agent


def _session(session_id: str | None) -> Session:
    if session_id and session_id in _sessions:
        _sessions.move_to_end(session_id)
        return _sessions[session_id]
    session = Session()
    _sessions[session.id] = session
    while len(_sessions) > MAX_SESSIONS:  # evict the least recently used
        _sessions.popitem(last=False)
    return session


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=MAX_MESSAGE_CHARS)
    session_id: str | None = None


class ChatOut(BaseModel):
    session_id: str
    reply: str
    escalated: bool
    tool_calls: list[dict]
    latency_ms: float
    tokens_in: int
    tokens_out: int
    trace_id: str


def _run(session: Session, text: str) -> ChatOut:
    result = get_agent().respond(session, text)
    return ChatOut(
        session_id=session.id,
        reply=result.text,
        escalated=result.escalated,
        tool_calls=result.tool_calls,
        latency_ms=result.latency_ms,
        tokens_in=result.tokens_in,
        tokens_out=result.tokens_out,
        trace_id=result.trace_id,
    )


@app.get("/healthz")
def healthz() -> dict:
    return {"status": "ok", "backend": os.getenv("BACKEND", "baseline")}


@app.post("/chat", response_model=ChatOut)
def chat(body: ChatIn) -> ChatOut:
    return _run(_session(body.session_id), body.message)


@app.post("/voice", response_model=ChatOut)
async def voice(audio: UploadFile = File(...), session_id: str | None = Form(None), language: str | None = Form(None)) -> ChatOut:
    """Upload a short audio clip. It is transcribed with Whisper, then handled like /chat."""
    from .asr import transcribe

    data = await audio.read()
    if len(data) > 10 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Audio is larger than 10 MB.")
    with tempfile.NamedTemporaryFile(suffix=os.path.splitext(audio.filename or "clip.wav")[1] or ".wav") as tmp:
        tmp.write(data)
        tmp.flush()
        try:
            text, lang, _ = transcribe(tmp.name, language=language)
        except RuntimeError as exc:
            raise HTTPException(status_code=501, detail=str(exc))
    if not text:
        raise HTTPException(status_code=422, detail="No speech detected.")
    session = _session(session_id)
    session.lang_hint = lang
    return _run(session, text)
