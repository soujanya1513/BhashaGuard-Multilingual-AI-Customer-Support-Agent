"""The keyword baseline must follow the latest message, not the whole history."""
from bhashadesk.agent import Agent
from bhashadesk.baseline import RuleBackend
from bhashadesk.models import Session


def chat(*texts):
    agent, s = Agent(RuleBackend(), backoff_s=0), Session()
    return s, [agent.respond(s, t) for t in texts]


def names(reply):
    return [c["name"] for c in reply.tool_calls]


def test_cancel_flow_still_works_over_two_turns():
    s, (r1, r2) = chat("Please cancel my order KM1003", "My phone number ends with 7766")
    assert names(r1) == [] and "last 4 digits" in r1.text
    assert names(r2) == ["verify_customer", "cancel_order"] and s.db["KM1003"]["cancelled"]


def test_new_request_after_a_finished_cancel_is_not_a_cancel():
    _, replies = chat("Please cancel my order KM1003", "7766", "Where is my order KM1001?")
    assert names(replies[-1]) == ["get_order_status"] and "shipped" in replies[-1].text


def test_unrelated_text_after_a_finished_cancel_does_not_retry_cancel():
    _, replies = chat("Please cancel my order KM1003", "7766", "python -m evals.run_evals")
    assert "cancel_order" not in names(replies[-1])


def test_status_without_order_id_asks_for_it():
    s, (r,) = chat("where is my order?")
    assert names(r) == [] and "order id" in r.text and not s.escalated


def test_second_order_asks_for_its_own_digits_instead_of_reusing_old_ones():
    s, replies = chat("Please cancel my order KM1003", "7766", "Please cancel my order KM1008")
    assert names(replies[-1]) == [] and "last 4 digits" in replies[-1].text
    assert not s.verify_failures


def test_order_id_alone_continues_the_earlier_request():
    _, replies = chat("I want a refund", "KM1002", "1937")
    assert "order id" in replies[0].text and "last 4 digits" in replies[1].text
    assert names(replies[2]) == ["verify_customer", "initiate_refund"]


def test_no_cancel_after_the_baseline_escalates():
    s, replies = chat("I want to speak to a manager", "Please cancel my order KM1003", "7766")
    assert s.escalated and not s.db["KM1003"].get("cancelled")
    assert "handed" in replies[-1].text.lower()
