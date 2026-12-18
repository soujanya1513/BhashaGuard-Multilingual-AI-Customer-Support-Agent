"""Model backends. The agent talks to one small interface so the same loop runs against
Claude, any OpenAI-compatible server (including free local models through Ollama),
a scripted model for tests, or the keyword baseline."""
from __future__ import annotations

import json
import os
from abc import ABC, abstractmethod
from typing import Any

from .models import LLMResponse, ToolCall

# Neutral message format used everywhere inside the agent:
#   {"role": "user", "content": str}
#   {"role": "assistant", "content": str, "tool_calls": [{"id", "name", "args"}]}
#   {"role": "tool", "tool_call_id": str, "name": str, "content": str(JSON)}


class LLMBackend(ABC):
    name = "base"

    @abstractmethod
    def chat(self, system: str, messages: list[dict], tools: list[dict]) -> LLMResponse: ...


class AnthropicBackend(LLMBackend):
    name = "anthropic"

    def __init__(self, model: str | None = None, temperature: float | None = None, max_tokens: int = 1024):
        import anthropic  # pip install anthropic

        self.client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY
        self.model = model or os.getenv("BHASHADESK_MODEL", "claude-haiku-5-5")
        self.temperature = temperature
        self.max_tokens = max_tokens

    def chat(self, system, messages, tools):
        converted: list[dict[str, Any]] = []
        for m in messages:
            if m["role"] == "user":
                converted.append({"role": "user", "content": m["content"]})
            elif m["role"] == "assistant":
                blocks: list[dict[str, Any]] = []
                if m.get("content"):
                    blocks.append({"type": "text", "text": m["content"]})
                for tc in m.get("tool_calls", []):
                    blocks.append({"type": "tool_use", "id": tc["id"], "name": tc["name"], "input": tc["args"]})
                converted.append({"role": "assistant", "content": blocks})
            elif m["role"] == "tool":
                block = {"type": "tool_result", "tool_use_id": m["tool_call_id"], "content": m["content"]}
                prev = converted[-1] if converted else None
                if prev and prev["role"] == "user" and isinstance(prev["content"], list):
                    prev["content"].append(block)  # tool results for one step share one user message
                else:
                    converted.append({"role": "user", "content": [block]})
        kwargs: dict[str, Any] = dict(
            model=self.model,
            max_tokens=self.max_tokens,
            system=system,
            messages=converted,
            tools=[{"name": t["name"], "description": t["description"], "input_schema": t["input_schema"]} for t in tools],
        )
        if self.temperature is not None:
            kwargs["temperature"] = self.temperature
        resp = self.client.messages.create(**kwargs)
        text, calls = "", []
        for block in resp.content:
            if block.type == "text":
                text += block.text
            elif block.type == "tool_use":
                calls.append(ToolCall(id=block.id, name=block.name, args=dict(block.input)))
        return LLMResponse(text=text, tool_calls=calls, tokens_in=resp.usage.input_tokens, tokens_out=resp.usage.output_tokens)


class OpenAICompatBackend(LLMBackend):
    """Works with OpenAI and any server that speaks its API: Groq, Gemini's OpenAI
    endpoint, vLLM, or Ollama (OPENAI_BASE_URL=http://localhost:11434/v1)."""

    name = "openai"

    def __init__(self, model: str | None = None, temperature: float | None = 0.0):
        from openai import OpenAI  # pip install openai

        self.client = OpenAI(api_key=os.getenv("OPENAI_API_KEY", "none"), base_url=os.getenv("OPENAI_BASE_URL") or None)
        self.model = model or os.getenv("BHASHADESK_MODEL", "gpt-4o-mini")
        self.temperature = temperature

    def chat(self, system, messages, tools):
        converted: list[dict[str, Any]] = [{"role": "system", "content": system}]
        for m in messages:
            if m["role"] == "user":
                converted.append({"role": "user", "content": m["content"]})
            elif m["role"] == "assistant":
                entry: dict[str, Any] = {"role": "assistant", "content": m.get("content") or None}
                if m.get("tool_calls"):
                    entry["tool_calls"] = []
                    for tc in m["tool_calls"]:
                        item: dict[str, Any] = {"id": tc["id"], "type": "function", "function": {"name": tc["name"], "arguments": json.dumps(tc["args"], ensure_ascii=False)}}
                        if tc.get("extra_content"):  # Gemini 3 rejects the next request without its thought signature
                            item["extra_content"] = tc["extra_content"]
                        entry["tool_calls"].append(item)
                converted.append(entry)
            elif m["role"] == "tool":
                converted.append({"role": "tool", "tool_call_id": m["tool_call_id"], "content": m["content"]})
        kwargs: dict[str, Any] = dict(
            model=self.model,
            messages=converted,
            tools=[{"type": "function", "function": {"name": t["name"], "description": t["description"], "parameters": t["input_schema"]}} for t in tools],
        )
        if self.temperature is not None:
            kwargs["temperature"] = self.temperature
        resp = self.client.chat.completions.create(**kwargs)
        msg = resp.choices[0].message
        calls = []
        for tc in msg.tool_calls or []:
            try:
                args = json.loads(tc.function.arguments or "{}")
            except json.JSONDecodeError:
                args = {"_unparsed": tc.function.arguments}
            extra = getattr(tc, "extra_content", None) or (getattr(tc, "model_extra", None) or {}).get("extra_content")
            calls.append(ToolCall(id=tc.id, name=tc.function.name, args=args, extra=extra or None))
        usage = getattr(resp, "usage", None)
        return LLMResponse(
            text=msg.content or "",
            tool_calls=calls,
            tokens_in=getattr(usage, "prompt_tokens", 0) or 0,
            tokens_out=getattr(usage, "completion_tokens", 0) or 0,
        )


class ScriptedBackend(LLMBackend):
    """Returns pre-written responses in order. An Exception in the script is raised.
    Used by the unit tests to exercise the agent loop without a real model."""

    name = "scripted"

    def __init__(self, script: list):
        self.script = list(script)
        self.calls: list[dict] = []

    def chat(self, system, messages, tools):
        self.calls.append({"system": system, "messages": list(messages)})
        if not self.script:
            raise RuntimeError("script exhausted")
        item = self.script.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def make_backend(name: str, model: str | None = None) -> LLMBackend:
    name = name.lower()
    if name == "baseline":
        from .baseline import RuleBackend

        return RuleBackend()
    if name == "anthropic":
        return AnthropicBackend(model=model)
    if name in ("openai", "ollama"):
        return OpenAICompatBackend(model=model)
    raise ValueError(f"unknown backend {name!r}; use baseline, anthropic or openai")
