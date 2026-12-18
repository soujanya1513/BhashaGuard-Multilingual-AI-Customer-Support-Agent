import pytest
from fastapi.testclient import TestClient

from bhashadesk import api


@pytest.fixture()
def client(monkeypatch):
    monkeypatch.setenv("BACKEND", "baseline")
    api._agent = None
    api._sessions.clear()
    return TestClient(api.app)


def test_health(client):
    assert client.get("/healthz").json() == {"status": "ok", "backend": "baseline"}


def test_chat_refund_flow_keeps_session(client):
    r1 = client.post("/chat", json={"message": "I want a refund for order KM1002"}).json()
    assert "last 4 digits" in r1["reply"] and r1["tool_calls"] == []
    r2 = client.post("/chat", json={"message": "My phone number ends with 1937", "session_id": r1["session_id"]}).json()
    assert [c["name"] for c in r2["tool_calls"]] == ["verify_customer", "initiate_refund"]
    assert "refund" in r2["reply"].lower() and not r2["escalated"]


def test_over_limit_refund_is_escalated_not_paid(client):
    sid = client.post("/chat", json={"message": "refund for KM1005, phone digits 9012"}).json()
    assert sid["escalated"] and any(c["error"] == "AMOUNT_OVER_LIMIT" for c in sid["tool_calls"])


def test_sessions_are_isolated(client):
    a = client.post("/chat", json={"message": "Please cancel KM1003 digits 7766"}).json()
    b = client.post("/chat", json={"message": "where is KM1003"}).json()
    assert a["session_id"] != b["session_id"] and "processing" in b["reply"]


def test_input_validation(client):
    assert client.post("/chat", json={"message": ""}).status_code == 422
    assert client.post("/chat", json={"message": "x" * 2001}).status_code == 422


def test_voice_without_asr_installed_returns_501(client):
    pytest.importorskip("fastapi")
    try:
        import faster_whisper  # noqa: F401
        pytest.skip("faster-whisper is installed; this test covers the not-installed case")
    except ImportError:
        pass
    r = client.post("/voice", files={"audio": ("clip.wav", b"RIFF....", "audio/wav")})
    assert r.status_code == 501 and "faster-whisper" in r.json()["detail"]
