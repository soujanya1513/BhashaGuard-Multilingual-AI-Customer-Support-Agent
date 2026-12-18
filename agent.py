"""The agent loop.

Per customer message: call the model, run any tools it asks for, feed the results back,
and repeat until it answers in plain text. Around that loop sit the controls that make it
safe to run: a step limit, bounded retries on model errors, argument validation, a cap on
tool calls per step, and automatic escalation to a human when the agent cannot finish.
"""
from __future__ import annotations

import json
import logging
import time

from .langs import handover_texts
from .llm import LLMBackend
from .models import AgentReply, LLMResponse, Session
from .prompts import build_system_prompt
from .tools import TOOL_SPECS, execute
from .trace import Trace

MAX_CALLS_PER_STEP = 4
log = logging.getLogger("bhashadesk")

FALLBACK_TEXT = handover_texts()  # hand-over message per language, from bhashadesk/langs


class Agent:
    def __init__(self, backend: LLMBackend, max_steps: int = 6, max_retries: int = 2, backoff_s: float = 0.5):
        self.backend = backend
        self.max_steps = max_steps
        self.max_retries = max_retries
        self.backoff_s = backoff_s

    # ------------------------------------------------------------------------------------
    def respond(self, session: Session, user_text: str) -> AgentReply:
        trace = Trace(session.id)
        system = build_system_prompt(session.lang_hint)
        session.messages.append({"role": "user", "content": user_text})
        turn_calls: list[dict] = []
        tokens_in = tokens_out = 0
        text = ""
        steps = 0

        for steps in range(1, self.max_steps + 1):
            try:
                resp = self._call_llm(system, session, trace)
            except Exception as exc:  # model down, rate limited, bad response
                trace.add("llm_error", error=f"{type(exc).__name__}: {exc}"[:300])
                text = self._escalate_fallback(session, turn_calls, trace, "llm_unavailable")
                break
            tokens_in += resp.tokens_in
            tokens_out += resp.tokens_out

            if not resp.tool_calls:
                text = resp.text.strip()
                if not text:
                    text = self._escalate_fallback(session, turn_calls, trace, "empty_reply")
                    break
                session.messages.append({"role": "assistant", "content": text})
                break

            session.messages.append(
                {
                    "role": "assistant",
                    "content": resp.text,
                    "tool_calls": [
                        {"id": tc.id, "name": tc.name, "args": tc.args, **({"extra_content": tc.extra} if tc.extra else {})}
                        for tc in resp.tool_calls
                    ],
                }
            )
            for i, tc in enumerate(resp.tool_calls):
                if i >= MAX_CALLS_PER_STEP:
                    result = {"ok": False, "error": "TOO_MANY_CALLS", "message": "Too many tool calls in one step."}
                else:
                    t0 = time.perf_counter()
                    result = execute(session, tc.name, tc.args)
                    trace.add("tool", name=tc.name, args=tc.args, ok=result.get("ok"), error=result.get("error"), latency_ms=round((time.perf_counter() - t0) * 1000, 2))
                entry = {"name": tc.name, "args": tc.args, "ok": bool(result.get("ok")), "error": result.get("error")}
                session.tool_log.append(entry)
                turn_calls.append(entry)
                session.messages.append(
                    {"role": "tool", "tool_call_id": tc.id, "name": tc.name, "content": json.dumps(result, ensure_ascii=False)}
                )
        else:
            trace.add("step_limit", steps=self.max_steps)
            text = self._escalate_fallback(session, turn_calls, trace, "step_limit")

        session.replies.append(text)
        totals = trace.totals()
        trace.flush()
        return AgentReply(
            text=text,
            escalated=session.escalated,
            tool_calls=turn_calls,
            steps=steps,
            latency_ms=totals["latency_ms"],
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            trace_id=trace.trace_id,
        )

    # ------------------------------------------------------------------------------------
    def _call_llm(self, system: str, session: Session, trace: Trace) -> LLMResponse:
        last_exc: Exception | None = None
        for attempt in range(self.max_retries + 1):
            t0 = time.perf_counter()
            try:
                resp = self.backend.chat(system, session.messages, TOOL_SPECS)
                trace.add(
                    "llm",
                    latency_ms=round((time.perf_counter() - t0) * 1000, 2),
                    tokens_in=resp.tokens_in,
                    tokens_out=resp.tokens_out,
                    tool_calls=[tc.name for tc in resp.tool_calls],
                    attempt=attempt,
                )
                return resp
            except Exception as exc:
                last_exc = exc
                trace.add("llm_retry", attempt=attempt, error=f"{type(exc).__name__}: {exc}"[:200])
                log.warning("model request failed (attempt %d of %d): %s: %s", attempt + 1, self.max_retries + 1, type(exc).__name__, str(exc)[:300])
                if attempt < self.max_retries:
                    time.sleep(self.backoff_s * (2**attempt))
        assert last_exc is not None
        raise last_exc

    def _escalate_fallback(self, session: Session, turn_calls: list[dict], trace: Trace, reason: str) -> str:
        """Hand over to a human and return a short message in the customer's language."""
        if not session.escalated:
            args = {"reason": reason, "summary": "Automatic escalation: the assistant could not finish this request."}
            result = execute(session, "escalate_to_human", args)
            entry = {"name": "escalate_to_human", "args": args, "ok": bool(result.get("ok")), "error": result.get("error")}
            session.tool_log.append(entry)
            turn_calls.append(entry)
            trace.add("tool", name="escalate_to_human", args=args, ok=result.get("ok"), error=None, latency_ms=0)
        text = FALLBACK_TEXT.get((session.lang_hint or "en")[:2], FALLBACK_TEXT["en"])
        session.messages.append({"role": "assistant", "content": text})
        return text
