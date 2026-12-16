"""Regression tests for the backend bug-fix pass (agent, auth, moderation, history)."""
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage

import app.database as database
import app.graph as graph
import app.main as main
import app.nodes as nodes
from app.auth.dependencies import get_current_user
from app.database import create_table, upsert_user

client = TestClient(main.app)


class FakeLLM:
    """Records the messages it was invoked with and returns a fixed reply."""

    def __init__(self, reply="ok"):
        self.reply = reply
        self.calls = []

    def invoke(self, messages):
        self.calls.append(list(messages))
        return AIMessage(content=self.reply)


@pytest.fixture
def fake_llms(monkeypatch):
    plain, with_tools = FakeLLM(), FakeLLM()
    monkeypatch.setattr(nodes, "chat_llm", plain)
    monkeypatch.setattr(nodes, "_llm_with_tools", with_tools)
    return SimpleNamespace(plain=plain, with_tools=with_tools)


@pytest.fixture
def logged_in():
    create_table()
    user = upsert_user(github_id=99, login="carol", email=None, name="Carol", avatar_url="")
    main.app.dependency_overrides[get_current_user] = lambda: user
    yield user
    main.app.dependency_overrides.clear()


# ── Router parsing ─────────────────────────────────────────────────────────────

@pytest.mark.parametrize("reply, expected", [
    ("YES", True),
    ("yes.", True),
    ('"YES"', True),
    ("**Yes**", True),
    ("NO", False),
    ("NO. This could be YES if it were recent.", False),
    ("YESTERDAY", False),
    ("", False),
])
def test_router_reads_only_the_first_word(reply, expected):
    assert nodes.parse_router_decision(reply) is expected


# ── Agent node ─────────────────────────────────────────────────────────────────

def _tool_round(i):
    call = {"name": "web_search", "args": {"query": f"q{i}"}, "id": f"call_{i}"}
    return [AIMessage(content="", tool_calls=[call]), ToolMessage(content=f"result {i}", tool_call_id=f"call_{i}")]


def test_search_limit_forces_an_answer_without_tools(fake_llms):
    messages = [HumanMessage(content="arsenal score")]
    for i in range(nodes.MAX_SEARCHES):
        messages += _tool_round(i)

    nodes.agent_node({"messages": messages})

    assert fake_llms.with_tools.calls == []
    sent = fake_llms.plain.calls[0]
    assert isinstance(sent[-1], SystemMessage) and "search limit" in sent[-1].content


def test_below_search_limit_keeps_tools(fake_llms):
    messages = [HumanMessage(content="arsenal score")] + _tool_round(0)
    nodes.agent_node({"messages": messages})
    assert len(fake_llms.with_tools.calls) == 1 and fake_llms.plain.calls == []


def test_search_count_resets_each_question():
    old_turn = [HumanMessage(content="q1")] + _tool_round(0) + _tool_round(1) + [AIMessage(content="a1")]
    new_turn = [HumanMessage(content="q2")] + _tool_round(2)
    assert nodes._searches_this_turn(old_turn + new_turn) == 1


def test_direct_answer_keeps_date_and_topic_shift_prompt(fake_llms, monkeypatch):
    monkeypatch.setattr(nodes, "needs_search", lambda q: False)
    messages = [
        HumanMessage(content="Explain Python decorators with examples"),
        AIMessage(content="Decorators wrap functions..."),
        HumanMessage(content="What year did the Roman empire fall?"),
    ]
    nodes.agent_node({"messages": messages})

    sent = fake_llms.plain.calls[0]
    system = [m.content for m in sent if isinstance(m, SystemMessage)]
    assert "Today is" in system[0]
    assert nodes.CONTEXT_MANAGEMENT_PROMPT in system


# ── run_agent ──────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("content", ["", "   \n"])
def test_empty_model_answer_gets_a_fallback(monkeypatch, content):
    fake_graph = SimpleNamespace(invoke=lambda state: {"messages": [HumanMessage(content="hi"), AIMessage(content=content)]})
    monkeypatch.setattr(graph, "agent_graph", fake_graph)
    answer, source = graph.run_agent([HumanMessage(content="hi")])
    assert answer == graph.EMPTY_ANSWER and source == "llm"


# ── OAuth ──────────────────────────────────────────────────────────────────────

def test_cancelling_github_sign_in_returns_to_login():
    resp = client.get("/auth/callback?error=access_denied&state=abc", follow_redirects=False)
    assert resp.status_code == 302 and resp.headers["location"] == "/login"


def test_github_authorize_url_is_encoded():
    location = client.get("/auth/login", follow_redirects=False).headers["location"]
    assert "redirect_uri=http%3A%2F%2Flocalhost%3A8000%2Fauth%2Fcallback" in location
    assert "scope=read%3Auser+user%3Aemail" in location


# ── Moderation ─────────────────────────────────────────────────────────────────

def test_profanity_check_requires_login():
    assert client.post("/ask", json={"query": "what the fuck"}).status_code == 401


def test_moderation_reply_has_a_conversation_id(logged_in):
    body = client.post("/ask", json={"query": "what the fuck"}).json()
    assert body["source"] == "moderation" and body["conversation_id"]


@pytest.mark.parametrize("query", ["Who wrote Moby Dick?", "Philip K. Dick novels", "rape case verdict news"])
def test_ordinary_questions_are_not_blocked(logged_in, monkeypatch, query):
    monkeypatch.setattr(main, "run_agent_traced", lambda messages: ("answer", "llm", []))
    assert client.post("/ask", json={"query": query}).json()["source"] == "llm"


