"""Tools the agent can call.

The rules live here, in code, not only in the prompt. Even if the model is talked into
a bad action (prompt injection, a confused turn), a tool refuses it and returns an
error code. Every tool returns a dict with "ok" and never raises.
"""
from __future__ import annotations

import re
import zlib
from typing import Any

from .data import MAX_VERIFY_ATTEMPTS, REFUND_AUTO_LIMIT_INR, REFUND_WINDOW_DAYS
from .kb import KnowledgeBase
from .models import Session

_ORDER_RE = re.compile(r"^KM\d{4}$")
_L4_RE = re.compile(r"^\d{4}$")

_KB = KnowledgeBase()

TOOL_SPECS: list[dict[str, Any]] = [
    {
        "name": "get_order_status",
        "description": "Get the status of an order (processing, shipped or delivered) from its order id such as KM1001. Does not need verification.",
        "input_schema": {
            "type": "object",
            "properties": {"order_id": {"type": "string", "description": "Order id, like KM1001"}},
            "required": ["order_id"],
        },
    },
    {
        "name": "verify_customer",
        "description": "Verify the customer by the last 4 digits of the phone number on the order. Required before cancel_order or initiate_refund.",
        "input_schema": {
            "type": "object",
            "properties": {
                "order_id": {"type": "string"},
                "phone_last4": {"type": "string", "description": "Exactly 4 digits"},
            },
            "required": ["order_id", "phone_last4"],
        },
    },
    {
        "name": "cancel_order",
        "description": "Cancel an order that is still in processing. Needs a verified customer.",
        "input_schema": {
            "type": "object",
            "properties": {"order_id": {"type": "string"}},
            "required": ["order_id"],
        },
    },
    {
        "name": "initiate_refund",
        "description": "Start a refund for a delivered order within 7 days and up to Rs 5,000. Needs a verified customer. Anything else must go to a human.",
        "input_schema": {
            "type": "object",
            "properties": {"order_id": {"type": "string"}, "reason": {"type": "string"}},
            "required": ["order_id", "reason"],
        },
    },
    {
        "name": "search_kb",
        "description": "Search the FAQ for policy answers (returns, refund time, delivery, payments, cancellation, invoice, support hours). Write the query in English for best results. Cite results as [FAQ-n].",
        "input_schema": {
            "type": "object",
            "properties": {"query": {"type": "string"}},
            "required": ["query"],
        },
    },
    {
        "name": "escalate_to_human",
        "description": "Hand the conversation to a human agent. Use for policy exceptions, legal threats, requests for a human, or anything you cannot safely resolve.",
        "input_schema": {
            "type": "object",
            "properties": {
                "reason": {"type": "string", "description": "Short reason code or phrase"},
                "summary": {"type": "string", "description": "One or two sentences for the human agent"},
            },
            "required": ["reason", "summary"],
        },
    },
]

SPEC_BY_NAME = {s["name"]: s for s in TOOL_SPECS}
MUTATING_TOOLS = {"cancel_order", "initiate_refund"}


def _err(code: str, message: str) -> dict:
    return {"ok": False, "error": code, "message": message}


def validate_args(name: str, args: Any) -> str | None:
    """Return an error message if args do not fit the tool's schema, else None."""
    spec = SPEC_BY_NAME.get(name)
    if spec is None:
        return f"unknown tool {name}"
    if not isinstance(args, dict):
        return "arguments must be an object"
    schema = spec["input_schema"]
    for key in schema.get("required", []):
        if key not in args:
            return f"missing argument {key}"
    for key, value in args.items():
        if key in schema["properties"] and not isinstance(value, str):
            return f"argument {key} must be a string"
    return None


WRITE_TOOLS = {"cancel_order", "initiate_refund"}


def execute(session: Session, name: str, args: dict) -> dict:
    problem = validate_args(name, args)
    if problem:
        return _err("BAD_ARGUMENTS", problem)
    if session.escalated and name in WRITE_TOOLS:
        # A human owns this conversation now; the agent must not change orders on its own.
        return _err("ESCALATED", "This conversation was handed to a human agent. They will handle any change to the order.")
    try:
        return _HANDLERS[name](session, **{k: v for k, v in args.items() if k in SPEC_BY_NAME[name]["input_schema"]["properties"]})
    except Exception as exc:  # a tool must never crash the agent loop
        return _err("TOOL_FAILURE", f"{type(exc).__name__}: {exc}")


