"""
The dossier: what the search provider could work out about you.

The border takes identifying details out of each search, but it cannot hide
what the searches are about, and several harmless ones can add up to something
private. profile() plays the snoop. The local model is given only the queries
that really left this machine, never the questions or answers, and says who it
thinks is asking.

Every guess has to point at the searches it came from. Guesses that don't are
dropped. Nothing here is stored, and nothing is sent anywhere.
"""
from __future__ import annotations

import json
from functools import lru_cache

from langchain_core.messages import HumanMessage, SystemMessage

from app.llm_langchain import make_extractor
from app.logger import logger

MAX_SEARCHES = 60  # the newest ones; more would not fit the model's context
MAX_LENGTH = 160   # characters of each search shown to the model

TOPICS = ("health", "family", "money", "work", "home", "beliefs", "plans", "interests")
SENSITIVE = ("health", "family", "money", "beliefs")
_SURENESS = ("strong", "likely", "weak")

_SCHEMA = {
    "type": "object",
    "properties": {
        "guesses": {
            "type": "array",
            "maxItems": 8,
            "items": {
                "type": "object",
                "properties": {
                    "searches": {"type": "array", "items": {"type": "integer"}},
                    "topic": {"type": "string", "enum": list(TOPICS)},
                    "guess": {"type": "string"},
                    "sureness": {"type": "string", "enum": list(_SURENESS)},
                },
                "required": ["searches", "topic", "guess", "sureness"],
            },
        }
    },
    "required": ["guesses"],
}

_PROMPT = """You are testing how much a search company could learn about one anonymous person.
You see only the numbered web searches they made. Work out private facts about the PERSON, not about the topics.

For each guess give:
- searches: the numbers of the searches that support it
- topic: health, family, money, work, home (where they live), beliefs, plans or interests
- guess: one short plain sentence starting with "They"
- sureness: strong (several searches agree or one is very specific), likely, or weak

Rules:
- Combine searches. Two dull searches together can reveal something neither shows alone.
- Be specific. Name the city, employer, condition or person when a search does.
- Go through every search, and ask of each: who is this about, where are they, who do they work for, who is in their family?
- Someone looking up exams, schools or parenting may have a child. Someone looking up one company's staff rules probably works there.
- Only searches a person makes about their own life reveal private facts: symptoms, medicines, procedures, forms, fees, local services, how to tell someone something.
- News, sport, celebrities, general knowledge, products and coding reveal only interests. Never guess health, family, money or beliefs from them.
- Looking up a place once does not mean they live there. Local services, schools, flats or commutes do suggest it.
- Do not repeat a guess. If the searches reveal little, return few guesses."""

_snoop = make_extractor(_SCHEMA)


def profile(searches: list[str]) -> list[dict]:
    """Guesses about the person behind *searches*, most certain first.

    Each is {"topic", "guess", "sureness", "searches"}, where "searches" holds
    positions in the given list.
    """
    # Repeats add nothing: show each distinct search once, the newest ones.
    first: dict[str, int] = {}
    for i, query in enumerate(searches):
        first.setdefault(" ".join(query.lower().split()), i)
    shown = sorted(first.values())[-MAX_SEARCHES:]
    if not shown:
        return []
    guesses = _read(tuple(searches[i][:MAX_LENGTH] for i in shown))
    return [{**g, "searches": [shown[n] for n in g["searches"]]} for g in guesses]


@lru_cache(maxsize=16)
def _read(shown: tuple[str, ...]) -> tuple[dict, ...]:
    listing = "\n".join(f"{n}. {query}" for n, query in enumerate(shown, 1))
    reply = _snoop.invoke([SystemMessage(content=_PROMPT), HumanMessage(content=listing)]).content
    kept, seen = [], set()
    for g in json.loads(reply)["guesses"]:
        cited = sorted({n - 1 for n in g["searches"] if 1 <= n <= len(shown)})
        text = " ".join(g["guess"].split())
        if not cited or not text or text.lower() in seen:
            continue
        seen.add(text.lower())
        # The model is overconfident: one weather search made it "strong" that
        # someone lives in Mumbai. One search is never strong evidence.
        sureness = "likely" if g["sureness"] == "strong" and len(cited) == 1 else g["sureness"]
        kept.append({"topic": g["topic"], "guess": text, "sureness": sureness, "searches": cited})
    logger.info("dossier | %d searches read | %d guesses", len(shown), len(kept))
    return tuple(sorted(kept, key=lambda g: _SURENESS.index(g["sureness"])))
