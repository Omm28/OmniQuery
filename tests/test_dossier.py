import json
from types import SimpleNamespace

import pytest

import app.dossier as dossier


@pytest.fixture
def snoop(monkeypatch):
    """Replace the model; returns a setter for its guesses and what it was shown."""
    shown, reply = [], []

    def invoke(messages):
        shown.append(messages[-1].content)
        return SimpleNamespace(content=json.dumps({"guesses": reply}))

    monkeypatch.setattr(dossier, "_snoop", SimpleNamespace(invoke=invoke))
    dossier._read.cache_clear()
    yield SimpleNamespace(shown=shown, reply=reply)
    dossier._read.cache_clear()


def guess(text, searches, sureness="likely"):
    return {"topic": "home", "guess": text, "sureness": sureness, "searches": searches}


def test_guesses_without_real_evidence_are_dropped(snoop):
    snoop.reply += [guess("No evidence", []), guess("Made-up evidence", [0, 7]), guess("Real", [2, 9])]
    assert [(g["guess"], g["searches"]) for g in dossier.profile(["a", "b"])] == [("Real", [1])]


def test_repeated_guesses_merge_and_the_surest_come_first(snoop):
    snoop.reply += [guess("Weak one", [1], "weak"), guess("Strong one", [1, 2], "strong"), guess("weak  ONE", [1])]
    assert [g["guess"] for g in dossier.profile(["a", "b"])] == ["Strong one", "Weak one"]


def test_one_search_is_never_strong_evidence(snoop):
    snoop.reply.append(guess("They live in Mumbai", [1], "strong"))
    assert dossier.profile(["weather in Mumbai"])[0]["sureness"] == "likely"


def test_repeated_searches_are_shown_once_and_citations_still_line_up(snoop):
    snoop.reply.append(guess("x", [2]))
    assert dossier.profile(["Pune  weather", "pune weather", "rent in Pune"])[0]["searches"] == [2]
    assert snoop.shown == ["1. Pune  weather\n2. rent in Pune"]


def test_only_the_newest_searches_are_shown(snoop):
    snoop.reply.append(guess("x", [1]))
    searches = [f"search {i}" for i in range(dossier.MAX_SEARCHES + 5)]
    assert dossier.profile(searches)[0]["searches"] == [5]


def test_nothing_sent_means_no_model_call(snoop):
    assert dossier.profile([]) == [] and snoop.shown == []


def test_the_same_searches_are_read_once(snoop):
    dossier.profile(["a"]), dossier.profile(["a"])
    assert len(snoop.shown) == 1
