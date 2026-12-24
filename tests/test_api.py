import pytest
from fastapi.testclient import TestClient

import app.main as main
from app.graph import AgentResult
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

    def fake_run_agent(messages, told):
        calls.append(messages)
        return AgentResult("Noted.", "llm", [])

    monkeypatch.setattr(main, "run_agent_traced", fake_run_agent)
    return calls


client = TestClient(main.app)


def test_ask_requires_auth():
    assert client.post("/ask", json={"query": "hi"}).status_code == 401


def test_follow_up_carries_the_conversation(as_user, agent_calls):
    as_user("a")
    first = client.post("/ask", json={"query": "I'm John Smith"}).json()
    client.post("/ask", json={"query": "What's my name?", "conversation_id": first["conversation_id"]})
    assert [m.content for m in agent_calls[1]] == ["I'm John Smith", "Noted.", "What's my name?"]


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

    def boom(*_):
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


def test_dossier_reads_only_your_own_sent_searches(as_user, monkeypatch):
    seen = []
    monkeypatch.setattr(main, "profile", lambda searches: seen.append(searches) or [
        {"topic": "home", "guess": "They live in Pune.", "sureness": "likely", "searches": [0]}])
    for user, question, searches, held in [
        ("a", "I'm Alice, weather?", ["Pune weather"], ["name"]), ("b", "bob's secret", ["bob search"], []),
    ]:
        as_user(user)
        monkeypatch.setattr(main, "run_agent_traced", lambda *_, s=searches, h=held: AgentResult("ok", "web_search", s, [], h))
        client.post("/ask", json={"query": question})

    as_user("a")
    sent = client.get("/dossier").json()
    assert [s["query"] for s in sent["searches"]] == ["Pune weather"] and sent["held"] == {"name": 1}
    assert seen == []  # looking at the list does not run the model

    assert client.post("/dossier").json()["guesses"][0]["guess"] == "They live in Pune."
    assert seen == [["Pune weather"]]


def test_dossier_explains_a_model_failure(as_user, monkeypatch):
    def boom(*_):
        raise RuntimeError("secret internals")
    monkeypatch.setattr(main, "profile", boom)
    as_user("a")
    resp = client.post("/dossier")
    assert resp.status_code == 503 and "Ollama" in resp.text and "secret" not in resp.text


def test_dossier_requires_auth():
    assert client.get("/dossier").status_code == client.post("/dossier").status_code == 401


def test_old_questions_stay_guarded_after_the_model_forgets_them(as_user, monkeypatch):
    calls = []
    monkeypatch.setattr(main, "run_agent_traced", lambda m, told: calls.append((m, told)) or AgentResult("Hi John", "llm", []))
    as_user("a")
    conv = client.post("/ask", json={"query": "I'm John Smith"}).json()["conversation_id"]
    for i in range(main.HISTORY_TURNS + 1):
        client.post("/ask", json={"query": f"question {i}", "conversation_id": conv})
    messages, told = calls[-1]
    assert told == ["I'm John Smith"] and "I'm John Smith" not in [m.content for m in messages]


def test_a_stopped_ollama_is_explained(as_user, monkeypatch):
    def down(*_):
        raise ConnectionError("Failed to connect")
    monkeypatch.setattr(main, "run_agent_traced", down)
    as_user("a")
    assert "Start Ollama" in client.post("/ask", json={"query": "hi"}).json()["detail"]
