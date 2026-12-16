from datetime import date

import httpx
from langchain_core.tools import tool

from app.config import (
    TAVILY_API_KEY,
    SEARCH_MAX_RESULTS,
    SEARCH_RECENCY_DAYS,
)
from app.logger import logger
import os

# Search strategy (see _build_payload). "recency" won the eval in eval/README.md;
# "legacy" is the original behaviour, kept for comparison.
SEARCH_MODE: str = os.getenv("SEARCH_MODE", "recency")

_RECENCY_KEYWORDS = frozenset({
    "today", "yesterday", "tonight", "last night", "this morning",
    "latest", "recent", "now", "live", "score", "result", "match",
    "news", "update", "current", "breaking", "just", "week",
    "ipl", "nba", "nfl", "premier league", "cricket", "football",
    "stock", "price", "weather",
})

def _is_time_sensitive(query: str) -> bool:
    lowered = query.lower()
    return any(kw in lowered for kw in _RECENCY_KEYWORDS)

# Phrases that mean "something that happened in the last few days".
_WEEK_PHRASES = (
    "today", "tonight", "yesterday", "last night", "this morning", "this week",
    "last week", "this weekend", "last weekend", "monday night", "sunday night",
    "thursday night",
)
# Phrases that mean "the most recent state of things" (results, tables, form).
_MONTH_PHRASES = (
    "latest", "most recent", "right now", "currently", "current", "this season",
    "so far", "standings", "table", "top scorer", "live", "last race",
    "last game", "last match", "last fixture",
)
# Future events: fixture/calendar pages are not "news", so never filter these.
_UPCOMING_PHRASES = (
    "next", "upcoming", "schedule", "fixture list", "fixtures", "when is",
    "when does", "kick-off", "kickoff", "tip-off",
)


def recency_window(query: str, today: date | None = None) -> str | None:
    """Tavily time_range for a query: 'week', 'month' or None (no filter)."""
    today = today or date.today()
    lowered = query.lower()
    # Note: explicit dates are NOT a trigger. Models append today's date to
    # almost every query ("IPL 2026 winner December 16, 2026"), which would
    # hide the June articles that hold the answer.
    if any(p in lowered for p in _UPCOMING_PHRASES):
        return None
    if any(p in lowered for p in _WEEK_PHRASES):
        return "week"
    if any(p in lowered for p in _MONTH_PHRASES):
        return "month"
    return None


def _build_payload(query: str, mode: str) -> dict:
    time_sensitive = _is_time_sensitive(query)
    payload = {
        "api_key": TAVILY_API_KEY,
        "query": query,
        "search_depth": "advanced" if time_sensitive else "basic",
        "max_results": SEARCH_MAX_RESULTS,
        "include_answer": True,
    }
    if mode == "legacy":
        # Note: Tavily only honours `days` together with topic="news", so this
        # recency filter is silently ignored by the API.
        if time_sensitive:
            payload["days"] = SEARCH_RECENCY_DAYS
    elif mode == "no_summary":
        # Tavily's generated answer is often confidently wrong on recent
        # events, and small models copy it verbatim. Give them sources only.
        payload["include_answer"] = False
    elif mode == "recency":
        payload["include_answer"] = False
        window = recency_window(query)
        if window:
            payload["topic"] = "news"
            payload["time_range"] = window
    else:
        raise ValueError(f"Unknown SEARCH_MODE {mode!r}")
    return payload


def _search_tavily(query: str) -> str:
    url = "https://api.tavily.com/search"
    payload = _build_payload(query, SEARCH_MODE)

    logger.info(
        "Tavily search | mode=%s | query=%r | depth=%s | topic=%s | time_range=%s",
        SEARCH_MODE, query, payload["search_depth"], payload.get("topic", "general"), payload.get("time_range"),
    )
    response = httpx.post(url, json=payload, timeout=15)
    response.raise_for_status()
    data = response.json()

    parts: list[str] = []

    if data.get("answer"):
        parts.append(f"Summary: {data['answer']}")

    for i, result in enumerate(data.get("results", []), start=1):
        title       = result.get("title", "")
        snippet     = result.get("content", "")
        url_        = result.get("url", "")
        published   = result.get("published_date", "")
        date_tag    = f" [{published}]" if published else ""
        parts.append(f"[{i}] {title}{date_tag}\n{snippet}\nSource: {url_}")

    if not parts:
        return "No results found."
    if SEARCH_MODE != "legacy":
        # Small models can't tell past fixtures from future ones without a
        # reference point, so state today's date next to the evidence.
        today = date.today()
        parts.insert(0, f"Search run on {today:%A, %B} {today.day}, {today.year}. "
                        "Results are not sorted by date; check each date against today.")
    return "\n\n".join(parts)

@tool
def web_search(query: str) -> str:
    """Search the web for up-to-date information on any topic.

    Use this tool when the query asks about recent or real-time information
    (news, prices, weather, sports scores, current events, or anything where
    being out-of-date would give a wrong answer).

    Questions about recent events ("today", "this week", "latest", standings)
    are searched in recent news. Other queries search the whole web, so results
    can be old: check each result's date. Results are not sorted by date.

    Args:
        query: The search query string.

    Returns:
        A formatted string of search results with titles, snippets, source URLs,
        and publication dates where available.
    """
    try:
        return _search_tavily(query)
    except httpx.HTTPStatusError as exc:
        logger.error("Search HTTP error %d: %s", exc.response.status_code, exc)
        raise RuntimeError(f"Search API returned {exc.response.status_code}") from exc
    except Exception as exc:
        logger.error("Search failed: %s", exc)
        raise RuntimeError(f"Search failed: {exc}") from exc
