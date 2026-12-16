"""
PII Anonymization module — powered by Microsoft Presidio.

Usage:
    from app.anonymizer import anonymize, deanonymize

    anon_text, mapping = anonymize("Call me at 555-1234 or email john@example.com")
    # anon_text  → "Call me at <PHONE_NUMBER_1> or email <EMAIL_ADDRESS_1>"
    # mapping    → {"<PHONE_NUMBER_1>": "555-1234", "<EMAIL_ADDRESS_1>": "john@example.com"}

    restored = deanonymize(agent_reply, mapping)
    # Replaces placeholders back with the originals in the agent's response.

To mask a whole conversation consistently, pass the same ``mapping`` to every
call: a value seen before reuses its placeholder, and new values get the next
free number for their entity type.
"""

from __future__ import annotations

import logging
import re
from typing import Dict, Optional, Tuple

log = logging.getLogger(__name__)

_ENTITIES = [
    "PERSON",
    "EMAIL_ADDRESS",
    "PHONE_NUMBER",
    "CREDIT_CARD",
    "IP_ADDRESS",
    "US_SSN",
    "US_BANK_NUMBER",
    "US_DRIVER_LICENSE",
    "US_ITIN",
    "US_PASSPORT",
    "MEDICAL_LICENSE",
    "URL",
    "LOCATION",
]

_SCORE_THRESHOLD = 0.5

_PLACEHOLDER_RE = re.compile(r"^<([A-Z_]+)_(\d+)>$")

# Loaded on first use: building the analyzer loads a large spaCy model, which
# should not happen at import time (slow startup, and tests can inject a fake).
_analyzer = None


def _get_analyzer():
    global _analyzer
    if _analyzer is None:
        from presidio_analyzer import AnalyzerEngine

        _analyzer = AnalyzerEngine()
    return _analyzer


def _drop_overlaps(results: list) -> list:
    """Keep the highest-scoring result where detected spans overlap."""
    kept: list = []
    for r in sorted(results, key=lambda r: (-r.score, r.start)):
        if all(r.end <= k.start or r.start >= k.end for k in kept):
            kept.append(r)
    return sorted(kept, key=lambda r: r.start)


def anonymize(
    text: str, mapping: Optional[Dict[str, str]] = None
) -> Tuple[str, Dict[str, str]]:
    """
    Detect and replace PII in *text* with stable placeholders.

    Placeholders look like ``<ENTITY_TYPE_N>``, numbered in reading order,
    e.g. ``<EMAIL_ADDRESS_1>, <EMAIL_ADDRESS_2>, <PHONE_NUMBER_1>``.

    If *mapping* is given it is updated in place and returned, so several
    texts (e.g. every turn of a conversation) share one set of placeholders.

    Returns
    -------
    anonymized_text : str
        The text with PII replaced by placeholders.
    mapping : dict[str, str]
        ``{placeholder: original_value}`` so the caller can later restore PII
        in the agent's response via :func:`deanonymize`.
    """
    if mapping is None:
        mapping = {}

    if not text or not text.strip():
        return text, mapping

    results = _get_analyzer().analyze(
        text=text,
        language="en",
        entities=_ENTITIES,
        score_threshold=_SCORE_THRESHOLD,
    )
    if not results:
        return text, mapping

    results = _drop_overlaps(results)

    by_value = {original: ph for ph, original in mapping.items()}
    counters: Dict[str, int] = {}
    for ph in mapping:
        m = _PLACEHOLDER_RE.match(ph)
        if m:
            counters[m.group(1)] = max(counters.get(m.group(1), 0), int(m.group(2)))

    pieces: list[str] = []
    cursor = 0
    for result in results:
        end = result.end
        # spaCy often includes a possessive ("John Smith's"); keep it outside
        # the placeholder so the name maps to the same token in every turn.
        if result.entity_type == "PERSON":
            for suffix in ("'s", "’s"):
                if text[result.start:end].endswith(suffix) and end - len(suffix) > result.start:
                    end -= len(suffix)
                    break
        original = text[result.start:end]
        placeholder = by_value.get(original)
        if placeholder is None:
            entity = result.entity_type
            counters[entity] = counters.get(entity, 0) + 1
            placeholder = f"<{entity}_{counters[entity]}>"
            mapping[placeholder] = original
            by_value[original] = placeholder
        pieces.append(text[cursor:result.start])
        pieces.append(placeholder)
        cursor = end
    pieces.append(text[cursor:])

    log.info(
        "anonymizer | detected %d PII entities | types=%s",
        len(results),
        sorted({r.entity_type for r in results}),
    )
    return "".join(pieces), mapping


def deanonymize(text: str, mapping: Dict[str, str]) -> str:
    """
    Restore PII placeholders in *text* using the ``mapping`` from :func:`anonymize`.

    If the agent's response never echoed a placeholder the result is returned
    unchanged — this is always safe to call even when ``mapping`` is empty.

    Example
    -------
    >>> deanonymize("Send a reply to <EMAIL_ADDRESS_1>", {"<EMAIL_ADDRESS_1>": "john@example.com"})
    'Send a reply to john@example.com'
    """
    if not mapping:
        return text

    result = text
    for placeholder, original in mapping.items():
        result = result.replace(placeholder, original)

    return result
