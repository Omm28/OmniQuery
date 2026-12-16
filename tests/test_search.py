from datetime import date

import pytest

from app.tools import search
from app.tools.search import _build_payload, recency_window

TODAY = date(2026, 12, 16)


@pytest.mark.parametrize(
    "query, expected",
    [
        ("Monday Night Football final score this week", "week"),
        ("who won the game last night", "week"),
        ("Premier League table right now", "month"),
        ("Formula 1 latest race winner", "month"),
        ("Formula 1 last race winner December 16, 2026", "month"),
        ("IPL 2026 winner", None),  # named past event: don't hide June articles
        ("IPL 2026 winner December 16, 2026", None),  # model-appended date is not a trigger
        ("Arsenal next match December 16, 2026", None),  # upcoming: fixture pages aren't news
        ("when is the next Lakers game tonight", None),
        ("2026 FIFA World Cup winner", None),
        ("Who won the World Cup in 2014", None),
    ],
)
def test_recency_window(query, expected):
    assert recency_window(query, TODAY) == expected


def test_legacy_mode_keeps_original_payload():
    p = _build_payload("IPL score today", "legacy")
    assert p["include_answer"] is True
    assert "topic" not in p  # the original bug: `days` without topic="news"
    assert p["days"] == search.SEARCH_RECENCY_DAYS


def test_no_summary_mode_drops_generated_answer():
    p = _build_payload("IPL score today", "no_summary")
    assert p["include_answer"] is False
    assert "days" not in p and "topic" not in p


def test_recency_mode_uses_news_filter_only_when_recent():
    recent = _build_payload("who won the game last night", "recency")
    assert recent["topic"] == "news" and recent["time_range"] == "week"
    assert recent["include_answer"] is False

    past = _build_payload("2026 FIFA World Cup winner", "recency")
    assert "topic" not in past and "time_range" not in past


def test_unknown_mode_is_rejected():
    with pytest.raises(ValueError):
        _build_payload("x", "bogus")
