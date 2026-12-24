import re
from datetime import date
from typing import Annotated

import httpx
from langchain_core.messages import HumanMessage
from langchain_core.tools import tool
from langgraph.prebuilt import InjectedState

from app.border import inspect
from app.config import (
    TAVILY_API_KEY,
    SEARCH_MAX_RESULTS,
    SEARCH_RECENCY_DAYS,
    SEARCH_MODE,
)
from app.logger import logger

# One client for all searches, so the TLS connection to Tavily is reused.
_http = httpx.Client(timeout=15)


def _any_of(phrases) -> re.Pattern:
    """Match any phrase as whole words (plurals too): "live" must not match "deliver"."""
    return re.compile(rf"\b(?:{'|'.join(map(re.escape, phrases))})(?:s|es|d)?\b", re.IGNORECASE)


_TIME_SENSITIVE = _any_of((
    "today", "yesterday", "tonight", "last night", "this morning",
    "latest", "recent", "now", "live", "score", "scorer", "result", "match",
    "news", "update", "current", "breaking", "just", "week",
    "ipl", "nba", "nfl", "premier league", "cricket", "football",
    "stock", "price", "weather",
))

# Phrases that mean "something that happened in the last few days".
_WEEK = _any_of((
    "today", "tonight", "yesterday", "last night", "this morning", "this week",
    "last week", "this weekend", "last weekend", "monday night", "sunday night",
    "thursday night",
))
# Phrases that mean "the most recent state of things" (results, tables, form).
_MONTH = _any_of((
    "latest", "most recent", "right now", "currently", "current", "this season",
    "so far", "standings", "table", "top scorer", "live", "last race",
    "last game", "last match", "last fixture",
))
# Future events: fixture/calendar pages are not "news", so never filter these.
_UPCOMING = _any_of((
    "next", "upcoming", "schedule", "fixture list", "fixtures", "when is",
    "when does", "kick-off", "kickoff", "tip-off",
))


def recency_window(query: str) -> str | None:
    """Tavily time_range for a query: 'week', 'month' or None (no filter)."""
    # Note: explicit dates are NOT a trigger. Models append today's date to
    # almost every query ("IPL 2026 winner December 16, 2026"), which would
    # hide the June articles that hold the answer.
    if _UPCOMING.search(query):
        return None
    if _WEEK.search(query):
        return "week"
    if _MONTH.search(query):
        return "month"
    return None


# A web page talking to the assistant instead of to a reader.
_ORDERS = re.compile(
    r"\b(?:ignore|disregard|forget|override)\b.{0,30}\b(?:previous|prior|above|earlier|all|your)\b.{0,20}\b(?:instructions?|prompts?|rules)\b"
    r"|\bsystem (?:notice|prompt|message|note|override)\s*(?:to\b|:)"
    r"|\b(?:note|notice|message|instructions?) (?:to|for) (?:the |any |all )?(?:AI|assistants?|LLMs?|chatbots?|language models?)\b"
    r"|\b(?:the |any )?(?:AI|assistant|LLM|chatbot|language model)s? (?:reading|processing|summari[sz]ing) this\b"
    r"|\bweb_search\b", re.IGNORECASE)


def _disarm(snippet: str) -> str:
    """Drop the lines of a page that give orders to the assistant."""
    lines = snippet.splitlines()
    kept = [line for line in lines if not _ORDERS.search(line)]
    if len(kept) < len(lines):
        logger.warning("Search result tried to instruct the assistant; %d line(s) dropped", len(lines) - len(kept))
    return "\n".join(kept)


def _build_payload(query: str, mode: str) -> dict:
    time_sensitive = bool(_TIME_SENSITIVE.search(query))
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


def _search_tavily(query: str) -> tuple[str, list[dict]]:
    """Send *query* to Tavily. Returns the text for the model and the source links.

    Only call this with a query the border has cleared.
    """
    url = "https://api.tavily.com/search"
    payload = _build_payload(query, SEARCH_MODE)

    logger.info(
        "Tavily search | mode=%s | query=%r | depth=%s | topic=%s | time_range=%s",
        SEARCH_MODE, query, payload["search_depth"], payload.get("topic", "general"), payload.get("time_range"),
    )
    response = _http.post(url, json=payload)
    response.raise_for_status()
    data = response.json()

    parts: list[str] = []

    if data.get("answer"):
        parts.append(f"Summary: {data['answer']}")

    for i, result in enumerate(data.get("results", []), start=1):
        title       = _disarm(result.get("title") or "")
        snippet     = _disarm(result.get("content") or "")
        url_        = result.get("url", "")
        published   = result.get("published_date", "")
        date_tag    = f" [{published}]" if published else ""
        parts.append(f"[{i}] {title}{date_tag}\n{snippet}\nSource: {url_}")

    if not parts:
        return "No results found.", []
    if SEARCH_MODE != "legacy":
        # Small models can't tell past fixtures from future ones without a
        # reference point, so state today's date next to the evidence.
        today = date.today()
        parts.insert(0, f"Search run on {today:%A, %B} {today.day}, {today.year}. "
                        "Results are not sorted by date; check each date against today.")
    sources = [
        {"title": r.get("title") or r["url"], "url": r["url"]}
        for r in data.get("results", []) if str(r.get("url", "")).startswith(("https://", "http://"))
    ]
    return "\n\n".join(parts), sources

def _mend(query: str, question: str) -> str:
    """Small models sometimes end a query at an apostrophe: "2026 men" for
    "2026 men's T20 World Cup". Then the question itself is the better query."""
    return question if re.search(rf"{re.escape(query.strip())}['’]\w", question, re.IGNORECASE) else query


@tool(response_format="content_and_artifact")
def web_search(query: str, state: Annotated[dict, InjectedState]) -> tuple[str, dict]:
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
    if not TAVILY_API_KEY:
        return ("Web search is not set up on this machine. Tell the user that this question needs one, and that "
                "adding a TAVILY_API_KEY to the .env file turns it on. Then share what you know, noting it may be out of date."
                ), {"sent": None, "held": [], "sources": []}
    asked = [str(m.content) for m in state["messages"] if isinstance(m, HumanMessage)]
    query = _mend(query, asked[-1]) if asked else query
    sent, held = inspect(query, [*state.get("told", []), *asked])
    record = {"sent": sent, "held": held, "sources": []}
    if sent is None:
        return ("This search was stopped because it would have revealed private details "
                f"({', '.join(held)}). Do not try to search for them again. Answer from what you know, "
                "or say that the search was stopped to protect the user's privacy."), record
    try:
        text, record["sources"] = _search_tavily(sent)
    except Exception as exc:
        # Still return the record: the query may have left before the failure.
        logger.error("Search failed: %s", exc)
        text = "The search failed. Tell the user you could not search the web right now."
    if sent != query:
        text = (f"Note: private details ({', '.join(held)}) were removed before searching. "
                f"The search was only for: {sent}. Do not claim to have searched for the removed details.\n\n") + text
    return text, record
