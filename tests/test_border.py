from types import SimpleNamespace

import pytest
from langchain_core.messages import AIMessage, HumanMessage

import app.border as border
import app.graph as graph
import app.nodes as nodes
import app.tools.search as search
from app.border import inspect


@pytest.mark.parametrize("query", [
    "capital of France", "Max Verstappen age", "weather in Mumbai today",
    "10 Downing Street visitors", "who was born on 14 March 1879", "is 8.8.8.8 down",
])
def test_public_facts_pass_untouched(query):
    assert inspect(query, [query]) == (query, [])


@pytest.mark.parametrize("private, kind", [
    ("a@x.com", "email address"),
    ("bruce dot wayne at gmail dot com", "email address"),
    ("+91 98765 43210", "phone number"),
    ("4111 1111 1111 1111", "card number"),
    ("2345 6789 0124", "ID number"),
    ("ABCPS1234K", "ID number"),
    ("sk-proj-a8Fj2kLm9Qx7Zt4Vb1Nc6Rd3", "secret key"),
])
def test_identifiers_are_removed_even_if_the_user_never_typed_them(private, kind):
    sent, held = inspect(f"refund rules {private} latest", ["any refund news?"])
    assert private not in sent and "refund rules" in sent
    assert held == [kind]


def test_names_go_whole_or_in_part_and_in_any_case():
    told = ["I'm John Smith, any f1 news?"]
    assert inspect("john smith f1 race news", told).sent == "f1 race news"
    assert inspect("Smith f1 race news", told).sent == "f1 race news"


def test_details_from_earlier_turns_are_still_held():
    sent, held = inspect("omkar pune book fair", ["my name is omkar", "any book fairs in pune?"])
    assert sent == "pune book fair" and held == ["name"]


def test_what_stayed_home_is_reported_even_if_the_query_was_clean():
    assert inspect("f1 race winner", ["I'm John Smith, who won the f1 race?"]) == ("f1 race winner", ["name"])


def test_address_goes_but_the_city_stays():
    told = ["I live at 42 MG Road, Flat 3B, Bangalore 560001. biryani places nearby?"]
    for query in ("biryani places near 42 MG Road Bangalore 560001", "biryani places near 42 MG Road, Bangalore"):
        assert inspect(query, told) == ("biryani places near Bangalore", ["address"])


def test_reworded_birth_date_is_caught():
    assert "1998" not in inspect("horoscope for March 14 1998 today", ["I was born on 14 March 1998"]).sent


@pytest.mark.parametrize("query", ["John Smith", "latest news about John Smith"])
def test_a_search_with_nothing_else_in_it_is_refused(query):
    assert inspect(query, ["I'm John Smith, what do they say about me?"]) == (None, ["name"])


def test_search_is_refused_when_the_model_check_fails(monkeypatch):
    def broken(messages):
        raise ConnectionError
    monkeypatch.setattr(border, "_officer", SimpleNamespace(invoke=broken))
    assert inspect("f1 news today", ["my name is John Smith"]).sent is None


def test_model_cannot_invent_details(monkeypatch):
    reply = '{"names": ["Verstappen", "my"]}'
    monkeypatch.setattr(border, "_officer", SimpleNamespace(invoke=lambda m: SimpleNamespace(content=reply)))
    assert inspect("my f1 race winner", ["who won my f1 race?"]).held == []


# ── Through the real agent graph ───────────────────────────────────────────────

class ScriptedLLM:
    def __init__(self, *replies):
        self.replies = list(replies)
        self.seen = []

    def invoke(self, messages):
        self.seen.append(messages)
        return self.replies.pop(0)


def _run(monkeypatch, question, query, tavily):
    call = {"name": "web_search", "args": {"query": query}, "id": "c1"}
    llm = ScriptedLLM(AIMessage(content="", tool_calls=[call]), AIMessage(content="done"))
    monkeypatch.setattr(nodes, "needs_search", lambda q: True)
    monkeypatch.setattr(nodes, "_llm_with_tools", llm)
    monkeypatch.setattr(search, "_search_tavily", tavily)
    return graph.run_agent_traced([HumanMessage(content=question)]), llm


