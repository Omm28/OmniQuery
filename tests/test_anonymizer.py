from types import SimpleNamespace

from app import anonymizer
from app.anonymizer import anonymize, deanonymize


def test_no_pii_returns_text_unchanged():
    text, mapping = anonymize("What is TCP vs UDP?")
    assert text == "What is TCP vs UDP?"
    assert mapping == {}


def test_placeholders_are_numbered_in_reading_order():
    text, mapping = anonymize("Email a@x.com then b@y.com")
    assert text == "Email <EMAIL_ADDRESS_1> then <EMAIL_ADDRESS_2>"
    assert mapping == {"<EMAIL_ADDRESS_1>": "a@x.com", "<EMAIL_ADDRESS_2>": "b@y.com"}


def test_repeated_value_reuses_placeholder():
    text, mapping = anonymize("John Smith met John Smith")
    assert text == "<PERSON_1> met <PERSON_1>"
    assert mapping == {"<PERSON_1>": "John Smith"}


def test_shared_mapping_is_consistent_across_calls():
    mapping: dict[str, str] = {}
    first, _ = anonymize("I am John Smith, a@x.com", mapping)
    second, _ = anonymize("Did John Smith reply to Jane Doe?", mapping)

    assert first == "I am <PERSON_1>, <EMAIL_ADDRESS_1>"
    # Known value keeps its placeholder; new value takes the next number.
    assert second == "Did <PERSON_1> reply to <PERSON_2>?"
    assert mapping["<PERSON_2>"] == "Jane Doe"


def test_possessive_name_reuses_the_same_placeholder(monkeypatch):
    # Real Presidio/spaCy returns "John Smith's" as the PERSON span.
    class PossessiveAnalyzer:
        def analyze(self, text, **_):
            start = text.index("John")
            end = start + len("John Smith's") if "Smith's" in text else start + len("John Smith")
            return [SimpleNamespace(entity_type="PERSON", start=start, end=end, score=0.85)]

    monkeypatch.setattr(anonymizer, "_analyzer", PossessiveAnalyzer())
    mapping: dict[str, str] = {}
    anonymize("I'm John Smith", mapping)
    text, _ = anonymize("Is John Smith's order here?", mapping)
    assert text == "Is <PERSON_1>'s order here?"
    assert mapping == {"<PERSON_1>": "John Smith"}


def test_overlapping_spans_keep_highest_score(monkeypatch):
    class OverlapAnalyzer:
        def analyze(self, text, **_):
            return [
                SimpleNamespace(entity_type="URL", start=4, end=12, score=0.5),
                SimpleNamespace(entity_type="EMAIL_ADDRESS", start=0, end=12, score=1.0),
            ]

    monkeypatch.setattr(anonymizer, "_analyzer", OverlapAnalyzer())
    text, mapping = anonymize("bob@ex.ample!")
    assert text == "<EMAIL_ADDRESS_1>!"
    assert mapping == {"<EMAIL_ADDRESS_1>": "bob@ex.ample"}


def test_round_trip_restores_original():
    original = "Ask Jane Doe at jane@corp.io about John Smith"
    masked, mapping = anonymize(original)
    assert "Jane Doe" not in masked and "jane@corp.io" not in masked
    assert deanonymize(masked, mapping) == original


def test_deanonymize_with_empty_mapping_is_noop():
    assert deanonymize("hello <PERSON_1>", {}) == "hello <PERSON_1>"
