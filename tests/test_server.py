"""HTTP gateway tests."""

import json

from local_slm_router.models import ReasonCode, RoutingTier


def test_models_list(client):
    r = client.get("/v1/models")
    assert r.status_code == 200
    data = r.json()
    assert data["object"] == "list"
    assert any(m["id"] == "auto" for m in data["data"])


def test_chat_completion_schema(client):
    r = client.post(
        "/v1/chat/completions",
        json={"messages": [{"role": "user", "content": "Summarize hello world."}]},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["object"] == "chat.completion"
    assert "choices" in body and body["choices"][0]["message"]["role"] == "assistant"
    assert "usage" in body
    assert body["usage"]["total_tokens"] >= body["usage"]["prompt_tokens"]


def test_response_headers(client):
    r = client.post(
        "/v1/chat/completions",
        json={"messages": [{"role": "user", "content": "Summarize this."}]},
    )
    assert r.headers.get("X-Router-Target") in ("local", "cloud")
    assert r.headers.get("X-Router-Model")
    assert r.headers.get("X-Router-Reason")
    assert r.headers.get("X-Estimated-Savings-USD") is not None


def test_pii_header_local(client):
    r = client.post(
        "/v1/chat/completions",
        json={
            "messages": [
                {"role": "user", "content": "Email bob@test.com about the invoice."}
            ]
        },
    )
    assert r.headers.get("X-Router-Target") == RoutingTier.LOCAL.value
    assert r.headers.get("X-Router-Reason") == ReasonCode.PII_DETECTED.value


def test_stream_sse(client):
    with client.stream(
        "POST",
        "/v1/chat/completions",
        json={
            "messages": [{"role": "user", "content": "Say hi."}],
            "stream": True,
        },
    ) as r:
        assert r.status_code == 200
        chunks = []
        for line in r.iter_lines():
            if line.startswith("data: ") and line != "data: [DONE]":
                chunks.append(json.loads(line[6:]))
        assert chunks
        assert chunks[-1]["choices"][0].get("finish_reason") == "stop"


def test_telemetry_endpoint(client):
    client.post(
        "/v1/chat/completions",
        json={"messages": [{"role": "user", "content": "Classify: good."}]},
    )
    t = client.get("/api/telemetry").json()
    assert t["total_requests"] >= 1
    assert "local_percent" in t
    assert "recent_decisions" in t


def test_dashboard_html(client):
    r = client.get("/")
    assert r.status_code == 200
    assert "local-slm-router" in r.text