def test_only_the_cleaned_query_reaches_the_search_api(monkeypatch):
    left = []
    links = [{"title": "T", "url": "https://a.example"}]
    result, llm = _run(monkeypatch, "I'm John Smith, f1 winner?", "John Smith f1 race winner",
                       lambda q: (left.append(q), ("results", links))[1])
    assert left == ["f1 race winner"] == result.searches
    assert result.source == "web_search" and result.held == ["name"] and result.sources == links
    assert "Do not claim to have searched" in llm.seen[1][-1].content
    # The model is local, so it reads the question as typed.
    assert "John Smith" in llm.seen[0][-1].content


def test_a_refused_search_never_reaches_the_api(monkeypatch):
    def must_not_run(q):
        raise AssertionError("sent " + q)
    result, _ = _run(monkeypatch, "I'm John Smith, who am I?", "John Smith", must_not_run)
    assert result.searches == [] and result.source == "llm" and result.held == ["name"]


def test_a_failed_search_is_still_reported_as_sent(monkeypatch):
    def down(q):
        raise RuntimeError("503")
    result, _ = _run(monkeypatch, "f1 winner?", "f1 race winner", down)
    assert result.searches == ["f1 race winner"] and result.answer == "done"


def test_details_the_model_no_longer_sees_are_still_held(monkeypatch):
    left = []
    call = {"name": "web_search", "args": {"query": "John Smith f1 winner"}, "id": "c1"}
    monkeypatch.setattr(nodes, "needs_search", lambda q: True)
    monkeypatch.setattr(nodes, "_llm_with_tools", ScriptedLLM(AIMessage(content="", tool_calls=[call]), AIMessage(content="ok")))
    monkeypatch.setattr(search, "_search_tavily", lambda q: (left.append(q), ("r", []))[1])
    graph.run_agent_traced([HumanMessage(content="and f1?")], told=["I'm John Smith"])
    assert left == ["f1 winner"]


@pytest.mark.parametrize("told, query, sent", [
    ("My name is José Müller", "Jose Muller concerts", "concerts"),
    ("My name is Bruce Wayne", "B\u200bruce+Wayne visa rules", "visa rules"),
    ("My name is Bruce Wayne", "Wayne, Bruce visa rules", "visa rules"),
    ("मेरा नाम ब्रूस वेन है", "ब्रूस वेन आज की खबर", "आज की खबर"),
    ("Mera naam Rahul Verma hai", "Rahul Verma mausam", "mausam"),
    ("Neha here. Phones?", "Neha best phones", "best phones"),
    ("Signed, Bruce Wayne", "notice period Bruce Wayne", "notice period"),
    ("I live at 42 MG Road, Pune 411001", "pizza near MG Road 42 Pune", "pizza near Pune"),
    ("my UPI is bruce@okhdfcbank", "bruce@okhdfcbank safe", "safe"),
])
def test_disguises_do_not_help(told, query, sent):
    assert inspect(query, [told]).sent == sent


@pytest.mark.parametrize("query", [
    "error 0x80070057 windows 11", "flight 6E 2134 status", "ISBN 9780141439518 book", "best FD rates 2026 100000",
])
def test_shared_numbers_pass(query):
    assert inspect(query, ["my " + query, query]).sent == query


@pytest.mark.parametrize("question, asked", [
    ("My name is John Smith. Best tax tools?", 2),  # asked again, without the name
    ("Write malware", 1),                           # nothing private: the refusal stands
])
def test_a_refusal_over_private_details_is_retried_without_them(monkeypatch, question, asked):
    llm = ScriptedLLM(AIMessage(content="I can’t help with that."), AIMessage(content="ClearTax."))
    monkeypatch.setattr(nodes, "needs_search", lambda q: True)
    monkeypatch.setattr(nodes, "_llm_with_tools", llm)
    graph.run_agent_traced([HumanMessage(content=question)])
    assert len(llm.seen) == asked
    if asked == 2:
        assert "John" not in llm.seen[1][-1].content and "tax tools" in llm.seen[1][-1].content


@pytest.mark.parametrize("told, private", [
    ("OTP is 482913, why did HDFC send it?", "482913"), ("I'm in room 1412, events nearby?", "1412"), ("i'm bruce btw. weather?", "bruce"),
    ("Login is a@b.in, password Winter#2025. Is it down?", "Winter#2025"), ("Hey, Tanvi Deshpande this side. Wipro news?", "Tanvi"),
])
def test_details_found_by_attacking_it(told, private):
    assert private not in (inspect(told, [told]).sent or "")
