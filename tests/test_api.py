import pytest
from fastapi.testclient import TestClient

import app.main as main
from app.auth.dependencies import get_current_user
from app.database import create_table, upsert_user



@pytest.fixture(scope="module", autouse=True)
def users():
    create_table()
    a = upsert_user(github_id=1, login="alice", email=None, name="Alice", avatar_url="")
    b = upsert_user(github_id=2, login="bob", email=None, name="Bob", avatar_url="")
    return {"a": a, "b": b}


@pytest.fixture
def as_user(users):
    def _login(key):
        main.app.dependency_overrides[get_current_user] = lambda: users[key]
    yield _login
    main.app.dependency_overrides.clear()


@pytest.fixture
def agent_calls(monkeypatch):
    """Replace the LLM agent; record the messages it was given."""
    calls: list[list] = []

    def fake_run_agent(messages):
        calls.append(messages)
        # Echo the placeholder back, as a real model would when it refers to the user.
        return "Hello <PERSON_1>, noted.", "llm", []

    monkeypatch.setattr(main, "run_agent_traced", fake_run_agent)
    return calls


client = TestClient(main.app)


def test_ask_requires_auth():
    assert client.post("/ask", json={"query": "hi"}).status_code == 401


def test_llm_never_sees_raw_pii_in_history(as_user, agent_calls):
    as_user("a")
    first = client.post("/ask", json={"query": "I'm John Smith, mail me at js@corp.io"})
    assert first.status_code == 200
    body = first.json()
    # The user gets their real name back, and that is what is stored.
    assert body["answer"] == "Hello John Smith, noted."

    second = client.post(
        "/ask",
        json={"query": "What did I say my email was?", "conversation_id": body["conversation_id"]},
    )
    assert second.status_code == 200

    sent_to_llm = " ".join(m.content for m in agent_calls[1])
    assert "John Smith" not in sent_to_llm
    assert "js@corp.io" not in sent_to_llm
    assert "<PERSON_1>" in sent_to_llm and "<EMAIL_ADDRESS_1>" in sent_to_llm


def test_history_is_isolated_per_user(as_user, agent_calls):
    as_user("a")
    conv = client.post("/ask", json={"query": "private question"}).json()["conversation_id"]

    as_user("b")
    assert client.get(f"/history/{conv}").status_code == 404
    assert client.delete(f"/history/{conv}").status_code == 404
    assert all(c["conversation_id"] != conv for c in client.get("/history").json())

    as_user("a")
    assert client.get(f"/history/{conv}").status_code == 200
    assert client.delete(f"/history/{conv}").status_code == 200
    assert client.get(f"/history/{conv}").status_code == 404


def test_agent_failure_does_not_leak_internals(as_user, monkeypatch):
    as_user("a")

    def boom(_):
        raise RuntimeError("Cannot reach Ollama at http://10.0.0.5:11434")

    monkeypatch.setattr(main, "run_agent_traced", boom)
    resp = client.post("/ask", json={"query": "hi"})
    assert resp.status_code == 500
    assert "10.0.0.5" not in resp.text


def test_profanity_is_blocked_before_the_agent(as_user, agent_calls):
    as_user("a")
    resp = client.post("/ask", json={"query": "what the fuck"})
    assert resp.json()["source"] == "moderation"
    assert agent_calls == []