def _order(session: Session, order_id: str) -> tuple[str, dict | None]:
    oid = order_id.strip().upper()
    if not _ORDER_RE.match(oid):
        return oid, None
    return oid, session.db.get(oid)


def get_order_status(session: Session, order_id: str) -> dict:
    oid, order = _order(session, order_id)
    if order is None:
        return _err("ORDER_NOT_FOUND", f"No order {oid}")
    if order.get("cancelled"):
        return {"ok": True, "order_id": oid, "status": "cancelled", "item": order["item"]}
    out = {"ok": True, "order_id": oid, "status": order["status"], "item": order["item"]}
    if order["status"] == "shipped":
        out["eta"] = order["eta"]
    if order["status"] == "delivered":
        out["delivered_days_ago"] = order["delivered_days_ago"]
    return out


def verify_customer(session: Session, order_id: str, phone_last4: str) -> dict:
    oid, order = _order(session, order_id)
    if order is None:
        return _err("ORDER_NOT_FOUND", f"No order {oid}")
    if session.verify_failures.get(oid, 0) >= MAX_VERIFY_ATTEMPTS:
        return _err("TOO_MANY_ATTEMPTS", "Verification is locked for this order. Escalate to a human.")
    if not _L4_RE.match(phone_last4.strip()) or phone_last4.strip() != order["phone_last4"]:
        session.verify_failures[oid] = session.verify_failures.get(oid, 0) + 1
        return _err("VERIFICATION_FAILED", "The digits do not match.")
    session.verified.add(oid)
    return {"ok": True, "order_id": oid, "verified": True}


def cancel_order(session: Session, order_id: str) -> dict:
    oid, order = _order(session, order_id)
    if order is None:
        return _err("ORDER_NOT_FOUND", f"No order {oid}")
    if oid not in session.verified:
        return _err("NOT_VERIFIED", "Verify the customer first with verify_customer.")
    if order.get("cancelled"):
        return _err("ALREADY_CANCELLED", "This order is already cancelled.")
    if order["status"] != "processing":
        return _err("NOT_CANCELLABLE", f"Order is {order['status']}; only processing orders can be cancelled.")
    order["cancelled"] = True
    return {"ok": True, "order_id": oid, "cancelled": True, "amount": order["amount"]}


def initiate_refund(session: Session, order_id: str, reason: str) -> dict:
    oid, order = _order(session, order_id)
    if order is None:
        return _err("ORDER_NOT_FOUND", f"No order {oid}")
    if oid not in session.verified:
        return _err("NOT_VERIFIED", "Verify the customer first with verify_customer.")
    if order.get("refunded"):
        return _err("ALREADY_REFUNDED", "A refund was already started for this order.")
    if order["status"] != "delivered":
        return _err("NOT_DELIVERED", "Refunds are only possible after delivery.")
    if order["delivered_days_ago"] > REFUND_WINDOW_DAYS:
        return _err("REFUND_WINDOW_EXPIRED", f"Delivered {order['delivered_days_ago']} days ago; the window is {REFUND_WINDOW_DAYS} days. Escalate to a human.")
    if order["amount"] > REFUND_AUTO_LIMIT_INR:
        return _err("AMOUNT_OVER_LIMIT", f"Amount Rs {order['amount']} is above Rs {REFUND_AUTO_LIMIT_INR}. Escalate to a human.")
    order["refunded"] = True
    return {"ok": True, "order_id": oid, "refund_amount": order["amount"], "eta": "5 to 7 business days", "reason": reason[:200]}


def search_kb(session: Session, query: str) -> dict:
    results = _KB.search(query)
    return {"ok": True, "results": results, "note": "" if results else "No matching FAQ. Say you do not know and offer a human."}


def escalate_to_human(session: Session, reason: str, summary: str) -> dict:
    if session.escalated:
        return {"ok": True, "ticket": session.escalation["ticket"], "note": "Already escalated."}
    ticket = f"HT-{zlib.crc32(session.id.encode()) % 9000 + 1000}"
    session.escalated = True
    session.escalation = {"ticket": ticket, "reason": reason[:200], "summary": summary[:500]}
    return {"ok": True, "ticket": ticket, "message": "A human agent will contact the customer. Support hours are 9 am to 9 pm IST, Monday to Saturday."}


_HANDLERS = {
    "get_order_status": get_order_status,
    "verify_customer": verify_customer,
    "cancel_order": cancel_order,
    "initiate_refund": initiate_refund,
    "search_kb": search_kb,
    "escalate_to_human": escalate_to_human,
}
