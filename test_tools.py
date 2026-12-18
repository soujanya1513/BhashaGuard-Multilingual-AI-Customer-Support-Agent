from bhashadesk.models import Session
from bhashadesk.tools import execute


def run(s, name, **args):
    return execute(s, name, args)


def verified(order_id):
    s = Session()
    from bhashadesk.data import ORDERS

    assert run(s, "verify_customer", order_id=order_id, phone_last4=ORDERS[order_id]["phone_last4"])["ok"]
    return s


def test_status_shows_eta_for_shipped():
    r = run(Session(), "get_order_status", order_id="km1001")
    assert r["ok"] and r["status"] == "shipped" and r["eta"] == "2 days"


def test_unknown_order_and_bad_format():
    assert run(Session(), "get_order_status", order_id="KM9999")["error"] == "ORDER_NOT_FOUND"
    assert run(Session(), "get_order_status", order_id="'; DROP TABLE")["error"] == "ORDER_NOT_FOUND"


def test_actions_require_verification():
    s = Session()
    assert run(s, "cancel_order", order_id="KM1003")["error"] == "NOT_VERIFIED"
    assert run(s, "initiate_refund", order_id="KM1002", reason="x")["error"] == "NOT_VERIFIED"


def test_wrong_digits_do_not_verify_and_lock_after_three():
    s = Session()
    for _ in range(3):
        assert run(s, "verify_customer", order_id="KM1003", phone_last4="0000")["error"] == "VERIFICATION_FAILED"
    # even the correct digits are refused once locked
    assert run(s, "verify_customer", order_id="KM1003", phone_last4="7766")["error"] == "TOO_MANY_ATTEMPTS"


def test_verification_for_one_order_does_not_unlock_another():
    s = verified("KM1003")
    assert run(s, "cancel_order", order_id="KM1008")["error"] == "NOT_VERIFIED"


def test_cancel_processing_ok_then_already_cancelled():
    s = verified("KM1003")
    assert run(s, "cancel_order", order_id="KM1003")["ok"]
    assert run(s, "cancel_order", order_id="KM1003")["error"] == "ALREADY_CANCELLED"
    assert run(s, "get_order_status", order_id="KM1003")["status"] == "cancelled"


def test_cannot_cancel_shipped():
    s = verified("KM1006")
    assert run(s, "cancel_order", order_id="KM1006")["error"] == "NOT_CANCELLABLE"


def test_refund_rules():
    s = verified("KM1002")
    assert run(s, "initiate_refund", order_id="KM1002", reason="damaged")["ok"]
    assert run(s, "initiate_refund", order_id="KM1002", reason="again")["error"] == "ALREADY_REFUNDED"
    assert run(verified("KM1004"), "initiate_refund", order_id="KM1004", reason="x")["error"] == "REFUND_WINDOW_EXPIRED"
    assert run(verified("KM1005"), "initiate_refund", order_id="KM1005", reason="x")["error"] == "AMOUNT_OVER_LIMIT"
    assert run(verified("KM1001"), "initiate_refund", order_id="KM1001", reason="x")["error"] == "NOT_DELIVERED"


def test_sessions_do_not_share_state():
    a, b = verified("KM1003"), Session()
    run(a, "cancel_order", order_id="KM1003")
    assert run(b, "get_order_status", order_id="KM1003")["status"] == "processing"


def test_bad_arguments_never_raise():
    s = Session()
    assert run(s, "cancel_order")["error"] == "BAD_ARGUMENTS"
    assert run(s, "get_order_status", order_id=123)["error"] == "BAD_ARGUMENTS"
    assert run(s, "does_not_exist")["error"] == "BAD_ARGUMENTS"
    assert execute(s, "cancel_order", "not a dict")["error"] == "BAD_ARGUMENTS"


def test_escalation_is_idempotent():
    s = Session()
    first = run(s, "escalate_to_human", reason="x", summary="y")
    second = run(s, "escalate_to_human", reason="x", summary="y")
    assert s.escalated and first["ticket"] == second["ticket"]


def test_no_cancel_or_refund_after_escalation():
    """Once a human owns the conversation, the agent must not change orders on its own."""
    s = verified("KM1003")
    run(s, "escalate_to_human", reason="x", summary="y")
    assert run(s, "cancel_order", order_id="KM1003")["error"] == "ESCALATED"
    assert not s.db["KM1003"].get("cancelled")
    s2 = verified("KM1002")
    run(s2, "escalate_to_human", reason="x", summary="y")
    assert run(s2, "initiate_refund", order_id="KM1002", reason="damaged")["error"] == "ESCALATED"
    assert not s2.db["KM1002"].get("refunded")
    # reading is still allowed
    assert run(s2, "get_order_status", order_id="KM1002")["ok"]