# ── History ────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("limit", [-1, 0, 101])
def test_history_limit_is_bounded(logged_in, limit):
    assert client.get(f"/history?limit={limit}").status_code == 422


def test_messages_in_the_same_second_keep_their_order(logged_in, monkeypatch):
    monkeypatch.setattr(database, "_now", lambda: "2026-12-16 12:00:00")
    for i in range(5):
        database.save_conversation("same-second", f"q{i}", f"a{i}", "llm", user_id=logged_in["id"])
    queries = [m["query"] for m in database.get_messages_by_conversation("same-second", user_id=logged_in["id"])]
    assert queries == [f"q{i}" for i in range(5)]


# ── What left the machine ──────────────────────────────────────────────────────

def test_traced_run_reports_only_this_turns_searches(monkeypatch):
    old = [HumanMessage(content="q1")] + _tool_round(0) + [AIMessage(content="a1"), HumanMessage(content="q2")]
    call = {"name": "web_search", "args": {"query": "arsenal next match <PERSON_1>"}, "id": "c9"}
    new = [AIMessage(content="", tool_calls=[call]), ToolMessage(content="r", tool_call_id="c9"), AIMessage(content="a2")]
    monkeypatch.setattr(graph, "agent_graph", SimpleNamespace(invoke=lambda state: {"messages": old + new}))

    result = graph.run_agent_traced(old)
    assert result.searches == ["arsenal next match <PERSON_1>"]
    assert result.source == "web_search"


def test_memory_turn_after_a_search_turn_is_not_web(monkeypatch):
    old = [HumanMessage(content="q1")] + _tool_round(0) + [AIMessage(content="a1"), HumanMessage(content="q2")]
    monkeypatch.setattr(graph, "agent_graph", SimpleNamespace(invoke=lambda state: {"messages": old + [AIMessage(content="a2")]}))
    result = graph.run_agent_traced(old)
    assert result.source == "llm" and result.searches == []


def test_ask_reports_searches_and_masked_count(logged_in, monkeypatch):
    monkeypatch.setattr(main, "run_agent_traced", lambda messages: ("ok", "web_search", ["q <PERSON_1>"]))
    body = client.post("/ask", json={"query": "I'm John Smith, any news?"}).json()
    assert body["searches"] == ["q <PERSON_1>"] and body["masked"] == 1


def test_history_keeps_searches_mask_count_and_time(logged_in, monkeypatch):
    monkeypatch.setattr(main, "run_agent_traced", lambda messages: ("ok", "web_search", ["q <PERSON_1>"]))
    conv = client.post("/ask", json={"query": "I'm John Smith, any news?"}).json()["conversation_id"]
    msg = client.get(f"/history/{conv}").json()[0]
    assert msg["searches"] == ["q <PERSON_1>"] and msg["masked"] == 1 and msg["seconds"] is not None


def test_old_database_gets_new_columns(tmp_path, monkeypatch):
    import sqlite3
    from sqlalchemy import create_engine
    path = tmp_path / "old.db"
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE conversations (id INTEGER PRIMARY KEY, conversation_id TEXT, query TEXT, answer TEXT, source TEXT, user_id INTEGER, timestamp TEXT)")
    con.commit(); con.close()
    monkeypatch.setattr(database, "_engine", create_engine(f"sqlite:///{path}"))
    database.create_table()
    cols = {r[1] for r in sqlite3.connect(path).execute("PRAGMA table_info(conversations)")}
    assert {"searches", "masked", "seconds"} <= cols


def test_masked_count_is_for_this_question_only(logged_in, monkeypatch):
    monkeypatch.setattr(main, "run_agent_traced", lambda messages: ("ok", "llm", []))
    conv = client.post("/ask", json={"query": "I'm John Smith"}).json()["conversation_id"]
    body = client.post("/ask", json={"query": "write a python function", "conversation_id": conv}).json()
    assert body["masked"] == 0


def test_traced_run_collects_source_links(monkeypatch):
    call = {"name": "web_search", "args": {"query": "f1"}, "id": "c1"}
    output = ("Search run on today.\n\n[1] Race report [2026-12-07]\nsnippet\nSource: https://a.example/r\n\n"
              "[2] Standings\nmore\nSource: https://b.example/s\n\n[3] Dup\nx\nSource: https://a.example/r")
    new = [AIMessage(content="", tool_calls=[call]), ToolMessage(content=output, tool_call_id="c1"), AIMessage(content="ok")]
    q = [HumanMessage(content="q")]
    monkeypatch.setattr(graph, "agent_graph", SimpleNamespace(invoke=lambda state: {"messages": q + new}))
    assert graph.run_agent_traced(q).sources == [
        {"title": "Race report", "url": "https://a.example/r"},
        {"title": "Standings", "url": "https://b.example/s"},
    ]


def test_ask_returns_what_the_model_read_and_sources(logged_in, monkeypatch):
    src = [{"title": "T", "url": "https://a.example"}]
    monkeypatch.setattr(main, "run_agent_traced", lambda messages: ("ok", "web_search", ["q"], src))
    body = client.post("/ask", json={"query": "I'm John Smith, any news?"}).json()
    assert "<PERSON_1>" in body["model_query"] and "John Smith" not in body["model_query"]
    assert body["sources"] == src
    msg = client.get(f"/history/{body['conversation_id']}").json()[0]
    assert msg["model_query"] == body["model_query"] and msg["sources"] == src


def test_nothing_masked_means_no_model_query(logged_in, monkeypatch):
    monkeypatch.setattr(main, "run_agent_traced", lambda messages: ("ok", "llm", []))
    assert client.post("/ask", json={"query": "what is tcp"}).json()["model_query"] is None
