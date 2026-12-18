"""Plain data classes shared across the package."""
from __future__ import annotations

import copy
import uuid
from dataclasses import dataclass, field
from typing import Any

from .data import ORDERS


@dataclass
class ToolCall:
    id: str
    name: str
    args: dict[str, Any]
    # Provider-specific data that must go back unchanged on the next request, e.g. the
    # thought signature Gemini 3 attaches to a tool call (extra_content.google.thought_signature).
    extra: dict[str, Any] | None = None


@dataclass
class LLMResponse:
    text: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    tokens_in: int = 0
    tokens_out: int = 0


@dataclass
class Session:
    """State for one customer conversation. Each session gets its own copy of the
    order database so evaluation cases cannot affect each other."""

    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    lang_hint: str | None = None
    db: dict[str, dict] = field(default_factory=lambda: copy.deepcopy(ORDERS))
    verified: set[str] = field(default_factory=set)
    verify_failures: dict[str, int] = field(default_factory=dict)
    escalated: bool = False
    escalation: dict | None = None
    messages: list[dict] = field(default_factory=list)  # neutral chat history
    tool_log: list[dict] = field(default_factory=list)  # every tool call, in order
    replies: list[str] = field(default_factory=list)  # every assistant reply


@dataclass
class AgentReply:
    text: str
    escalated: bool
    tool_calls: list[dict]
    steps: int
    latency_ms: float
    tokens_in: int
    tokens_out: int
    trace_id: str
