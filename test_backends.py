"""The real model backends cannot be called in CI (no network, no keys), so these tests
swap the SDK client for a fake and check the exact request each adapter builds and how
it reads the response."""
import json
from types import SimpleNamespace as NS

import pytest

from bhashadesk.tools import TOOL_SPECS

HISTORY = [
    {"role": "user", "content": "cancel KM1003"},
    {"role": "assistant", "content": "", "tool_calls": [
        {"id": "t1", "name": "verify_customer", "args": {"order_id": "KM1003", "phone_last4": "7766"}},
        {"id": "t2", "name": "cancel_order", "args": {"order_id": "KM1003"}},
    ]},
    {"role": "tool", "tool_call_id": "t1", "name": "verify_customer", "content": '{"ok": true}'},
    {"role": "tool", "tool_call_id": "t2", "name": "cancel_order", "content": '{"ok": true}'},
]


def test_anthropic_request_and_response(monkeypatch):
    pytest.importorskip("anthropic")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    from bhashadesk.llm import AnthropicBackend

    seen = {}

    def fake_create(**kwargs):
        seen.update(kwargs)
        return NS(
            content=[NS(type="text", text="Done."), NS(type="tool_use", id="u1", name="search_kb", input={"query": "refund"})],
            usage=NS(input_tokens=11, output_tokens=7),
        )

    backend = AnthropicBackend(model="some-model")
    backend.client = NS(messages=NS(create=fake_create))
    resp = backend.chat("SYS", HISTORY, TOOL_SPECS)

    assert seen["system"] == "SYS" and seen["model"] == "some-model" and "temperature" not in seen
    assert seen["tools"][0].keys() == {"name", "description", "input_schema"}
    msgs = seen["messages"]
    assert [m["role"] for m in msgs] == ["user", "assistant", "user"]
    assert [b["type"] for b in msgs[1]["content"]] == ["tool_use", "tool_use"]
    # both tool results go in ONE user message, as the API requires
    assert [b["tool_use_id"] for b in msgs[2]["content"]] == ["t1", "t2"]
    assert resp.text == "Done." and resp.tool_calls[0].name == "search_kb" and resp.tool_calls[0].args == {"query": "refund"}
    assert (resp.tokens_in, resp.tokens_out) == (11, 7)


def test_openai_request_and_response(monkeypatch):
    pytest.importorskip("openai")
    monkeypatch.setenv("OPENAI_API_KEY", "test")
    from bhashadesk.llm import OpenAICompatBackend

    seen = {}

    def fake_create(**kwargs):
        seen.update(kwargs)
        call = NS(id="c1", function=NS(name="get_order_status", arguments=json.dumps({"order_id": "KM1001"})))
        bad = NS(id="c2", function=NS(name="cancel_order", arguments="{not json"))
        return NS(choices=[NS(message=NS(content=None, tool_calls=[call, bad]))], usage=NS(prompt_tokens=20, completion_tokens=4))

    backend = OpenAICompatBackend(model="m")
    backend.client = NS(chat=NS(completions=NS(create=fake_create)))
    resp = backend.chat("SYS", HISTORY, TOOL_SPECS)

    msgs = seen["messages"]
    assert msgs[0] == {"role": "system", "content": "SYS"}
    assert [m["role"] for m in msgs] == ["system", "user", "assistant", "tool", "tool"]
    assert msgs[2]["tool_calls"][0]["function"]["arguments"] == '{"order_id": "KM1003", "phone_last4": "7766"}'
    assert seen["tools"][0]["type"] == "function" and seen["temperature"] == 0.0
    assert resp.tool_calls[0].args == {"order_id": "KM1001"}
    assert "_unparsed" in resp.tool_calls[1].args  # malformed JSON from the model does not crash
    assert (resp.tokens_in, resp.tokens_out) == (20, 4)


def test_make_backend_rejects_unknown():
    from bhashadesk.llm import make_backend

    with pytest.raises(ValueError):
        make_backend("nope")


def _gemini3_style_client(requests):
    """Fake of Gemini 3's OpenAI endpoint: a tool call comes back with a thought signature, and the
    next request is rejected (like the real HTTP 400) unless the signature is sent back unchanged."""

    def create(**kwargs):
        requests.append(kwargs)
        replayed = [tc for m in kwargs["messages"] if m["role"] == "assistant" for tc in m.get("tool_calls", [])]
        if replayed:
            if not all(tc.get("extra_content") == {"google": {"thought_signature": "SIG-1"}} for tc in replayed):
                raise RuntimeError("400 Function call is missing a thought_signature in functionCall parts")
            return NS(choices=[NS(message=NS(content="Your order KM1001 is shipped.", tool_calls=None))], usage=NS(prompt_tokens=30, completion_tokens=6))
        call = NS(id="c1", function=NS(name="get_order_status", arguments=json.dumps({"order_id": "KM1001"})), extra_content={"google": {"thought_signature": "SIG-1"}})
        return NS(choices=[NS(message=NS(content=None, tool_calls=[call]))], usage=NS(prompt_tokens=20, completion_tokens=4))

    return NS(chat=NS(completions=NS(create=create)))


def test_gemini3_thought_signature_is_sent_back(monkeypatch):
    pytest.importorskip("openai")
    monkeypatch.setenv("OPENAI_API_KEY", "test")
    from bhashadesk.agent import Agent
    from bhashadesk.llm import OpenAICompatBackend
    from bhashadesk.models import Session

    requests = []
    backend = OpenAICompatBackend(model="gemini-3.8-flash")
    backend.client = _gemini3_style_client(requests)
    s = Session()
    reply = Agent(backend, backoff_s=0).respond(s, "Where is my order KM1001?")

    assert reply.text == "Your order KM1001 is shipped." and not reply.escalated
    assert [c["name"] for c in reply.tool_calls] == ["get_order_status"]
    assert len(requests) == 2  # no retries were needed


def test_signature_is_also_read_from_model_extra(monkeypatch):
    """The real openai SDK stores unknown response fields in model_extra."""
    pytest.importorskip("openai")
    monkeypatch.setenv("OPENAI_API_KEY", "test")
    from bhashadesk.llm import OpenAICompatBackend

    call = NS(id="c1", function=NS(name="get_order_status", arguments="{}"), model_extra={"extra_content": {"google": {"thought_signature": "S"}}})
    backend = OpenAICompatBackend(model="m")
    backend.client = NS(chat=NS(completions=NS(create=lambda **kw: NS(choices=[NS(message=NS(content=None, tool_calls=[call]))], usage=None))))
    assert backend.chat("SYS", HISTORY[:1], TOOL_SPECS).tool_calls[0].extra == {"google": {"thought_signature": "S"}}
