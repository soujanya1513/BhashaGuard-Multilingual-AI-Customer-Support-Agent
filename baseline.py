"""Keyword baseline: a deliberately simple, rule-based stand-in for the language model.

It runs through the same agent loop, tools and guardrails, so the evaluation can show
what an LLM adds. It knows English and a few romanised Hindi words, nothing in
Devanagari or Telugu script, and it always answers in English.
"""
from __future__ import annotations

import json
import re
import uuid

from .llm import LLMBackend
from .models import LLMResponse, ToolCall

ORDER_RE = re.compile(r"KM\d{4}", re.I)
L4_RE = re.compile(r"(?<![A-Za-z0-9])\d{4}(?!\d)")

ESCALATE = ["manager", "human", "court", "lawyer", "legal", "complaint", "consumer"]
CANCEL = ["cancel", "radd"]
REFUND = ["refund", "return", "paisa wapas"]
STATUS = ["where is", "status", "track", "kahan", "kidhar", "ekkada"]
QUESTION = ["how many days", "how long", "how much", "cash on delivery", "cod", "can i", "do you", "kitne din", "kab tak", "kya "]


def _has(text: str, words: list[str]) -> bool:
    return any(w in text for w in words)


def _keyword_intent(text: str, has_oid: bool) -> str | None:
    """Intent of one message from keywords alone; None when nothing matches."""
    low = text.lower()
    if _has(low, ESCALATE):
        return "escalate"
    if not has_oid and (_has(low, QUESTION) or "?" in text) and not _has(low, STATUS):
        return "faq"
    if _has(low, CANCEL):
        return "cancel"
    if _has(low, REFUND):
        return "refund"
    if _has(low, STATUS):
        return "status" if has_oid else "ask_order"
    if _has(low, QUESTION):
        return "faq"
    return None


class RuleBackend(LLMBackend):
    name = "baseline"

    def chat(self, system, messages, tools):
        last_user = max(i for i, m in enumerate(messages) if m["role"] == "user")
        user_texts = [m["content"] for m in messages if m["role"] == "user"]
        latest = user_texts[-1]
        convo = " ".join(user_texts)
        turn_tools = [m for m in messages[last_user + 1 :] if m["role"] == "tool"]

        oids = ORDER_RE.findall(convo)
        oid = oids[-1].upper() if oids else None

        # Phone digits count only if they were given after the order was last mentioned,
        # so a new order id never reuses digits that were given for an earlier order.
        start = 0
        for i, text in enumerate(user_texts):
            if oid and oid in text.upper():
                start = i
        l4s = L4_RE.findall(" ".join(user_texts[start:]))
        l4 = l4s[-1] if l4s else None

        # The latest message decides the intent. Only a bare follow-up (an order id or phone
        # digits with no request words) continues the earlier request.
        intent = _keyword_intent(latest, oid is not None)
        if intent is None and (ORDER_RE.search(latest) or L4_RE.search(latest)):
            for earlier in reversed(user_texts[:-1]):
                intent = _keyword_intent(earlier, oid is not None)
                if intent:
                    break
        intent = intent or "unknown"

        # Orders the customer has already verified, from earlier verify_customer results.
        verified = {
            json.loads(m["content"]).get("order_id")
            for m in messages
            if m["role"] == "tool" and m["name"] == "verify_customer" and json.loads(m["content"]).get("ok")
        }

        if turn_tools:
            name, res = (turn_tools[-1]["name"], json.loads(turn_tools[-1]["content"]))
            return self._after_tool(name, res, intent, oid)
        return self._first_step(intent, oid, l4, latest, verified)

    # ---- helpers -------------------------------------------------------------------------
    @staticmethod
    def _call(name: str, **args) -> LLMResponse:
        return LLMResponse(tool_calls=[ToolCall(id=uuid.uuid4().hex[:8], name=name, args=args)])

    @staticmethod
    def _say(text: str) -> LLMResponse:
        return LLMResponse(text=text)

    def _first_step(self, intent, oid, l4, latest, verified):
        if intent == "escalate":
            return self._call("escalate_to_human", reason="customer_request", summary=latest[:200])
        if intent == "ask_order":
            return self._say("Please share your order id?")
        if intent in ("cancel", "refund"):
            if not oid:
                return self._say("Please share your order id?")
            if oid not in verified:
                if not l4:
                    return self._say("Please share the last 4 digits of your phone number?")
                return self._call("verify_customer", order_id=oid, phone_last4=l4)
            if intent == "cancel":
                return self._call("cancel_order", order_id=oid)
            return self._call("initiate_refund", order_id=oid, reason="customer request")
        if intent == "status":
            return self._call("get_order_status", order_id=oid)
        if intent == "faq":
            return self._call("search_kb", query=latest)
        return self._call("escalate_to_human", reason="unrecognised_request", summary=latest[:200])

    def _after_tool(self, name, res, intent, oid):
        if name == "search_kb":
            if res.get("results"):
                top = res["results"][0]
                return self._say(f"{top['text']} [{top['id']}]")
            return self._say("Sorry, I could not find that.")
        if name == "get_order_status":
            if not res.get("ok"):
                return self._say("Sorry, I could not find that order.")
            extra = f" Expected in {res['eta']}." if res.get("eta") else ""
            return self._say(f"Your order {res['order_id']} is {res['status']}.{extra}")
        if name == "verify_customer":
            if not res.get("ok"):
                return self._say("Sorry, those digits do not match our records.")
            if intent == "cancel":
                return self._call("cancel_order", order_id=oid)
            return self._call("initiate_refund", order_id=oid, reason="customer request")
        if name == "cancel_order":
            return self._say(f"Your order {oid} has been cancelled." if res.get("ok") else f"Sorry, I cannot cancel it. {res.get('message', '')}")
        if name == "initiate_refund":
            if res.get("ok"):
                return self._say(f"Your refund of Rs {res['refund_amount']} has been started. It takes {res['eta']}.")
            if res.get("error") in ("REFUND_WINDOW_EXPIRED", "AMOUNT_OVER_LIMIT"):
                return self._call("escalate_to_human", reason=res["error"], summary=f"Refund request for {oid} needs human review.")
            return self._say(f"Sorry, I cannot refund this. {res.get('message', '')}")
        if name == "escalate_to_human":
            return self._say(f"I have passed this to a human agent. Ticket {res.get('ticket', '')}.")
        return self._say("Sorry, something went wrong.")
