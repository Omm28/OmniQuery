"""Regression tests for the backend bug-fix pass (agent, auth, moderation, history)."""
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage

import app.database as database
import app.graph as graph
import app.main as main
from app.graph import AgentResult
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


# ── Search or not ──────────────────────────────────────────────────────────────

@pytest.fixture
def sorter(monkeypatch):
    """The model's part of the decision, with a fixed answer."""
    llm = FakeLLM('{"kind": "fixed"}')
    monkeypatch.setattr(nodes, "_router", llm)
    return llm


@pytest.mark.parametrize("question", ["weather in Pune", "latest AI news", f"IPL {nodes.date.today().year} winner"])
def test_words_that_mean_now_search_without_asking_the_model(sorter, question):
    assert nodes.needs_search(question) is True and sorter.calls == []


@pytest.mark.parametrize("kind, expected", [("current", True), ("fixed", False), ("task", False)])
def test_other_questions_are_sorted_by_the_model(sorter, kind, expected):
    sorter.reply = f'{{"kind": "{kind}"}}'
    assert nodes.needs_search("capital of France") is expected


@pytest.mark.parametrize("questions, read", [
    (["Who runs the UK?", "what about Germany?"], "Who runs the UK? what about Germany?"),
    (["Who runs the UK?", "thanks, that helps"], "thanks, that helps"),
    (["Who runs the UK?", "Explain how photosynthesis works in plants"], "Explain how photosynthesis works in plants"),
    (["hi"], "hi"),
])
def test_follow_ups_are_read_with_the_question_before(questions, read):
    assert nodes._in_context(questions) == read


def test_not_knowing_allows_a_search_after_all(fake_llms, monkeypatch):
    monkeypatch.setattr(nodes, "needs_search", lambda q: False)
    fake_llms.plain.reply = "I don’t have information about Super Bowl LX."
    fake_llms.with_tools.reply = "searching"
    assert nodes.agent_node({"messages": [HumanMessage(content="Who won Super Bowl LX?")]})["messages"][0].content == "searching"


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


# ── run_agent_traced ──────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("content", ["", "   \n"])
def test_empty_model_answer_gets_a_fallback(monkeypatch, content):
    fake_graph = SimpleNamespace(invoke=lambda state: {"messages": [HumanMessage(content="hi"), AIMessage(content=content)]})
    monkeypatch.setattr(graph, "agent_graph", fake_graph)
    result = graph.run_agent_traced([HumanMessage(content="hi")])
    assert result.answer == graph.EMPTY_ANSWER and result.source == "llm"


# ── OAuth ──────────────────────────────────────────────────────────────────────

def test_cancelling_github_sign_in_returns_to_login():
    resp = client.get("/auth/callback?error=access_denied&state=abc", follow_redirects=False)
    assert resp.status_code == 302 and resp.headers["location"] == "/login"


def test_github_authorize_url_is_encoded():
    location = client.get("/auth/login", follow_redirects=False).headers["location"]
    assert "redirect_uri=http%3A%2F%2Flocalhost%3A8000%2Fauth%2Fcallback" in location
    assert "scope" not in location  # the public profile is enough


# ── Moderation ─────────────────────────────────────────────────────────────────

def test_profanity_check_requires_login():
    assert client.post("/ask", json={"query": "what the fuck"}).status_code == 401


def test_moderation_reply_has_a_conversation_id(logged_in):
    body = client.post("/ask", json={"query": "what the fuck"}).json()
    assert body["source"] == "moderation" and body["conversation_id"]


@pytest.mark.parametrize("query", ["Who wrote Moby Dick?", "Philip K. Dick novels", "rape case verdict news"])
def test_ordinary_questions_are_not_blocked(logged_in, monkeypatch, query):
    monkeypatch.setattr(main, "run_agent_traced", lambda messages, told: AgentResult("answer", "llm", []))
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
    record = {"sent": "arsenal next match", "held": ["name"], "sources": []}
    new = [AIMessage(content="", tool_calls=[call]), ToolMessage(content="r", tool_call_id="c9", artifact=record), AIMessage(content="a2")]
    monkeypatch.setattr(graph, "agent_graph", SimpleNamespace(invoke=lambda state: {"messages": old + new}))

    result = graph.run_agent_traced(old)
    assert result.searches == ["arsenal next match"]  # what left, not what the model wrote
    assert result.source == "web_search"


def test_memory_turn_after_a_search_turn_is_not_web(monkeypatch):
    old = [HumanMessage(content="q1")] + _tool_round(0) + [AIMessage(content="a1"), HumanMessage(content="q2")]
    monkeypatch.setattr(graph, "agent_graph", SimpleNamespace(invoke=lambda state: {"messages": old + [AIMessage(content="a2")]}))
    result = graph.run_agent_traced(old)
    assert result.source == "llm" and result.searches == []


def test_ask_and_history_report_what_left_and_what_stayed(logged_in, monkeypatch):
    src = [{"title": "T", "url": "https://a.example"}]
    monkeypatch.setattr(main, "run_agent_traced", lambda messages, told: AgentResult("ok", "web_search", ["q"], src, ["name"]))
    body = client.post("/ask", json={"query": "I'm John Smith, any news?"}).json()
    msg = client.get(f"/history/{body['conversation_id']}").json()[0]
    for reply in (body, msg):
        assert reply["searches"] == ["q"] and reply["sources"] == src and reply["held"] == ["name"]
        assert reply["seconds"] is not None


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
    assert {"searches", "masked", "seconds", "held"} <= cols


# ── Pages ──────────────────────────────────────────────────────────────────────

def test_cookie_for_a_missing_user_shows_sign_in_instead_of_looping():
    from app.auth.jwt import create_access_token
    create_table()
    stale = TestClient(main.app)
    stale.cookies.set("oq_token", create_access_token({"sub": "999999"}))
    assert stale.get("/", follow_redirects=False).headers["location"] == "/login"
    assert stale.get("/login", follow_redirects=False).status_code == 200


def test_static_files_are_revalidated():
    assert client.get("/static/app.js").headers["cache-control"] == "no-cache"


def test_history_context_is_the_newest_turns_in_order(logged_in):
    for i in range(8):
        database.save_conversation("long", f"q{i}", f"a{i}", "llm", logged_in["id"])
    newest = database.get_messages_by_conversation("long", logged_in["id"], last=5)
    assert [m["query"] for m in newest] == ["q3", "q4", "q5", "q6", "q7"]
